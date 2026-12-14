# Prompt for translating one chunk

Give this to each subagent, with the target language and the chunk path.

---

Translate the file `chunks/NNNN.md` into **{language}** and write the result to `out/NNNN.md`.

The file is a list of lines, one block of the book per line:

```
⟦b0001⟧ Chapter One
⟦b0002⟧ The letter arrived on a {1}bright{/1} morning in April.
⟦b0003⟧ See {2}the appendix{/2}.
```

Rules:

1. Output exactly the same lines in the same order. Start every line with its `⟦bNNNN⟧` marker, unchanged.
2. Translate only the text after the marker. Keep a block on one line (do not break it).
3. `{1}`, `{/1}` and `{2/}` are formatting. Keep each one exactly once, around the words it wrapped in the source. Move them if the word order changes: `{1}明るい{/1}朝に`.
4. Do not translate names of people only when the glossary says so. Use `glossary.tsv` terms exactly as given.
5. Keep numbers, URLs and anything inside backticks as they are.
6. Keep the tone and register of the source. Do not summarise, add notes or explain choices.
7. In Markdown, keep the leading `#`, `-`, `1.` or `>`.

When you finish, write only the translated lines to the output file, nothing else.
