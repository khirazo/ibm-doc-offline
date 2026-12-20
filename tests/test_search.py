from pathlib import Path

import pytest

from ibmdoc import search
from ibmdoc.products import Product

KEY = "P_1.0"


def topic(title: str, body: str) -> str:
    return f"<html><body><main><h1>{title}</h1>{body}</main></body></html>"


@pytest.fixture
def product(tmp_path: Path) -> Product:
    content = tmp_path / "content" / KEY
    (content / "inst").mkdir(parents=True)
    (content / "META-INF" / KEY).mkdir(parents=True)
    files = {
        "inst/helm.html": topic(
            "Installing with Helm",
            "<p>Intro.</p><h2>Upgrade</h2><p>Run helm upgrade with the KMIP chart.</p>",
        ),
        "inst/kmip.html": topic("KMIP setup", "<p>Configure KMIP. KMIP KMIP.</p>"),
        "other.html": topic("Other", "<p>Use a &gt; b and A&amp;B here.</p>"),
        "code.html": topic("Code", "<pre><code># not a heading\nkmip here</code></pre>"),
    }
    for rel, html in files.items():
        (content / rel).write_text(html, encoding="utf-8")
    (content / "META-INF" / KEY / "bot.html").write_text(topic("Bot", "kmip"), encoding="utf-8")
    return Product(KEY, "Prod", "1.0", "1.0", "p/1.0", (), None, ("en",), content)


def paths(hits):
    return [h.path for h in search.rank(hits)]


def test_all_terms_required_by_default(product):
    assert paths(search.search_product(product, ["helm", "kmip"])) == ["inst/helm.html"]


def test_any_mode(product):
    got = set(paths(search.search_product(product, ["helm", "kmip"], any_mode=True)))
    assert got == {"inst/helm.html", "inst/kmip.html", "code.html"}


def test_title_match_ranks_first_and_meta_inf_is_skipped(product):
    got = paths(search.search_product(product, ["KMIP"]))
    assert got[0] == "inst/kmip.html"
    assert all(not p.startswith("META-INF") for p in got)


def test_phrase_and_case_insensitive(product):
    assert paths(search.search_product(product, ["HELM UPGRADE"])) == ["inst/helm.html"]
    assert search.search_product(product, ["upgrade helm"]) == []


def test_entities_are_matched_on_rendered_text(product):
    assert paths(search.search_product(product, ["a > b"])) == ["other.html"]
    assert paths(search.search_product(product, ["a&b"])) == ["other.html"]


def test_hit_has_section_and_excerpt(product):
    (hit,) = search.search_product(product, ["helm", "kmip"])
    assert hit.title == "Installing with Helm"
    assert hit.heading == "Installing with Helm > Upgrade"
    assert "helm upgrade" in hit.excerpt.lower()


def test_heading_inside_code_fence_is_not_a_section():
    sections = search.split_sections("# T\n\n```\n# comment\n```\n\n## S\n\nx")
    assert [s.heading for s in sections] == ["T", "T > S"]


def test_heading_breadcrumb_resets_on_same_level():
    sections = search.split_sections("# A\n\n## B\n\nx\n\n### C\n\ny\n\n## D\n\nz")
    assert [s.heading for s in sections] == ["A", "A > B", "A > B > C", "A > D"]


def test_excerpt_is_trimmed_around_first_match():
    text = "word " * 100 + "TARGET here " + "tail " * 100
    ex = search.make_excerpt(text, ["target"])
    assert ex.startswith("...") and ex.endswith("...")
    assert "TARGET" in ex and len(ex) <= search.EXCERPT_CHARS + 6


def test_excerpt_drops_heading_markers_and_fences():
    ex = search.make_excerpt("## Heading\n\nSome text\n\n```bash\nrun kmip now\n```", ["kmip"])
    assert "#" not in ex and "```" not in ex
    assert ex == "Heading Some text run kmip now"


def test_prefilterable():
    assert search._prefilterable("kmip")
    assert search._prefilterable("air-gapped")
    assert not search._prefilterable("a > b")
    assert not search._prefilterable("a&b")
    assert not search._prefilterable("two words")
