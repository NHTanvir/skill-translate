# How do I resume a translation after a crash?

Everything is on disk in `<book>.skill-translate/`. Finished chunks are in `out/`. Run:

```bash
python3 scripts/st.py status      # which chunks are done
python3 scripts/st.py validate    # re-check what exists
```

Then translate the chunks that are still pending and run `merge`. If you ran `split` again, finished chunks whose text did not change are kept, and changed ones are reported so you can redo them. If the source book itself changed, `validate` tells you to run `split` again first.
