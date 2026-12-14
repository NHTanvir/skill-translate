"""Find translatable blocks in HTML, WordprocessingML and Markdown without rewriting the rest.

Each scanner returns offsets into the original text, so everything outside a block stays as it was.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

BLOCK_TAGS = {
    "p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "td", "th", "figcaption", "dt", "dd", "caption",
}  # fmt: skip
SKIP_TAGS = {"script", "style", "pre", "svg", "math"}


@dataclass
class Span:
    start: int
    end: int
    tag: str


@dataclass
class _Frame:
    tag: str
    content: int
    child: bool = False


class _HtmlScanner(HTMLParser):
    def __init__(self, text: str) -> None:
        super().__init__(convert_charrefs=False)
        self.text = text
        self.line_starts = [0]
        for match in re.finditer("\n", text):
            self.line_starts.append(match.end())
        self.stack: list[_Frame] = []
        self.skip = 0
        self.spans: list[Span] = []
        self.skipped = 0

    def _offset(self) -> int:
        line, column = self.getpos()
        return self.line_starts[line - 1] + column

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in SKIP_TAGS:
            self.skip += 1
            return
        if tag in BLOCK_TAGS and not self.skip:
            if self.stack:
                self.stack[-1].child = True
            raw = self.get_starttag_text() or ""
            self.stack.append(_Frame(tag, self._offset() + len(raw)))

    def handle_endtag(self, tag: str) -> None:
        if tag in SKIP_TAGS:
            self.skip = max(0, self.skip - 1)
            return
        if tag not in BLOCK_TAGS or self.skip:
            return
        index = next(
            (i for i in range(len(self.stack) - 1, -1, -1) if self.stack[i].tag == tag), None
        )
        if index is None:
            return
        frame = self.stack[index]
        del self.stack[index:]
        if not frame.child:
            self.spans.append(Span(frame.content, self._offset(), tag))

    def close(self) -> None:
        super().close()
        self.skipped = len(self.stack)


def find_html_blocks(text: str) -> tuple[list[Span], int]:
    """Leaf block elements (those holding no other block). Returns (spans, unclosed blocks skipped)."""
    scanner = _HtmlScanner(text)
    scanner.feed(text)
    scanner.close()
    return sorted(scanner.spans, key=lambda s: s.start), scanner.skipped


W_TAG = re.compile(r"<(/?)w:(p|t)(?=[\s/>])([^>]*?)(/?)>")


@dataclass
class _PFrame:
    start: int
    child: bool = False
    runs: list[tuple[int, int, int, int]] = field(default_factory=list)


@dataclass
class DocxParagraph:
    start: int
    end: int
    runs: list[
        tuple[int, int, int, int]
    ]  # (open tag start, open tag end, content start, content end)


def find_docx_paragraphs(xml: str) -> list[DocxParagraph]:
    """Leaf `w:p` elements and the `w:t` text elements inside them."""
    result: list[DocxParagraph] = []
    stack: list[_PFrame] = []
    open_t: tuple[int, int] | None = None
    for match in W_TAG.finditer(xml):
        closing, name, self_closing = match.group(1) == "/", match.group(2), match.group(4) == "/"
        if name == "p":
            if not closing and not self_closing:
                if stack:
                    stack[-1].child = True
                stack.append(_PFrame(match.start()))
            elif closing and stack:
                frame = stack.pop()
                if not frame.child:
                    result.append(DocxParagraph(frame.start, match.end(), frame.runs))
        elif stack:
            if not closing and not self_closing:
                open_t = (match.start(), match.end())
            elif closing and open_t is not None:
                stack[-1].runs.append((open_t[0], open_t[1], open_t[1], match.start()))
                open_t = None
    return sorted(result, key=lambda p: p.start)


FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
NEW_BLOCK = re.compile(r"^\s*(?:#{1,6}\s|[-*+]\s|\d+[.)]\s|>)")
HEADING = re.compile(r"^\s{0,3}#{1,6}(?:\s|$)")


@dataclass
class TextSpan:
    start: int
    end: int


def find_markdown_blocks(text: str, plain: bool = False) -> tuple[list[TextSpan], int]:
    """Paragraphs, headings and list items. Front matter, fenced code and HTML blocks are skipped."""
    lines = text.splitlines(keepends=True)
    offsets, position = [], 0
    for line in lines:
        offsets.append(position)
        position += len(line)
    spans: list[TextSpan] = []
    skipped = 0
    index = 0
    if not plain and lines and lines[0].strip() == "---":
        for j in range(1, len(lines)):
            if lines[j].strip() in ("---", "..."):
                index = j + 1
                break
    current: tuple[int, int] | None = None
    in_html = False

    def flush() -> None:
        nonlocal current, skipped
        if current is not None:
            first, last = current
            spans.append(TextSpan(offsets[first], offsets[last] + len(lines[last].rstrip("\r\n"))))
        current = None

    fence: str | None = None
    previous_heading = False
    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        if not plain:
            if fence is not None:
                if stripped.startswith(fence[0] * len(fence)) and not stripped.strip(fence[0]):
                    fence = None
                index += 1
                continue
            opener = FENCE.match(line)
            if opener:
                flush()
                fence = opener.group(1)
                skipped += 1
                index += 1
                continue
        if not stripped:
            flush()
            in_html = False
            previous_heading = False
            index += 1
            continue
        if not plain and (in_html or (current is None and stripped.startswith("<"))):
            in_html = True
            index += 1
            continue
        starts_new = plain is False and (NEW_BLOCK.match(line) is not None or previous_heading)
        if current is None or starts_new:
            flush()
            current = (index, index)
        else:
            current = (current[0], index)
        previous_heading = (not plain) and HEADING.match(line) is not None
        index += 1
    flush()
    return spans, skipped
