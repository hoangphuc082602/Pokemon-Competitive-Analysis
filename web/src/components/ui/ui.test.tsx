// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { Button } from "./Button";
import { TypeBadge } from "./TypeBadge";

afterEach(cleanup);

describe("TypeBadge", () => {
  it("colours a type with its semantic colour and a contrasting text colour", () => {
    render(<TypeBadge type="fire" />);
    const fire = screen.getByText("Fire");
    expect(fire.getAttribute("style")).toMatch(/background-color: (rgb\(238, 129, 48\)|#EE8130)/i);
    expect(fire.getAttribute("style")).toMatch(/color: (rgb\(28, 29, 31\)|#1c1d1f)/i);
  });

  it("shows an unknown type as plain text, not as a badge", () => {
    render(<TypeBadge type="shadow" />);
    expect(screen.getByText("Shadow").dataset.testid).toBeUndefined();
  });
});

describe("Button", () => {
  it("is a type=button by default and passes disabled through", () => {
    render(<Button disabled>Save</Button>);
    const b = screen.getByRole("button", { name: "Save" });
    expect([b.getAttribute("type"), b.hasAttribute("disabled")]).toEqual(["button", true]);
  });
});
