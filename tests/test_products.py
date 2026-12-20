import json
from pathlib import Path

import pytest

from ibmdoc import products


def write_config(products_dir: Path, key: str, **value) -> None:
    configs = products_dir / "configs"
    configs.mkdir(parents=True, exist_ok=True)
    value.setdefault("PRODUCT_KEY", key)
    (configs / f"{key}.json").write_text(
        json.dumps({"id": f"lifecycle:{key}", "key": key, "value": value}), encoding="utf-8"
    )


def make_content(products_dir: Path, key: str, locales=("en",)) -> None:
    meta = products_dir / "content" / key / "META-INF" / key
    meta.mkdir(parents=True)
    (meta / "locales.json").write_text(json.dumps(list(locales)), encoding="utf-8")


@pytest.fixture
def products_dir(tmp_path: Path) -> Path:
    d = tmp_path / "products"
    (d / "content").mkdir(parents=True)
    write_config(
        d,
        "FAM",
        PRODUCT_TYPE="family",
        PRODUCT_NAME="Quantum Safe",
        PRODUCT_URL_KEY="qs",
        OLD_PRODUCT_URL_KEYS=["gcm"],
        PRODUCT_CHILDREN=["FAM_2.0.0", "FAM_1.0.0", "NEW_2.1.x"],
    )
    write_config(
        d,
        "FAM_2.0.0",
        PRODUCT_TYPE="product",
        PRODUCT_NAME="IBM Guardium Cryptography Manager",
        PRODUCT_VERSION="2.0.0",
        PRODUCT_VERSION_TEXT="2.0.x",
        PRODUCT_URL_KEY="gcm/2.0.0",
        OLD_PRODUCT_URL_KEYS=["gcm/2.0.x", "qs/2.0.0"],
        PARENT_PRODUCT="FAM",
    )
    write_config(
        d,
        "NEW_2.1.x",
        PRODUCT_TYPE="product",
        PRODUCT_NAME="IBM Quantum Safe Cryptography Manager",
        PRODUCT_VERSION="2.1.x",
        PRODUCT_VERSION_TEXT="2.1.x",
        PRODUCT_URL_KEY="qs/2.1.x",
        OLD_PRODUCT_URL_KEYS=["gcm/2.1.x"],
        PARENT_PRODUCT="FAM",
    )
    write_config(
        d, "FAM_1.0.0", PRODUCT_TYPE="product", PRODUCT_NAME="Old", PRODUCT_VERSION="1.0.0"
    )
    make_content(d, "FAM_2.0.0")
    make_content(d, "NEW_2.1.x")
    return d


def test_only_imported_products_listed(products_dir):
    cat = products.load_catalog(products_dir)
    assert [p.key for p in cat.products] == ["FAM_2.0.0", "NEW_2.1.x"]
    fam = cat.families[0]
    assert fam.imported == ("FAM_2.0.0", "NEW_2.1.x")
    assert fam.not_imported == ("FAM_1.0.0",)
    assert cat.products[0].locales == ("en",)


@pytest.mark.parametrize(
    "ref",
    ["NEW_2.1.x", "new_2.1.x", "qs/2.1.x", "QS/2.1.X/", "gcm/2.1.x"],
)
def test_resolve_exact_forms(products_dir, ref):
    cat = products.load_catalog(products_dir)
    assert products.resolve(cat, ref).key == "NEW_2.1.x"


def test_resolve_old_url_key_across_names(products_dir):
    cat = products.load_catalog(products_dir)
    assert products.resolve(cat, "qs/2.0.0").key == "FAM_2.0.0"


def test_resolve_by_name_with_unique_match(products_dir):
    cat = products.load_catalog(products_dir)
    assert products.resolve(cat, "Guardium").key == "FAM_2.0.0"
    assert products.resolve(cat, "Quantum Safe Cryptography").key == "NEW_2.1.x"


def test_family_reference_with_several_children_is_ambiguous(products_dir):
    cat = products.load_catalog(products_dir)
    with pytest.raises(products.ProductError) as exc:
        products.resolve(cat, "qs")
    msg = str(exc.value)
    assert "FAM_2.0.0" in msg and "NEW_2.1.x" in msg


def test_name_matching_several_is_ambiguous(products_dir):
    cat = products.load_catalog(products_dir)
    with pytest.raises(products.ProductError, match="several products"):
        products.resolve(cat, "Cryptography Manager")


def test_unknown_lists_available(products_dir):
    cat = products.load_catalog(products_dir)
    with pytest.raises(products.ProductError) as exc:
        products.resolve(cat, "nothing")
    assert "Available" in str(exc.value) and "NEW_2.1.x" in str(exc.value)


def test_empty_reference(products_dir):
    cat = products.load_catalog(products_dir)
    with pytest.raises(products.ProductError, match="empty"):
        products.resolve(cat, "  ")


def test_unreadable_config_is_reported_not_fatal(products_dir):
    (products_dir / "configs" / "broken.json").write_text("{not json", encoding="utf-8")
    cat = products.load_catalog(products_dir)
    assert len(cat.products) == 2
    assert any("broken.json" in w for w in cat.warnings)
