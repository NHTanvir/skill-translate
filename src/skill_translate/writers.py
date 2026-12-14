"""Put translated text back into the book. Only the text changes; every other byte stays as it was."""

from __future__ import annotations

import re
import zipfile
from html import escape
from pathlib import Path

from .inline import TOKEN, detokenize_html, detokenize_markdown, escape_text
from .model import Block, Document

BOM = "﻿"


def apply_edits(text: str, edits: list[tuple[int, int, str]]) -> str:
    """Apply non-overlapping (start, end, replacement) edits from the end, so offsets stay valid."""
    for start, end, replacement in sorted(edits, reverse=True):
        text = text[:start] + replacement + text[end:]
    return text


def _docx_edits(block: Block, translation: str, xml: str) -> list[tuple[int, int, str]]:
    runs: list[tuple[int, int, int, int]] = block.meta["runs"]
    filled = [r for r in runs if xml[r[2] : r[3]].strip()] or runs[:1]
    if not filled:
        return []
    first = filled[0]
    open_tag = xml[first[0] : first[1]]
    if "xml:space" not in open_tag:
        open_tag = open_tag[:-1] + ' xml:space="preserve">'
    edits = [(first[0], first[3], open_tag + escape_text(translation))]
    edits += [(r[2], r[3], "") for r in runs if r is not first and xml[r[2] : r[3]]]
    return edits


def render_texts(
    doc: Document, translations: dict[str, str], allow_partial: bool = False
) -> dict[str, str]:
    """Return the new text of every file that changed, keyed by its name inside the book."""
    edits: dict[str, list[tuple[int, int, str]]] = {}
    missing = [b.id for b in doc.blocks if b.id not in translations]
    if missing and not allow_partial:
        raise KeyError(f"no translation for {len(missing)} block(s), first: {missing[0]}")
    for block in doc.blocks:
        translation = translations.get(block.id)
        if translation is None:
            continue
        file_edits = edits.setdefault(block.file, [])
        if block.mode == "html":
            file_edits.append(
                (
                    block.start,
                    block.end,
                    block.lead + detokenize_html(translation, block.tokens) + block.trail,
                )
            )
        elif block.mode == "docx":
            file_edits += _docx_edits(block, translation, doc.texts[block.file])
        elif block.mode == "md":
            file_edits.append(
                (block.start, block.end, detokenize_markdown(translation, block.tokens))
            )
        else:
            file_edits.append((block.start, block.end, translation))
    return {name: apply_edits(doc.texts[name], items) for name, items in edits.items() if items}


def _encode(doc: Document, name: str, text: str) -> bytes:
    return (BOM + text if name in doc.boms else text).encode("utf-8")


def output_path(book: Path, language: str, suffix: str | None = None) -> Path:
    tag = re.sub(r"[^A-Za-z0-9_-]", "-", language)
    return book.with_name(f"{book.stem}.{tag}{suffix or book.suffix}")


def write_book(doc: Document, new_texts: dict[str, str], out: Path) -> None:
    if doc.format in ("epub", "docx"):
        _write_zip(doc, new_texts, out)
    else:
        name = next(iter(doc.texts))
        out.write_bytes(_encode(doc, name, new_texts.get(name, doc.texts[name])))


def _write_zip(doc: Document, new_texts: dict[str, str], out: Path) -> None:
    with zipfile.ZipFile(doc.path) as source, zipfile.ZipFile(out, "w") as target:
        infos = source.infolist()
        infos.sort(key=lambda i: i.filename != "mimetype")
        for info in infos:
            data = source.read(info.filename)
            if info.filename in new_texts:
                data = _encode(doc, info.filename, new_texts[info.filename])
            copy = zipfile.ZipInfo(info.filename, info.date_time)
            copy.external_attr = info.external_attr
            copy.create_system = info.create_system
            copy.extra = info.extra
            copy.comment = info.comment
            copy.compress_type = (
                zipfile.ZIP_STORED if info.filename == "mimetype" else info.compress_type
            )
            target.writestr(copy, data)


def plain(text: str) -> str:
    return TOKEN.sub("", text)


def write_bilingual(doc: Document, translations: dict[str, str], out: Path, language: str) -> None:
    rows = "".join(
        f'<tr><td lang="und">{escape(plain(b.text))}</td><td lang="{escape(language, quote=True)}">'
        f"{escape(plain(translations.get(b.id, '')))}</td></tr>\n"
        for b in doc.blocks
    )
    html = (
        '<!doctype html>\n<html><head><meta charset="utf-8">'
        f"<title>{escape(doc.path.stem)} ({escape(language)})</title>"
        "<style>body{font:16px/1.5 serif;max-width:60rem;margin:2rem auto;padding:0 1rem}"
        "td{vertical-align:top;padding:.4rem .8rem;width:50%;border-bottom:1px solid #8884}</style></head>"
        f"<body><table>\n{rows}</table></body></html>\n"
    )
    out.write_text(html, encoding="utf-8")
