"""Read and render a product's table of contents (``toc_en.json``, gzip-compressed JSON)."""

from __future__ import annotations

import gzip
import json
from dataclasses import dataclass, field

from .products import Product


class TocError(Exception):
    """Raised when the table of contents cannot be read."""


@dataclass
class TocNode:
    label: str
    topic_id: str
    path: str | None  # relative to the product content dir, without '?'/'#'; None if no href
    exists: bool
    children: list[TocNode] = field(default_factory=list)


def clean_href(href: str, product_key: str) -> str | None:
    """Turn a TOC href into a path relative to the product content directory.

    Drops the leading ``<product key>/`` and any ``?query`` / ``#fragment``.
    The product root itself (href equal to the key) has no file, so returns None.
    """
    href = href.split("#", 1)[0].split("?", 1)[0]
    prefix = f"{product_key}/"
    if href.startswith(prefix):
        href = href[len(prefix) :]
    elif href == product_key:
        return None
    return href or None


def _load_raw(product: Product, locale: str) -> dict:
    path = product.content_dir / "META-INF" / product.key / f"toc_{locale}.json"
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise TocError(f"cannot read table of contents: {path} ({exc})") from exc
    try:
        data = json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)
    except (OSError, EOFError, json.JSONDecodeError) as exc:
        raise TocError(f"table of contents is not valid JSON: {path} ({exc})") from exc
    toc = data.get("toc") if isinstance(data, dict) else None
    if not isinstance(toc, dict):
        raise TocError(f"unexpected table of contents structure: {path}")
    return toc


def _build(raw: dict, product: Product) -> TocNode:
    href = raw.get("href")
    path = clean_href(href, product.key) if isinstance(href, str) else None
    exists = bool(path) and (product.content_dir / path).is_file()
    return TocNode(
        label=str(raw.get("label", "")),
        topic_id=str(raw.get("topicId", "")),
        path=path,
        exists=exists,
        children=[_build(c, product) for c in raw.get("topics") or [] if isinstance(c, dict)],
    )


def load_toc(product: Product, locale: str = "en") -> TocNode:
    return _build(_load_raw(product, locale), product)


def count(node: TocNode) -> int:
    return 1 + sum(count(c) for c in node.children)


def to_dict(node: TocNode, max_depth: int | None = None) -> dict:
    """Dictionary form; ``max_depth`` limits levels below ``node`` (None = unlimited)."""
    below = [] if max_depth is not None and max_depth <= 0 else node.children
    next_depth = None if max_depth is None else max_depth - 1
    return {
        "label": node.label,
        "topic_id": node.topic_id,
        "path": node.path,
        "exists": node.exists,
        "descendants": count(node) - 1,
        "children": [to_dict(c, next_depth) for c in below],
    }


def render_markdown(root: TocNode, max_depth: int | None = None) -> str:
    """Nested Markdown list of the root's children.

    ``max_depth`` is the number of levels shown (1 = top level only). Entries whose
    children are hidden carry a ``[+N below]`` marker.
    """
    lines: list[str] = []

    def walk(node: TocNode, depth: int) -> None:
        if node.path is None:
            ref = ""
        elif node.exists:
            ref = f" `{node.path}`"
        else:
            ref = f" `{node.path}` (file not found)"
        hidden = max_depth is not None and depth + 1 >= max_depth and node.children
        more = f" [+{count(node) - 1} below]" if hidden else ""
        lines.append(f"{'  ' * depth}- {node.label}{ref}{more}")
        if not hidden:
            for child in node.children:
                walk(child, depth + 1)

    for top in root.children:
        walk(top, 0)
    return "\n".join(lines)
