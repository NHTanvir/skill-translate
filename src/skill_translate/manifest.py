"""The work folder next to the book: chunks to translate, translated output, and a manifest."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .chunker import render_chunk
from .model import Block

VERSION = 1


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@dataclass
class ChunkEntry:
    n: int
    sha256: str
    blocks: list[str]
    chars: int
    done: bool = False

    @property
    def name(self) -> str:
        return f"{self.n:04d}.md"


@dataclass
class Manifest:
    source: str
    source_sha256: str
    format: str
    to: str
    from_: str | None
    chunk_size: int
    chunks: list[ChunkEntry] = field(default_factory=list)
    version: int = VERSION


def workdir_for(book: Path) -> Path:
    return book.parent / f"{book.stem}.skill-translate"


def save(workdir: Path, manifest: Manifest) -> None:
    data = asdict(manifest)
    data["from"] = data.pop("from_")
    (workdir / "manifest.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def load(workdir: Path) -> Manifest:
    path = workdir / "manifest.json"
    if not path.is_file():
        raise FileNotFoundError(f"{path} was not found; run split first")
    data = json.loads(path.read_text(encoding="utf-8"))
    chunks = [ChunkEntry(**c) for c in data["chunks"]]
    return Manifest(
        source=data["source"],
        source_sha256=data["source_sha256"],
        format=data["format"],
        to=data["to"],
        from_=data.get("from"),
        chunk_size=data["chunk_size"],
        chunks=chunks,
        version=data.get("version", VERSION),
    )


def write_chunks(
    workdir: Path,
    groups: list[list[Block]],
    manifest: Manifest,
    previous: Manifest | None,
) -> tuple[int, int]:
    """Write chunks/NNNN.md. A chunk whose text is unchanged and already done stays done.

    Returns (kept, reset): finished chunks kept, and finished chunks that went stale.
    """
    (workdir / "chunks").mkdir(parents=True, exist_ok=True)
    (workdir / "out").mkdir(exist_ok=True)
    old = {c.n: c for c in previous.chunks} if previous else {}
    kept = reset = 0
    manifest.chunks = []
    for number, blocks in enumerate(groups, start=1):
        text = render_chunk(blocks)
        entry = ChunkEntry(number, sha256_text(text), [b.id for b in blocks], len(text))
        before = old.get(number)
        if before and before.done:
            if before.sha256 == entry.sha256 and (workdir / "out" / entry.name).is_file():
                entry.done = True
                kept += 1
            else:
                reset += 1
        (workdir / "chunks" / entry.name).write_text(text, encoding="utf-8")
        manifest.chunks.append(entry)
    for stale in (workdir / "chunks").glob("*.md"):
        if int(stale.stem) > len(groups):
            stale.unlink()
    return kept, reset
