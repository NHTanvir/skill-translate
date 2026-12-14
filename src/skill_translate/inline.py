"""Turn inline markup into numbered tokens a translator can keep, and back.

HTML: `The <em>bright</em> day` becomes `The {1}bright{/1} day`. A tag with no content, such as
`<br/>` or `<img/>`, becomes `{2/}`. Markdown: inline code and link targets become `{n/}`.
"""

from __future__ import annotations

import html
import re
from collections import Counter
from dataclasses import dataclass

TOKEN = re.compile(r"\{(/?)(\d+)(/?)\}")
VOID = {"br", "img", "hr", "wbr", "input", "meta", "link", "col", "area", "base", "source", "embed"}
TAG = re.compile(
    r"<!--.*?-->|<\?.*?\?>|<![^>]*>|</?[A-Za-z][^>\"']*(?:(?:\"[^\"]*\"|'[^']*')[^>\"']*)*>",
    re.DOTALL,
)
NAME = re.compile(r"</?([A-Za-z][A-Za-z0-9:_.-]*)")


@dataclass
class Token:
    open: str
    close: str | None = None


class TokenError(ValueError):
    """The text refers to a token that does not exist."""


def _norm(text: str) -> str:
    return re.sub(r"[ \t\r\n\f\v]+", " ", text)


def tokenize_html(inner: str) -> tuple[str, dict[int, Token]]:
    """Return (text with tokens, token table) for the inside of a block element."""
    tokens: dict[int, Token] = {}
    stack: list[tuple[int, str]] = []
    parts: list[str] = []
    position = 0
    for match in TAG.finditer(inner):
        if match.start() > position:
            parts.append(_norm(html.unescape(inner[position : match.start()])))
        raw = match.group(0)
        position = match.end()
        name_match = NAME.match(raw)
        name = name_match.group(1).lower() if name_match else ""
        number = len(tokens) + 1
        if raw.startswith(("<!", "<?")) or not name_match:
            tokens[number] = Token(raw)
            parts.append(f"{{{number}/}}")
        elif raw.startswith("</"):
            index = next((i for i in range(len(stack) - 1, -1, -1) if stack[i][1] == name), None)
            if index is None:
                tokens[number] = Token(raw)
                parts.append(f"{{{number}/}}")
            else:
                opened, _ = stack[index]
                del stack[index:]
                tokens[opened].close = raw
                parts.append(f"{{/{opened}}}")
        elif raw.endswith("/>") or name in VOID:
            tokens[number] = Token(raw)
            parts.append(f"{{{number}/}}")
        else:
            tokens[number] = Token(raw)
            stack.append((number, name))
            parts.append(f"{{{number}}}")
    if position < len(inner):
        parts.append(_norm(html.unescape(inner[position:])))
    return "".join(parts).strip(" \t\r\n"), tokens


def escape_text(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def detokenize_html(text: str, tokens: dict[int, Token]) -> str:
    """Put the original tags back and escape the text between them."""
    out: list[str] = []
    position = 0
    for match in TOKEN.finditer(text):
        out.append(escape_text(text[position : match.start()]))
        position = match.end()
        closing, number = match.group(1) == "/", int(match.group(2))
        token = tokens.get(number)
        if token is None:
            raise TokenError(f"{{{match.group(0)[1:-1]}}} is not a token of this block")
        if closing:
            out.append(token.close or "")
        else:
            out.append(token.open)
    out.append(escape_text(text[position:]))
    return "".join(out)


CODE = re.compile(r"(`+)(?:(?!\1).)+?\1")
LINK_TARGET = re.compile(r"\]\([^)\s]*(?:\s+\"[^\"]*\")?\)")
AUTOLINK = re.compile(r"<https?://[^>\s]+>")


def tokenize_markdown(text: str) -> tuple[str, dict[int, Token]]:
    """Protect inline code, link targets and autolinks; the rest stays as written."""
    tokens: dict[int, Token] = {}
    matches: list[tuple[int, int]] = []
    for pattern in (CODE, LINK_TARGET, AUTOLINK):
        matches += [m.span() for m in pattern.finditer(text)]
    matches.sort()
    parts: list[str] = []
    position = 0
    for start, end in matches:
        if start < position:
            continue
        parts.append(text[position:start])
        number = len(tokens) + 1
        tokens[number] = Token(text[start:end])
        parts.append(f"{{{number}/}}")
        position = end
    parts.append(text[position:])
    return "".join(parts), tokens


def detokenize_markdown(text: str, tokens: dict[int, Token]) -> str:
    out: list[str] = []
    position = 0
    for match in TOKEN.finditer(text):
        out.append(text[position : match.start()])
        position = match.end()
        token = tokens.get(int(match.group(2)))
        if token is None:
            raise TokenError(f"{match.group(0)} is not a token of this block")
        out.append(token.open)
    out.append(text[position:])
    return "".join(out)


def signature(text: str) -> Counter[str]:
    """Which tokens a text holds. A faithful translation has the same signature as its source."""
    return Counter(match.group(0) for match in TOKEN.finditer(text))
