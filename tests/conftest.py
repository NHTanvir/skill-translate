from __future__ import annotations

import re
import zipfile
from pathlib import Path

from skill_translate.model import MARK_CLOSE, MARK_OPEN

CH1 = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="en">
<head><title>Chapter One</title><link rel="stylesheet" type="text/css" href="style.css"/></head>
<body>
  <h1 class="title">Chapter One</h1>
  <p>The letter arrived on a <em>bright</em> morning in April.</p>
  <p class="note">See <a href="appendix.xhtml#a">the appendix</a>.&#160;Done &amp; dusted.</p>
  <ul><li>First item</li><li>Second <b>item</b></li></ul>
  <pre>code stays as it is</pre>
  <p><img src="images/cover.png" alt="cover"/></p>
  <blockquote><p>A quoted line.</p></blockquote>
  <p>Line one<br/>line two.</p>
</body>
</html>
"""

CH2 = """<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"><head><title>Two</title></head>
<body>
<h2>Chapter Two</h2>
<p>Second chapter text.</p>
</body></html>
"""

PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR\x00\xff\x00\xff\r\n"
CSS = b"body { font-family: serif; }\r\n.note { color: #333; }\r\n"

OPF = """<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Sample Book</dc:title><dc:language>en</dc:language><dc:identifier id="id">x</dc:identifier></metadata>
  <manifest>
    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
    <item id="css" href="style.css" media-type="text/css"/>
    <item id="img" href="images/cover.png" media-type="image/png"/>
    <item id="c2" href="text/ch%202.xhtml" media-type="application/xhtml+xml"/>
    <item id="c1" href="ch1.xhtml" media-type="application/xhtml+xml"/>
  </manifest>
  <spine><itemref idref="c1"/><itemref idref="c2"/></spine>
</package>
"""

CONTAINER = """<?xml version="1.0"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>
"""

NAV = '<?xml version="1.0"?><html xmlns="http://www.w3.org/1999/xhtml"><body><nav><ol><li><a href="ch1.xhtml">Chapter One</a></li></ol></nav></body></html>'


def make_epub(path: Path, ch1: str = CH1, ch2: str = CH2) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", zipfile.ZIP_STORED)
        entries = {
            "META-INF/container.xml": CONTAINER.encode(),
            "OEBPS/content.opf": OPF.encode(),
            "OEBPS/nav.xhtml": NAV.encode(),
            "OEBPS/style.css": CSS,
            "OEBPS/images/cover.png": PNG,
            "OEBPS/ch1.xhtml": ch1.encode(),
            "OEBPS/text/ch 2.xhtml": ch2.encode(),
        }
        for name, data in entries.items():
            archive.writestr(
                zipfile.ZipInfo(name, (2020, 1, 2, 3, 4, 6)), data, zipfile.ZIP_DEFLATED
            )
    return path


DOCX_BODY = (
    '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Chapter Title</w:t></w:r></w:p>'
    '<w:p><w:pPr><w:jc w:val="center"/><w:spacing w:after="120"/></w:pPr>'
    '<w:r><w:rPr><w:b/></w:rPr><w:t xml:space="preserve">Hello </w:t></w:r><w:r><w:t>world &amp; friends</w:t></w:r></w:p>'
    "<w:p/>"
    "<w:p><w:r><w:t/></w:r></w:p>"
    '<w:p><w:pPr><w:pStyle w:val="Quote"/></w:pPr><w:r><w:t>Third paragraph.</w:t></w:r><w:r><w:tab/></w:r><w:r><w:t>More.</w:t></w:r></w:p>'
)


def docx_xml(body: str = DOCX_BODY) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f'<w:body>{body}<w:sectPr><w:pgSz w:w="12240"/></w:sectPr></w:body></w:document>'
    )


def make_docx(path: Path, body: str = DOCX_BODY) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "[Content_Types].xml",
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>',
        )
        archive.writestr("_rels/.rels", "<Relationships/>")
        archive.writestr("word/styles.xml", "<w:styles/>")
        archive.writestr("word/document.xml", docx_xml(body))
    return path


def upper_words(text: str) -> str:
    """A stand-in translator: capitalise every word and leave {n} tokens alone."""
    return re.sub(r"[A-Za-z]+", lambda m: m.group(0).upper(), text)


def translate_chunks(workdir: Path, fn=upper_words) -> None:  # type: ignore[no-untyped-def]
    """Write out/NNNN.md for every chunk, the way a subagent would."""
    out = workdir / "out"
    out.mkdir(exist_ok=True)
    pattern = re.compile(rf"^({MARK_OPEN}b\d+{MARK_CLOSE}) (.*)$")
    for chunk in sorted((workdir / "chunks").glob("*.md")):
        lines = []
        for line in chunk.read_text(encoding="utf-8").splitlines():
            match = pattern.match(line)
            assert match, line
            lines.append(f"{match.group(1)} {fn(match.group(2))}")
        (out / chunk.name).write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_zip(path: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as archive:
        return {i.filename: archive.read(i.filename) for i in archive.infolist()}
