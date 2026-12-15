"""Inspect Google Skills wrapper HTMLs for folder naming/iframe URLs and extract clean lesson text."""

from __future__ import annotations

import glob
import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path


class _TextExtractor(HTMLParser):
    """Lightweight HTML-to-text converter preserving headings, lists, tables, and code."""

    def __init__(self) -> None:
        super().__init__()
        self.out: list[str] = []
        self.in_pre = False
        self.in_code = False

    def handle_starttag(self, tag: str, _attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.out.append(f"\n\n## [{tag.upper()}] ")
        elif tag == "li":
            self.out.append("\n- ")
        elif tag == "p":
            self.out.append("\n\n")
        elif tag == "pre":
            self.in_pre = True
            self.out.append("\n```\n")
        elif tag == "code" and not self.in_pre:
            self.in_code = True
            self.out.append("`")
        elif tag == "br":
            self.out.append("\n")
        elif tag in ("td", "th"):
            self.out.append(" | ")
        elif tag == "tr":
            self.out.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag == "pre":
            self.in_pre = False
            self.out.append("\n```\n")
        elif tag == "code" and self.in_code:
            self.in_code = False
            self.out.append("`")

    def handle_data(self, data: str) -> None:
        if self.in_pre:
            self.out.append(data)
            return
        cleaned = re.sub(r"[ \t\r\n]+", " ", data)
        if cleaned.strip():
            self.out.append(cleaned)


def inspect_wrapper(wrapper_path: Path) -> dict[str, object]:
    """Extract breadcrumbs, numbered outline position, and embedded iframe src from wrapper HTML."""
    raw = wrapper_path.read_text(encoding="utf-8", errors="replace")
    breadcrumbs = [
        re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", b)).strip()
        for b in re.findall(r'<li class="breadcrumb-item[^"]*"[^>]*>(.*?)</li>', raw, re.S)
    ]
    breadcrumbs = [b.replace("navigate_next", "").strip() for b in breadcrumbs if "home_filled" not in b]

    iframes = re.findall(r'<iframe[^>]+src="([^"]+)"', raw)
    lesson_title = breadcrumbs[-1] if breadcrumbs else wrapper_path.stem
    lesson_number = None
    module_title = None

    selected_id_match = re.search(r'selectedactivityid="(\d+)"', raw)
    selected_id = selected_id_match.group(1) if selected_id_match else None

    match = re.search(r'modules="([^"]+)"', raw)
    if match:
        modules = json.loads(html.unescape(match.group(1)))
        idx = 0
        for mod in modules:
            for step in mod.get("steps", []):
                for act in step.get("activities", []):
                    title = act.get("title", "")
                    is_numbered = title not in ("Module overview", "Course introduction", "Course summary")
                    if is_numbered:
                        idx += 1
                    matched = (
                        act.get("id") == selected_id
                        if selected_id
                        else (title == lesson_title and is_numbered)
                    )
                    if matched:
                        module_title = mod.get("title")
                        lesson_number = idx if is_numbered else None

    return {
        "wrapper": str(wrapper_path),
        "breadcrumbs": breadcrumbs,
        "module_title": module_title,
        "lesson_number": lesson_number,
        "lesson_title": lesson_title,
        "iframe_src": iframes[0] if iframes else None,
    }


def extract_lesson_text(html_path: Path) -> str:
    """Convert a lesson HTML file into compact plain text with structural markers."""
    raw = html_path.read_text(encoding="utf-8", errors="replace")
    stripped = re.sub(r"<(script|style|svg)[^>]*>.*?</\1>", "", raw, flags=re.S | re.I)
    parser = _TextExtractor()
    parser.feed(stripped)
    return re.sub(r"\n{3,}", "\n\n", "".join(parser.out)).strip()


def main() -> None:
    html_files = sorted(Path(p) for p in glob.glob("webpage/*.html"))
    if not html_files:
        print("No HTML files found in webpage/", file=sys.stderr)
        sys.exit(1)

    wrappers = [p for p in html_files if "Google Skills for Partners" in p.name]
    inner_files = [p for p in html_files if p not in wrappers]

    for wrapper in wrappers:
        info = inspect_wrapper(wrapper)
        print("WRAPPER_INFO:", json.dumps(info, indent=2))

    targets = inner_files or [p for p in html_files if p not in wrappers]
    for target in targets:
        text = extract_lesson_text(target)
        print(f"\n=== EXTRACTED ({target.name}: {len(text)} chars) ===")
        print(text)


if __name__ == "__main__":
    main()
