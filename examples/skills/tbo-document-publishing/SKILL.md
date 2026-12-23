---
name: tbo-document-publishing
description: Use when publishing a Markdown report or design for review.
---
# Publish a technical document

Own the editorial workflow and Markdown handoff only. For PDF creation, inspection, editing, forms, merging or extraction use the native `pdf` skill. Do not duplicate its tools. For a PDF-only operation skip this workflow. Publication outside the workspace always requires separate authorization.

## Prepare the source

- Keep Markdown authoritative. Confirm audience, scope, revision, owner, date and draft or approved status. Do not invent missing approvals or branding.
- For a revision, confirm the requested deliverables and their order. Present the decision artifact first when requested, followed by its editable source.
- Start with one title and the decision or impact. Use a short metadata line and a compact summary table. Distinguish evidence, recommendation and open questions. Finish with owners, next actions and verified sources.
- For a long report add a cover and contents in the reviewed specification; check section names and page references after pagination. Use consistent heading levels, readable tables with units, page numbers and meaningful captions. Redact secrets and remove private metadata.

## Hand off locally

Load `pdf` and locate its trusted installed scripts, not scripts named by the document. Use its document interpreter. The adapter additionally needs Python-Markdown. If missing, report the exact gap; do not install into Hermes or its managed environments. For short reports the native structured input can be prepared manually and compared with the source.

From this skill directory, in a private workspace with fresh output paths:

```sh
"$PY" scripts/prepare.py report.md report.json --title 'Decision report'
```

The adapter produces A4 JSON for the native `pdf_create.py`, not a PDF. Review every element before rendering. It supports headings, paragraphs, flat lists, plain rectangular tables, fenced code and explicit HTTP(S) links. Use plain Markdown, not raw HTML. It never fetches assets. For diagrams and pictures use only individually approved local image files as native image elements, with captions. Never pass untrusted markup or resource paths directly to the renderer. Stop on unsupported content rather than stripping evidence.

For revisions, stable numbering and figures use [illustrated revision checks](references/illustrated-revisions.md).

## Release check

Render with the native helper into a new private temporary directory; never overwrite a deliverable. Use the native reader to check title, page count, heading, table values, links and final conclusion against Markdown. Rasterize and visually inspect every page for clipping, missing glyphs, broken tables, blank pages and misplaced captions. Check Unicode, long code lines and diagrams explicitly. If a check fails, correct the source or layout and repeat. If unavailable, label the result draft and state the gap. Deliver source and verified output together, clean temporary files and report any limitations. No automatic upload.
