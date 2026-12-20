from pathlib import Path

import pytest

from ibmdoc import topics
from ibmdoc.products import Product

KEY = "P_1.0"


@pytest.fixture
def product(tmp_path: Path) -> Product:
    content = tmp_path / "content" / KEY
    (content / "sub").mkdir(parents=True)
    (content / "sub" / "a.html").write_text("<main><h1>A</h1></main>", encoding="utf-8")
    (content / "data.json").write_text("{}", encoding="utf-8")
    (tmp_path / "content" / "secret.html").write_text("<p>secret</p>", encoding="utf-8")
    return Product(KEY, "Prod", "1.0", "1.0", "p/1.0", (), None, ("en",), content)


@pytest.mark.parametrize(
    "raw",
    [
        "sub/a.html",
        "sub\\a.html",
        f"{KEY}/sub/a.html",
        "sub/a.html?pos=2",
        "sub/a.html#x",
        "./sub/a.html",
    ],
)
def test_path_forms_normalize(product, raw):
    assert topics.read_topic(product, raw).path == "sub/a.html"


@pytest.mark.parametrize(
    "raw", ["../secret.html", "sub/../../secret.html", "/etc/passwd", "C:/Windows/x.html", "", ".."]
)
def test_escaping_paths_are_rejected(product, raw):
    with pytest.raises(topics.TopicError):
        topics.read_topic(product, raw)


def test_missing_and_non_html(product):
    with pytest.raises(topics.TopicError, match="not found"):
        topics.read_topic(product, "sub/none.html")
    with pytest.raises(topics.TopicError, match="not an HTML"):
        topics.read_topic(product, "data.json")


def test_symlink_escape_is_rejected(product, tmp_path):
    link = product.content_dir / "link.html"
    try:
        link.symlink_to(tmp_path / "content" / "secret.html")
    except OSError:
        pytest.skip("symlinks not permitted on this platform")
    with pytest.raises(topics.TopicError, match="outside"):
        topics.read_topic(product, "link.html")


def test_truncate_cuts_on_line_break_and_pages():
    text = "\n".join(f"line{i:03}" for i in range(100))
    first, more = topics.truncate(text, 0, 100)
    assert more and first.endswith("line" + first[-3:]) and len(first) <= 100
    second, _ = topics.truncate(text, len(first), 100)
    assert (first + second).startswith(first)
    whole, more = topics.truncate(text, 0, 0)
    assert whole == text and not more
    tail, more = topics.truncate(text, 10, 10_000)
    assert tail == text[10:] and not more


def test_truncate_hard_cut_without_line_breaks():
    chunk, more = topics.truncate("x" * 500, 0, 100)
    assert len(chunk) == 100 and more


def test_truncate_rejects_negative():
    with pytest.raises(topics.TopicError):
        topics.truncate("abc", -1, 10)
    with pytest.raises(topics.TopicError):
        topics.truncate("abc", 0, -1)
