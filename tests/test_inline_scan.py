from __future__ import annotations

import pytest

from skill_translate.inline import (
    TokenError,
    detokenize_html,
    detokenize_markdown,
    signature,
    tokenize_html,
    tokenize_markdown,
)
from skill_translate.scan import find_docx_paragraphs, find_html_blocks, find_markdown_blocks


def test_inline_tokens_roundtrip() -> None:
    inner = 'The <em>bright</em> day, see <a href="x.html#a" class="r">the <b>appendix</b></a>.<br/>New &amp; old&#160;line.'
    text, tokens = tokenize_html(inner)
    assert text == "The {1}bright{/1} day, see {2}the {3}appendix{/3}{/2}.{4/}New & old\xa0line."
    assert detokenize_html(text, tokens) == (
        'The <em>bright</em> day, see <a href="x.html#a" class="r">the <b>appendix</b></a>.<br/>New &amp; old\xa0line.'
    )


def test_translation_may_reorder_tokens_and_text() -> None:
    text, tokens = tokenize_html("Read <b>this</b> and <i>that</i>")
    assert detokenize_html("{2}それ{/2} と {1}これ{/1}", tokens) == "<i>それ</i> と <b>これ</b>"


def test_unmatched_and_special_tags_become_void_tokens() -> None:
    text, tokens = tokenize_html("a</b> b<!-- note --> c<?pi x?>")
    assert text == "a{1/} b{2/} c{3/}"
    assert detokenize_html(text, tokens) == "a</b> b<!-- note --> c<?pi x?>"


def test_unclosed_open_tag_keeps_its_open_token() -> None:
    text, tokens = tokenize_html("a <b>bold never closed")
    assert text == "a {1}bold never closed"
    assert detokenize_html(text, tokens) == "a <b>bold never closed"


def test_markup_characters_in_translations_are_escaped() -> None:
    _, tokens = tokenize_html("x")
    assert detokenize_html("1 < 2 & 3 > 2", tokens) == "1 &lt; 2 &amp; 3 &gt; 2"


def test_an_unknown_token_is_an_error() -> None:
    _, tokens = tokenize_html("<b>x</b>")
    with pytest.raises(TokenError):
        detokenize_html("{9}x{/9}", tokens)
    with pytest.raises(TokenError):
        detokenize_markdown("{4/}", {})


def test_token_signature_counts_each_token() -> None:
    assert signature("a {1}b{/1} {2/}") == signature("{2/} x {/1} y {1}")
    assert signature("{1}a") != signature("{1}a{/1}")


def test_markdown_protects_code_links_and_autolinks() -> None:
    text, tokens = tokenize_markdown(
        'Use `pip install x` and [the docs](https://x.test/a_b?c=1 "t") or <https://y.test>.'
    )
    assert text == "Use {1/} and [the docs{2/} or {3/}."
    assert (
        detokenize_markdown(text, tokens)
        == 'Use `pip install x` and [the docs](https://x.test/a_b?c=1 "t") or <https://y.test>.'
    )


def test_html_blocks_are_leaf_blocks_with_exact_offsets() -> None:
    html = "<body><blockquote><p>Inner <em>q</em></p></blockquote><ul><li>One</li><li>Two<ul><li>Nested</li></ul></li></ul><pre><p>no</p></pre><script>var p='<p>x</p>';</script></body>"
    spans, skipped = find_html_blocks(html)
    assert [html[s.start : s.end] for s in spans] == ["Inner <em>q</em>", "One", "Nested"]
    assert skipped == 0


def test_unclosed_blocks_are_counted_not_translated() -> None:
    spans, skipped = find_html_blocks("<p>closed</p><p>never closed")
    assert len(spans) == 1 and skipped == 1


def test_docx_paragraphs_and_runs() -> None:
    xml = '<w:body><w:p><w:pPr/><w:r><w:t>A</w:t></w:r><w:r><w:t xml:space="preserve"> B</w:t></w:r></w:p><w:p/><w:p><w:r><w:t/></w:r></w:p></w:body>'
    paragraphs = find_docx_paragraphs(xml)
    assert len(paragraphs) == 2
    first = paragraphs[0]
    assert [xml[c0:c1] for (_, _, c0, c1) in first.runs] == ["A", " B"]
    assert paragraphs[1].runs == []
    assert (
        find_docx_paragraphs(
            "<w:p><w:pPr><w:pStyle/></w:pPr><w:p><w:r><w:t>in</w:t></w:r></w:p></w:p>"
        )[0].runs[0][2]
        > 0
    )


def test_markdown_blocks_skip_front_matter_code_and_html() -> None:
    text = (
        "---\ntitle: T\n---\n# Heading\nIntro line one\ncontinues here.\n\n```py\ncode here\n```\n\n"
        "- item a\n- item b\n  more b\n\n<div>\nhtml\n</div>\n\n> quote\n\nLast paragraph.\n"
    )
    spans, skipped = find_markdown_blocks(text)
    found = [text[s.start : s.end] for s in spans]
    assert found == [
        "# Heading",
        "Intro line one\ncontinues here.",
        "- item a",
        "- item b\n  more b",
        "> quote",
        "Last paragraph.",
    ]
    assert skipped == 1


def test_plain_text_blocks_are_paragraphs() -> None:
    spans, _ = find_markdown_blocks("# not a heading\nstill the same\n\nsecond\n", plain=True)
    assert len(spans) == 2
