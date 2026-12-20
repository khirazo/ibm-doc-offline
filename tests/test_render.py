from ibmdoc.render import normalize_link, to_markdown


def md(body: str, path: str = "dir/page.html") -> str:
    return to_markdown(
        f"<html><head><title>T</title></head><body><main>{body}</main></body></html>", path
    ).body


def test_headings_paragraphs_and_inline():
    out = md(
        "<h1>Title</h1><p class='shortdesc'>Short <strong>bold</strong> <em>it</em> "
        "<code>x</code></p><h2>Sec</h2><p>Body</p>"
    )
    assert out == "# Title\n\nShort **bold** *it* `x`\n\n## Sec\n\nBody"


def test_skips_head_script_style_and_edit_link():
    html = (
        "<html><head><title>T</title><style>p{}</style></head><body><main>"
        "<h1>A</h1><div class='edit-source-topic'><a href='http://x'>Edit online</a></div>"
        "<script>alert(1)</script><p>keep</p></main></body></html>"
    )
    out = to_markdown(html, "a.html").body
    assert out == "# A\n\nkeep"


def test_title_comes_from_h1():
    r = to_markdown("<main><h1>Real title</h1><p>x</p></main>", "a.html")
    assert r.title == "Real title"


def test_links_are_normalized_relative_to_current_topic():
    out = md(
        "<p><a href='../other/x.html?pos=2#frag'>rel</a> "
        "<a href='sib.html'>sib</a> <a href='https://example.com/a'>ext</a> "
        "<a href='#top'>frag</a></p>",
        "dir/page.html",
    )
    assert out == "[rel](other/x.html) [sib](dir/sib.html) [ext](https://example.com/a) frag"


def test_normalize_link():
    assert normalize_link("a.html", "x/y.html") == "x/a.html"
    assert normalize_link("../a.html", "x/y.html") == "a.html"
    assert normalize_link("#f", "x/y.html") is None
    assert normalize_link("mailto:a@b.c", "x/y.html") == "mailto:a@b.c"


def test_lists_nested_and_ordered():
    out = md("<ul><li>a<ul><li>b</li></ul></li><li>c</li></ul><ol><li>x</li><li>y</li></ol>")
    assert out == "- a\n  - b\n- c\n\n1. x\n2. y"


def test_code_block_is_verbatim_and_unescaped():
    out = md("<pre><code>if a &gt; b:\n    print('&amp;')</code></pre>")
    assert out == "```\nif a > b:\n    print('&')\n```"


def test_code_block_with_backticks_gets_longer_fence():
    out = md("<pre><code>a ``` b</code></pre>")
    assert out.startswith("````\n") and out.endswith("\n````")


def test_code_block_already_fenced_is_unwrapped_with_language():
    out = md("<pre><code>```bash\ncurl x\n```</code></pre>")
    assert out == "```bash\ncurl x\n```"


def test_list_item_starting_with_code_block():
    out = md("<ol><li><pre><code>x\ny</code></pre></li><li>t</li></ol>")
    assert out == "1. ```\n   x\n   y\n   ```\n2. t"


def test_code_inside_list_item_stays_in_item():
    out = md("<ol><li>Run:<pre><code>ls</code></pre></li></ol>")
    assert out == "1. Run:\n   ```\n   ls\n   ```"


def test_note_becomes_blockquote_with_label():
    out = md("<div class='note note_note'><span class='note__title'>Note:</span> careful</div>")
    assert out == "> **Note:** careful"


def test_table_with_header_caption_and_cell_blocks():
    out = md(
        "<table><caption><span>Table 1. </span>Cap</caption>"
        "<thead><tr><th>A</th><th>B</th></tr></thead>"
        "<tbody><tr><td>1</td><td><p>x</p><p>y | z</p></td></tr></tbody></table>"
    )
    assert out == "**Table 1. Cap**\n\n| A | B |\n| --- | --- |\n| 1 | x<br>y \\| z |"


def test_table_without_header_and_ragged_rows():
    out = md("<table><tr><td>a</td><td>b</td></tr><tr><td>c</td></tr></table>")
    assert out == "|  |  |\n| --- | --- |\n| a | b |\n| c |  |"


def test_definition_list():
    out = md("<dl><dt>Term</dt><dd>Desc</dd></dl>")
    assert out == "**Term**\n\nDesc"


def test_figure_and_image():
    out = md("<figure><figcaption>Figure 1. Flow</figcaption><img src='../images/a.png'></figure>")
    assert out == "[image: Figure 1. Flow] (images/a.png)"
    assert md("<p><img src='a.png' alt='icon'></p>", "d/p.html") == "[image: icon] (d/a.png)"


def test_related_links_section():
    out = md(
        "<p>x</p><nav class='related-links'><ul><li><strong><a href='c/1.html'>One</a></strong>"
        "<br>desc</li></ul></nav>"
    )
    # href is relative to the current topic (dir/page.html), so it resolves under dir/.
    assert out == "x\n\n## Related topics\n\n- [One](dir/c/1.html)"


def test_unknown_inline_wrappers_keep_text():
    assert md("<p><span class='ph'>a</span> <abbr title='t'>b</abbr></p>") == "a b"
