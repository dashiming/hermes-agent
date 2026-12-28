"""Structural tests for optional-skills/creative/interactive-deck.

Static checks only: no network, no browser, no playwright import.
"""
from __future__ import annotations

import py_compile
import re
from pathlib import Path

import pytest

import hermes_yaml as yaml

REPO = Path(__file__).resolve().parents[2]
SKILL_DIR = REPO / "optional-skills" / "creative" / "interactive-deck"
SKILL_MD = SKILL_DIR / "SKILL.md"
MARKETING = re.compile(
    r"\b(powerful|comprehensive|seamless|revolutionary|cutting-edge|state-of-the-art)\b",
    re.IGNORECASE,
)
MACHINE_LOCAL = re.compile(r"/home/(?!runner\b)[a-z0-9_-]+/|[A-Z]:\\\\+Users\\\\+(?!<)|/Users/[a-z0-9_.-]+/")


def _frontmatter() -> tuple[dict, str]:
    content = SKILL_MD.read_text(encoding="utf-8")
    assert content.startswith("---")
    match = re.search(r"\n---\s*\n", content[3:])
    assert match, "unclosed frontmatter"
    return yaml.safe_load(content[3 : match.start() + 3]), content


def test_skill_dir_exists():
    assert SKILL_MD.is_file()


def test_required_frontmatter_fields():
    fm, _ = _frontmatter()
    for field in ("name", "description", "version", "author", "license", "platforms"):
        assert field in fm, f"missing {field}"
    assert fm["name"] == SKILL_DIR.name
    assert fm["license"] == "MIT"
    assert set(fm["platforms"]) == {"linux", "macos", "windows"}
    assert (fm.get("metadata") or {}).get("hermes", {}).get("tags")


def test_description_hardline():
    fm, _ = _frontmatter()
    desc = str(fm["description"])
    assert len(desc) <= 60, f"description {len(desc)} chars"
    assert desc.rstrip().endswith(".")
    assert not MARKETING.search(desc)


def test_author_credits_human_first():
    fm, _ = _frontmatter()
    author = str(fm["author"])
    assert "Hermes Agent" in author
    assert author.index("Hermes Agent") > 0, "human contributor must come first"


def test_related_skills_resolve_in_repo():
    fm, _ = _frontmatter()
    names = {p.parent.name for p in REPO.glob("skills/**/SKILL.md")} | {
        p.parent.name for p in REPO.glob("optional-skills/**/SKILL.md")
    }
    for rel in (fm.get("metadata") or {}).get("hermes", {}).get("related_skills", []):
        assert rel in names, f"dangling related skill: {rel}"


def test_required_sections_in_order():
    _, content = _frontmatter()
    headings = [
        "## When to Use",
        "## Prerequisites",
        "## How to Run",
        "## Quick Reference",
        "## Procedure",
        "## Pitfalls",
        "## Verification",
    ]
    positions = [content.find(h) for h in headings]
    assert all(p >= 0 for p in positions), f"missing sections: {[h for h, p in zip(headings, positions) if p < 0]}"
    assert positions == sorted(positions), "sections out of order"


def test_referenced_files_exist_and_are_all_linked():
    _, content = _frontmatter()
    refs = sorted((SKILL_DIR / "references").glob("*.md"))
    scripts = sorted((SKILL_DIR / "scripts").glob("*.py"))
    assert refs and scripts
    for path in refs + scripts:
        rel = path.relative_to(SKILL_DIR).as_posix()
        assert rel in content, f"{rel} is not referenced from SKILL.md"
    for target in re.findall(r"`((?:references|scripts)/[A-Za-z0-9_.-]+)`", content):
        assert (SKILL_DIR / target).exists(), f"SKILL.md links missing file: {target}"


def test_no_machine_local_paths():
    for path in SKILL_DIR.rglob("*"):
        if path.is_file():
            text = path.read_text(encoding="utf-8", errors="replace")
            match = MACHINE_LOCAL.search(text)
            assert not match, f"{path.name}: machine-local path {match.group(0)!r}"


def test_scripts_compile_without_browser_deps(tmp_path):
    for path in sorted((SKILL_DIR / "scripts").glob("*.py")):
        py_compile.compile(str(path), doraise=True, cfile=str(tmp_path / (path.stem + ".pyc")))


def test_scripts_are_cross_platform():
    shoot = (SKILL_DIR / "scripts" / "shoot_deck.py").read_text(encoding="utf-8")
    sheet = (SKILL_DIR / "scripts" / "contact_sheet.py").read_text(encoding="utf-8")
    for text in (shoot, sheet):
        assert "tempfile" in text
        assert '"/tmp' not in text and "'/tmp" not in text
    assert "--chromium" in shoot
    assert "PLAYWRIGHT_CHROMIUM" in shoot
    assert "argparse" in sheet


def test_procedure_steps_have_completion_criteria():
    fm, content = _frontmatter()
    body = content.split("## Procedure", 1)[1].split("## Pitfalls", 1)[0]
    steps = re.findall(r"^\d+\.\s+\*\*(.+?)\.\*\*", body, re.MULTILINE)
    assert len(steps) >= 6
    assert body.count("Completion:") >= len(steps) - 1


def test_skill_size_under_limit():
    assert SKILL_MD.stat().st_size <= 100_000


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
