<!-- Cover page -->

![BrainPlay Solutions](resources/logo-brainplaysolutions.png)

# Local Models — Web Server Usability Prototypes

**Document:** Web Server Usability Prototypes
**Version:** 0.1 (for review)
**Date:** 2026-12-11
**Status:** Three proposals for decision — no application code written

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

## 7. Decision requested

Choose one proposal, or a combination. One example: the layout of A with the context panel of C as an optional side panel, and the restore and maintenance screens of B. Once the choice is made, the selected screens will be detailed (empty states, errors, small-screen layout) before implementation.

*This document belongs to BrainPlay Solutions and all information included is strictly confidential all rights reserved, no part of this publication may be produced, stored in a retrieval system, or transmitted in any form or by any means electronic, mechanical photocopying or otherwise.*
