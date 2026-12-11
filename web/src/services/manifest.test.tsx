// @vitest-environment jsdom
import { cleanup, renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { manifestFixture } from "./manifest.fixtures";
import { sharedFetcher, useManifest } from "./manifest";

const MANIFEST = manifestFixture();

afterEach(cleanup);   // vitest runs without globals, so RTL does not clean up by itself

describe("useManifest", () => {
  it("starts loading, then gives the parsed manifest", async () => {
    const urls: string[] = [];
    const { result } = renderHook(() => useManifest(async (url) => { urls.push(url); return MANIFEST; }, "base/"));
    expect(result.current.status).toBe("loading");
    await waitFor(() => expect(result.current.status).toBe("ready"));
    expect(result.current.status === "ready" && result.current.manifest.snapshot_date).toBe("2026-10-14");
    expect(urls).toEqual(["base/manifest.json"]);
  });

  it("reports a data error (wrong schema) instead of throwing", async () => {
    const { result } = renderHook(() => useManifest(async () => ({ ...MANIFEST, schema_version: 1 }), "base/"));
    await waitFor(() => expect(result.current.status).toBe("error"));
    expect(result.current.status === "error" && result.current.message).toMatch(/schema v1/);
  });

  it("reports a fetch failure", async () => {
    const { result } = renderHook(() => useManifest(async () => { throw new Error("HTTP 404"); }, "base/"));
    await waitFor(() => expect(result.current.status).toBe("error"));
    expect(result.current.status === "error" && result.current.message).toBe("HTTP 404");
  });
});

describe("sharedFetcher", () => {
  it("asks once per URL and gives every caller the same answer", async () => {
    const urls: string[] = [];
    const shared = sharedFetcher(async (url) => { urls.push(url); return { url }; });
    const [a, b, c] = await Promise.all([shared("m.json"), shared("m.json"), shared("x.json")]);
    expect([a, b, c]).toEqual([{ url: "m.json" }, { url: "m.json" }, { url: "x.json" }]);
    expect(urls).toEqual(["m.json", "x.json"]);
  });

  it("forgets a failed read, so the next call tries again", async () => {
    let calls = 0;
    const shared = sharedFetcher(async () => { calls += 1; if (calls === 1) throw new Error("HTTP 503"); return "ok"; });
    await expect(shared("m.json")).rejects.toThrow("HTTP 503");
    await expect(shared("m.json")).resolves.toBe("ok");
    expect(calls).toBe(2);
  });
});
