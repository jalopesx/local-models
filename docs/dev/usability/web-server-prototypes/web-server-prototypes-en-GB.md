<!-- Cover page -->

![BrainPlay Solutions](resources/logo-brainplaysolutions.png)

# Local Models — Web Server Usability Prototypes

**Document:** Web Server Usability Prototypes
**Version:** 0.2 (for review)
**Date:** 2026-12-11
**Status:** Design selected: A + C — no application code written

<div style="page-break-after: always;"></div>

## 1. Purpose

This document presents three distinct usability proposals for the `web-server` user interface, as required by `AGENTS.md` (*Front End Code Generation*) before any screen is implemented. One proposal (or a combination) must be chosen before development starts.

The prototypes are **static mock-ups** in HTML and CSS: no behaviour and no data access. They follow `docs/dev/usability/brainplay-solutions-visual-style.md` (light surfaces, Neural Red for actions and active states, Signal Gold for focus and one accent, status never shown by colour alone). The interface language is English (`en-GB`). The functions are those of `docs/dev/architecture/architecture-en-GB.md`.

## 2. How to view

Open the HTML files in `resources/` in a browser (they work offline):

| Proposal | File |
|---|---|
| A — Classic workspace | [`resources/proposal-a-workspace.html`](resources/proposal-a-workspace.html) |
| B — Focused reading | [`resources/proposal-b-reading.html`](resources/proposal-b-reading.html) |
| C — Transparent context | [`resources/proposal-c-context.html`](resources/proposal-c-context.html) |
| **Selected — A + C** | [`resources/proposal-ac-selected.html`](resources/proposal-ac-selected.html) |

Shared styles and design tokens are in `resources/prototypes.css`; each proposal has its own CSS file.

## 3. Functions covered

| Function | Profile | A | B | C |
|---|---|---|---|---|
| Chat with knowledge sources and citations | user | A1 | B1 | C1 |
| Reading web pages given by the user (`read_url`) | user | A1 | B1 | C1 |
| Theme restriction requested in the message | user | A1 | B1 | C1 |
| Confirmation before `write_file` | user | A2 | B2 | C2 |
| Own conversation history | user | A1 (list column) | B2 (drawer) | C1 (selector) |
| Themes and documents, upload, processing status | administrator (read-only for user) | A3 | B3 | C3 |
| Conversations of all users | administrator | A3 (navigation) | B3 (navigation) | C4 |
| Backups: create, download, restore | administrator | A4 | B4 | C3 |
| Maintenance mode during a restore | all | — | B4 | — |
| User management (Keycloak console, new tab) | administrator | A3 | B3 | C3 |

Screens marked "—" or shown only as navigation would follow the same pattern as the rest of that proposal.

## 4. The three proposals

### 4.1 Proposal A — Classic workspace

A navigation rail on the left, a list column (conversations or themes) and the working area. Tool activity appears as short lines above each answer, the sources are listed under it, and the `write_file` confirmation is a card in the message flow.

- **Strengths:** familiar from common chat tools, so users learn it quickly. Switching between chat and administration is fast, and the history is always visible.
- **Trade-offs:** less width for the answer. Long conversations mix answers, tool lines and confirmations in a single flow.

### 4.2 Proposal B — Focused reading

The answer is presented as a document: one centred reading column, large type, and numbered footnotes for the sources. A slim top bar handles navigation, and the history opens in a drawer. The `write_file` confirmation is a dialog that shows the change against the current file. Administration pages use broad sections per theme.

- **Strengths:** the most readable layout for long answers, closest to the BrainPlay document style, and the one that works best on small screens.
- **Trade-offs:** the history is one click further away, and administrators see less information at once.

### 4.3 Proposal C — Transparent context

The chat sits next to a permanent context panel. The panel shows the themes searched (and those excluded by the user's request), the passages retrieved with their relevance, the web pages read, and the pending actions. Administrators switch to a "control room" with an overview of the knowledge base, backups, housekeeping and recent audit activity.

- **Strengths:** the most transparent of the three: users see what each answer is based on, and pending actions never get lost in the message flow. Administrators see the state of the whole system on one screen.
- **Trade-offs:** a denser screen that needs a wide display (the panel collapses below 1200 px), and more front-end work.

## 5. Comparison

| Criterion | A | B | C |
|---|---|---|---|
| Learning curve | Lowest | Low | Medium |
| Readability of long answers | Good | Best | Good |
| Transparency of sources and tools | Medium | Medium | Best |
| Visibility of pending `write_file` actions | Good (in flow) | Best (blocking dialog) | Good (panel) |
| Administration efficiency | Good | Medium | Best |
| Small screens | Medium | Best | Weakest |
| Implementation effort | Medium | Low | High |

## 6. Elements common to all proposals

- **Login:** provided by Keycloak. Its login pages get a BrainPlay theme (logo, colours, fonts), so the change of server is not visible to the user.
- **Status badges:** each status has a text label and a distinct shape (filled circle = ready, open circle = processing, diamond = error).
- **Restore:** a confirmation that states what will be replaced and requires typing `RESTORE`, followed by a maintenance page with the progress of each step.
- **`write_file` confirmation:** always shows the file name, whether it is new or existing, the result of the path check, the full content, and the remaining time before it expires.
- **Retention:** the 30-day retention of conversations is stated where the history is listed.
- **Focus:** keyboard focus uses a two-colour ring (Signal Gold and Deep Graphite).

## 7. Decision

Selected design: **A + C**. It combines the layout of proposal A, the context panel of proposal C as an optional side panel, and the control-room overview of C for administrators. The restore and maintenance screens come from proposal B.

## 8. Selected design (A + C)

Prototype: [`resources/proposal-ac-selected.html`](resources/proposal-ac-selected.html) (styles in `resources/proposal-ac.css`, built on the CSS of A and C).

### 8.1 Rules

| Topic | Rule |
|---|---|
| Layout | Navigation rail, conversation list and chat (proposal A). |
| Context panel | Closed by default. It opens with the *Context* button in the chat header, with *Sources (n)* under an answer, or by selecting a citation, which highlights the matching passage. The open/closed choice is remembered per user. |
| Rail | Full width with labels; collapses to icons when the context panel is open or the screen is narrower than 1440 px. |
| Panel content | Themes searched (excluded themes are shown struck through and named), passages used with relevance score, web pages read. |
| `write_file` confirmation | Always a card in the message flow (screen A2), whether the panel is open or not. The chat header shows "Waiting for your confirmation" until the user decides. |
| Administration | Rail section *Administration*: Overview (control room, AC4), Conversations (table of C4; opening one shows it read-only with its context panel), Backups (A4), Users (Keycloak console, new tab). The Knowledge base screen is A3. |
| Restore | Confirmation dialog of A4 (type `RESTORE`), then the maintenance page of B4 while the restore runs. |

### 8.2 Screens

| Screen | Content |
|---|---|
| AC1 | Chat with the context panel open, compact rail, citation selected |
| AC2 | Empty states: first conversation (introduction and examples), no history; empty knowledge base described in the note |
| AC3 | Errors: model unavailable (banner, message kept), web page not read (time-out), address not written by the user (blocked); other errors described in the note |
| AC4 | Administration overview: knowledge base and processing queue, backups, housekeeping, recent audit activity |
| AC5 | Small screens: chat, context panel as a bottom sheet, navigation and history in a drawer; breakpoint table |
| A2, A3, A4, B4 | Reused unchanged from the original proposals |

### 8.3 Breakpoints

| Width | Rail | Conversation list | Context panel |
|---|---|---|---|
| ≥ 1440 px | Full (compact when the panel is open) | Column | Side column |
| 1200 – 1439 px | Compact | Column | Side column |
| 900 – 1199 px | Compact | Collapsible | Overlay over the chat |
| < 900 px | Drawer | Inside the drawer | Bottom sheet |

Administration screens are designed for widths of 1200 px and above. Below that they stack vertically and tables scroll horizontally.

*This document belongs to BrainPlay Solutions and all information included is strictly confidential all rights reserved, no part of this publication may be produced, stored in a retrieval system, or transmitted in any form or by any means electronic, mechanical photocopying or otherwise.*
