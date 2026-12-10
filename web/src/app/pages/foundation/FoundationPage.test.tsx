// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { manifestFixture } from "../../../services/manifest.fixtures";
import { FoundationPage } from "./FoundationPage";

const MANIFEST = manifestFixture();

afterEach(cleanup);   // vitest runs without globals, so RTL does not clean up by itself

describe("FoundationPage", () => {
  it("shows the loading state, then the manifest it read through the data layer", async () => {
    render(<FoundationPage fetchJson={async () => MANIFEST} />);
    expect(screen.getByRole("status").textContent).toMatch(/Loading/);
    expect(await screen.findByText(/snapshot 2026-10-14/)).toBeTruthy();
    expect(screen.getByRole("status").textContent).toMatch(/2,547,946 battles/);
  });

  it("shows a data error as an alert", async () => {
    render(<FoundationPage fetchJson={async () => { throw new Error("HTTP 404"); }} />);
    expect((await screen.findByRole("alert")).textContent).toMatch(/HTTP 404/);
  });

  it("says so when the manifest lists no regulation (empty state)", async () => {
    render(<FoundationPage fetchJson={async () => manifestFixture([])} />);
    expect(await screen.findByText(/lists no regulation/)).toBeTruthy();
  });

  it("renders a badge per type with the type colour, and the M2 button variants", () => {
    render(<FoundationPage fetchJson={async () => MANIFEST} />);
    const fire = screen.getByText("Fire");
    expect(fire.getAttribute("style")).toMatch(/background-color: (rgb\(238, 129, 48\)|#EE8130)/i);
    expect(screen.getAllByTestId("type-badge")).toHaveLength(19);
    expect(screen.getByRole("button", { name: "Disabled" }).hasAttribute("disabled")).toBe(true);
  });
});
