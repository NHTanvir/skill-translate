"""Command line: split, status, validate, merge, glossary-check."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from . import manifest as mf
from .chunker import DEFAULT_CHUNK_CHARS, make_chunks
from .model import Block, Document
from .readers import ReadError, read_document
from .validate import Problem, parse_output, validate_chunk
from .writers import output_path, render_texts, write_bilingual, write_book

LANG = r"^[A-Za-z][A-Za-z0-9_-]{0,31}$"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="skill-translate", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    split = sub.add_parser("split", help="read a book and write the chunks to translate")
    split.add_argument("book", type=Path)
    split.add_argument("--to", required=True, help="target language code, for example ja")
    split.add_argument("--from", dest="source_language", help="source language code (optional)")
    split.add_argument(
        "--chunk-size", type=int, default=DEFAULT_CHUNK_CHARS, help="target characters per chunk"
    )
    for name, text in (
        ("status", "show which chunks are done"),
        ("validate", "check the translated chunks"),
        ("merge", "write the translated book next to the source"),
        ("glossary-check", "report glossary terms the translation missed"),
    ):
        p = sub.add_parser(name, help=text)
        p.add_argument(
            "book",
            nargs="?",
            type=Path,
            help="the book, or its .skill-translate folder (default: find it here)",
        )
        if name == "merge":
            p.add_argument(
                "--bilingual", action="store_true", help="also write a side-by-side HTML file"
            )
            p.add_argument(
                "--allow-partial",
                action="store_true",
                help="keep source text for blocks not translated yet",
            )
        if name == "glossary-check":
            p.add_argument(
                "--glossary",
                type=Path,
                help="TSV of source<TAB>target (default: glossary.tsv in the work folder)",
            )
    return parser


def find_workdir(book: Path | None) -> Path:
    if book is None:
        found = sorted(Path.cwd().glob("*.skill-translate"))
        if len(found) != 1:
            where = (
                f"found {len(found)} work folders here" if found else "found no work folder here"
            )
            raise ValueError(f"name the book ({where})")
        return found[0]
    if book.is_dir() and book.name.endswith(".skill-translate"):
        return book
    return mf.workdir_for(book)


def load_state(workdir: Path) -> tuple[mf.Manifest, Document, dict[str, Block]]:
    manifest = mf.load(workdir)
    source = workdir.parent / manifest.source
    document = read_document(source)
    if mf.sha256_file(source) != manifest.source_sha256:
        raise ValueError(
            "the source book changed since split; run split again (finished chunks that are still valid are kept)"
        )
    return manifest, document, {b.id: b for b in document.blocks}


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return _dispatch(args)
    except (ReadError, FileNotFoundError, KeyError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


def _dispatch(args: argparse.Namespace) -> int:
    if args.command == "split":
        return _split(args)
    workdir = find_workdir(args.book)
    if args.command == "status":
        return _status(workdir)
    if args.command == "validate":
        return _validate(workdir)
    if args.command == "merge":
        return _merge(workdir, args.bilingual, args.allow_partial)
    return _glossary(workdir, args.glossary)


def _split(args: argparse.Namespace) -> int:
    import re

    if not re.match(LANG, args.to):
        raise ValueError(f"'{args.to}' is not a language code such as ja, fr or pt-BR")
    book: Path = args.book
    document = read_document(book)
    if not document.blocks:
        raise ValueError(f"{book.name} has no translatable text")
    workdir = mf.workdir_for(book)
    workdir.mkdir(exist_ok=True)
    previous = None
    if (workdir / "manifest.json").is_file():
        previous = mf.load(workdir)
        if previous.to != args.to:
            raise ValueError(
                f"{workdir.name} was split for '{previous.to}'; delete it to start over for '{args.to}'"
            )
    manifest = mf.Manifest(
        book.name,
        mf.sha256_file(book),
        document.format,
        args.to,
        args.source_language,
        args.chunk_size,
    )
    groups = make_chunks(document.blocks, args.chunk_size)
    kept, reset = mf.write_chunks(workdir, groups, manifest, previous)
    mf.save(workdir, manifest)
    print(f"{len(document.blocks)} blocks in {len(groups)} chunks -> {workdir}")
    if kept or reset:
        print(f"kept {kept} finished chunk(s); {reset} changed and must be translated again")
    if document.skipped:
        print(f"note: {document.skipped} block(s) were skipped because their tags are never closed")
    return 0


def _status(workdir: Path) -> int:
    manifest = mf.load(workdir)
    done = sum(c.done for c in manifest.chunks)
    for chunk in manifest.chunks:
        out = workdir / "out" / chunk.name
        state = (
            "done" if chunk.done else ("translated, not validated" if out.is_file() else "pending")
        )
        print(f"{chunk.name}  {state}")
    print(f"{done} of {len(manifest.chunks)} chunks done")
    return 0


def _check_all(workdir: Path) -> tuple[mf.Manifest, Document, list[Problem]]:
    manifest, document, by_id = load_state(workdir)
    problems: list[Problem] = []
    for chunk in manifest.chunks:
        out = workdir / "out" / chunk.name
        chunk.done = False
        if not out.is_file():
            continue
        found = validate_chunk(
            chunk.n, [by_id[i] for i in chunk.blocks], out.read_text(encoding="utf-8")
        )
        problems += found
        chunk.done = not found
    mf.save(workdir, manifest)
    return manifest, document, problems


def _validate(workdir: Path) -> int:
    manifest, _, problems = _check_all(workdir)
    for problem in problems:
        print(problem)
    pending = [c.name for c in manifest.chunks if not (workdir / "out" / c.name).is_file()]
    print(
        f"{sum(c.done for c in manifest.chunks)} of {len(manifest.chunks)} chunks valid"
        + (
            f"; not translated yet: {', '.join(pending[:5])}{' ...' if len(pending) > 5 else ''}"
            if pending
            else ""
        )
    )
    return 1 if problems or pending else 0


def _translations(workdir: Path, manifest: mf.Manifest) -> dict[str, str]:
    result: dict[str, str] = {}
    for chunk in manifest.chunks:
        out = workdir / "out" / chunk.name
        if out.is_file():
            result.update(parse_output(out.read_text(encoding="utf-8"))[0])
    return result


def _merge(workdir: Path, bilingual: bool, allow_partial: bool) -> int:
    manifest, document, problems = _check_all(workdir)
    if problems:
        for problem in problems:
            print(problem, file=sys.stderr)
        print(
            "error: fix the chunks above first (they are listed by chunk and block)",
            file=sys.stderr,
        )
        return 1
    translations = _translations(workdir, manifest)
    if not allow_partial and len(translations) < len(document.blocks):
        pending = [c.name for c in manifest.chunks if not c.done]
        print(
            f"error: not every chunk is translated yet: {', '.join(pending[:8])}", file=sys.stderr
        )
        return 1
    new_texts = render_texts(document, translations, allow_partial)
    out = output_path(document.path, manifest.to)
    write_book(document, new_texts, out)
    print(f"wrote {out}")
    if bilingual:
        side = output_path(document.path, manifest.to, ".bilingual.html")
        write_bilingual(document, translations, side, manifest.to)
        print(f"wrote {side}")
    return 0


def _glossary(workdir: Path, glossary: Path | None) -> int:
    path = glossary or workdir / "glossary.tsv"
    if not path.is_file():
        raise FileNotFoundError(f"{path} was not found; make a TSV with source<TAB>target per line")
    terms = []
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        if len(parts) >= 2 and parts[0].strip() and parts[1].strip():
            terms.append((parts[0].strip(), parts[1].strip()))
    manifest, document, by_id = load_state(workdir)
    translations = _translations(workdir, manifest)
    misses = 0
    for identifier, translated in translations.items():
        block = by_id.get(identifier)
        if block is None:
            continue
        for source_term, target_term in terms:
            if (
                source_term.lower() in block.text.lower()
                and target_term.lower() not in translated.lower()
            ):
                misses += 1
                print(
                    f"{identifier}: '{source_term}' is in the source but '{target_term}' is not in the translation"
                )
    print(f"{misses} glossary miss(es) in {len(translations)} translated block(s)")
    return 1 if misses else 0
