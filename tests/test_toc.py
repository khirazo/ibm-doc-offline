import gzip
import json
from pathlib import Path

import pytest

from ibmdoc import toc
from ibmdoc.products import Product

KEY = "P_1.0"

TOC = {
    "_id": KEY,
    "toc": {
        "href": KEY,
        "label": "Root",
        "topicId": "root",
        "topics": [
            {"label": "Welcome", "topicId": "w", "href": f"{KEY}/dummy.html"},
            {
                "label": "Install",
                "topicId": "i",
                "href": f"{KEY}/Installing/a.html",
                "topics": [
                    {"label": "Step", "topicId": "s", "href": f"{KEY}/Installing/b.html?pos=2"},
                    {
                        "label": "Group",
                        "topicId": "g",
                        "topics": [{"label": "Deep", "topicId": "d"}],
                    },
                ],
            },
        ],
    },
}


@pytest.fixture
def product(tmp_path: Path) -> Product:
    content = tmp_path / "content" / KEY
    (content / "Installing").mkdir(parents=True)
    (content / "Installing" / "a.html").write_text("<html></html>", encoding="utf-8")
    (content / "Installing" / "b.html").write_text("<html></html>", encoding="utf-8")
    meta = content / "META-INF" / KEY
    meta.mkdir(parents=True)
    (meta / "toc_en.json").write_bytes(gzip.compress(json.dumps(TOC).encode("utf-8")))
    return Product(KEY, "Prod", "1.0", "1.0", "p/1.0", (), None, ("en",), content)


@pytest.mark.parametrize(
    ("href", "expected"),
    [
        (f"{KEY}/a/b.html", "a/b.html"),
        (f"{KEY}/a/b.html?pos=2", "a/b.html"),
        (f"{KEY}/a/b.html#frag", "a/b.html"),
        (KEY, None),
        ("", None),
    ],
)
def test_clean_href(href, expected):
    assert toc.clean_href(href, KEY) == expected


def test_load_and_existence(product):
    root = toc.load_toc(product)
    welcome, install = root.children
    assert welcome.path == "dummy.html" and welcome.exists is False
    assert install.path == "Installing/a.html" and install.exists is True
    step = install.children[0]
    assert step.path == "Installing/b.html" and step.exists is True  # '?pos=2' removed
    group = install.children[1]
    assert group.path is None and group.exists is False
    assert toc.count(root) == 6


def test_plain_json_is_accepted_too(product):
    path = product.content_dir / "META-INF" / KEY / "toc_en.json"
    path.write_text(json.dumps(TOC), encoding="utf-8")
    assert toc.load_toc(product).label == "Root"


def test_render_full_and_depth_limited(product):
    root = toc.load_toc(product)
    full = toc.render_markdown(root).splitlines()
    assert "- Welcome `dummy.html` (file not found)" in full
    assert "  - Step `Installing/b.html`" in full
    assert "    - Deep" in full

    top = toc.render_markdown(root, 1).splitlines()
    assert top == [
        "- Welcome `dummy.html` (file not found)",
        "- Install `Installing/a.html` [+3 below]",
    ]
    assert "Deep" not in toc.render_markdown(root, 2)
    assert "[+1 below]" in toc.render_markdown(root, 2)  # Group hides Deep


def test_to_dict_depth(product):
    root = toc.load_toc(product)
    d = toc.to_dict(root, 1)
    install = d["children"][1]
    assert install["descendants"] == 3 and install["children"] == []
    assert toc.to_dict(root)["children"][1]["children"][1]["children"][0]["label"] == "Deep"


def test_errors(product):
    path = product.content_dir / "META-INF" / KEY / "toc_en.json"
    path.write_bytes(b"\x1f\x8bnot-really-gzip")
    with pytest.raises(toc.TocError):
        toc.load_toc(product)
    path.write_text("[]", encoding="utf-8")
    with pytest.raises(toc.TocError, match="unexpected"):
        toc.load_toc(product)
    path.unlink()
    with pytest.raises(toc.TocError, match="cannot read"):
        toc.load_toc(product)
