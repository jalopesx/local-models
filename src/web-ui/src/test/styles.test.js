import { describe, expect, it } from "vitest";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

const root = join(__dirname, "..");
const styles = join(root, "styles");

function sources(folder) {
    return readdirSync(folder, { withFileTypes: true }).flatMap((entry) => {
        const path = join(folder, entry.name);
        if (entry.isDirectory()) {
            return entry.name === "test" ? [] : sources(path);
        }
        return /\.(css|js|jsx)$/.test(entry.name) ? [path] : [];
    });
}

describe("styles", () => {
    it("colours come only from the design tokens", () => {
        const offenders = sources(root)
            .filter((path) => !path.endsWith("tokens.css"))
            .filter((path) => /#[0-9a-fA-F]{3,8}\b|rgba?\(/.test(readFileSync(path, "utf8")));
        expect(offenders).toEqual([]);
    });

    it("the tokens follow the BrainPlay Solutions palette", () => {
        const tokens = readFileSync(join(styles, "tokens.css"), "utf8");
        for (const [name, value] of Object.entries({ graphite: "#2b2b2b", stone: "#c7c1b6", red: "#d14233", gold: "#f5b800", ivory: "#f6efe3", white: "#fffdf9", muted: "#68645e", border: "#ded8cf" })) {
            expect(tokens).toContain("--bps-" + name + ": " + value + ";");
        }
    });

    it("every interactive element gets the two-colour focus ring", () => {
        const base = readFileSync(join(styles, "base.css"), "utf8");
        expect(base).toMatch(/:focus-visible,[\s\S]*?outline: 2px solid var\(--bps-gold\);[\s\S]*?box-shadow: 0 0 0 4px var\(--bps-graphite\);/);
        // No rule removes the outline, except the message box, whose frame shows the focus instead (.composer-box:focus-within).
        const all = sources(styles).map((path) => readFileSync(path, "utf8")).join("\n");
        const removals = all.match(/[^}]*\{[^}]*outline:\s*(none|0)[^}]*\}/g) || [];
        expect(removals.map((rule) => rule.trim().split("{")[0].trim())).toEqual([".composer-input:focus-visible"]);
        expect(all).toContain(".composer-box:focus-within");
    });

    it("clickable elements are real buttons or links (reachable with the keyboard)", () => {
        const offenders = sources(root)
            .filter((path) => path.endsWith(".jsx"))
            .flatMap((path) =>
                (readFileSync(path, "utf8").match(/<(div|span|li|td|tr|p|section|img)\b[^>]*\bonClick=/g) || []).map((tag) => path.substring(root.length) + ": " + tag),
            );
        expect(offenders).toEqual([]);
    });
});
