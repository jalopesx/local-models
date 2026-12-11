import { describe, expect, it } from "vitest";
import { parseEvents } from "../lib/api.js";
import { applyToolEvent, buildItems, searchedThemes, storedTool, toolLabel } from "../lib/conversation.js";
import { ageGroup, countdown, initials, size } from "../lib/format.js";
import { sizeFor } from "../lib/hooks.js";

describe("Server-Sent Events", () => {
    it("parses complete events and keeps the incomplete rest", () => {
        const { events, rest } = parseEvents('event:token\ndata:{"text":"Hel"}\n\nevent:token\ndata:{"text":"lo"}\n\nevent:do');
        expect(events).toEqual([
            { name: "token", data: { text: "Hel" } },
            { name: "token", data: { text: "lo" } },
        ]);
        expect(rest).toBe("event:do");
    });

    it("accepts CRLF and a space after the colon", () => {
        const { events } = parseEvents('event: done\r\ndata: {"waiting":false}\r\n\r\n');
        expect(events).toEqual([{ name: "done", data: { waiting: false } }]);
    });
});

describe("stored tool calls", () => {
    it("reads a search with its themes", () => {
        const tool = storedTool({ role: "tool", toolName: "search_knowledge", content: 'search_knowledge {"query":"allowance","themes":["Human Resources"]}\n{"results":[]}' });
        expect(tool).toMatchObject({ name: "search_knowledge", status: "ok", target: "Human Resources" });
        expect(toolLabel(tool)).toBe("Searched knowledge base");
    });

    it("reads a blocked address", () => {
        const tool = storedTool({ role: "tool", toolName: "read_url", content: "blocked address (not written by the user): https://tracker.example/collect" });
        expect(tool).toMatchObject({ name: "read_url", status: "blocked", target: "https://tracker.example/collect" });
        expect(toolLabel(tool)).toBe("Not allowed");
    });

    it("reads a rejected write_file", () => {
        const tool = storedTool({ role: "tool", toolName: "write_file", content: 'rejected by the user: write_file {"filename":"a.py","content":"x"}' });
        expect(tool).toMatchObject({ name: "write_file", status: "rejected", target: "a.py" });
        expect(toolLabel(tool)).toBe("You rejected writing the file");
    });

    it("reads a failed web page", () => {
        const tool = storedTool({ role: "tool", toolName: "read_url", content: 'read_url {"url":"https://slow.example"}\nError: the site did not answer within 15 seconds' });
        expect(tool).toMatchObject({ status: "error", target: "https://slow.example", detail: "the site did not answer within 15 seconds" });
        expect(toolLabel(tool)).toBe("Could not read");
    });

    it("follows live tool events", () => {
        let tools = applyToolEvent([], { name: "search_knowledge", status: "started", arguments: { query: "x" } });
        expect(toolLabel(tools[0])).toBe("Searching knowledge base…");
        tools = applyToolEvent(tools, { name: "search_knowledge", status: "ok" });
        expect(tools[0].status).toBe("ok");
        tools = applyToolEvent(tools, { name: "read_url", status: "blocked", url: "https://x.example" });
        expect(tools[1]).toMatchObject({ status: "blocked", target: "https://x.example" });
    });
});

describe("conversation items", () => {
    it("attaches tool calls and sources to their answer", () => {
        const messages = [
            { id: 1, role: "user", content: "question" },
            { id: 2, role: "tool", toolName: "search_knowledge", content: 'search_knowledge {"query":"q"}\n{}' },
            { id: 3, role: "assistant", content: "answer" },
            { id: 4, role: "user", content: "write it" },
            { id: 5, role: "tool", toolName: "write_file", content: 'rejected by the user: write_file {"filename":"a"}' },
        ];
        const sources = [{ messageId: 3, kind: "knowledge", title: "HR Policy.pdf", page: 12, score: 0.86 }];
        const items = buildItems(messages, sources);
        expect(items.map((item) => item.type)).toEqual(["user", "assistant", "user", "tools"]);
        expect(items[1].tools).toHaveLength(1);
        expect(items[1].sources).toEqual(sources);
        expect(items[3].tools[0].status).toBe("rejected");
    });

    it("tells which themes were searched", () => {
        expect(searchedThemes([])).toEqual({ searched: false, themes: null });
        expect(searchedThemes([{ name: "search_knowledge", status: "ok", args: {} }])).toEqual({ searched: true, themes: null });
        expect(searchedThemes([{ name: "search_knowledge", status: "ok", args: { themes: ["A", "B"] } }])).toEqual({ searched: true, themes: ["A", "B"] });
    });
});

describe("formatting", () => {
    it("formats sizes, initials and countdowns", () => {
        expect(size(310 * 1024)).toBe("310 KB");
        expect(size(2.4 * 1024 * 1024)).toBe("2.4 MB");
        expect(initials("joao.costa")).toBe("JC");
        expect(initials("Ana Silva")).toBe("AS");
        expect(countdown(new Date(1_000_000 + 581_000), 1_000_000)).toBe("09:41");
    });

    it("groups conversations by age", () => {
        const now = new Date("2026-12-11T12:00:00");
        expect(ageGroup("2026-12-11T09:00:00", now)).toBe("Today");
        expect(ageGroup("2026-12-08T09:00:00", now)).toBe("Previous 7 days");
        expect(ageGroup("2026-11-20T09:00:00", now)).toBe("Older");
    });

    it("maps widths to the breakpoints of the design", () => {
        expect(sizeFor(1600)).toBe("wide");
        expect(sizeFor(1440)).toBe("wide");
        expect(sizeFor(1439)).toBe("large");
        expect(sizeFor(1200)).toBe("large");
        expect(sizeFor(1199)).toBe("medium");
        expect(sizeFor(900)).toBe("medium");
        expect(sizeFor(899)).toBe("small");
    });
});
