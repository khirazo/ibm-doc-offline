"""Convert a DITA-derived IBM Docs HTML topic into Markdown (standard library only)."""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

VOID = {"br", "img", "hr", "meta", "link", "input", "col", "wbr", "source", "area", "base"}
SKIP = {"head", "script", "style", "template", "noscript"}
HEADINGS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}
BLOCK_CONTAINERS = {
    "div",
    "section",
    "article",
    "main",
    "body",
    "html",
    "span_block",
    "figure",
    "caption",
    "figcaption",
}


@dataclass
class Node:
    tag: str
    attrs: dict[str, str] = field(default_factory=dict)
    children: list[Node | str] = field(default_factory=list)

    @property
    def classes(self) -> set[str]:
        return set(self.attrs.get("class", "").split())


class _TreeBuilder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("#root")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, {k: v or "" for k, v in attrs})
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].children.append(Node(tag, {k: v or "" for k, v in attrs}))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def parse(html: str) -> Node:
    builder = _TreeBuilder()
    builder.feed(html)
    builder.close()
    return builder.root


def find(node: Node, tag: str) -> Node | None:
    for child in node.children:
        if isinstance(child, Node):
            if child.tag == tag:
                return child
            hit = find(child, tag)
            if hit:
                return hit
    return None


def text_of(node: Node | str) -> str:
    if isinstance(node, str):
        return node
    if node.tag in SKIP:
        return ""
    return "".join(text_of(c) for c in node.children)


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text)


@dataclass
class Link:
    text: str
    target: str  # product-relative path, or absolute URL


def normalize_link(href: str, current: str) -> str | None:
    """Normalize an href found in topic ``current`` (product-relative path).

    Returns a product-relative path (no query/fragment), an absolute URL, or None
    when the link has no usable target (e.g. a bare ``#fragment``).
    """
    href = href.strip()
    if not href or href.startswith("#"):
        return None
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", href):
        return href
    href = href.split("#", 1)[0].split("?", 1)[0]
    if not href:
        return None
    base = posixpath.dirname(current)
    return posixpath.normpath(posixpath.join(base, href))


class Renderer:
    def __init__(self, current_path: str) -> None:
        self.current = current_path

    # ---- inline -------------------------------------------------------------------------
    def inline(self, node: Node | str) -> str:
        if isinstance(node, str):
            return node
        tag = node.tag
        if tag in SKIP:
            return ""
        if tag == "br":
            return "\n"
        if tag == "img":
            return self.image(node)
        inner = "".join(self.inline(c) for c in node.children)
        if tag in {"code", "samp", "kbd", "var"} or "codeph" in node.classes:
            body = _squash(inner).strip()
            return f"`{body}`" if body else ""
        if tag in {"strong", "b"}:
            body = _squash(inner).strip()
            return f"**{body}**" if body else ""
        if tag in {"em", "i", "cite", "dfn"}:
            body = _squash(inner).strip()
            return f"*{body}*" if body else ""
        if tag == "a":
            return self.link(node, inner)
        return inner

    def image(self, node: Node) -> str:
        src = node.attrs.get("src", "")
        alt = node.attrs.get("alt", "").strip()
        path = normalize_link(src, self.current) or src
        label = f"image: {alt}" if alt else "image"
        return f"[{label}] ({path})"

    def link(self, node: Node, inner: str) -> str:
        text = _squash(inner).strip()
        target = normalize_link(node.attrs.get("href", ""), self.current)
        if not text:
            return ""
        if target is None:
            return text
        return f"[{text}]({target})"

    # ---- blocks -------------------------------------------------------------------------
    def blocks(self, nodes: list[Node | str]) -> list[str]:
        """Render children as a list of Markdown blocks (separated by blank lines)."""
        out: list[str] = []
        pending: list[Node | str] = []

        def flush() -> None:
            text = _squash("".join(self.inline(n) for n in pending)).strip()
            if text:
                out.append(text)
            pending.clear()

        for child in nodes:
            if isinstance(child, str) or not self.is_block(child):
                pending.append(child)
            else:
                flush()
                out.extend(self.block(child))
        flush()
        return out

    def is_block(self, node: Node) -> bool:
        tag = node.tag
        if tag in SKIP:
            return False
        if tag in HEADINGS or tag in {
            "p",
            "ul",
            "ol",
            "pre",
            "table",
            "dl",
            "nav",
            "blockquote",
            "hr",
        }:
            return True
        if tag in BLOCK_CONTAINERS:
            return True
        return tag == "li"

    def block(self, node: Node) -> list[str]:
        tag = node.tag
        cls = node.classes
        if "edit-source-topic" in cls:
            return []
        if tag in HEADINGS:
            text = _squash(self.inline_children(node)).strip()
            return [f"{'#' * HEADINGS[tag]} {text}"] if text else []
        if tag == "p":
            text = _squash(self.inline_children(node)).strip()
            return [text] if text else []
        if tag == "pre":
            return [self.code_block(node)]
        if tag in {"ul", "ol"}:
            lst = self.list_block(node, 0)
            return [lst] if lst else []
        if tag == "table":
            table = self.table(node)
            return [table] if table else []
        if tag == "dl":
            return self.definition_list(node)
        if tag == "nav":
            return self.related_links(node)
        if tag == "hr":
            return ["---"]
        if tag == "blockquote":
            return [self.quote(self.blocks(node.children))]
        if tag == "li":
            return self.blocks(node.children)
        if "note" in cls:
            return [self.note(node)]
        if tag in {"figure", "figcaption", "caption"}:
            return self.figure(node)
        return self.blocks(node.children)

    def inline_children(self, node: Node) -> str:
        return "".join(self.inline(c) for c in node.children)

    def code_block(self, node: Node) -> str:
        code = text_of(node).strip("\n").rstrip()
        # Some sources already wrap the code in their own ``` fence; unwrap it and keep
        # its language tag instead of nesting fences.
        lang = ""
        wrapped = re.fullmatch(r"```([\w+-]*)[ \t]*\n(.*?)\n?```", code, flags=re.S)
        if wrapped:
            lang, code = wrapped.group(1), wrapped.group(2).rstrip()
        fence = "```"
        while fence in code:
            fence += "`"
        return f"{fence}{lang}\n{code}\n{fence}"

    def quote(self, blocks: list[str]) -> str:
        joined = "\n\n".join(blocks)
        return "\n".join(f"> {line}".rstrip() for line in joined.splitlines())

    def note(self, node: Node) -> str:
        label = ""
        rest: list[Node | str] = []
        for child in node.children:
            if isinstance(child, Node) and "note__title" in child.classes:
                label = _squash(text_of(child)).strip().rstrip(":")
            else:
                rest.append(child)
        blocks = self.blocks(rest)
        if label and blocks:
            blocks[0] = f"**{label}:** {blocks[0]}"
        return self.quote(blocks)

    def figure(self, node: Node) -> list[str]:
        caption = ""
        images: list[str] = []
        for child in node.children:
            if isinstance(child, Node) and child.tag == "figcaption":
                caption = _squash(text_of(child)).strip()
            elif isinstance(child, Node) and child.tag == "img":
                images.append(self.image(child))
            elif isinstance(child, Node):
                images.extend(self.blocks([child]))
        if not images and not caption:
            return []
        if caption and len(images) == 1 and images[0].startswith("[image]"):
            images[0] = images[0].replace("[image]", f"[image: {caption}]", 1)
            return images
        return ([caption] if caption else []) + images

    def definition_list(self, node: Node) -> list[str]:
        out: list[str] = []
        for child in node.children:
            if not isinstance(child, Node):
                continue
            if child.tag == "dt":
                term = _squash(self.inline_children(child)).strip()
                if term:
                    out.append(f"**{term}**")
            elif child.tag == "dd":
                out.extend(self.blocks(child.children))
        return out

    def related_links(self, node: Node) -> list[str]:
        items: list[str] = []

        def collect(n: Node) -> None:
            for child in n.children:
                if not isinstance(child, Node):
                    continue
                if child.tag == "li":
                    anchor = find(child, "a")
                    if anchor is not None:
                        link = self.link(anchor, self.inline_children(anchor))
                        if link:
                            items.append(f"- {link}")
                else:
                    collect(child)

        collect(node)
        return ["## Related topics", "\n".join(items)] if items else []

    # ---- lists --------------------------------------------------------------------------
    def list_block(self, node: Node, indent_width: int) -> str:
        ordered = node.tag == "ol"
        lines: list[str] = []
        number = 0
        for child in node.children:
            if not (isinstance(child, Node) and child.tag == "li"):
                continue
            number += 1
            marker = f"{number}." if ordered else "-"
            indent = " " * indent_width
            body = self.list_item(child, indent_width + len(marker) + 1)
            if not body:
                continue
            first, *rest = body.split("\n")
            # When the item starts with a block (e.g. a code fence), that block was
            # pre-indented for continuation lines; the marker line must not repeat it.
            lines.append(f"{indent}{marker} {first.lstrip()}".rstrip())
            lines.extend(rest)
        return "\n".join(lines)

    def list_item(self, li: Node, content_indent: int) -> str:
        """Render one item: text, then nested lists / code blocks indented under it.

        ``content_indent`` is the column where the item text starts (after the marker),
        so continuation blocks line up with it and stay inside the item.
        """
        pad = " " * content_indent
        text_parts: list[Node | str] = []
        extras: list[str] = []

        def flush_text() -> None:
            text = _squash("".join(self.inline(n) for n in text_parts)).strip()
            if text:
                extras.append(text)
            text_parts.clear()

        for child in li.children:
            if isinstance(child, Node) and child.tag in {"ul", "ol"}:
                flush_text()
                nested = self.list_block(child, content_indent)
                if nested:
                    extras.append("\0" + nested)
            elif isinstance(child, Node) and self.is_block(child):
                flush_text()
                for blk in self.block(child):
                    extras.append("\0" + _indent(blk, pad) if "\n" in blk else blk)
            else:
                text_parts.append(child)
        flush_text()

        if not extras:
            return ""
        lines: list[str] = []
        for i, part in enumerate(extras):
            if part.startswith("\0"):
                lines.extend(part[1:].split("\n"))
            elif i == 0:
                lines.append(part)
            else:
                lines.append(f"{pad}{part}")
        return "\n".join(lines)

    # ---- tables -------------------------------------------------------------------------
    def table(self, node: Node) -> str:
        caption = ""
        rows: list[list[str]] = []
        header_rows = 0

        def collect(n: Node, in_head: bool) -> None:
            nonlocal caption, header_rows
            for child in n.children:
                if not isinstance(child, Node):
                    continue
                if child.tag == "caption":
                    caption = _squash(text_of(child)).strip()
                elif child.tag == "tr":
                    cells = [
                        self.cell(c)
                        for c in child.children
                        if isinstance(c, Node) and c.tag in {"td", "th"}
                    ]
                    if cells:
                        rows.append(cells)
                        if in_head:
                            header_rows += 1
                elif child.tag in {"thead", "tbody", "tfoot"}:
                    collect(child, child.tag == "thead")
                elif child.tag not in {"colgroup", "col"}:
                    collect(child, in_head)

        collect(node, False)
        if not rows:
            return ""
        width = max(len(r) for r in rows)
        rows = [r + [""] * (width - len(r)) for r in rows]
        if header_rows == 0:
            header, body = [""] * width, rows
        else:
            header, body = rows[0], rows[header_rows:]
            # Extra header rows (rare) are kept as body rows.
            body = rows[1:header_rows] + body
        lines = [_row(header), _row(["---"] * width), *[_row(r) for r in body]]
        table = "\n".join(lines)
        return f"**{caption}**\n\n{table}" if caption else table

    def cell(self, node: Node) -> str:
        parts = self.blocks(node.children)
        text = "<br>".join(p.replace("\n", "<br>") for p in parts)
        return text.replace("|", "\\|")


def _row(cells: list[str]) -> str:
    return "| " + " | ".join(c.strip() for c in cells) + " |"


def _indent(block: str, pad: str) -> str:
    return "\n".join(f"{pad}{line}" if line else line for line in block.split("\n"))


@dataclass
class Rendered:
    title: str
    body: str


def to_markdown(html: str, current_path: str) -> Rendered:
    """Convert one topic. ``current_path`` is the product-relative path of the file."""
    root = parse(html)
    title_node = find(root, "title")
    page_title = _squash(text_of(title_node)).strip() if title_node else ""
    container = find(root, "main") or find(root, "body") or root
    blocks = Renderer(current_path).blocks(container.children)
    body = "\n\n".join(b for b in blocks if b.strip())
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    title = page_title
    first = body.splitlines()[0] if body else ""
    if first.startswith("# "):
        title = first[2:].strip() or page_title
    return Rendered(title=title, body=body)
