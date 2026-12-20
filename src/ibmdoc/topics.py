"""Locate and read topic files inside a product, safely."""

from __future__ import annotations

import posixpath
from dataclasses import dataclass

from .products import Product


class TopicError(Exception):
    """Raised when a topic path is invalid or cannot be read."""


@dataclass(frozen=True)
class Topic:
    path: str  # normalized, product-relative, forward slashes
    html: str


def normalize_path(raw: str, product_key: str) -> str:
    """Normalize a user-supplied topic path to a product-relative POSIX path.

    Accepts backslashes, a leading ``<product key>/``, and ``?query`` / ``#fragment``.
    Rejects absolute paths and anything that escapes the product folder.
    """
    path = raw.strip().replace("\\", "/")
    path = path.split("#", 1)[0].split("?", 1)[0]
    if path.startswith("/") or (len(path) > 1 and path[1] == ":"):
        raise TopicError(f"topic path must be relative to the product: {raw}")
    if path.startswith(f"{product_key}/"):
        path = path[len(product_key) + 1 :]
    norm = posixpath.normpath(path) if path else ""
    if norm in {"", "."} or norm == ".." or norm.startswith("../"):
        raise TopicError(f"topic path is outside the product: {raw}")
    return norm


def read_topic(product: Product, raw_path: str) -> Topic:
    path = normalize_path(raw_path, product.key)
    root = product.content_dir.resolve()
    file = (product.content_dir / path).resolve()
    if not file.is_relative_to(root):
        raise TopicError(f"topic path is outside the product: {raw_path}")
    if file.suffix.lower() not in {".html", ".htm"}:
        raise TopicError(f"not an HTML topic: {path}")
    if not file.is_file():
        raise TopicError(
            f"topic not found in {product.key}: {path} "
            f"(see 'ibmdoc toc {product.key}' for available paths)"
        )
    try:
        html = file.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise TopicError(f"cannot read {path}: {exc}") from exc
    return Topic(path=path, html=html)


def truncate(text: str, offset: int, max_chars: int) -> tuple[str, bool]:
    """Slice ``text`` from ``offset``; cut at ``max_chars`` (0 = unlimited) on a line break.

    Returns the slice and whether more text remains after it.
    """
    if offset < 0:
        raise TopicError("--offset must be 0 or more")
    if max_chars < 0:
        raise TopicError("--max-chars must be 0 or more")
    rest = text[offset:]
    if max_chars == 0 or len(rest) <= max_chars:
        return rest, False
    cut = rest.rfind("\n", 0, max_chars)
    if cut < max_chars // 2:  # no reasonable line break; cut hard
        cut = max_chars
    return rest[:cut], True
