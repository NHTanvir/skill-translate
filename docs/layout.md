# Why did my translated EPUB lose its layout?

It should not. The tool changes only the text inside paragraphs, headings, list items, quotes and table cells. Stylesheets, images, fonts, chapter files, the OPF and the navigation document are copied unchanged, and `mimetype` is written first and uncompressed as the EPUB rules require.

If something looks different, check these:

- The original uses text that sits outside a block element (directly in a `div`). It is left in the source language, not moved.
- The chapter has tags that are never closed. `split` prints how many blocks it skipped.
- A reader caches the old book. Remove it and add the new file.

Compare the two files: `unzip -l` shows the same entries, and every non-chapter entry is byte-identical.
