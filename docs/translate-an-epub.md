# How do I translate an EPUB with Claude Code?

Install the skill and ask:

```bash
npx skills add NHTanvir/skill-translate
```

"Translate `book.epub` into Japanese with skill-translate." The agent runs `split`, starts one subagent per chunk, runs `validate` and fixes any chunk it names, then runs `merge`. You get `book.ja.epub` next to the original.

To do it by hand, run the commands in the README yourself and have the agent translate each `chunks/NNNN.md` into `out/NNNN.md`. Put a `glossary.tsv` in the work folder for names and terms you want kept consistent.
