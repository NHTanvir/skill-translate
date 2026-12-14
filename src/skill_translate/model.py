"""The shared shape of a book: blocks of translatable text, found at known places in the source."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .inline import Token

MARK_OPEN = "⟦"
MARK_CLOSE = "⟧"


def block_id(number: int) -> str:
    return f"b{number:04d}"


def marker(identifier: str) -> str:
    return f"{MARK_OPEN}{identifier}{MARK_CLOSE}"


@dataclass
class Block:
    id: str
    text: str
    tokens: dict[int, Token]
    file: str
    start: int
    end: int
    mode: str
    lead: str = ""
    trail: str = ""
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class Document:
    format: str
    path: Path
    blocks: list[Block]
    texts: dict[str, str]
    skipped: int = 0
    boms: set[str] = field(default_factory=set)
