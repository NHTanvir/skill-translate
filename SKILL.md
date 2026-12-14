---
name: skill-translate
description: Translates a whole book (EPUB, DOCX, Markdown, HTML or text) into another language and keeps the original layout, styles and images. Use when the user asks to translate a book, ebook or long document, or to resume a translation. Does not read PDFs; convert those to EPUB or DOCX first.
---

# skill-translate

Splits a book into chunks, you translate each chunk (one subagent per chunk if you can start them), then the tool puts the text back into a copy of the original file. Only text changes; CSS, images, fonts, chapter files and the table of contents stay as they were. Python 3.11 or newer, no installs.

## Workflow

1. **Split.** `python3 scripts/st.py split <book> --to <lang>` (add `--from <lang>` if known; `--chunk-size 6000` is the default). It writes `<book>.skill-translate/chunks/NNNN.md` and `manifest.json` next to the book. Running it again keeps finished chunks that are still valid.
2. **Glossary (optional).** Put `glossary.tsv` (`source<TAB>target`) in the work folder so names and terms stay consistent.
3. **Translate.** For every `chunks/NNNN.md`, write `out/NNNN.md`. Follow `references/subagent-prompt.md` for the rules and give each subagent one chunk. If you cannot start subagents, follow `references/sequential-mode.md`.
4. **Validate.** `python3 scripts/st.py validate`. It lists problems by chunk and block (a missing id, a lost `{1}` token, a truncated chunk). Redo only the chunks it names, then validate again.
5. **Check terms (optional).** `python3 scripts/st.py glossary-check`.
6. **Merge.** `python3 scripts/st.py merge` writes `<book>.<lang>.<ext>` next to the original. Add `--bilingual` for a side-by-side HTML file.

`status` shows which chunks are done. Run `validate`, `merge` and `status` from the book's folder, or pass the book path.

## Rules you must keep

- A chunk line looks like `⟦b0002⟧ The letter arrived on a {1}bright{/1} morning.` Keep every `⟦id⟧` marker, on its own line, once.
- Keep every `{1}`, `{/1}` and `{2/}` token exactly, around the matching words. You may move them to follow the target language's word order.
- Do not add, drop or merge blocks. Do not translate the ids or tokens.
- In Markdown books, keep the leading `#`, `-`, `1.` or `>` of each line.

## Formats

EPUB, DOCX, Markdown, HTML and plain text. Details and limits are in `references/formats.md`. PDF, scanned books and images with text are out of scope.

## If something fails

The tool never edits the original. If `validate` keeps failing on a chunk, translate that chunk again in smaller pieces (`split --chunk-size 3000`). After editing the source book, run `split` again.
