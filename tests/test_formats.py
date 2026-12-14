from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from skill_translate.readers import ReadError, read_document
from skill_translate.writers import render_texts, write_book
from tests.conftest import CH1, CH2, CSS, PNG, docx_xml, make_docx, make_epub, read_zip


def identity(doc) -> dict[str, str]:  # type: ignore[no-untyped-def]
    return {b.id: b.text for b in doc.blocks}


def test_epub_reads_blocks_in_spine_order(tmp_path: Path) -> None:
    doc = read_document(make_epub(tmp_path / "book.epub"))
    assert doc.format == "epub"
    texts = [b.text for b in doc.blocks]
    assert texts[0] == "Chapter One"
    assert "The letter arrived on a {1}bright{/1} morning in April." in texts
    assert "See {1}the appendix{/1}.\xa0Done & dusted." in texts
    assert "code stays as it is" not in " ".join(texts)
    assert texts[-2:] == ["Chapter Two", "Second chapter text."]
    assert [b.id for b in doc.blocks][:2] == ["b0001", "b0002"]
    assert "Line one{1/}line two." in texts and "A quoted line." in texts
    assert {b.file for b in doc.blocks} == {"OEBPS/ch1.xhtml", "OEBPS/text/ch 2.xhtml"}


def test_epub_identity_roundtrip(tmp_path: Path) -> None:
    source = make_epub(tmp_path / "book.epub")
    doc = read_document(source)
    out = tmp_path / "book.xx.epub"
    write_book(doc, render_texts(doc, identity(doc)), out)
    before, after = read_zip(source), read_zip(out)
    assert list(after) == ["mimetype", *[n for n in before if n != "mimetype"]]
    for name in before:
        if name.endswith(".xhtml") and "nav" not in name:
            continue
        assert after[name] == before[name], name
    assert after["OEBPS/images/cover.png"] == PNG and after["OEBPS/style.css"] == CSS
    assert after["OEBPS/ch1.xhtml"].decode().count("<em>bright</em>") == 1
    assert b"<pre>code stays as it is</pre>" in after["OEBPS/ch1.xhtml"]


def test_a_chapter_with_plain_markup_is_byte_identical_after_identity(tmp_path: Path) -> None:
    simple = '<?xml version="1.0"?>\n<html xmlns="http://www.w3.org/1999/xhtml"><body>\n<h1>Title</h1>\n  <p>Plain text <em>here</em>.</p>\n</body></html>\n'
    source = make_epub(tmp_path / "s.epub", ch1=simple)
    doc = read_document(source)
    out = tmp_path / "s.xx.epub"
    write_book(doc, render_texts(doc, identity(doc)), out)
    assert read_zip(out)["OEBPS/ch1.xhtml"] == simple.encode()


def test_epub_mimetype_first_uncompressed(tmp_path: Path) -> None:
    source = make_epub(tmp_path / "book.epub")
    doc = read_document(source)
    out = tmp_path / "book.xx.epub"
    write_book(doc, render_texts(doc, {b.id: b.text.upper() for b in doc.blocks}), out)
    with zipfile.ZipFile(out) as archive:
        first = archive.infolist()[0]
        assert first.filename == "mimetype" and first.compress_type == zipfile.ZIP_STORED
        assert archive.read("mimetype") == b"application/epub+zip"
        assert archive.testzip() is None
        assert archive.getinfo("OEBPS/style.css").date_time == (2020, 1, 2, 3, 4, 6)


def test_translated_epub_changes_only_text(tmp_path: Path) -> None:
    source = make_epub(tmp_path / "book.epub")
    doc = read_document(source)
    translations = {
        b.id: b.text.replace("bright", "BRIGHT").replace("{1}BRIGHT{/1}", "{1}clair{/1}")
        for b in doc.blocks
    }
    out = tmp_path / "t.epub"
    write_book(doc, render_texts(doc, translations), out)
    chapter = read_zip(out)["OEBPS/ch1.xhtml"].decode()
    assert "<em>clair</em>" in chapter and '<a href="appendix.xhtml#a">the appendix</a>' in chapter
    assert 'class="title"' in chapter and "<!DOCTYPE html>" in chapter
    assert read_zip(out)["OEBPS/content.opf"] == read_zip(source)["OEBPS/content.opf"]


def test_epub_errors_are_clear(tmp_path: Path) -> None:
    (tmp_path / "bad.epub").write_bytes(b"not a zip")
    with pytest.raises(ReadError, match="not a valid EPUB"):
        read_document(tmp_path / "bad.epub")
    empty = tmp_path / "empty.epub"
    with zipfile.ZipFile(empty, "w") as archive:
        archive.writestr("hello.txt", "x")
    with pytest.raises(ReadError, match="container.xml"):
        read_document(empty)
    with pytest.raises(ReadError, match="unsupported format '.pdf'"):
        read_document(tmp_path / "x.pdf")
    with pytest.raises(ReadError, match="was not found"):
        read_document(tmp_path / "missing.epub")


def test_bom_is_kept(tmp_path: Path) -> None:
    source = tmp_path / "page.html"
    source.write_bytes(b"\xef\xbb\xbf<html><body><p>Hi there</p></body></html>")
    doc = read_document(source)
    out = tmp_path / "page.xx.html"
    write_book(doc, render_texts(doc, {"b0001": "Salut"}), out)
    assert out.read_bytes() == b"\xef\xbb\xbf<html><body><p>Salut</p></body></html>"


def test_docx_blocks_and_paragraph_styles_kept(tmp_path: Path) -> None:
    source = make_docx(tmp_path / "doc.docx")
    doc = read_document(source)
    assert [b.text for b in doc.blocks] == [
        "Chapter Title",
        "Hello world & friends",
        "Third paragraph.More.",
    ]
    out = tmp_path / "doc.xx.docx"
    write_book(
        doc,
        render_texts(
            doc, {"b0001": "Titre", "b0002": "Bonjour <le monde> & amis", "b0003": "Troisième."}
        ),
        out,
    )
    original, result = read_zip(source), read_zip(out)
    xml = result["word/document.xml"].decode()
    for style in (
        '<w:pPr><w:pStyle w:val="Heading1"/></w:pPr>',
        '<w:pPr><w:jc w:val="center"/><w:spacing w:after="120"/></w:pPr>',
        '<w:pPr><w:pStyle w:val="Quote"/></w:pPr>',
    ):
        assert style in xml
    assert "Bonjour &lt;le monde&gt; &amp; amis" in xml and ">world &amp; friends<" not in xml
    assert '<w:t xml:space="preserve">Titre</w:t>' in xml
    assert "<w:p/>" in xml and "<w:sectPr>" in xml and "<w:rPr><w:b/></w:rPr>" in xml
    assert (
        result["word/styles.xml"] == original["word/styles.xml"]
        and result["[Content_Types].xml"] == original["[Content_Types].xml"]
    )


def test_docx_identity_changes_only_run_text(tmp_path: Path) -> None:
    source = make_docx(tmp_path / "doc.docx")
    doc = read_document(source)
    out = tmp_path / "id.docx"
    write_book(doc, render_texts(doc, {b.id: b.text for b in doc.blocks}), out)
    xml = read_zip(out)["word/document.xml"].decode()
    assert xml.count("<w:p>") + xml.count("<w:p/>") == docx_xml().count("<w:p>") + docx_xml().count(
        "<w:p/>"
    )
    assert "<w:t></w:t>" in xml  # the extra runs are emptied, not removed


def test_docx_without_a_document_part(tmp_path: Path) -> None:
    path = tmp_path / "x.docx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("other.xml", "x")
    with pytest.raises(ReadError, match="word/document.xml"):
        read_document(path)


def test_markdown_code_fence_untouched(tmp_path: Path) -> None:
    text = "---\ntitle: Book\n---\n# Intro\n\nUse `pip install x` and [docs](https://x.test/a_b).\n\n```python\nprint('hello')\n```\n\n- first item\n- second item\n\nDone.\n"
    source = tmp_path / "book.md"
    source.write_text(text)
    doc = read_document(source)
    assert [b.text for b in doc.blocks] == [
        "# Intro",
        "Use {1/} and [docs{2/}.",
        "- first item",
        "- second item",
        "Done.",
    ]
    assert all("print" not in b.text and "title" not in b.text for b in doc.blocks)
    out = tmp_path / "book.xx.md"
    write_book(
        doc,
        render_texts(
            doc,
            {
                "b0001": "# Introduction",
                "b0002": "Utilisez {1/} et [la doc{2/}.",
                "b0003": "- premier",
                "b0004": "- second",
                "b0005": "Fini.",
            },
        ),
        out,
    )
    assert (
        out.read_text()
        == "---\ntitle: Book\n---\n# Introduction\n\nUtilisez `pip install x` et [la doc](https://x.test/a_b).\n\n```python\nprint('hello')\n```\n\n- premier\n- second\n\nFini.\n"
    )


def test_markdown_keeps_crlf_and_plain_text_paragraphs(tmp_path: Path) -> None:
    md = tmp_path / "a.md"
    md.write_bytes(b"# One\r\n\r\nTwo words.\r\n")
    doc = read_document(md)
    out = tmp_path / "a.xx.md"
    write_book(doc, render_texts(doc, {"b0001": "# Un", "b0002": "Deux mots."}), out)
    assert out.read_bytes() == b"# Un\r\n\r\nDeux mots.\r\n"
    txt = tmp_path / "n.txt"
    txt.write_text("First paragraph\nwraps here.\n\nSecond.\n")
    plain = read_document(txt)
    assert [b.text for b in plain.blocks] == ["First paragraph wraps here.", "Second."]
    write_book(
        plain, render_texts(plain, {"b0001": "Premier.", "b0002": "Second."}), tmp_path / "n.xx.txt"
    )
    assert (tmp_path / "n.xx.txt").read_text() == "Premier.\n\nSecond.\n"


def test_missing_translations_need_allow_partial(tmp_path: Path) -> None:
    doc = read_document(make_epub(tmp_path / "book.epub"))
    with pytest.raises(KeyError, match="no translation for"):
        render_texts(doc, {"b0001": "x"})
    partial = render_texts(doc, {"b0001": "Capitulo"}, allow_partial=True)
    assert (
        "Capitulo" in partial["OEBPS/ch1.xhtml"]
        and "The letter arrived" in partial["OEBPS/ch1.xhtml"]
    )


def test_ch_constants_are_used() -> None:
    assert "Chapter One" in CH1 and "Chapter Two" in CH2
