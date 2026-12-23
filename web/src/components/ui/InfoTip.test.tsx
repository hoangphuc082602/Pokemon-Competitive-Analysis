// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { InfoTip } from "./InfoTip";

afterEach(cleanup);

const setup = () => {
  render(<><InfoTip label="Partners" href="./method.html#partners">Lift compares with chance.</InfoTip><button>Next</button></>);
  return screen.getByRole("button", { name: "About Partners" });
};
const details = () => screen.queryByRole("link", { name: "Details: Partners" });

describe("InfoTip", () => {
  it("is closed at first, and its text already describes the button", () => {
    const button = setup();
    expect(button.getAttribute("aria-expanded")).toBe("false");
    expect(details()).toBeNull();
    expect(document.getElementById(button.getAttribute("aria-describedby")!)!.textContent).toBe("Lift compares with chance.");
  });

  it("opens and closes on its button, with a link to the details", () => {
    const button = setup();
    fireEvent.click(button);
    expect(button.getAttribute("aria-expanded")).toBe("true");
    expect(details()!.getAttribute("href")).toBe("./method.html#partners");
    fireEvent.click(button);
    expect(details()).toBeNull();
  });

  it("closes on Escape, focus back on the button", () => {
    const button = setup();
    fireEvent.click(button);
    details()!.focus();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(details()).toBeNull();
    expect(document.activeElement).toBe(button);
  });

  it("closes on a press outside, not on one inside", () => {
    fireEvent.click(setup());
    fireEvent.pointerDown(screen.getByText("Lift compares with chance."));
    expect(details()).not.toBeNull();
    fireEvent.pointerDown(document.body);
    expect(details()).toBeNull();
  });

  it("stays open while focus moves to its link, closes when focus leaves", () => {
    const button = setup();
    button.focus();
    fireEvent.click(button);
    details()!.focus();
    expect(details()).not.toBeNull();
    act(() => screen.getByRole("button", { name: "Next" }).focus());
    expect(details()).toBeNull();
  });
});
