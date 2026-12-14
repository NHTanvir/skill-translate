# Can I translate a book on Windows without WSL?

Yes. The tool uses only the Python standard library and `pathlib`, with no shell scripts, so it runs in PowerShell or Command Prompt:

```powershell
py scripts\st.py split book.epub --to ja
py scripts\st.py validate
py scripts\st.py merge
```

Tests run on Windows in CI. You need Python 3.11 or newer and nothing else.
