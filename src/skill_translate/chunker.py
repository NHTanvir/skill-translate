"""Group blocks into chunk files. A block is never split."""

from __future__ import annotations

from .model import Block, marker

DEFAULT_CHUNK_CHARS = 6000


def render_line(block: Block) -> str:
    return f"{marker(block.id)} {block.text}"


def render_chunk(blocks: list[Block]) -> str:
    return "".join(f"{render_line(b)}\n" for b in blocks)


def make_chunks(blocks: list[Block], target: int = DEFAULT_CHUNK_CHARS) -> list[list[Block]]:
    chunks: list[list[Block]] = []
    current: list[Block] = []
    size = 0
    for block in blocks:
        length = len(render_line(block)) + 1
        if current and size + length > target:
            chunks.append(current)
            current, size = [], 0
        current.append(block)
        size += length
        if size >= target:
            chunks.append(current)
            current, size = [], 0
    if current:
        chunks.append(current)
    return chunks
