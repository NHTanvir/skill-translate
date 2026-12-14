"""Read EPUB, DOCX, HTML, Markdown and plain text into blocks."""

from __future__ import annotations

import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from urllib.parse import unquote

from .inline import Token, tokenize_html, tokenize_markdown
from .model import Block, Document, block_id
from .scan import find_docx_paragraphs, find_html_blocks, find_markdown_blocks

SUPPORTED = {
    ".epub": "epub",
    ".docx": "docx",
    ".html": "html",
    ".htm": "html",
    ".xhtml": "html",
    ".md": "md",
    ".markdown": "md",
    ".txt": "txt",
}
NS_CONTAINER = "{urn:oasis:names:tc:opendocument:xmlns:container}"
NS_OPF = "{http://www.idpf.org/2007/opf}"
WORD_DOC = "word/document.xml"
WS = " \t\r\n"


class ReadError(Exception):
    """The book cannot be read."""


def decode(data: bytes, name: str) -> str:
    try:
        return (
            data.decode("utf-8-sig") if data.startswith(b"\xef\xbb\xbf") else data.decode("utf-8")
        )
    except UnicodeDecodeError as exc:
        raise ReadError(f"{name} is not UTF-8 text; convert it to UTF-8 first") from exc


def _html_blocks(file: str, text: str, counter: list[int]) -> tuple[list[Block], int]:
    spans, skipped = find_html_blocks(text)
    blocks: list[Block] = []
    for span in spans:
        inner = text[span.start : span.end]
        converted, tokens = tokenize_html(inner)
        if not re.sub(r"\{/?\d+/?\}", "", converted).strip(WS):
            continue
        counter[0] += 1
        lead = inner[: len(inner) - len(inner.lstrip(WS))]
        trail = inner[len(inner.rstrip(WS)) :]
        blocks.append(
            Block(
                block_id(counter[0]),
                converted,
                tokens,
                file,
                span.start,
                span.end,
                "html",
                lead,
                trail,
            )
        )
    return blocks, skipped


def _read_epub(path: Path) -> Document:
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise ReadError(f"{path.name} is not a valid EPUB (zip) file") from exc
    with archive:
        names = archive.namelist()
        if "META-INF/container.xml" not in names:
            raise ReadError(f"{path.name} has no META-INF/container.xml")
        container = ET.fromstring(archive.read("META-INF/container.xml"))
        rootfile = container.find(f".//{NS_CONTAINER}rootfile")
        if rootfile is None or not rootfile.get("full-path"):
            raise ReadError("container.xml names no package file")
        opf_path = rootfile.get("full-path", "")
        opf = ET.fromstring(archive.read(opf_path))
        manifest = {
            item.get("id", ""): item for item in opf.findall(f"{NS_OPF}manifest/{NS_OPF}item")
        }
        base = posixpath.dirname(opf_path)
        order: list[str] = []
        for ref in opf.findall(f"{NS_OPF}spine/{NS_OPF}itemref"):
            item = manifest.get(ref.get("idref", ""))
            if item is None or item.get("media-type") not in ("application/xhtml+xml", "text/html"):
                continue
            name = posixpath.normpath(
                posixpath.join(base, unquote(item.get("href", "").split("#")[0]))
            )
            if name in names and name not in order:
                order.append(name)
        if not order:
            raise ReadError("the EPUB spine lists no readable chapters")
        counter = [0]
        blocks: list[Block] = []
        texts: dict[str, str] = {}
        boms: set[str] = set()
        skipped = 0
        for name in order:
            raw = archive.read(name)
            text = decode(raw, name)
            texts[name] = text
            if raw.startswith(b"\xef\xbb\xbf"):
                boms.add(name)
            found, missed = _html_blocks(name, text, counter)
            blocks += found
            skipped += missed
    return Document("epub", path, blocks, texts, skipped, boms)


def _read_docx(path: Path) -> Document:
    try:
        with zipfile.ZipFile(path) as archive:
            if WORD_DOC not in archive.namelist():
                raise ReadError(f"{path.name} has no {WORD_DOC}")
            raw = archive.read(WORD_DOC)
            xml = decode(raw, WORD_DOC)
    except zipfile.BadZipFile as exc:
        raise ReadError(f"{path.name} is not a valid DOCX (zip) file") from exc
    blocks: list[Block] = []
    for paragraph in find_docx_paragraphs(xml):
        pieces = [xml[c0:c1] for (_, _, c0, c1) in paragraph.runs]
        text = re.sub(
            r"[ \t\r\n]+", " ", _unescape("".join(re.sub(r"<[^>]+>", "", p) for p in pieces))
        ).strip(WS)
        if not text:
            continue
        number = len(blocks) + 1
        blocks.append(
            Block(
                block_id(number),
                text,
                {},
                WORD_DOC,
                paragraph.start,
                paragraph.end,
                "docx",
                meta={"runs": paragraph.runs},
            )
        )
    return Document(
        "docx",
        path,
        blocks,
        {WORD_DOC: xml},
        boms={WORD_DOC} if raw.startswith(b"\xef\xbb\xbf") else set(),
    )


def _unescape(text: str) -> str:
    import html

    return html.unescape(text)


def _read_html(path: Path) -> Document:
    raw = path.read_bytes()
    text = decode(raw, path.name)
    blocks, skipped = _html_blocks(path.name, text, [0])
    bom = {path.name} if raw.startswith(b"\xef\xbb\xbf") else set()
    return Document("html", path, blocks, {path.name: text}, skipped, bom)


def _read_text(path: Path, plain: bool) -> Document:
    raw = path.read_bytes()
    text = decode(raw, path.name)
    spans, skipped = find_markdown_blocks(text, plain=plain)
    blocks: list[Block] = []
    for span in spans:
        piece = text[span.start : span.end]
        collapsed = re.sub(r"[ \t]*\r?\n[ \t]*", " ", piece).strip(" \t\r\n")
        tokens: dict[int, Token] = {}
        if plain:
            converted = collapsed
        else:
            converted, tokens = tokenize_markdown(collapsed)
        if not converted.strip():
            continue
        blocks.append(
            Block(
                block_id(len(blocks) + 1),
                converted,
                tokens,
                path.name,
                span.start,
                span.end,
                "txt" if plain else "md",
            )
        )
    bom = {path.name} if raw.startswith(b"\xef\xbb\xbf") else set()
    return Document("txt" if plain else "md", path, blocks, {path.name: text}, skipped, bom)


def read_document(path: Path) -> Document:
    suffix = path.suffix.lower()
    kind = SUPPORTED.get(suffix)
    if kind is None:
        raise ReadError(
            f"{path.name}: unsupported format '{suffix}'. Supported: {', '.join(sorted(SUPPORTED))}. "
            "Convert a PDF to EPUB or DOCX first."
        )
    if not path.is_file():
        raise ReadError(f"{path} was not found")
    if kind == "epub":
        return _read_epub(path)
    if kind == "docx":
        return _read_docx(path)
    if kind == "html":
        return _read_html(path)
    return _read_text(path, plain=kind == "txt")
