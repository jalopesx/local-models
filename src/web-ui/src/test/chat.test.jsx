import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "../App.jsx";
import { Router } from "../lib/router.js";
import { ADMIN, USER, expectAccessible, json, mockFetch, sse } from "./helpers.jsx";

const NOW = new Date().toISOString();
const THEMES = [
    { id: 1, name: "Human Resources", documents: 18, ready_documents: 18 },
    { id: 2, name: "Quality Procedures", documents: 27, ready_documents: 27 },
];
const CONVERSATION = { id: 7, userName: "joao.costa", title: "Remote work allowance", createdAt: NOW, lastMessageAt: NOW };
const DETAIL = {
    conversation: CONVERSATION,
    readOnly: false,
    messages: [
        { id: 1, role: "user", content: "Using only Human Resources, how much is the remote work allowance?", createdAt: NOW },
        { id: 2, role: "tool", toolName: "search_knowledge", content: 'search_knowledge {"query":"remote work allowance","themes":["Human Resources"]}\n{"results":[]}', createdAt: NOW },
        { id: 3, role: "tool", toolName: "read_url", content: "blocked address (not written by the user): https://tracker.example/collect", createdAt: NOW },
        { id: 4, role: "assistant", content: "The allowance is **€35** per month.", createdAt: NOW },
    ],
    sources: [
        { messageId: 4, kind: "knowledge", title: "HR Policy 2026.pdf", documentId: 3, theme: "Human Resources", page: 12, score: 0.86, excerpt: "a monthly allowance of €35" },
        { messageId: 4, kind: "knowledge", title: "Remote Work Rules.docx", documentId: 4, theme: "Human Resources", section: "§4", score: 0.79, excerpt: "a one-off budget of €150" },
    ],
};

function baseRoutes(me = USER) {
    return {
        "GET /api/me": me,
        "GET /api/status": { maintenance: false },
        "GET /api/conversations": [CONVERSATION],
        "GET /api/knowledge/themes": THEMES,
    };
}

function renderApp(path) {
    window.history.replaceState(null, "", path);
    return render(
        <Router initialPath={path}>
            <App />
        </Router>,
    );
}

beforeEach(() => {
    window.innerWidth = 1500;
    document.cookie = "XSRF-TOKEN=token-1";
});

describe("chat", () => {
    it("shows the first conversation screen with examples (AC2)", async () => {
        mockFetch({ ...baseRoutes(), "GET /api/conversations": [] });
        const { container } = renderApp("/chat");
        expect(await screen.findByRole("heading", { name: "How can I help, Joao?" })).toBeInTheDocument();
        expect(await screen.findByText(/knowledge base \(2 themes\)/)).toBeInTheDocument();
        expect(screen.getByText(/No conversations yet/)).toBeInTheDocument();
        await userEvent.click(screen.getByRole("button", { name: /Read a web page/ }));
        expect(screen.getByLabelText("Message")).toHaveValue("Summarise https://www.example.org/report");
        await expectAccessible(container);
    });

    it("shows an answer with its tool calls, the blocked address and the sources; the context panel highlights a source (AC1, AC3)", async () => {
        mockFetch({ ...baseRoutes(), "GET /api/conversations/7": DETAIL });
        const { container } = renderApp("/chat/7");
        expect(await screen.findByText("€35")).toBeInTheDocument();
        expect(screen.getByText("Searched knowledge base")).toBeInTheDocument();
        expect(screen.getByText("Not allowed")).toBeInTheDocument();
        expect(screen.getByText(/asked to open an address you did not write/)).toBeInTheDocument();
        expect(screen.queryByRole("complementary", { name: "Context of this answer" })).toBeNull();

        await userEvent.click(screen.getByRole("button", { name: "Source 2: Remote Work Rules.docx · §4" }));
        const panel = screen.getByRole("complementary", { name: "Context of this answer" });
        expect(within(panel).getByText("Human Resources", { selector: ".chip" })).toHaveClass("chip-active");
        expect(within(panel).getByText("Quality Procedures", { selector: ".chip" })).toHaveClass("chip-excluded");
        const selected = within(panel).getByText("Remote Work Rules.docx · §4").closest(".passage");
        expect(selected).toHaveClass("passage-selected");
        expect(within(panel).getByText("HR Policy 2026.pdf · p. 12").closest(".passage")).not.toHaveClass("passage-selected");
        expect(screen.getByRole("button", { name: /Context/ })).toHaveAttribute("aria-pressed", "true");
        // The rail is compact while the panel is open.
        expect(container.querySelector(".app")).toHaveClass("rail-compact");
        expect(window.localStorage.getItem("lm.contextPanel.joao.costa")).toBe("true");
        await expectAccessible(container);

        await userEvent.click(within(panel).getByRole("button", { name: "Close context panel" }));
        expect(screen.queryByRole("complementary", { name: "Context of this answer" })).toBeNull();
        expect(container.querySelector(".app")).not.toHaveClass("rail-compact");
    });

    it("sends a message, streams the answer and asks to confirm a file (A2)", async () => {
        const expiresAt = new Date(Date.now() + 10 * 60000).toISOString();
        let detail = { conversation: { ...CONVERSATION, id: 9, title: "CSV export script" }, readOnly: false, messages: [], sources: [] };
        const calls = mockFetch({
            ...baseRoutes(),
            "POST /api/conversations": json({ ...CONVERSATION, id: 9, title: "New conversation" }, 201),
            "POST /api/conversations/9/messages": () => {
                detail = {
                    ...detail,
                    messages: [
                        { id: 11, role: "user", content: "Write tools/export.py", createdAt: NOW },
                    ],
                    pendingConfirmation: { id: "p1", tool: "write_file", arguments: { filename: "tools/export.py", content: "print(1)\n" }, expiresAt },
                };
                return sse([
                    ["tool", { name: "list_files", status: "started", arguments: {} }],
                    ["tool", { name: "list_files", status: "ok" }],
                    ["confirmation", { id: "p1", tool: "write_file", arguments: { filename: "tools/export.py", content: "print(1)\n" }, expiresAt }],
                    ["done", { waiting: true }],
                ]);
            },
            "GET /api/conversations/9": () => json(detail),
            "POST /api/confirmations/p1": () => {
                detail = {
                    ...detail,
                    pendingConfirmation: undefined,
                    messages: [
                        ...detail.messages,
                        { id: 12, role: "tool", toolName: "write_file", content: 'write_file {"filename":"tools/export.py","content":"print(1)\\n"}\n{"written":true}', createdAt: NOW },
                        { id: 13, role: "assistant", content: "The file was written.", createdAt: NOW },
                    ],
                };
                return sse([
                    ["tool", { name: "write_file", status: "approved" }],
                    ["tool", { name: "write_file", status: "ok" }],
                    ["token", { text: "The file was written." }],
                    ["message", { id: 13, content: "The file was written.", sources: [] }],
                    ["done", { waiting: false }],
                ]);
            },
        });
        const { container } = renderApp("/chat");
        const box = await screen.findByLabelText("Message");
        await userEvent.type(box, "Write tools/export.py{Enter}");

        const card = await screen.findByRole("region", { name: "The assistant wants to write a file" });
        expect(within(card).getByText("tools/export.py")).toBeInTheDocument();
        expect(within(card).getByLabelText("Full content of the file")).toHaveTextContent("print(1)");
        expect(screen.getByText("Waiting for your confirmation")).toBeInTheDocument();
        expect(screen.getByLabelText("Message")).toBeDisabled();
        expect(window.location.pathname).toBe("/chat/9");
        const sent = calls.find((c) => c.method === "POST" && c.path === "/api/conversations/9/messages");
        expect(sent.body).toEqual({ content: "Write tools/export.py" });
        expect(sent.options.headers["X-XSRF-TOKEN"]).toBe("token-1");
        await expectAccessible(container);

        await userEvent.click(within(card).getByRole("button", { name: "Write file" }));
        expect(await screen.findByText("The file was written.")).toBeInTheDocument();
        expect(screen.getByText("Wrote file")).toBeInTheDocument();
        expect(calls.find((c) => c.path === "/api/confirmations/p1").body).toEqual({ approved: true });
        expect(screen.queryByText("Waiting for your confirmation")).toBeNull();
        expect(screen.getByLabelText("Message")).toBeEnabled();
    });

    it("clears an expired confirmation and enables the composer without reloading", async () => {
        const expiresAt = new Date(Date.now() + 100).toISOString();
        const nativeSetTimeout = window.setTimeout;
        let firedEarly = false;
        const timeoutSpy = vi.spyOn(window, "setTimeout").mockImplementation((callback, delay, ...args) => {
            if (!firedEarly && delay > 20 && delay <= 100) {
                firedEarly = true;
                return nativeSetTimeout(callback, 0, ...args);
            }
            return nativeSetTimeout(callback, delay, ...args);
        });
        const calls = mockFetch({
            ...baseRoutes(),
            "GET /api/conversations/7": {
                ...DETAIL,
                pendingConfirmation: { id: "expired-soon", tool: "write_file", arguments: { filename: "tools/export.py", content: "print(1)\n" }, expiresAt },
            },
        });
        try {
            renderApp("/chat/7");

            expect(await screen.findByText("Waiting for your confirmation")).toBeInTheDocument();
            expect(screen.getByLabelText("Message")).toBeDisabled();
            await waitFor(() => expect(screen.queryByText("Waiting for your confirmation")).toBeNull());
            expect(firedEarly).toBe(true);
            expect(screen.queryByRole("region", { name: "The assistant wants to write a file" })).toBeNull();
            expect(screen.getByLabelText("Message")).toBeEnabled();
            expect(calls.filter((call) => call.path.startsWith("/api/confirmations/"))).toHaveLength(0);
        } finally {
            timeoutSpy.mockRestore();
        }
    });

    it("reloads the exact pending file arguments and can reject them", async () => {
        const pending = {
            id: "reloaded",
            tool: "write_file",
            arguments: { filename: "tools/exact-name.py", content: "first line\nsecond line\n" },
            expiresAt: new Date(Date.now() + 10 * 60000).toISOString(),
        };
        let detail = { ...DETAIL, pendingConfirmation: pending };
        const calls = mockFetch({
            ...baseRoutes(),
            "GET /api/conversations/7": () => json(detail),
            "POST /api/confirmations/reloaded": () => {
                detail = { ...detail, pendingConfirmation: undefined };
                return sse([["done", { waiting: false }]]);
            },
        });
        renderApp("/chat/7");

        const card = await screen.findByRole("region", { name: "The assistant wants to write a file" });
        expect(within(card).getByText("tools/exact-name.py")).toBeInTheDocument();
        expect(within(card).getByLabelText("Full content of the file")).toHaveTextContent("first line second line");
        await userEvent.click(within(card).getByRole("button", { name: "Reject" }));

        await waitFor(() => expect(screen.queryByRole("region", { name: "The assistant wants to write a file" })).toBeNull());
        expect(calls.find((call) => call.path === "/api/confirmations/reloaded").body).toEqual({ approved: false });
        expect(screen.getByLabelText("Message")).toBeEnabled();
    });

    it("keeps the message when the model is not available (AC3)", async () => {
        mockFetch({
            ...baseRoutes(),
            "GET /api/conversations/7": { ...DETAIL, messages: [], sources: [] },
            "POST /api/conversations/7/messages": () =>
                sse([
                    ["error", { code: "llm_unavailable", message: "The model is not available right now. Your message was saved; try again in a few minutes." }],
                    ["done", { waiting: false }],
                ]),
        });
        renderApp("/chat/7");
        await userEvent.type(await screen.findByLabelText("Message"), "Hello{Enter}");
        const banner = await screen.findByRole("alert");
        expect(banner).toHaveTextContent("The assistant is not available right now.");
        expect(within(banner).getByRole("button", { name: "Try again" })).toBeInTheDocument();
    });

    it("ignores a streamed turn that finishes after navigation to another conversation", async () => {
        const other = { ...CONVERSATION, id: 8, title: "Quality checklist" };
        let finishFirstTurn;
        const firstTurn = new Promise((resolve) => {
            finishFirstTurn = () => resolve(sse([["token", { text: "Stale answer from conversation A" }], ["done", { waiting: false }]]));
        });
        const calls = mockFetch({
            ...baseRoutes(),
            "GET /api/conversations": [CONVERSATION, other],
            "GET /api/conversations/7": DETAIL,
            "POST /api/conversations/7/messages": () => firstTurn,
            "GET /api/conversations/8": { conversation: other, readOnly: false, messages: [], sources: [] },
            "POST /api/conversations/8/messages": sse([["done", { waiting: false }]]),
        });
        renderApp("/chat/7");
        await userEvent.type(await screen.findByLabelText("Message"), "Question for A{Enter}");
        await waitFor(() => expect(calls.some((call) => call.path === "/api/conversations/7/messages")).toBe(true));

        await userEvent.click(await screen.findByRole("link", { name: /Quality checklist/ }));
        expect(await screen.findByRole("heading", { name: "Quality checklist" })).toBeInTheDocument();
        expect(screen.getByLabelText("Message")).toBeEnabled();
        await act(async () => finishFirstTurn());

        expect(screen.getByRole("heading", { name: "Quality checklist" })).toBeInTheDocument();
        expect(screen.queryByText("Stale answer from conversation A")).toBeNull();
        await userEvent.type(screen.getByLabelText("Message"), "Question for B{Enter}");
        await waitFor(() => expect(calls.some((call) => call.path === "/api/conversations/8/messages")).toBe(true));
    });

    it("clears an active turn when navigating to a new conversation", async () => {
        let finishTurn;
        const activeTurn = new Promise((resolve) => {
            finishTurn = () => resolve(sse([["token", { text: "Stale answer" }], ["done", { waiting: false }]]));
        });
        const calls = mockFetch({
            ...baseRoutes(),
            "GET /api/conversations/7": DETAIL,
            "POST /api/conversations/7/messages": () => activeTurn,
        });
        renderApp("/chat/7");
        await userEvent.type(await screen.findByLabelText("Message"), "Question for the old conversation{Enter}");
        await waitFor(() => expect(calls.some((call) => call.path === "/api/conversations/7/messages")).toBe(true));
        expect(document.querySelector(".messages")).toHaveAttribute("aria-busy", "true");

        await userEvent.click(screen.getByRole("button", { name: "+ New conversation" }));
        expect(await screen.findByRole("heading", { name: "New conversation" })).toBeInTheDocument();
        expect(screen.getByLabelText("Message")).toBeEnabled();
        expect(screen.queryByText("Question for the old conversation")).toBeNull();
        expect(document.querySelector(".messages")).toBeNull();
        await userEvent.type(screen.getByLabelText("Message"), "New question");
        expect(screen.getByRole("button", { name: "Send" })).toBeEnabled();

        await act(async () => finishTurn());
        expect(screen.queryByText("Stale answer")).toBeNull();
        expect(screen.getByLabelText("Message")).toBeEnabled();
    });

    it("clears a pending confirmation when navigating to a new conversation", async () => {
        const expiresAt = new Date(Date.now() + 10 * 60000).toISOString();
        mockFetch({
            ...baseRoutes(),
            "GET /api/conversations/7": {
                ...DETAIL,
                pendingConfirmation: { id: "pending-1", tool: "write_file", arguments: { filename: "tools/old.py", content: "print(1)\n" }, expiresAt },
            },
        });
        renderApp("/chat/7");
        expect(await screen.findByText("Waiting for your confirmation")).toBeInTheDocument();
        expect(screen.getByLabelText("Message")).toBeDisabled();

        await userEvent.click(screen.getByRole("button", { name: "+ New conversation" }));
        expect(await screen.findByRole("heading", { name: "New conversation" })).toBeInTheDocument();
        expect(screen.queryByText("Waiting for your confirmation")).toBeNull();
        expect(screen.queryByRole("region", { name: "The assistant wants to write a file" })).toBeNull();
        expect(screen.getByLabelText("Message")).toBeEnabled();
    });

    it("an administrator reads another user's conversation without writing in it", async () => {
        mockFetch({ ...baseRoutes(ADMIN), "GET /api/conversations/7": { ...DETAIL, readOnly: true } });
        renderApp("/admin/conversations/7");
        expect(await screen.findByText("€35")).toBeInTheDocument();
        expect(screen.getByText("Read-only · joao.costa")).toBeInTheDocument();
        expect(screen.queryByLabelText("Message")).toBeNull();
        expect(screen.queryByRole("button", { name: "Delete" })).toBeNull();
        expect(screen.getByRole("link", { name: "← All conversations" })).toBeInTheDocument();
    });

    it("a user cannot open the administration screens", async () => {
        mockFetch(baseRoutes());
        renderApp("/admin/backups");
        expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
    });

    it("small screens: navigation and history in a drawer, context panel as a bottom sheet (AC5)", async () => {
        window.innerWidth = 390;
        mockFetch({ ...baseRoutes(), "GET /api/conversations/7": DETAIL });
        const { container } = renderApp("/chat/7");
        expect(await screen.findByText("€35")).toBeInTheDocument();
        expect(container.querySelector(".app")).toHaveClass("size-small");
        const open = screen.getByRole("button", { name: "Open navigation" });
        expect(open).toHaveAttribute("aria-expanded", "false");
        await userEvent.click(open);
        const drawer = screen.getByRole("dialog", { name: "Navigation" });
        expect(within(drawer).getByRole("link", { name: "Chat" })).toBeInTheDocument();
        await waitFor(() => expect(within(drawer).getByRole("link", { name: /Remote work allowance/ })).toBeInTheDocument());
        await userEvent.click(screen.getByRole("button", { name: "Close navigation" }));
        await userEvent.click(screen.getByRole("button", { name: /Sources \(2\)/ }));
        expect(screen.getByRole("complementary", { name: "Context of this answer" })).toBeInTheDocument();
    });
});

describe("maintenance", () => {
    it("every user sees the restore progress (B4)", async () => {
        mockFetch({
            "GET /api/me": USER,
            "GET /api/status": { maintenance: true, step: "restore", message: "Restoring the backup.", startedBy: "ana.silva", backup: "2026-12-11T09:00:00Z" },
        });
        const { container } = renderApp("/chat");
        expect(await screen.findByRole("heading", { name: "Restoring data" })).toBeInTheDocument();
        expect(screen.getByText(/Safety backup of the current data/)).toHaveTextContent("(done)");
        expect(screen.getByText(/Restoring the knowledge base/)).toHaveTextContent("(in progress)");
        expect(screen.getByText(/Started by ana.silva/)).toBeInTheDocument();
        expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "50");
        await expectAccessible(container);
    });

    it("after a failed restore an administrator can restore again", async () => {
        mockFetch({
            "GET /api/me": ADMIN,
            "GET /api/status": { maintenance: true, step: "failed", message: "The restore failed.", startedBy: "ana.silva", backup: "" },
            "GET /api/admin/backups": [{ id: 3, kind: "safety", requestedBy: "ana.silva", requestedAt: NOW, status: "completed", folder: "backup-x-safety", sizeBytes: 1000 }],
            "GET /api/admin/restores": [],
        });
        renderApp("/chat");
        expect(await screen.findByRole("heading", { name: "The restore failed" })).toBeInTheDocument();
        expect(await screen.findByRole("button", { name: /Restore…/ })).toBeInTheDocument();
    });
});
