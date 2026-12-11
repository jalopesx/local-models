import { beforeEach, describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { KnowledgePage } from "../pages/KnowledgePage.jsx";
import { OverviewPage } from "../pages/OverviewPage.jsx";
import { ConversationsPage } from "../pages/ConversationsPage.jsx";
import { BackupsPage } from "../pages/BackupsPage.jsx";
import { AuditPage } from "../pages/AuditPage.jsx";
import { ADMIN, USER, expectAccessible, json, mockFetch, renderWithApp } from "./helpers.jsx";

const NOW = new Date().toISOString();
const THEMES = [
    { id: 1, name: "Human Resources", description: "Policies and rules", documents: 3, ready_documents: 2 },
    { id: 2, name: "Quality Procedures", description: "", documents: 0, ready_documents: 0 },
];
const DOCUMENTS = [
    { id: 10, theme_id: 1, theme: "Human Resources", file_name: "HR Policy 2026.pdf", size_bytes: 2516582, status: "ready", uploaded_at: NOW, uploaded_by: "ana.silva" },
    { id: 11, theme_id: 1, theme: "Human Resources", file_name: "Onboarding (scanned).pdf", size_bytes: 19083264, status: "processing", uploaded_at: NOW, uploaded_by: "ana.silva" },
    { id: 12, theme_id: 1, theme: "Human Resources", file_name: "Holiday calendar.html", size_bytes: 46080, status: "error", error_message: "no readable text", uploaded_at: NOW, uploaded_by: "rui.mendes" },
];
const BACKUPS = [
    { id: 2, kind: "manual", requestedBy: "ana.silva", requestedAt: "2026-12-11T09:00:00Z", status: "completed", folder: "backup-20261211-090000", sizeBytes: 432013312 },
    { id: 1, kind: "manual", requestedBy: "ana.silva", requestedAt: "2026-12-04T18:25:00Z", status: "failed", folder: "backup-20261204-182500", errorMessage: "disk full" },
];

beforeEach(() => {
    document.cookie = "XSRF-TOKEN=token-2";
});

describe("knowledge base (A3)", () => {
    it("a user sees the documents read-only", async () => {
        mockFetch({ "GET /api/knowledge/themes": THEMES, "GET /api/knowledge/documents?theme=1": DOCUMENTS });
        const { container } = renderWithApp(<KnowledgePage themeId={1} />, { me: USER, path: "/knowledge/1" });
        expect(await screen.findByText("HR Policy 2026.pdf")).toBeInTheDocument();
        expect(screen.getByText("Error · no readable text")).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: "Upload documents" })).toBeNull();
        expect(screen.queryByRole("button", { name: /Remove/ })).toBeNull();
        expect(screen.queryByRole("button", { name: "+ New theme" })).toBeNull();
        expect(screen.queryByText("Drop files here")).toBeNull();
        expect(screen.getByText(/Ask an administrator to add documents/)).toBeInTheDocument();
        await expectAccessible(container);
    });

    it("filters by status and by name", async () => {
        mockFetch({ "GET /api/knowledge/themes": THEMES, "GET /api/knowledge/documents?theme=1": DOCUMENTS });
        renderWithApp(<KnowledgePage themeId={1} />, { me: USER, path: "/knowledge/1" });
        await screen.findByText("HR Policy 2026.pdf");
        await userEvent.click(screen.getByRole("button", { name: "Error" }));
        expect(screen.getByRole("button", { name: "Error" })).toHaveAttribute("aria-pressed", "true");
        expect(screen.queryByText("HR Policy 2026.pdf")).toBeNull();
        expect(screen.getByText("Holiday calendar.html")).toBeInTheDocument();
        await userEvent.click(screen.getByRole("button", { name: "All statuses" }));
        await userEvent.type(screen.getByLabelText("Search documents"), "policy");
        expect(screen.getByText("HR Policy 2026.pdf")).toBeInTheDocument();
        expect(screen.queryByText("Holiday calendar.html")).toBeNull();
    });

    it("an administrator uploads documents; files that are too large or of another format are refused here", async () => {
        const calls = mockFetch({
            "GET /api/knowledge/themes": THEMES,
            "GET /api/knowledge/documents?theme=1": DOCUMENTS,
            "POST /api/knowledge/documents": json({ id: 13, status: "processing" }, 202),
        });
        const { container } = renderWithApp(<KnowledgePage themeId={1} />, { me: ADMIN, path: "/knowledge/1" });
        await screen.findByText("HR Policy 2026.pdf");
        expect(screen.getByText(/up to 20 MB each/)).toBeInTheDocument();
        const input = screen.getByLabelText("Upload documents to Human Resources");
        const good = new File(["hello"], "notes.md", { type: "text/markdown" });
        const big = new File([new Uint8Array(21 * 1024 * 1024)], "big.pdf", { type: "application/pdf" });
        const wrong = new File(["x"], "image.png", { type: "image/png" });
        await userEvent.upload(input, [good, big, wrong], { applyAccept: false });
        expect(await screen.findByText(/notes.md · uploaded, now processing/)).toBeInTheDocument();
        expect(screen.getByText(/big.pdf · larger than 20 MB/)).toBeInTheDocument();
        expect(screen.getByText(/image.png · unsupported format/)).toBeInTheDocument();
        const uploads = calls.filter((c) => c.method === "POST" && c.path === "/api/knowledge/documents");
        expect(uploads).toHaveLength(1);
        expect(uploads[0].body.get("theme")).toBe("1");
        expect(uploads[0].body.get("file").name).toBe("notes.md");
        expect(uploads[0].options.headers["X-XSRF-TOKEN"]).toBe("token-2");
        await expectAccessible(container);
    });

    it("shows the reason when the server refuses an upload", async () => {
        mockFetch({
            "GET /api/knowledge/themes": THEMES,
            "GET /api/knowledge/documents?theme=1": DOCUMENTS,
            "POST /api/knowledge/documents": json({ error: "this file is already in the theme" }, 409),
        });
        renderWithApp(<KnowledgePage themeId={1} />, { me: ADMIN, path: "/knowledge/1" });
        await screen.findByText("HR Policy 2026.pdf");
        await userEvent.upload(screen.getByLabelText("Upload documents to Human Resources"), new File(["x"], "again.txt", { type: "text/plain" }));
        expect(await screen.findByText(/again.txt · this file is already in the theme/)).toBeInTheDocument();
    });

    it("an administrator removes a document after confirming", async () => {
        const calls = mockFetch({ "GET /api/knowledge/themes": THEMES, "GET /api/knowledge/documents?theme=1": DOCUMENTS, "DELETE /api/knowledge/documents/10": json(null, 204) });
        renderWithApp(<KnowledgePage themeId={1} />, { me: ADMIN, path: "/knowledge/1" });
        await userEvent.click(await screen.findByRole("button", { name: "Remove HR Policy 2026.pdf" }));
        const dialog = screen.getByRole("alertdialog", { name: "Remove HR Policy 2026.pdf?" });
        await userEvent.click(within(dialog).getByRole("button", { name: "Remove" }));
        await waitFor(() => expect(calls.some((c) => c.method === "DELETE" && c.path === "/api/knowledge/documents/10")).toBe(true));
    });

    it("an empty theme says so", async () => {
        mockFetch({ "GET /api/knowledge/themes": THEMES, "GET /api/knowledge/documents?theme=2": [] });
        renderWithApp(<KnowledgePage themeId={2} />, { me: USER, path: "/knowledge/2" });
        expect(await screen.findByText("No documents in this theme yet.")).toBeInTheDocument();
    });
});

describe("administration", () => {
    it("overview shows the knowledge base, backups, usage and recent activity (AC4)", async () => {
        mockFetch({
            "GET /api/admin/overview": { conversations: 12, conversationsLast24h: 3, messagesLast24h: 9, activeUsersLast7d: 4, blockedAddressesLast7d: 1, pendingConfirmations: 0 },
            "GET /api/knowledge/themes": THEMES,
            "GET /api/knowledge/documents": DOCUMENTS,
            "GET /api/admin/backups": BACKUPS,
            "GET /api/admin/audit?limit=8": [{ id: 1, timestamp: NOW, userName: "joao.costa", action: "read_url blocked", target: "https://tracker.example", result: "blocked" }],
            "GET /api/admin/audit?action=housekeeping&limit=1": [{ id: 2, timestamp: NOW, action: "housekeeping", result: "deleted 2 conversations, 10 audit records, 0 confirmations" }],
        });
        const { container } = renderWithApp(<OverviewPage />, { me: ADMIN, path: "/admin" });
        expect(await screen.findByText("documents in 2 themes")).toBeInTheDocument();
        expect(screen.getByText("Onboarding (scanned).pdf")).toBeInTheDocument();
        expect(await screen.findByText("read_url blocked")).toBeInTheDocument();
        expect(screen.getByText(/deleted 2 conversations/)).toBeInTheDocument();
        expect(screen.getByText("blocked addresses (7 days)")).toBeInTheDocument();
        await expectAccessible(container);
    });

    it("conversations of all users can be filtered and opened read-only", async () => {
        mockFetch({
            "GET /api/admin/conversations": [
                { id: 7, userName: "joao.costa", title: "CSV export script", messageCount: 4, tools: ["write_file"], writeApproved: true, writeRejected: false, lastMessageAt: NOW, deleteOn: NOW },
                { id: 8, userName: "marta.reis", title: "Supplier audit", messageCount: 12, tools: ["read_url", "search_knowledge"], writeApproved: false, writeRejected: false, lastMessageAt: NOW, deleteOn: NOW },
            ],
        });
        const { container } = renderWithApp(<ConversationsPage />, { me: ADMIN, path: "/admin/conversations" });
        expect(await screen.findByText("CSV export script")).toBeInTheDocument();
        expect(screen.getByText(/✓ approved/)).toBeInTheDocument();
        await userEvent.click(screen.getByRole("button", { name: "Used web pages" }));
        expect(screen.queryByText("CSV export script")).toBeNull();
        expect(screen.getByText("Supplier audit")).toBeInTheDocument();
        await userEvent.click(screen.getByRole("button", { name: "Supplier audit" }));
        expect(window.location.pathname).toBe("/admin/conversations/8");
        await expectAccessible(container);
    });

    it("a restore needs the word RESTORE (A4)", async () => {
        let restoreStarted = false;
        const calls = mockFetch({
            "GET /api/admin/backups": BACKUPS,
            "GET /api/admin/restores": [],
            "POST /api/admin/backups/2/restore": () => {
                restoreStarted = true;
                return json({ started: true }, 202);
            },
        });
        const { container } = renderWithApp(<BackupsPage />, { me: ADMIN, path: "/admin/backups", context: { refreshStatus: () => {} } });
        expect(await screen.findByText("Failed · disk full")).toBeInTheDocument();
        expect(screen.getByRole("link", { name: /Download/ })).toHaveAttribute("href", "/api/admin/backups/2/download");
        await userEvent.click(screen.getByRole("button", { name: /Restore…/ }));
        const dialog = screen.getByRole("alertdialog", { name: /Restore backup of/ });
        expect(within(dialog).getByText(/users and passwords/)).toBeInTheDocument();
        const confirm = within(dialog).getByRole("button", { name: "Restore" });
        expect(confirm).toBeDisabled();
        expect(document.activeElement).toBe(within(dialog).getByLabelText(/to confirm/));
        await userEvent.type(document.activeElement, "restore");
        expect(confirm).toBeDisabled();
        await userEvent.clear(document.activeElement);
        await userEvent.type(document.activeElement, "RESTORE");
        expect(confirm).toBeEnabled();
        await expectAccessible(container);
        await userEvent.click(confirm);
        await waitFor(() => expect(restoreStarted).toBe(true));
        expect(calls.find((c) => c.path === "/api/admin/backups/2/restore").body).toEqual({ confirmation: "RESTORE" });
    });

    it("the audit log can be searched", async () => {
        const calls = mockFetch({
            "GET /api/admin/audit*": [{ id: 1, timestamp: NOW, userName: "ana.silva", action: "login", target: null, result: "ok", clientIp: "10.0.0.1" }],
        });
        const { container } = renderWithApp(<AuditPage />, { me: ADMIN, path: "/admin/audit" });
        expect(await screen.findByText("login")).toBeInTheDocument();
        await userEvent.type(screen.getByLabelText("User"), "ana.silva");
        await userEvent.click(screen.getByRole("button", { name: "Search" }));
        await waitFor(() => expect(calls.some((c) => c.path.includes("user=ana.silva"))).toBe(true));
        await expectAccessible(container);
    });
});
