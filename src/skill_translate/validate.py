"""Check a translated chunk against its source: ids, length, tokens and markdown markers."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .inline import signature
from .model import MARK_CLOSE, MARK_OPEN, Block

LINE = re.compile(rf"^{MARK_OPEN}(b\d+){MARK_CLOSE}[ \t]?(.*)$")
PREFIX = re.compile(r"^\s*(?:#{1,6}\s|[-*+]\s|\d+[.)]\s|>+\s?)")
MIN_RATIO = 0.3
MIN_SOURCE_CHARS = 120


@dataclass
class Problem:
    chunk: int
    block: str | None
    message: str

    def __str__(self) -> str:
        where = f"chunk {self.chunk:04d}" + (f", {self.block}" if self.block else "")
        return f"{where}: {self.message}"


def parse_output(text: str) -> tuple[dict[str, str], list[str]]:
    """Read `⟦id⟧ text` lines; a line with no marker continues the previous block. Returns (blocks, ids in order)."""
    result: dict[str, list[str]] = {}
    order: list[str] = []
    current: str | None = None
    for line in text.splitlines():
        match = LINE.match(line)
        if match:
            current = match.group(1)
            order.append(current)
            result.setdefault(current, []).append(match.group(2))
        elif current is not None and line.strip():
            result[current].append(line.strip())
    return {k: " ".join(p.strip() for p in v if p.strip()) for k, v in result.items()}, order


def validate_chunk(
    number: int, blocks: list[Block], output: str, min_ratio: float = MIN_RATIO
) -> list[Problem]:
    translated, order = parse_output(output)
    problems: list[Problem] = []
    wanted = {b.id for b in blocks}
    for block in blocks:
        count = order.count(block.id)
        if count == 0:
            problems.append(Problem(number, block.id, "missing from the output"))
        elif count > 1:
            problems.append(Problem(number, block.id, f"appears {count} times in the output"))
    for identifier in dict.fromkeys(order):
        if identifier not in wanted:
            problems.append(Problem(number, identifier, "is not a block of this chunk"))
    source_chars = out_chars = 0
    for block in blocks:
        if block.id not in translated:
            continue
        text = translated[block.id]
        source_chars += len(block.text)
        out_chars += len(text)
        if not text.strip():
            problems.append(Problem(number, block.id, "is empty"))
            continue
        if signature(block.text) != signature(text):
            missing = signature(block.text) - signature(text)
            extra = signature(text) - signature(block.text)
            detail = ", ".join(
                [*(f"missing {t}" for t in missing), *(f"unexpected {t}" for t in extra)]
            )
            problems.append(Problem(number, block.id, f"inline tokens differ ({detail})"))
        if block.mode == "md":
            a, b = PREFIX.match(block.text), PREFIX.match(text)
            if (a.group(0).strip() if a else "") != (b.group(0).strip() if b else ""):
                problems.append(
                    Problem(number, block.id, "the Markdown marker at the start changed")
                )
    if source_chars >= MIN_SOURCE_CHARS and out_chars < source_chars * min_ratio:
        problems.append(
            Problem(
                number,
                None,
                f"the output is {out_chars} characters for {source_chars} in the source; it looks truncated",
            )
        )
    return problems
