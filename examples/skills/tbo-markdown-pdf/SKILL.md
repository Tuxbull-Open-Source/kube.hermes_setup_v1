---
name: tbo-markdown-pdf
description: Use when exporting a Markdown design or report to PDF.
version: 0.1.0
platforms: [linux]
---
# TBO Markdown PDF

Keep the Markdown as source. For a text-first design or decision record, use the bundled local renderer; it needs Python-Markdown and fpdf2 in an approved document-tool environment. Seeding the skill does not install dependencies. Do not modify the agent's Python or enable Docker to make a PDF. If imports or fonts are missing, report exactly what is missing.

From the skill directory, with a new output path:

```sh
python3 scripts/render.py decision.md decision.pdf --title 'Design decision'
```

This path supports headings, paragraphs, lists, ordinary tables, fenced code and explicit HTTP(S) links. It accepts a limited HTML subset, does not fetch document resources, and rejects images instead of silently omitting diagram evidence. For text outside Latin-1, supply reviewed Unicode regular and bold TTF files using `--fonts REGULAR BOLD`; check code blocks and glyph coverage separately. No browser, web service or network is required to render. Do not overwrite an existing deliverable.

Check page count and extract the title, a body heading, and the final conclusion using an available PDF reader. Visually inspect a body page and the last page for overflow, clipping and missing glyphs; mark visual QA pending if unavailable. If diagrams, custom print CSS or advanced pagination are required, propose an isolated Pandoc + WeasyPrint environment rather than silently switching engines. Allow only explicitly approved local assets; block unintended file and network loads. Treat external skills as references, not installation instructions.

References: [Pandoc PDF engines](https://pandoc.org/MANUAL.html#creating-a-pdf), [WeasyPrint rendering security](https://doc.courtbouillon.org/weasyprint/stable/first_steps.html#security), [fpdf2 HTML support](https://py-pdf.github.io/fpdf2/HTML.html).
