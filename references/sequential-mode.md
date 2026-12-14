# Translating without subagents

Use this loop when your agent cannot start subagents. It uses the same manifest, so you can stop and resume at any time, even in a new session.

1. `python3 scripts/st.py split <book> --to <lang>`
2. Run `python3 scripts/st.py status`. Pick the first chunk that is `pending`.
3. Read `chunks/NNNN.md`, translate it following `subagent-prompt.md`, and write `out/NNNN.md`.
4. Run `python3 scripts/st.py validate`. If it names that chunk, fix it and validate again.
5. Go back to step 2 until `status` says `N of N chunks done`.
6. `python3 scripts/st.py merge`

Keep each translation step small: translate one chunk, write it, validate, then move on. Do not hold the whole book in your context. If a chunk is too long for you, run `split --chunk-size 3000` again; chunks you already finished and that did not change are kept.
