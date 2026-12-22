// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it } from "vitest";
import { Combobox, matchOptions } from "./Combobox";

afterEach(cleanup);
const OPTIONS = [{ value: "987", label: "Flutter-Mane" }, { value: "727", label: "Incineroar" }, { value: "10191", label: "Urshifu-Rapid-Strike" },
  { value: "892", label: "Urshifu-Single-Strike" }, { value: "6", label: "Charizard (not in this regulation)" }];

function Host({ start = "727" }: { start?: string }) {
  const [value, setValue] = useState(start);
  return <><Combobox label="Pokémon" value={value} options={OPTIONS} onChange={setValue} /><output data-testid="value">{value}</output></>;
}
const input = () => screen.getByRole("combobox", { name: "Pokémon" }) as HTMLInputElement;
const key = (k: string) => fireEvent.keyDown(input(), { key: k });
const options = () => screen.queryAllByRole("option").map((o) => o.textContent);
const live = () => document.querySelector("[aria-live=polite]")!.textContent;

describe("searchable picker (#174, ARIA combobox)", () => {
  it("matches typed text without case, spaces or hyphens, in list order", () => {
    expect(matchOptions(OPTIONS, "urshifu rapid").map((o) => o.value)).toEqual(["10191"]);
    expect(matchOptions(OPTIONS, "URSHIFU").map((o) => o.value)).toEqual(["10191", "892"]);
    expect(matchOptions(OPTIONS, "").length).toBe(5);
  });

  it("shows the picked label, filters as the visitor types, and announces the matches", () => {
    render(<Host />);
    expect(input().value).toBe("Incineroar");
    expect(input().getAttribute("aria-expanded")).toBe("false");
    fireEvent.change(input(), { target: { value: "urs" } });
    expect(input().getAttribute("aria-expanded")).toBe("true");
    expect(options()).toEqual(["Urshifu-Rapid-Strike", "Urshifu-Single-Strike"]);
    expect(live()).toBe("2 matches");
  });

  it("moves with the arrows, picks with Enter and names the active option", () => {
    render(<Host />);
    fireEvent.change(input(), { target: { value: "urs" } });
    key("ArrowDown");
    const active = input().getAttribute("aria-activedescendant")!;
    expect(document.getElementById(active)!.textContent).toBe("Urshifu-Single-Strike");
    expect(document.getElementById(active)!.getAttribute("aria-selected")).toBe("true");
    key("Enter");
    expect(screen.getByTestId("value").textContent).toBe("892");
    expect(input().value).toBe("Urshifu-Single-Strike");
    expect(screen.queryByRole("listbox")).toBeNull();
  });

  it("opens on the current choice with ArrowDown; Esc closes and restores it", () => {
    render(<Host />);
    key("ArrowDown");
    expect(document.getElementById(input().getAttribute("aria-activedescendant")!)!.textContent).toBe("Incineroar");
    fireEvent.change(input(), { target: { value: "zzz" } });
    expect(options()).toEqual(["No match"]);
    expect(live()).toBe("No match");
    key("Enter");   // nothing to pick
    expect(screen.getByTestId("value").textContent).toBe("727");
    key("Escape");
    expect([input().value, screen.queryByRole("listbox")]).toEqual(["Incineroar", null]);
  });

  it("picks with the pointer, lists a choice outside the regulation by name, and restores the label on blur", () => {
    render(<Host />);
    fireEvent.change(input(), { target: { value: "char" } });
    fireEvent.mouseDown(screen.getByRole("option", { name: "Charizard (not in this regulation)" }));
    expect(screen.getByTestId("value").textContent).toBe("6");
    fireEvent.change(input(), { target: { value: "flut" } });
    fireEvent.blur(input());
    expect(input().value).toBe("Charizard (not in this regulation)");
  });
});
