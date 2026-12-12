import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { BackupStatus, DocumentStatus, StatusBadge } from "../components/StatusBadge.jsx";
import { Dialog } from "../components/Dialog.jsx";
import { ConfirmationCard } from "../chat/ConfirmationCard.jsx";
import { Markdown } from "../lib/markdown.jsx";
import { Rail } from "../components/Rail.jsx";
import { Router } from "../lib/router.js";
import { ADMIN, USER, expectAccessible } from "./helpers.jsx";

describe("status is never shown by colour alone", () => {
    it("every status badge has a text and a decorative shape", () => {
        const { container } = render(
            <div>
                <DocumentStatus document={{ status: "ready" }} />
                <DocumentStatus document={{ status: "processing" }} />
                <DocumentStatus document={{ status: "error", error_message: "no readable text" }} />
                <BackupStatus backup={{ status: "completed" }} />
                <BackupStatus backup={{ status: "running" }} />
                <BackupStatus backup={{ status: "failed", errorMessage: "disk full" }} />
                <StatusBadge kind="waiting">Waiting for your confirmation</StatusBadge>
            </div>,
        );
        const badges = container.querySelectorAll(".badge");
        expect(badges).toHaveLength(7);
        badges.forEach((badge) => {
            expect(badge.textContent.trim().length).toBeGreaterThan(3);
            expect(badge.querySelector(".badge-icon")).toHaveAttribute("aria-hidden", "true");
        });
        expect(screen.getByText("Error · no readable text")).toBeInTheDocument();
        expect(screen.getByText("Failed · disk full")).toBeInTheDocument();
    });
});

describe("confirmation card", () => {
    const confirmation = {
        id: "c1",
        tool: "write_file",
        arguments: { filename: "tools/export_training.py", content: "import csv\nimport json\n" },
        expiresAt: new Date(Date.now() + 9 * 60000).toISOString(),
    };

    it("shows the file and its full content and sends the answer", async () => {
        const onAnswer = vi.fn();
        const { container } = render(<ConfirmationCard confirmation={confirmation} onAnswer={onAnswer} />);
        expect(screen.getByRole("heading", { name: "The assistant wants to write a file" })).toBeInTheDocument();
        expect(screen.getByText("tools/export_training.py")).toBeInTheDocument();
        expect(screen.getByLabelText("Full content of the file")).toHaveTextContent("import csv import json");
        expect(screen.getByText(/expires in 0[89]:/)).toBeInTheDocument();
        await userEvent.click(screen.getByRole("button", { name: "Write file" }));
        expect(onAnswer).toHaveBeenCalledWith(true);
        await userEvent.click(screen.getByRole("button", { name: "Reject" }));
        expect(onAnswer).toHaveBeenCalledWith(false);
        await expectAccessible(container);
    });

    it("cannot be answered once expired", () => {
        render(<ConfirmationCard confirmation={{ ...confirmation, expiresAt: new Date(Date.now() - 1000).toISOString() }} onAnswer={() => {}} />);
        expect(screen.getByText("expired")).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Write file" })).toBeDisabled();
        expect(screen.getByRole("button", { name: "Reject" })).toBeDisabled();
    });

    it("has no buttons for an administrator reading someone else's conversation", () => {
        render(<ConfirmationCard confirmation={confirmation} onAnswer={() => {}} readOnly />);
        expect(screen.queryByRole("button")).toBeNull();
        expect(screen.getByText(/Waiting for the owner/)).toBeInTheDocument();
    });
});

describe("dialog", () => {
    it("keeps the focus inside, closes with Escape and gives the focus back", async () => {
        const onClose = vi.fn();
        function Harness() {
            return (
                <>
                    <button type="button">Opener</button>
                    <Dialog title="Delete?" onClose={onClose} actions={<><button type="button">Cancel</button><button type="button">Delete</button></>}>
                        <p>Text</p>
                    </Dialog>
                </>
            );
        }
        const opener = document.createElement("button");
        document.body.appendChild(opener);
        opener.focus();
        const { unmount } = render(<Harness />);
        const dialog = screen.getByRole("dialog", { name: "Delete?" });
        expect(dialog).toContainElement(document.activeElement);
        await userEvent.tab();
        await userEvent.tab();
        expect(dialog).toContainElement(document.activeElement);
        await userEvent.keyboard("{Escape}");
        expect(onClose).toHaveBeenCalled();
        unmount();
        expect(document.activeElement).toBe(opener);
        opener.remove();
    });
});

describe("Markdown answers", () => {
    it("renders formatting but never HTML from the answer", () => {
        const { container } = render(<Markdown text={"**€35** per month\n\n- one\n- two\n\n<img src=x onerror=alert(1)>\n\n```\ncode <b>\n```"} />);
        expect(container.querySelector("strong")).toHaveTextContent("€35");
        expect(container.querySelectorAll("li")).toHaveLength(2);
        expect(container.querySelector("img")).toBeNull();
        expect(container.querySelector("b")).toBeNull();
        expect(container).toHaveTextContent("<img src=x onerror=alert(1)>");
    });

    it("opens only http and https links, in a new tab", () => {
        const { container } = render(<Markdown text={"[guide](https://example.org/a) and [bad](javascript:alert(1))"} />);
        const links = container.querySelectorAll("a");
        expect(links).toHaveLength(1);
        expect(links[0]).toHaveAttribute("rel", "noopener noreferrer");
    });
});

describe("navigation by role", () => {
    it("a user sees only the chat and the knowledge base", async () => {
        const { container } = render(
            <Router initialPath="/chat">
                <Rail me={USER} path="/chat" />
            </Router>,
        );
        expect(screen.getByRole("link", { name: "Chat" })).toHaveAttribute("aria-current", "page");
        expect(screen.getByRole("link", { name: "Knowledge base" })).toBeInTheDocument();
        expect(screen.queryByRole("link", { name: "Overview" })).toBeNull();
        expect(screen.queryByRole("link", { name: "Backups" })).toBeNull();
        expect(screen.queryByText(/Users/)).toBeNull();
        await expectAccessible(container);
    });

    it("an administrator also sees the administration and the user management", async () => {
        const { container } = render(
            <Router initialPath="/admin/backups">
                <Rail me={ADMIN} path="/admin/backups" />
            </Router>,
        );
        expect(screen.getByRole("link", { name: "Overview" })).toBeInTheDocument();
        expect(screen.getByRole("link", { name: "Conversations" })).toBeInTheDocument();
        expect(screen.getByRole("link", { name: "Backups" })).toHaveAttribute("aria-current", "page");
        const users = screen.getByRole("link", { name: /Users/ });
        expect(users).toHaveAttribute("href", ADMIN.settings.usersConsoleUrl);
        expect(users).toHaveAttribute("target", "_blank");
        expect(users).toHaveAttribute("rel", "noopener noreferrer");
        await expectAccessible(container);
    });
});
