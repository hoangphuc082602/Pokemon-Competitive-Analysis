"""Replay crawler (#206): replays of one format -> the Parquet file the parser reads. The replay site is faked."""
import json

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
    monkeypatch.setattr(data_vgc.requests, "get", site.get)
    monkeypatch.setattr("time.sleep", lambda _: None)

    def call(*options):
        data_vgc.main(["--formats", FMT, "--num_workers", "0", "--logs", str(tmp_path / "logs"), *options])

    call.site, call.out, call.logs = site, tmp_path / "source", tmp_path / "logs"
    return call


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
    kept = json.loads((crawl.logs / f"logs_{FMT}.json").read_text(encoding="utf-8"))
    assert len(kept) == 5
    crawl.site.replays.append({"id": f"{FMT}-9", "uploadtime": 2000, "log": LOG})
    crawl.site.broken.add(f"{FMT}-9")
    with pytest.raises(ConnectionError):
        crawl("--all-replays", "--out", str(crawl.out))
    assert json.loads((crawl.logs / f"logs_{FMT}.json").read_text(encoding="utf-8")) == kept
    assert not list(crawl.out.glob("*"))


def test_a_rate_limited_replay_is_retried(crawl):
    crawl.site.status[f"{FMT}-2"] = [429, 503]
    crawl("--all-replays", "--out", str(crawl.out))
    assert pq.read_table(crawl.out / f"{FMT}.parquet").num_rows == 5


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
