# skill-translate vs translate-book

[deusyu/translate-book](https://github.com/deusyu/translate-book) is a wider tool that also reads PDFs and builds several export formats. This one is narrower and lighter.

| | skill-translate | translate-book |
|---|---|---|
| Needs | Python 3.11 | Calibre and Pandoc, and WSL on Windows |
| Inputs | EPUB, DOCX, Markdown, HTML, text | PDF, DOCX, EPUB and more |
| EPUB and DOCX output | Rewritten in place: only text changes | Rebuilt through conversions |
| Skill file size | About 3 KB, details loaded on demand | A large SKILL.md |
| Without subagents | A resumable sequential mode | Needs subagents |
| PDF, formula-heavy and scanned books | Not supported | Supported |

Use skill-translate when your book is EPUB, DOCX or Markdown and you want the original layout kept with no system installs, on any operating system. Use translate-book when the source is a formula or table heavy PDF, or when you need DOCX or PDF exports rebuilt by Calibre.
