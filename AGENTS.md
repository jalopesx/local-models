# Repository Guidelines

## Repository Organization

- Java Code: Java code in `src/java/`
- Scripts Code: `src/bin/`
- Python Code: `src/python/`
- Config: `config/`
- Documentation folder in `docs/`
- DEV documentation folder in `docs/dev/`
- Manuals documentation folder in `docs/manuals/`
- QA documentation folder in `docs/qa/`
- Code Reviews documentation folder in `docs/dev/code-reviews/`.
- Build outputs: `target/`
- Skills to be used by agents: `.agents/skills`
- Tools directory: `tools/`
- Temporary worktrees (when required), are to be created in: `.worktrees`
  
## Build, Test & Run

- Requires JDK 26 and Maven 3.9+. 
- Tests use JUnit 4:
- Java formatting is enforced by Spotless with the Eclipse formatter profile `eclipse-formatter.xml` (4-space indent, lines wrapped only above 200 columns, manual line wraps and comments left as written). VS Code uses the same profile through `java.format.settings.url` in `.vscode/settings.json` and formats on save. `spotless:check` runs in the `validate` phase, so any build fails on unformatted Java code:
- Run from the repository root.

## Configuration

- To be defined


## Architecture 

- To be defined

## Code Standards & Coding Style & Naming Conventions

- Java standard conventions: classes `CamelCase`, methods `camelCase`, fields `_camelCase`, constants `UPPER_SNAKE`. Indent with 4 spaces, UTF‑8, LF endings.
- get and set members use standard conventions. a private/protected field named `_name` will have a getter named `getName` and a setter `setName` 
- Java standard conventions exceptions: serialVersionUID and other specific fields names that are pre-defined by default / best practicies
- All coding should be in `English`, Messages to the logs also in `English`, front end language should be in `Portuguese`
- html and javascript snippets should be kept when possible outside the java code and stored on `src\main\resources`


## Build & Filesystem Safety

- Before running `mvn clean`, verify that `target/` contains no symbolic links, junctions, or reparse points. If any exist, do not run the command until the QA environment has been safely rebuilt without links.
- QA environments that need project resources must use a real copy in a temporary directory outside `target/`; never link a disposable directory to the original resources.

## Branch & Commit & Pull Request Guidelines

- Before a agent does any change, create and checkout a feature branch named "some-short-feature-name_cx" (Codex) or "some-short-feature-name_cc" (Claude Code). Other agents should use other letters on the prefix. Make it and then commit your change in this branch.
- You must write automated tests for all new features
- You must compile successfully the code before committing 
- You must pass ALL the tests before proposing merging the branch.
- Commits: imperative, concise subjects (e.g., "Add …", "Fix …", "Upgrade …"); group related changes.
- PRs: include a clear description, rationale, breaking‑changes note, and how to test. Link issues. Include build/test results and any doc updates.
- Checklist: build passes, tests green, no unrelated changes, follows directory/package conventions.

## Documentation

- Each document should be kept on a distinct folder inside documentation folder
- Documentation must be written in markdown language. External resources of the markdown file (ex: images), should be kept on a named `resources` folder inside the document directory
- The manuals must be written in **Portuguese**, remaining documents in **English**
- Each markdown document should identify the language on the name. Example `requirements-usability-en-GB.md` means that the document is written in *English*
- Manuals (`docs/manuals/manual-*`) are written in Portuguese as `<name>-pt-PT.md`. Their English (`<name>-en-GB.md`) and Spanish (`<name>-es-ES.md`).
- The 1st page of each document must be the cover page. The cover page must include:
    - The document name ( End User Manual, Game Structure Manual, etc...)
    - The product logo: `docs\logos\logo-brainplaysolutions.png`
    - The date when the file was generated
- After the 1st page each page of each page should have:
    - On the the top right header the logo `docs\logos\logo-brainplaysolutions.png`
    - On the botton left footnote the logo: `docs\logos\logo-brainplaysolutions-image.png`
    - On the middle and right footnote area the disclaimer *This document belongs to BrainPlay Solutions and all information included is strictly confidential all rights reserved, no part of this publication may be produced, stored in a retrieval system, or transmitted in any form or by any means electronic, mechanical photocopying or otherwise.*, on small letters on the middle and the right of the footnote
- While building the project the all documents should be exported to pdf and placed on the build output directory (`target/documentation`). With exception of the following folders:
    - `docs\logos`
    - `docs\external-documents`

## Testing

- Try to avoid using browsers to test the aplication. If you need to use it ask permissions to do it. Only the the "custom-qa-tester" is allowed to use the browser. 
- Save QA documents please on `docs/qa` folder


# Requirements

## Usability Requirements

- To be defined

