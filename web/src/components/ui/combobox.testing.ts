// Test helpers for the searchable picker (#174): pick an option by value and read the picked value, as the tests did
// with a <select>. Used by test files only.
import { fireEvent } from "@testing-library/react";

const isCombobox = (el: HTMLElement) => el.getAttribute("role") === "combobox";

/** The picked value of a <select>, or of a Combobox (its data-value). */
export const valueOf = (el: HTMLElement): string =>
  isCombobox(el) ? el.getAttribute("data-value") ?? "" : (el as HTMLSelectElement).value;

/** Picks `value` in a <select> or a Combobox (the full list opened, the option clicked); throws when it is not listed. */
export function pickValue(el: HTMLElement, value: string): void {
  if (!isCombobox(el)) {
    fireEvent.change(el, { target: { value } });
    return;
  }
  fireEvent.change(el, { target: { value: "" } });   // the whole list (no change event when the field is empty already)
  if (el.getAttribute("aria-expanded") !== "true") fireEvent.keyDown(el, { key: "ArrowDown" });
  const list = document.getElementById(el.getAttribute("aria-controls") ?? "");
  const option = [...(list?.querySelectorAll<HTMLElement>("[role=option]") ?? [])].find((o) => o.dataset.value === value);
  if (!option) throw new Error(`option ${value} is not listed`);
  fireEvent.mouseDown(option);
}
