# Check procedures and media

## Make each step executable in the intended context

- Name the machine or container, working directory, interpreter or shell, required version, user and privileges. Distinguish commands for the workstation from commands for a managed target. Identify any state carried across steps or lost in a new shell.
- Define every input before first use. Separate literal values, illustrative values and values the reader must supply. Never put credentials into examples, command arguments, screenshots or URLs. Avoid copyable commands containing unsafe defaults or unresolved destructive targets.
- Separate commands from prompts, expected output and explanatory prose. Label pseudocode as such. Show mutually exclusive paths in separate blocks and state when each applies. Preserve quoting, argument boundaries, indentation, retries, timing, order and behavior on failure. A punctuation edit can change control flow.
- Before a disruptive step, explain what could fail, how to preserve access and data, which evidence is required to proceed and how to stop. If reversal is possible, specify the scope and verification of recovery. If not, explain the irreversible boundary and the alternative recovery decision. Do not promise that reverting a file undoes a completed migration.
- State what success looks like to the consumer, not just the command. Include a relevant negative case: for example, a denied user must still be denied. Do not turn a documentation assignment into a test against real accounts or systems.

## Match checks to claims

| Check | What to inspect | What it cannot prove |
| --- | --- | --- |
| Static review | Exact fenced blocks, links, variables, syntax highlighting, prerequisites and ordering | That a command ran |
| Syntax or schema | Parse the actual snippets with the correct language tools. Check generated files separately from the generator. | That the service accepts the change or behaves correctly |
| Isolated rehearsal | With approval, use disposable state, synthetic inputs and substitutes for external systems. Check results, forbidden side effects, repeat and failure paths. | Production behavior or every supported platform |
| Reader view | Inspect the actual rendered document in the intended renderer when authorized. Check headings, wrapping, copy behavior, tables, media and citations. | That the operational procedure works |
| Live observation | Identify the exact environment, revision, reader permissions and time observed. | Other environments or future availability |

Never execute unfamiliar code, macros, document hooks, plugins or a site build merely to validate text. Review executable dependencies and isolate credentials, filesystem and network first. If safe validation is unavailable, state which claim is untested. Do not install tools or weaken safeguards to obtain a pass.

### Example: what a restore claim needs

Suppose a guide promises that a backup will restore a project. A syntax check supports only “the command parses.” A successful process exit supports “the tool reported success” for that run. Neither proves the project is usable.

To support a stronger claim, specify an approved disposable destination, a known synthetic record and the intended reader account. Before any destructive step, check destination identity and recovery boundaries. An authorized rehearsal should show that invalid input is rejected before mutation and that the application can open the restored record with the expected permissions. Record the version and limits. If no rehearsal was authorized, label the procedure unverified rather than running it or claiming success.

## Links and layout

Check relative targets from the containing page, case sensitivity, generated slugs, anchors, redirects, localization and the deployed site's base path. Distinguish repository file paths from public routes. A successful response may be a login page or a fallback. Confirm the intended content and audience, not only a status code. Do not send private links to an external checker. Report untested external links separately.

Review the rendered page, not just Markdown source. Verify heading order, visible warnings before commands, line breaks, readable source lists, keyboard access and meaningful link text. Ensure task-critical instructions still work without images, color, JavaScript or collapsed sections. If the target renderer differs from the preview, mark that limitation.

## Media and disclosure

1. Establish provenance, permitted audience, license and approved storage for each asset. Authorization for the page does not automatically include a separate media host, public fork or external converter.
2. Inspect visible pixels, thumbnails, document layers, metadata, filenames, captions, alt text and embedded links for personal or operational information. Check terminal history, browser tabs and identifiers in adjacent panes. Use synthetic examples where possible.
3. Never alter the only original. If authorized, produce a sanitized derivative, remove recoverable content rather than covering it visually, then reopen the exact export and inspect it again. If the asset cannot be cleared, omit it or keep the draft private and ask for a replacement. Preserve required attribution.
4. Verify the linked file is the approved one, decodes correctly and is available to the intended audience. Give images concise alt text describing their purpose. Provide a text alternative for essential diagrams, a fallback link for media and captions where relevant. Do not autoplay recordings.
