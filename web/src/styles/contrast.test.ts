// WCAG AA contrast of the data highlights and accents in both themes (#141), read from the CSS files themselves:
// 4.5:1 for text, 3:1 for control borders and the notice frame.
import { describe, expect, it } from "vitest";
import v1Css from "../style.css?raw";
import tokensCss from "./tokens.css?raw";

type Vars = Record<string, string>;
type Pair = [name: string, min: number];

/** The #rrggbb custom properties of the rule with exactly this selector. */
function colours(css: string, selector: string): Vars {
  const start = css.search(new RegExp(`(^|\\n)\\s*${selector.replace(/[.[\]():*]/g, "\\$&")} \\{`));
  if (start < 0) throw new Error(`no rule ${selector}`);
  const body = css.slice(css.indexOf("{", start) + 1, css.indexOf("}", start));
  return Object.fromEntries([...body.matchAll(/--([\w-]+):\s*(#[0-9a-f]{6})\b/gi)].map((m) => [m[1], m[2]]));
}

function contrast(a: string, b: string): number {
  const luminance = (hex: string) => {
    const [r, g, bl] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
      .map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl;
  };
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

const FILES = {
  "tokens.css": {
    light: colours(tokensCss, ".vgc-ui"),
    osDark: colours(tokensCss, ':root:not([data-theme="light"]) .vgc-ui'),
    dark: colours(tokensCss, ':root[data-theme="dark"] .vgc-ui'),
    pairs: [["hl", 4.5], ["up", 4.5], ["down", 4.5], ["primary", 4.5], ["control-border", 3]] as Pair[],
  },
  "style.css": {
    light: colours(v1Css, ":root"),
    osDark: colours(v1Css, ':root:not([data-theme="light"])'),
    dark: colours(v1Css, ':root[data-theme="dark"]'),
    pairs: [["hl", 4.5], ["notice-hl", 4.5], ["up", 4.5], ["down", 4.5], ["accent", 4.5], ["notice-line", 3], ["control-border", 3]] as Pair[],
  },
};

it("measures contrast as WCAG does", () => {
  expect(contrast("#000000", "#ffffff")).toBeCloseTo(21, 5);
  expect(contrast("#767676", "#ffffff")).toBeCloseTo(4.54, 2);   // the well-known lightest AA grey on white
});

for (const [file, { light, osDark, dark, pairs }] of Object.entries(FILES)) {
  describe(file, () => {
    it("has the same dark colours from the OS scheme and from the header button", () => {
      expect(osDark).toEqual(dark);
    });
    for (const [theme, vars] of [["light", light], ["dark", dark]] as const) {
      it.each(pairs)(`${theme}: --%s is at least %s:1 on the page and panel grounds`, (name, min) => {
        expect(vars).toHaveProperty(name);
        for (const ground of ["bg", "surface"]) {
          expect(contrast(vars[name], vars[ground]), `--${name} on --${ground}`).toBeGreaterThanOrEqual(min);
        }
      });
    }
  });
}
