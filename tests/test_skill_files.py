from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_skill_md_is_small_and_valid() -> None:
    text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert len(text.encode()) < 5 * 1024
    match = re.match(r"^---\n(.*?)\n---", text, re.S)
    assert match is not None
    meta = dict(re.findall(r"^(name|description): (.*)$", match.group(1), re.M))
    assert meta["name"] == ROOT.name == "skill-translate"
    assert 0 < len(meta["description"]) <= 1024


def test_skill_md_links_only_to_files_that_exist() -> None:
    text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    for path in set(re.findall(r"`((?:references|scripts)/[\w./-]+)`", text)):
        assert (ROOT / path).is_file(), path


def test_the_commands_in_skill_md_exist_in_the_cli() -> None:
    from skill_translate.cli import build_parser

    text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    commands = set(re.findall(r"scripts/st\.py (\w[\w-]*)", text))
    parser = build_parser()
    choosers = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)]
    known = set(choosers[0].choices)
    assert commands and commands <= known


def test_reference_prompt_shows_the_real_marker_format() -> None:
    prompt = (ROOT / "references" / "subagent-prompt.md").read_text(encoding="utf-8")
    assert "⟦b0001⟧" in prompt and "{1}" in prompt and "{2/}" in prompt


def test_plugin_manifest_is_valid_json() -> None:
    manifest = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())
    assert manifest["plugins"][0]["name"] == "skill-translate"
