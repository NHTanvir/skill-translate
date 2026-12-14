# "ebook-convert: command not found": translate without Calibre

This tool does not use Calibre or Pandoc. It reads an EPUB or DOCX directly as a zip file, translates the text, and writes a zip back. If your book is a PDF, convert it to EPUB or DOCX with whatever tool you have, check the result, and then run `split` on that.
