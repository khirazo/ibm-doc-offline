"""Discover imported products from ``products/configs`` and resolve references to them.

A product is *imported* when ``products/content/<key>/`` exists. Family configs
(``PRODUCT_TYPE: family``) carry no content; they only group child products.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

PRODUCT_TYPE_FAMILY = "family"


class ProductError(Exception):
    """Raised when a product reference cannot be resolved."""


@dataclass(frozen=True)
class Product:
    key: str
    name: str
    version: str
    version_text: str
    url_key: str
    old_url_keys: tuple[str, ...]
    parent: str | None
    locales: tuple[str, ...]
    content_dir: Path

    @property
    def label(self) -> str:
        return f"{self.name} {self.version_text or self.version}".strip()


@dataclass(frozen=True)
class Family:
    key: str
    name: str
    url_key: str
    old_url_keys: tuple[str, ...]
    children: tuple[str, ...]
    imported: tuple[str, ...] = field(default=())
    not_imported: tuple[str, ...] = field(default=())


@dataclass(frozen=True)
class Catalog:
    products: tuple[Product, ...]
    families: tuple[Family, ...]
    warnings: tuple[str, ...]


def _read_config(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    value = data.get("value") if isinstance(data, dict) else None
    return value if isinstance(value, dict) else None


def _locales(content_dir: Path, key: str) -> tuple[str, ...]:
    path = content_dir / "META-INF" / key / "locales.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ()
    return tuple(x for x in data if isinstance(x, str)) if isinstance(data, list) else ()


def load_catalog(products_dir: Path) -> Catalog:
    """Scan ``configs/`` and build the catalog of imported products and families."""
    configs_dir = products_dir / "configs"
    content_root = products_dir / "content"
    products: list[Product] = []
    raw_families: list[dict] = []
    warnings: list[str] = []

    for path in sorted(configs_dir.glob("*.json")):
        value = _read_config(path)
        if value is None:
            warnings.append(f"skipped unreadable config: {path.name}")
            continue
        key = value.get("PRODUCT_KEY") or path.stem
        if value.get("PRODUCT_TYPE") == PRODUCT_TYPE_FAMILY:
            raw_families.append(value)
            continue
        content_dir = content_root / key
        if not content_dir.is_dir():
            continue  # configured but not imported
        products.append(
            Product(
                key=key,
                name=value.get("PRODUCT_NAME", key),
                version=value.get("PRODUCT_VERSION", ""),
                version_text=value.get("PRODUCT_VERSION_TEXT", ""),
                url_key=value.get("PRODUCT_URL_KEY", ""),
                old_url_keys=tuple(value.get("OLD_PRODUCT_URL_KEYS") or ()),
                parent=value.get("PARENT_PRODUCT"),
                locales=_locales(content_dir, key),
                content_dir=content_dir,
            )
        )

    imported = {p.key for p in products}
    families = []
    for value in raw_families:
        children = tuple(value.get("PRODUCT_CHILDREN") or ())
        families.append(
            Family(
                key=value.get("PRODUCT_KEY", ""),
                name=value.get("PRODUCT_NAME", ""),
                url_key=value.get("PRODUCT_URL_KEY", ""),
                old_url_keys=tuple(value.get("OLD_PRODUCT_URL_KEYS") or ()),
                children=children,
                imported=tuple(c for c in children if c in imported),
                not_imported=tuple(c for c in children if c not in imported),
            )
        )
    return Catalog(tuple(products), tuple(families), tuple(warnings))


def _norm(text: str) -> str:
    return text.strip().strip("/").casefold()


def _exact_refs(p: Product) -> list[str]:
    return [p.key, p.url_key, *p.old_url_keys]


def resolve(catalog: Catalog, ref: str) -> Product:
    """Resolve a user reference to exactly one imported product.

    Matching, in order (first stage with any hit wins):
    1. exact key / URL key / old URL key (case-insensitive)
    2. a family reference (key, URL key, old URL key) that has exactly one imported child
    3. product name substring, optionally followed by a version

    Raises ProductError listing candidates when nothing or several products match.
    """
    needle = _norm(ref)
    if not needle:
        raise ProductError("empty product reference")

    exact = [p for p in catalog.products if needle in {_norm(r) for r in _exact_refs(p) if r}]
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1:
        raise _ambiguous(ref, exact)

    by_key = {p.key: p for p in catalog.products}
    for fam in catalog.families:
        if needle in {_norm(r) for r in (fam.key, fam.url_key, *fam.old_url_keys) if r}:
            kids = [by_key[k] for k in fam.imported]
            if len(kids) == 1:
                return kids[0]
            if not kids:
                raise ProductError(f"family '{ref}' has no imported products")
            raise _ambiguous(ref, kids, f"family '{ref}' has several imported versions")

    fuzzy = [
        p
        for p in catalog.products
        if needle in _norm(p.name) or needle in _norm(p.label) or needle in _norm(p.key)
    ]
    if len(fuzzy) == 1:
        return fuzzy[0]
    if len(fuzzy) > 1:
        raise _ambiguous(ref, fuzzy)

    raise ProductError(
        f"no imported product matches '{ref}'.\n"
        + "Available:\n"
        + "\n".join(f"  {p.key}  ({p.label})" for p in catalog.products)
    )


def _ambiguous(ref: str, matches: list[Product], reason: str | None = None) -> ProductError:
    head = reason or f"'{ref}' matches several products"
    lines = "\n".join(f"  {p.key}  ({p.label}, {p.url_key})" for p in matches)
    return ProductError(f"{head}; specify one of:\n{lines}")
