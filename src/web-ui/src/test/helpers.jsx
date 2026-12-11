import axe from "axe-core";
import { expect, vi } from "vitest";
import { render } from "@testing-library/react";
import { Router } from "../lib/router.js";
import { AppContext } from "../context.js";

export const USER = {
    name: "joao.costa",
    profile: "user",
    administrator: false,
    settings: { conversationRetentionDays: 30, confirmationTimeoutMinutes: 10, maxMessageChars: 8000, maxPagesPerMessage: 3, maxUploadMb: 20 },
};

export const ADMIN = {
    name: "ana.silva",
    profile: "administrator",
    administrator: true,
    settings: { ...USER.settings, usersConsoleUrl: "http://localhost:8180/admin/local-models/console/" },
};

/** Accessibility check with axe (colour contrast needs a real layout: checked against the style guide instead). */
export async function expectAccessible(container) {
    const results = await axe.run(container, { rules: { "color-contrast": { enabled: false }, region: { enabled: false } } });
    expect(results.violations.map((v) => v.id + ": " + v.help + " → " + v.nodes.map((n) => n.target.join(" ")).join(" | "))).toEqual([]);
}

export function json(body, status = 200) {
    return new Response(body === null ? null : JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

/** Server-Sent Events answer made of the given events. */
export function sse(events) {
    const text = events.map(([name, data]) => "event:" + name + "\ndata:" + JSON.stringify(data) + "\n\n").join("");
    // Sent in small pieces, so that events split across reads are tested too.
    const bytes = new TextEncoder().encode(text);
    const body = new ReadableStream({
        start(controller) {
            for (let i = 0; i < bytes.length; i += 7) {
                controller.enqueue(bytes.slice(i, i + 7));
            }
            controller.close();
        },
    });
    return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } });
}

/**
 * Replaces fetch with a table of answers: { "GET /api/me": body | (request) => Response }. Every call is recorded.
 * Unknown requests answer 404, so a missing route shows up in the test.
 */
export function mockFetch(routes) {
    const calls = [];
    const fetchMock = vi.fn(async (url, options = {}) => {
        const method = (options.method || "GET").toUpperCase();
        const path = String(url);
        calls.push({ method, path, options, body: typeof options.body === "string" ? JSON.parse(options.body) : options.body });
        const key = method + " " + path;
        const exact = routes[key];
        const prefix = exact === undefined ? Object.keys(routes).find((k) => k.endsWith("*") && key.startsWith(k.slice(0, -1))) : null;
        const answer = exact !== undefined ? exact : prefix ? routes[prefix] : undefined;
        if (answer === undefined) {
            return json({ error: "no route " + key }, 404);
        }
        if (typeof answer === "function") {
            return answer({ method, path, options, body: calls[calls.length - 1].body });
        }
        if (answer instanceof Response) {
            return answer;
        }
        return json(answer);
    });
    vi.stubGlobal("fetch", fetchMock);
    return calls;
}

/** Renders a page inside the router and the application context. */
export function renderWithApp(ui, { me = USER, size = "wide", path = "/", context = {} } = {}) {
    window.history.replaceState(null, "", path);
    const value = {
        me,
        size,
        panelOpen: false,
        setPanelOpen: () => {},
        setTitle: () => {},
        drawerOpen: false,
        setDrawerOpen: () => {},
        drawerSlot: null,
        refreshStatus: () => {},
        draftKey: "lm.draft",
        ...context,
    };
    return render(
        <Router initialPath={path}>
            <AppContext.Provider value={value}>{ui}</AppContext.Provider>
        </Router>,
    );
}
