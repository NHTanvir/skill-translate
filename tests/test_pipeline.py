from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from skill_translate import manifest as mf
from skill_translate.chunker import make_chunks, render_chunk
from skill_translate.cli import main
from skill_translate.model import Block, marker
from skill_translate.readers import read_document
from skill_translate.validate import parse_output, validate_chunk
from tests.conftest import CH1, make_docx, make_epub, read_zip, translate_chunks, upper_words

ROOT = Path(__file__).resolve().parent.parent


def blocks(*texts: str) -> list[Block]:
    return [Block(f"b{i:04d}", t, {}, "f", 0, 0, "html") for i, t in enumerate(texts, start=1)]


def test_chunker_never_splits_block() -> None:
    big = "x" * 500
    chunks = make_chunks(blocks("a" * 50, "b" * 50, big, "c" * 50), target=120)
    assert [[b.id for b in c] for c in chunks] == [["b0001", "b0002"], ["b0003"], ["b0004"]]
    assert make_chunks([], 100) == []
    assert len(make_chunks(blocks("a" * 10, "b" * 10), target=10_000)) == 1
    assert render_chunk(blocks("one", "two")) == f"{marker('b0001')} one\n{marker('b0002')} two\n"


def test_parse_output_joins_continuation_lines() -> None:
    text = f"{marker('b0001')} First line\n  continues here\n{marker('b0002')} Second\n\n"
    assert parse_output(text) == (
        {"b0001": "First line continues here", "b0002": "Second"},
        ["b0001", "b0002"],
    )


def test_validate_flags_missing_id_and_truncation() -> None:
    source = blocks("A" * 100, "B" * 100)
    full = f"{marker('b0001')} {'a' * 100}\n{marker('b0002')} {'b' * 100}\n"
    assert validate_chunk(7, source, full) == []
    missing = validate_chunk(7, source, f"{marker('b0001')} {'a' * 100}\n")
    assert [str(p) for p in missing][0] == "chunk 0007, b0002: missing from the output"
    short = validate_chunk(7, source, f"{marker('b0001')} a\n{marker('b0002')} b\n")
    assert any("looks truncated" in p.message for p in short)
    extra = validate_chunk(7, source, full + f"{marker('b0099')} x\n{marker('b0001')} again\n")
    messages = [p.message for p in extra]
    assert (
        "is not a block of this chunk" in messages and "appears 2 times in the output" in messages
    )
    assert any(
        "is empty" in p.message
        for p in validate_chunk(1, source, f"{marker('b0001')}\n{marker('b0002')} ok\n")
    )


def test_validate_checks_inline_tokens_and_markdown_markers() -> None:
    html = Block("b0001", "The {1}bright{/1} day{2/}.", {}, "f", 0, 0, "html")
    assert validate_chunk(1, [html], f"{marker('b0001')} {{2/}} Le {{1}}jour{{/1}} .\n") == []
    problems = validate_chunk(1, [html], f"{marker('b0001')} Le {{1}}jour .\n")
    assert "inline tokens differ" in problems[0].message and "missing {/1}" in problems[0].message
    md = Block("b0001", "## Heading text", {}, "f", 0, 0, "md")
    assert (
        validate_chunk(1, [md], f"{marker('b0001')} # Titre\n")[0].message
        == "the Markdown marker at the start changed"
    )
    assert validate_chunk(1, [md], f"{marker('b0001')} ## Titre\n") == []


def test_manifest_resume_skips_done(tmp_path: Path) -> None:
    book = make_epub(tmp_path / "book.epub")
    assert main(["split", str(book), "--to", "xx", "--chunk-size", "120"]) == 0
    workdir = mf.workdir_for(book)
    manifest = mf.load(workdir)
    assert len(manifest.chunks) > 2 and not any(c.done for c in manifest.chunks)
    translate_chunks(workdir)
    assert main(["validate", str(book)]) == 0
    assert all(c.done for c in mf.load(workdir).chunks)
    assert main(["split", str(book), "--to", "xx", "--chunk-size", "120"]) == 0
    again = mf.load(workdir)
    assert all(c.done for c in again.chunks)


def test_manifest_detects_stale_output(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    book = make_epub(tmp_path / "book.epub")
    main(["split", str(book), "--to", "xx", "--chunk-size", "120"])
    workdir = mf.workdir_for(book)
    translate_chunks(workdir)
    main(["validate", str(book)])
    capsys.readouterr()
    make_epub(book, ch2=CH1.replace("Chapter One", "Chapter Zero"))
    assert main(["validate", str(book)]) == 1
    assert "the source book changed since split" in capsys.readouterr().err
    assert main(["split", str(book), "--to", "xx", "--chunk-size", "120"]) == 0
    manifest = mf.load(workdir)
    assert any(c.done for c in manifest.chunks) and not all(c.done for c in manifest.chunks)
    assert "must be translated again" in capsys.readouterr().out


def test_split_for_another_language_is_refused(tmp_path: Path) -> None:
    book = make_epub(tmp_path / "book.epub")
    assert main(["split", str(book), "--to", "xx"]) == 0
    assert main(["split", str(book), "--to", "yy"]) == 1
    assert main(["split", str(book), "--to", "not a lang!"]) == 1


def test_full_pipeline_epub_and_output_next_to_source(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "shelf"
    folder.mkdir()
    book = make_epub(folder / "book.epub")
    assert main(["split", str(book), "--to", "ja"]) == 0
    workdir = folder / "book.skill-translate"
    assert (workdir / "chunks" / "0001.md").is_file()
    assert main(["status", str(book)]) == 0
    assert "0 of 1 chunks done" in capsys.readouterr().out
    assert main(["validate", str(book)]) == 1
    assert main(["merge", str(book)]) == 1
    translate_chunks(workdir)
    assert main(["validate", str(book)]) == 0
    assert main(["merge", str(book), "--bilingual"]) == 0
    result = folder / "book.ja.epub"
    assert result.is_file() and (folder / "book.ja.bilingual.html").is_file()
    chapter = read_zip(result)["OEBPS/ch1.xhtml"].decode()
    assert "THE LETTER ARRIVED ON A <em>BRIGHT</em> MORNING IN APRIL." in chapter
    assert '<a href="appendix.xhtml#a">THE APPENDIX</a>' in chapter
    bilingual = (folder / "book.ja.bilingual.html").read_text()
    assert (
        "The letter arrived on a bright morning in April." in bilingual
        and "THE LETTER ARRIVED" in bilingual
    )
    assert read_zip(result)["OEBPS/images/cover.png"] == read_zip(book)["OEBPS/images/cover.png"]


def test_merge_rejects_a_chunk_that_fails_validation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    book = make_epub(tmp_path / "book.epub")
    main(["split", str(book), "--to", "xx"])
    workdir = mf.workdir_for(book)
    translate_chunks(workdir, fn=lambda t: upper_words(t).replace("{1}", ""))
    assert main(["merge", str(book)]) == 1
    err = capsys.readouterr().err
    assert "chunk 0001" in err and "inline tokens differ" in err
    assert not (tmp_path / "book.xx.epub").exists()


def test_merge_allow_partial_keeps_source_text(tmp_path: Path) -> None:
    book = make_epub(tmp_path / "book.epub")
    main(["split", str(book), "--to", "xx", "--chunk-size", "100"])
    workdir = mf.workdir_for(book)
    translate_chunks(workdir)
    (workdir / "out" / "0002.md").unlink()
    assert main(["merge", str(book)]) == 1
    assert main(["merge", str(book), "--allow-partial"]) == 0
    assert (tmp_path / "book.xx.epub").is_file()


def test_docx_and_markdown_pipelines(tmp_path: Path) -> None:
    notes = tmp_path / "notes.md"
    notes.write_text("# Title\n\nSome words here.\n")
    for book in (make_docx(tmp_path / "doc.docx"), notes):
        assert main(["split", str(book), "--to", "de"]) == 0
        translate_chunks(mf.workdir_for(book))
        assert main(["merge", str(book)]) == 0
        assert (tmp_path / f"{book.stem}.de{book.suffix}").is_file()
    assert "SOME WORDS HERE." in (tmp_path / "notes.de.md").read_text()


def test_paths_with_spaces_unicode_and_dollar(tmp_path: Path) -> None:
    folder = tmp_path / "my books $HOME"
    folder.mkdir()
    book = make_epub(folder / "$(rm -rf ~) café `x`.epub")
    marker_file = tmp_path / "pwned"
    assert main(["split", str(book), "--to", "fr"]) == 0
    translate_chunks(mf.workdir_for(book))
    assert main(["merge", str(book)]) == 0
    assert (folder / "$(rm -rf ~) café `x`.fr.epub").is_file()
    assert not marker_file.exists()
    assert Path.home().is_dir()


def test_glossary_check_reports_misses(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    book = make_epub(tmp_path / "book.epub")
    main(["split", str(book), "--to", "xx"])
    workdir = mf.workdir_for(book)
    translate_chunks(workdir)
    glossary = workdir / "glossary.tsv"
    glossary.write_text("letter\tLETTER\nappendix\tANNEXE\nunused\tNOPE\n")
    capsys.readouterr()
    assert main(["glossary-check", str(book)]) == 1
    out = capsys.readouterr().out
    assert "'appendix' is in the source but 'ANNEXE' is not in the translation" in out
    assert "'letter'" not in out and "'unused'" not in out
    glossary.write_text("letter\tLETTER\n")
    assert main(["glossary-check", str(book)]) == 0
    assert main(["glossary-check", str(book), "--glossary", str(tmp_path / "none.tsv")]) == 1


def test_unsupported_empty_and_unfindable(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "x.pdf").write_bytes(b"%PDF")
    assert main(["split", str(tmp_path / "x.pdf"), "--to", "xx"]) == 1
    assert "Convert a PDF to EPUB or DOCX" in capsys.readouterr().err
    (tmp_path / "empty.md").write_text("```\ncode only\n```\n")
    assert main(["split", str(tmp_path / "empty.md"), "--to", "xx"]) == 1
    monkeypatch.chdir(tmp_path)
    assert main(["status"]) == 1
    assert "name the book (found no work folder here)" in capsys.readouterr().err


def test_workdir_is_found_from_the_current_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    book = make_epub(tmp_path / "book.epub")
    main(["split", str(book), "--to", "xx"])
    translate_chunks(mf.workdir_for(book))
    monkeypatch.chdir(tmp_path)
    assert main(["validate"]) == 0
    assert main(["merge"]) == 0
    assert main(["status", str(tmp_path / "book.skill-translate")]) == 0


def test_entry_script_runs_without_installing(tmp_path: Path) -> None:
    book = make_epub(tmp_path / "book.epub")
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "st.py"), "split", str(book), "--to", "xx"],
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )
    assert result.returncode == 0 and "blocks in" in result.stdout
    assert read_document(book).blocks
