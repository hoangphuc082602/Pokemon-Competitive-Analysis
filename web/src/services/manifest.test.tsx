// @vitest-environment jsdom
import { cleanup, renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { manifestFixture } from "./manifest.fixtures";
import { useManifest } from "./manifest";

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
