"""Full-text search over the rendered topics of one or more products.

No index is built: topics are converted to Markdown on the fly (about one second for
all imported manuals) and scanned. Each query argument is one term; a term containing
spaces is matched as a phrase. All terms must appear in a topic unless ``any_mode``.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from . import render
from .products import Product

EXCERPT_CHARS = 240
EXCERPT_LEAD = 80

_FENCE = re.compile(r"^\s*(?:(?:\d+\.|-)\s+)?(`{3,})(.*)$")
_HEADING = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")


@dataclass
class Section:
    heading: str  # breadcrumb such as "Install > Prerequisites"; "" before the first heading
    text: str  # includes the heading line itself


@dataclass
class Hit:
    product: str
    path: str
    title: str
    heading: str
    score: int
    excerpt: str
    matched: list[str] = field(default_factory=list)


def split_sections(markdown: str) -> list[Section]:
    """Split Markdown at headings (ignoring ``#`` lines inside code fences)."""
    sections: list[Section] = []
    stack: list[tuple[int, str]] = []
    current_heading = ""
    lines: list[str] = []
    fence = 0

    def flush() -> None:
        text = "\n".join(lines).strip()
        if text:
            sections.append(Section(current_heading, text))
        lines.clear()

    for line in markdown.splitlines():
        m = _FENCE.match(line)
        if m:
            if not fence:
                fence = len(m.group(1))
            elif len(m.group(1)) >= fence and not m.group(2).strip():
                fence = 0
        heading = None if fence else _HEADING.match(line)
        if heading:
            flush()
            level, title = len(heading.group(1)), heading.group(2)
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, title))
            current_heading = " > ".join(t for _, t in stack)
        lines.append(line)
    flush()
    return sections


def _count(haystack: str, needle: str) -> int:
    return haystack.count(needle) if needle else 0


def score_topic(
    path: str,
    title: str,
    sections: list[Section],
    terms: list[str],
    any_mode: bool = False,
) -> tuple[int, list[str], Section | None]:
    """Return (score, matched terms, best section). Score 0 means no match."""
    lowered = [t.lower() for t in terms]
    full = "\n".join(s.text for s in sections).lower()
    counts = [_count(full, t) for t in lowered]
    matched = [t for t, c in zip(terms, counts, strict=True) if c]
    if not matched or (not any_mode and len(matched) != len(terms)):
        return 0, [], None

    title_l = title.lower()
    path_l = path.lower()
    headings = " ".join(s.heading for s in sections).lower()
    score = 0
    for t, c in zip(lowered, counts, strict=True):
        if not c:
            continue
        score += min(c, 10)
        if t in title_l:
            score += 20
        if t in headings:
            score += 8
        if t in path_l:
            score += 3
    score += 5 * (len(matched) - 1)  # reward topics covering more of the terms

    best, best_key = None, (-1, -1)
    for s in sections:
        sl = s.text.lower()
        hits = [_count(sl, t) for t in lowered]
        key = (sum(1 for h in hits if h), sum(hits))
        if key > best_key:
            best, best_key = s, key
    return score, matched, best


def make_excerpt(text: str, terms: list[str]) -> str:
    """A one-paragraph excerpt around the earliest match of any term."""
    # Drop heading markers and code fences: they are noise in a one-line excerpt.
    plain = re.sub(r"^\s*#{1,6}\s+", "", text, flags=re.M)
    plain = re.sub(r"^\s*`{3,}[\w+-]*\s*$", "", plain, flags=re.M)
    flat = re.sub(r"\s+", " ", plain).strip()
    low = flat.lower()
    positions = [p for t in terms if t and (p := low.find(t.lower())) >= 0]
    if not positions:
        return flat[:EXCERPT_CHARS]
    first = min(positions)
    start = max(0, first - EXCERPT_LEAD)
    if start:
        space = flat.find(" ", start)
        if 0 <= space < first:
            start = space + 1
    end = min(len(flat), start + EXCERPT_CHARS)
    if end < len(flat):
        space = flat.rfind(" ", first, end)
        if space > first:
            end = space
    return ("..." if start else "") + flat[start:end] + ("..." if end < len(flat) else "")


def iter_topic_files(product: Product) -> Iterator[tuple[str, str]]:
    """Yield (product-relative path, html) for every HTML topic, in a stable order."""
    for file in sorted(product.content_dir.rglob("*.html")):
        rel = file.relative_to(product.content_dir).as_posix()
        if rel.startswith("META-INF/"):
            continue
        try:
            yield rel, file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue


def _prefilterable(needle: str) -> bool:
    """Whether a raw-HTML substring check can safely rule a topic out for ``needle``."""
    return not any(ch in needle for ch in "<>&\"'") and not any(ch.isspace() for ch in needle)


def search_product(product: Product, terms: list[str], any_mode: bool = False) -> list[Hit]:
    hits: list[Hit] = []
    needles = [t.lower() for t in terms]
    for rel, html in iter_topic_files(product):
        # Cheap pre-filter on the raw HTML: skip topics that cannot contain a term.
        # Terms with characters that HTML may write as entities (&gt; &amp; ...) or
        # whose spacing may differ after rendering are not used for filtering.
        lowered = html.lower()
        filterable = [n for n in needles if _prefilterable(n)]
        if any_mode:
            # Only safe to skip when every term is filterable and none is present.
            all_filterable = len(filterable) == len(needles)
            if all_filterable and not any(n in lowered for n in filterable):
                continue
        elif not all(n in lowered for n in filterable):
            continue
        rendered = render.to_markdown(html, rel)
        sections = split_sections(rendered.body)
        score, matched, best = score_topic(rel, rendered.title, sections, terms, any_mode)
        if not score or best is None:
            continue
        hits.append(
            Hit(
                product=product.key,
                path=rel,
                title=rendered.title,
                heading=best.heading,
                score=score,
                excerpt=make_excerpt(best.text, matched),
                matched=matched,
            )
        )
    return hits


def rank(hits: list[Hit]) -> list[Hit]:
    return sorted(hits, key=lambda h: (-h.score, h.product, h.path))
