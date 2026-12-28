"""Replay crawler (#206): replays of one format -> the Parquet file the parser reads. The replay site is faked."""
import pyarrow.parquet as pq
import pytest

from python.crawl_data import data_vgc

FMT = "gen9championsvgc2026regma"
TEAMS = "|poke|p1|Pikachu, L50|\n" * 6 + "|poke|p2|Pikachu, L50|\n" * 6
LOG = "|player|p1|a|1|1200\n|player|p2|b|2|\n" + TEAMS + "\n|\n|start\n|turn|1\n"


class Site:
    """replay.pokemonshowdown.com: a search page lists the replays up to `before`, newest first."""

    def __init__(self, replays):
        self.replays, self.page, self.broken, self.status = replays, 2, set(), {}

    def get(self, url, **_):
        if "search.json" in url:
            before = int(url.rsplit("before=", 1)[1])
            hits = sorted((r for r in self.replays if r["uploadtime"] < before), key=lambda r: -r["uploadtime"])
            return Response([{"id": r["id"], "uploadtime": r["uploadtime"]} for r in hits[:self.page]])
        ident = url.rsplit("/", 1)[1].removesuffix(".json")
        if ident in self.broken:
            raise ConnectionError(ident)
        if self.status.get(ident):
            return Response({}, self.status[ident].pop(0))
        return Response(next(r for r in self.replays if r["id"] == ident))


class Response:
    def __init__(self, data, status=200):
        self.data, self.status_code = data, status

    def raise_for_status(self):
        if self.status_code != 200:
            raise data_vgc.requests.HTTPError(self.status_code, response=self)

    def json(self):
        return self.data


@pytest.fixture
def crawl(tmp_path, monkeypatch):
    replays = [{"id": f"{FMT}-{i}", "uploadtime": 1000 + i, "log": LOG} for i in range(5)]
    replays[3]["log"] = "|j|only one player\n"
    site = Site(replays)
    monkeypatch.setattr(data_vgc.SESSION, "get", site.get)
    monkeypatch.setattr("time.sleep", lambda _: None)

    def call(*options):
        data_vgc.main(["--formats", FMT, "--num_workers", "0", "--logs", str(tmp_path / "logs"), *options])

    call.site, call.out, call.logs = site, tmp_path / "source", tmp_path / "logs"
    return call


def _batches(crawl):
    return {p.name: pq.read_table(p)["id"].to_pylist() for p in (crawl.logs / FMT).glob("*.parquet")}


def test_every_replay_reaches_the_parsers_source_folder(crawl):
    crawl("--all-replays", "--out", str(crawl.out))
    table = pq.read_table(crawl.out / f"{FMT}.parquet")
    assert sorted(table["id"].to_pylist()) == [f"{FMT}-{i}" for i in range(5)]
    assert set(table["formatid"].to_pylist()) == {FMT}
    row = next(r for r in table.to_pylist() if r["id"] == f"{FMT}-2")
    assert row["log"] == LOG and row["uploadtime"] == 1002


def test_without_all_replays_battles_with_no_open_team_sheet_are_left_out(crawl):
    with pytest.raises(SystemExit, match="no replays"):
        crawl("--out", str(crawl.out))
    assert not crawl.out.exists()


def test_an_interrupted_crawl_keeps_its_replays_and_writes_no_source_file(crawl):
    crawl("--read_increment", "4", "--all-replays")
    kept = _batches(crawl)
    assert sum(map(len, kept.values())) == 5
    crawl.site.replays.append({"id": f"{FMT}-9", "uploadtime": 2000, "log": LOG})
    crawl.site.broken.add(f"{FMT}-9")
    with pytest.raises(ConnectionError):
        crawl("--all-replays", "--out", str(crawl.out))
    assert _batches(crawl) == kept
    assert not list(crawl.out.glob("*"))
    crawl.site.broken.clear()
    crawl("--all-replays", "--out", str(crawl.out))
    ids = pq.read_table(crawl.out / f"{FMT}.parquet")["id"].to_pylist()
    assert sorted(ids) == [f"{FMT}-{i}" for i in (0, 1, 2, 3, 4, 9)]


def test_a_large_format_is_kept_in_several_batch_files(crawl):
    """#211: a format can have hundreds of thousands of replays."""
    crawl("--read_increment", "3", "--all-replays", "--out", str(crawl.out))
    batches = _batches(crawl)
    assert len(batches) >= 2 and max(map(len, batches.values())) < 5
    ids = [i for b in batches.values() for i in b]
    assert sorted(ids) == sorted(pq.read_table(crawl.out / f"{FMT}.parquet")["id"].to_pylist()) == [
        f"{FMT}-{i}" for i in range(5)]


def test_the_rating_ranges_count_every_player_once(crawl, capsys):
    crawl("--all-replays")
    out = capsys.readouterr().out
    assert "total logs = 5" in out and "1200-1299: 4" in out       # one player of the four full logs
    assert "unrated:   6" in out                                   # the other one, and both of the log without players


def test_a_rate_limited_replay_is_retried(crawl):
    crawl.site.status[f"{FMT}-2"] = [429, 503, 522]
    crawl("--all-replays", "--out", str(crawl.out))
    assert pq.read_table(crawl.out / f"{FMT}.parquet").num_rows == 5


@pytest.mark.parametrize("fault", [data_vgc.requests.exceptions.ChunkedEncodingError("cut"),
                                   data_vgc.requests.exceptions.JSONDecodeError("no JSON", "", 0)])
def test_a_broken_answer_is_fetched_again(crawl, monkeypatch, fault):
    get, faults = crawl.site.get, [fault]

    def flaky(url, **options):
        if url.endswith(f"{FMT}-2.json") and faults:
            raise faults.pop()
        return get(url, **options)

    monkeypatch.setattr(data_vgc.SESSION, "get", flaky)
    crawl("--all-replays", "--out", str(crawl.out))
    assert not faults and pq.read_table(crawl.out / f"{FMT}.parquet").num_rows == 5


def test_a_replay_the_site_keeps_refusing_stops_the_crawl_instead_of_leaving_a_gap(crawl):
    crawl.site.status[f"{FMT}-2"] = [429] * 50
    with pytest.raises(data_vgc.requests.HTTPError):
        crawl("--all-replays", "--out", str(crawl.out))
    assert not crawl.out.exists()


def test_a_deleted_replay_is_left_out(crawl):
    crawl.site.status[f"{FMT}-2"] = [404] * 50
    crawl("--all-replays", "--out", str(crawl.out))
    assert pq.read_table(crawl.out / f"{FMT}.parquet").num_rows == 4


def test_a_format_without_replays_is_reported(crawl):
    crawl.site.replays.clear()
    with pytest.raises(SystemExit, match=FMT):
        crawl("--all-replays", "--out", str(crawl.out))


def test_a_format_with_a_single_replay_ends(crawl):
    del crawl.site.replays[1:]
    crawl("--all-replays", "--out", str(crawl.out))
    assert pq.read_table(crawl.out / f"{FMT}.parquet")["id"].to_pylist() == [f"{FMT}-0"]
