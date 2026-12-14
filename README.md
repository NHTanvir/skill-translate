# skill-translate — translate a whole book (EPUB, DOCX, Markdown) with Claude Code, Codex or Gemini CLI

Translate a whole EPUB, DOCX or Markdown book with your coding agent's subagents and get the same book back, with the same chapters, styles and images, in another language.

```bash
npx skills add NHTanvir/skill-translate        # then ask your agent: "translate book.epub into Japanese"
# or run the steps yourself:
python3 scripts/st.py split book.epub --to ja
#   ... your agent translates chunks/NNNN.md into out/NNNN.md ...
python3 scripts/st.py validate && python3 scripts/st.py merge     # -> book.ja.epub next to the original
```

- **No system binaries.** EPUB, DOCX, HTML, Markdown and text are read and written with the Python standard library: no Calibre, no Pandoc, no pip installs.
- **Native Windows.** Pure Python with `pathlib`. CI runs on Windows, macOS and Linux. No WSL.
- **In place.** Only text nodes change. CSS, images, fonts, chapter files, the table of contents and the OPF stay byte-identical, so chapters stay separate and images stay untouched. The result lands next to the source as `book.ja.epub`, not in a temp folder.
- **Small skill context.** `SKILL.md` is about 3 KB; the detail lives in `references/` and is read only when needed.
- **Works without subagents.** `references/sequential-mode.md` is a resumable one-chunk-at-a-time loop with the same manifest.
- **Auditable.** A few hundred lines of Python and a test for every format rule.

## How it works

`split` finds the translatable blocks (paragraphs, headings, list items, quotes, table cells) and writes them to chunk files of about 6,000 characters, never splitting a block:

```
⟦b0001⟧ Chapter One
⟦b0002⟧ The letter arrived on a {1}bright{/1} morning in April.
⟦b0003⟧ See {2}the appendix{/2}.
```

Inline tags such as `<em>` and `<a href>` become `{1}…{/1}` tokens. The translator keeps the tokens and may move them to fit the target language. `validate` checks every chunk: each block id once, the same tokens, no empty block and no truncated chunk (output under 30 percent of the source length). `merge` puts the text back by id and copies every other file in the book unchanged. A manifest records a sha256 per chunk, so a second `split` keeps finished chunks and marks changed ones to redo.

| Command | Purpose |
|---|---|
| `split <book> --to <lang> [--from <lang>] [--chunk-size N]` | write the chunks and manifest |
| `status` | show which chunks are done |
| `validate` | check translated chunks; exit 1 on any problem |
| `merge [--bilingual] [--allow-partial]` | write `<book>.<lang>.<ext>` (and a side-by-side HTML file) |
| `glossary-check [--glossary file]` | list terms from `glossary.tsv` the translation missed |

Run `validate`, `merge` and `status` from the book's folder, or pass the book path. Paths with spaces, Unicode or characters like `$(...)` are plain paths: no shell is ever involved.

## Formats

EPUB, DOCX, Markdown, HTML and plain text. See [`references/formats.md`](references/formats.md) for exactly what each keeps and its limits. PDFs, scanned books and text inside images are out of scope: convert a PDF to EPUB or DOCX first.

## For coding agents

```
To translate a book: python3 scripts/st.py split <book> --to <lang>
Translate each chunks/NNNN.md into out/NNNN.md (one subagent per chunk, follow references/subagent-prompt.md)
Then: python3 scripts/st.py validate && python3 scripts/st.py merge  -> <book>.<lang>.<ext> next to the source
```

## Docs

- [How do I translate an EPUB with Claude Code?](docs/translate-an-epub.md)
- [Can I translate a book on Windows without WSL?](docs/windows.md)
- ["ebook-convert: command not found": translate without Calibre](docs/without-calibre.md)
- [Why did my translated EPUB lose its layout?](docs/layout.md)
- [How do I resume a translation after a crash?](docs/resume.md)
- [skill-translate vs translate-book](docs/vs-translate-book.md)

## What this is not

No PDF parsing, OCR or translation of text inside images. No LLM client, API keys or model routing: your agent's subagents do the translating. No Calibre or Pandoc integration, no MOBI, AZW3 or PDF export. No GUI, web app or translation-memory server. No second-model quality scoring. No language detection beyond the `--from` flag.

## Development

```bash
uv sync
uv run ruff check . && uv run mypy && uv run pytest
```

MIT licensed.
