# What each format keeps and drops

| Format | What is translated | What stays exactly as it was |
|---|---|---|
| EPUB | Text of paragraphs, headings, list items, quotes, table cells and captions in every chapter of the spine | CSS, images, fonts, the OPF, the navigation document, the NCX, every chapter file's markup outside the translated text. The `mimetype` file is written first and stored |
| DOCX | Text of each paragraph in `word/document.xml` | Paragraph properties and styles, section settings, every other part (styles, numbering, media, relationships) |
| Markdown | Paragraphs, headings, list items and quotes | Front matter, fenced code, HTML blocks, inline code, link targets, autolinks |
| HTML | Same blocks as EPUB chapters | Everything outside the blocks |
| Text | Paragraphs separated by blank lines | Nothing else |

## Inline formatting

In EPUB and HTML, `<em>`, `<b>`, `<a href>` and other tags inside a block become `{n}…{/n}` tokens. The tool puts the original tags back, so link targets and classes are kept. Tags such as `<br/>` and `<img/>` become `{n/}`.

## Caveats

- **DOCX run formatting.** The translated paragraph goes into the first text run and the other runs are emptied. A paragraph that mixed bold and plain words takes the formatting of its first run.
- **DOCX scope.** Only the main document body. Headers, footers, footnotes, comments and text boxes are left in the source language.
- **EPUB metadata.** The title, language and table of contents are not translated and stay as in the source. Set `dc:language` yourself if a reader needs it.
- **Closing tags.** Blocks whose tags are never closed (sloppy HTML) are skipped, and `split` reports how many.
- **Leaf blocks.** A list item that holds another list, or a table cell that holds a paragraph, is translated through its inner blocks; text directly in the outer element is left alone.
- **Encoding.** Files must be UTF-8.
- **PDF.** Not supported. Convert to EPUB or DOCX first, then check the result.
