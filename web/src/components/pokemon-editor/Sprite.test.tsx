// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { Sprite, spriteUrl } from "./Sprite";

afterEach(cleanup);

describe("Sprite (#215)", () => {
  it("shows the form's own PokéAPI sprite, lazy, at a fixed size, named by its alt text", () => {
    render(<Sprite pokeId={10060} size={64} alt="Abomasnow-Mega" />);
    const img = screen.getByRole("img", { name: "Abomasnow-Mega" });
    expect(img.getAttribute("src")).toBe(spriteUrl(10060));
    expect(spriteUrl(10060)).toMatch(/\/sprites\/pokemon\/10060\.png$/);
    expect(["loading", "width", "height"].map((a) => img.getAttribute(a))).toEqual(["lazy", "64", "64"]);
  });

  it("an image that fails leaves a named placeholder of the same size; another form tries its own image", () => {
    const { rerender } = render(<Sprite pokeId={460} size={64} alt="Abomasnow" />);
    const size = screen.getByRole("img").className.match(/size-\d+/)![0];
    fireEvent.error(screen.getByRole("img"));
    const placeholder = screen.getByRole("img", { name: "Abomasnow" });
    expect(placeholder.tagName).toBe("SPAN");
    expect(placeholder.className).toContain(size);
    rerender(<Sprite pokeId={727} size={64} alt="Incineroar" />);
    expect(screen.getByRole("img", { name: "Incineroar" }).getAttribute("src")).toBe(spriteUrl(727));
  });

  it("next to the name (alt empty) it is hidden from assistive technology, placeholder included", () => {
    const { container } = render(<Sprite pokeId={727} size={32} alt="" />);
    expect(container.querySelector("img")!.getAttribute("alt")).toBe("");
    fireEvent.error(container.querySelector("img")!);
    expect(screen.queryByRole("img")).toBeNull();
    expect(container.querySelector("[aria-hidden=true]")!.className).toContain("size-8");
  });
});
