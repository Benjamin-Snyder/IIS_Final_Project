// Enforces gui/DESIGN.md: every component uses the design tokens, and none of
// the patterns that make an app look generated get in. Failing here means a
// one-off value slipped into a component: use a token instead (or, if the
// system really needs a new one, add it to index.css AND DESIGN.md).

import { describe, expect, it } from "vitest";
import catalogJson from "./test/fixtures/catalog.json";

const sources = import.meta.glob(["./**/*.{ts,tsx,css}", "!./**/*.test.{ts,tsx}", "!./test/**"], {
  query: "?raw",
  import: "default",
  eager: true,
}) as Record<string, string>;

const COLORS = new Set([
  "bg", "surface", "border", "hover", "fg-1", "fg-2", "fg-3", "accent", "accent-ink", "ok", "warn", "bad",
  "cap", "cap-shadow", "line", "transparent", "current", "inherit",
]);
// Non-colour utilities that share a colour utility's prefix.
const ALSO_OK: Record<string, string[]> = {
  text: ["xs", "sm", "md", "lg", "xl", "left", "right", "center"],
  border: ["t", "b", "l", "r", "x", "y", "0", "2", "l-2", "r-2", "t-2", "b-2", "dashed"],
  fill: ["none"],
  stroke: ["none"],
  outline: ["none"],
  bg: [],
  ring: [],
  divide: [],
};

/** Every class-like token in a file's string literals (variants like hover: stripped). */
function classTokens(text: string): string[] {
  const out: string[] = [];
  for (const m of text.matchAll(/(["'`])((?:(?!\1)[^\\\n]|\\.)*)\1/g)) {
    for (const raw of m[2].split(/[\s"'`{}()?,]+/)) {
      const token = raw.split(":").at(-1)!.replace(/^!/, "");
      if (/^-?[a-z][a-z0-9-]*(\/\d+)?(\[[^\]]*\])?$/.test(token) || /-\[/.test(token)) out.push(token);
    }
  }
  return out;
}

function offenders(test: (token: string) => boolean) {
  const found: string[] = [];
  for (const [file, text] of Object.entries(sources)) {
    if (file.endsWith(".css")) continue;
    for (const t of classTokens(text)) if (test(t)) found.push(`${file}: ${t}`);
  }
  return [...new Set(found)];
}

/** Code without its comments (same line numbers), so a comment can name a banned thing. */
const code = (text: string) =>
  text
    .replace(/\/\*[\s\S]*?\*\//g, (c) => c.replace(/[^\n]/g, " "))
    .split("\n")
    .map((line) => line.replace(/(^|\s)\/\/.*$/, ""));

function grep(pattern: RegExp, { css = true } = {}) {
  const found: string[] = [];
  for (const [file, text] of Object.entries(sources)) {
    if (!css && file.endsWith(".css")) continue;
    code(text).forEach((line, i) => pattern.test(line) && found.push(`${file}:${i + 1}: ${line.trim()}`));
  }
  return found;
}

describe("design system (gui/DESIGN.md)", () => {
  it("scans the app's sources", () => {
    expect(Object.keys(sources).length).toBeGreaterThan(20);
  });

  it("uses no one-off colours: hex, rgb() and hsl() live only in index.css", () => {
    expect(grep(/#[0-9a-fA-F]{3,8}\b|\b(rgba?|hsla?)\(/, { css: false })).toEqual([]);
  });

  it("uses only colour tokens in colour utilities", () => {
    expect(offenders((t) => {
      const m = /^(bg|text|border|fill|stroke|ring|outline|divide)-([a-z0-9-]+?)(\/\d+)?$/.exec(t);
      if (!m) return false;
      return !COLORS.has(m[2]) && !ALSO_OK[m[1]].includes(m[2]);
    })).toEqual([]);
  });

  it("has no gradients, blur, glass or glow", () => {
    expect(grep(/gradient|backdrop-|\bblur-|feGaussianBlur|drop-shadow|filter:\s*blur/i)).toEqual([]);
    expect(offenders((t) => /^(from|via|to)-/.test(t) && !/^to-(top|bottom)/.test(t))).toEqual([]);
  });

  it("has one shadow (shadow-pop), and only on floating surfaces", () => {
    expect(offenders((t) => /^shadow(-|$)/.test(t) && t !== "shadow-pop")).toEqual([]);
  });

  it("has no decorative animation classes (ping, pulse, bounce, spin, shimmer)", () => {
    expect(offenders((t) => /^animate-/.test(t))).toEqual([]);
    expect(grep(/shimmer|@keyframes/)).toEqual([]);
  });

  it("uses only the radius tokens", () => {
    expect(offenders((t) => /^rounded(-|$)/.test(t)
      && !/^rounded(-[trblse]{1,2})?-(surface|control|full)$/.test(t))).toEqual([]);
  });

  it("uses only the type scale and weights", () => {
    expect(offenders((t) => /^font-/.test(t) && !/^font-(sans|normal|medium|semibold)$/.test(t))).toEqual([]);
    expect(offenders((t) => /^leading-/.test(t))).toEqual([]);
  });

  it("uses the 4 px spacing scale: no arbitrary values, no half steps", () => {
    expect(offenders((t) => /-\[/.test(t))).toEqual([]);
    expect(offenders((t) => /^-?(p[xytrbl]?|m[xytrbl]?|gap(-[xy])?|space-[xy]|inset(-[xy])?|top|right|bottom|left|w|h|size|min-[wh]|max-[wh]|translate-[xy])-\d+\.5$/.test(t))).toEqual([]);
  });

  it("draws icons only through ui/Icon (lucide, one stroke width)", () => {
    const found: string[] = [];
    for (const [file, text] of Object.entries(sources)) {
      if (file.endsWith("ui/Icon.tsx")) continue;
      const imported = /import\s*{([^}]*)}\s*from\s*"lucide-react"/.exec(text)?.[1] ?? "";
      for (const name of imported.split(",").map((n) => n.replace(/\btype\b/, "").trim()).filter(Boolean)) {
        if (new RegExp(`<${name}[\\s/>]`).test(text)) found.push(`${file}: <${name}>`);
      }
    }
    expect(found).toEqual([]);
  });

  it("has no emoji, in the code or in what the catalog puts on screen", () => {
    const inCode = Object.entries(sources).filter(([, text]) => /\p{Extended_Pictographic}/u.test(text)).map(([f]) => f);
    expect(inCode).toEqual([]);
    const shown = [
      ...catalogJson.keys.groups.flatMap((g) => g.keys.map((k) => `${k.label} ${k.title}`)),
      ...catalogJson.node_types.flatMap((t) => [t.display, ...t.controls.map((c) => `${c.symbol} ${c.display}`)]),
    ];
    expect(shown.filter((s) => /\p{Extended_Pictographic}/u.test(s))).toEqual([]);
  });

  it("writes copy without exclamation marks or filler", () => {
    const strings = Object.entries(sources)
      .filter(([f]) => f.endsWith(".tsx"))
      .flatMap(([f, text]) => [...text.matchAll(/>([^<>{}=&|();]*[A-Za-z][^<>{}=&|();]*)</g)].map((m) => `${f}: ${m[1].trim()}`));
    expect(strings.filter((s) => /!|welcome|magic|awesome|oops/i.test(s.split(": ").slice(1).join(": ")))).toEqual([]);
  });
});
