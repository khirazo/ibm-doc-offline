"""Command-line entry point for ibmdoc."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, products, render, search, settings, skills, toc, topics

SUPPORTED_LOCALE = "en"
DEFAULT_MAX_CHARS = 20000
DEFAULT_LIMIT = 10


def _configure_stdio() -> None:
    """Always emit UTF-8, even on a legacy Windows console."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            reconfigure(encoding="utf-8", errors="replace")


def _cmd_config(args: argparse.Namespace) -> int:
    found, config_file = settings.candidates(args.data_dir)
    chosen = found[0]
    problems = settings.validate(chosen.path)
    info = {
        "data_dir": str(chosen.path),
        "source": chosen.source,
        "origin": chosen.detail,
        "valid": not problems,
        "problems": problems,
        "config_file": str(config_file),
        "config_file_exists": config_file.is_file(),
        "candidates": [
            {"source": c.source, "origin": c.detail, "path": str(c.path)} for c in found
        ],
    }
    if args.json:
        print(json.dumps(info, ensure_ascii=False, indent=2))
    else:
        print("# ibmdoc config\n")
        print(f"- data_dir: `{info['data_dir']}`")
        print(f"- source: {info['source']} ({info['origin']})")
        print(f"- valid: {'yes' if info['valid'] else 'NO'}")
        for p in problems:
            print(f"  - {p}")
        exists = "exists" if info["config_file_exists"] else "not found"
        print(f"- config file: `{info['config_file']}` ({exists})")
        print("\nCandidates (priority order):")
        for i, c in enumerate(info["candidates"], 1):
            print(f"{i}. {c['origin']}: `{c['path']}`")
    return 0 if info["valid"] else 1


def _cmd_products(args: argparse.Namespace) -> int:
    resolved = settings.resolve(args.data_dir)
    catalog = products.load_catalog(resolved.products_dir)
    if args.json:
        payload = {
            "products": [
                {
                    "key": p.key,
                    "name": p.name,
                    "version": p.version,
                    "version_text": p.version_text,
                    "url_key": p.url_key,
                    "old_url_keys": list(p.old_url_keys),
                    "parent": p.parent,
                    "locales": list(p.locales),
                }
                for p in catalog.products
            ],
            "families": [
                {
                    "key": f.key,
                    "name": f.name,
                    "url_key": f.url_key,
                    "imported": list(f.imported),
                    "not_imported": list(f.not_imported),
                }
                for f in catalog.families
            ],
            "warnings": list(catalog.warnings),
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    print(f"# Imported products ({len(catalog.products)})\n")
    if not catalog.products:
        print("(none; import a product in IBM Documentation Offline first)")
    for p in catalog.products:
        print(f"- `{p.key}`: {p.label}")
        print(f"  - url key: `{p.url_key}`")
        if p.old_url_keys:
            print("  - old url keys: " + ", ".join(f"`{k}`" for k in p.old_url_keys))
        print(f"  - locales: {', '.join(p.locales) or '(unknown)'}")
    for f in catalog.families:
        print(f"\nFamily `{f.key}` ({f.name}):")
        print(f"- imported: {', '.join(f'`{k}`' for k in f.imported) or '(none)'}")
        if f.not_imported:
            print(f"- not imported: {', '.join(f'`{k}`' for k in f.not_imported)}")
    for w in catalog.warnings:
        print(f"\nwarning: {w}", file=sys.stderr)
    return 0


def _find_product(args: argparse.Namespace) -> products.Product:
    resolved = settings.resolve(args.data_dir)
    catalog = products.load_catalog(resolved.products_dir)
    product = products.resolve(catalog, args.product)
    if SUPPORTED_LOCALE not in product.locales:
        have = ", ".join(product.locales) or "(unknown)"
        raise products.ProductError(
            f"{product.key} has no '{SUPPORTED_LOCALE}' content (locales: {have}); "
            "only English is supported for now"
        )
    return product


def _cmd_toc(args: argparse.Namespace) -> int:
    product = _find_product(args)
    root = toc.load_toc(product, SUPPORTED_LOCALE)
    if args.json:
        payload = {"product": product.key, "toc": toc.to_dict(root, args.depth)}
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    print(f"# {product.label} (`{product.key}`): table of contents\n")
    print(f"{toc.count(root) - 1} entries. Paths are relative to the product content folder.\n")
    print(toc.render_markdown(root, args.depth))
    return 0


def _cmd_show(args: argparse.Namespace) -> int:
    product = _find_product(args)
    topic = topics.read_topic(product, args.path)
    rendered = render.to_markdown(topic.html, topic.path)
    body, truncated = topics.truncate(rendered.body, args.offset, args.max_chars)
    if args.json:
        payload = {
            "product": product.key,
            "path": topic.path,
            "title": rendered.title,
            "offset": args.offset,
            "total_chars": len(rendered.body),
            "truncated": truncated,
            "markdown": body,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    print(f"<!-- product: {product.key} | path: {topic.path} -->\n")
    print(body.rstrip())
    if truncated:
        end = args.offset + len(body)
        print(
            f"\n[truncated: chars {args.offset}-{end} of {len(rendered.body)}. "
            f"Continue with: ibmdoc show {product.key} {topic.path} --offset {end}]"
        )
    return 0


def _cmd_search(args: argparse.Namespace) -> int:
    terms = [t.strip() for t in args.terms if t.strip()]
    if not terms:
        raise products.ProductError("give at least one search term")
    if args.limit < 1:
        raise products.ProductError("--limit must be 1 or more")
    if args.product:
        targets = [_find_product(argparse.Namespace(**{**vars(args), "product": args.product}))]
    else:
        resolved = settings.resolve(args.data_dir)
        catalog = products.load_catalog(resolved.products_dir)
        targets = [p for p in catalog.products if SUPPORTED_LOCALE in p.locales]
    hits: list[search.Hit] = []
    for product in targets:
        hits.extend(search.search_product(product, terms, args.any))
    ranked = search.rank(hits)
    shown = ranked[: args.limit]

    if args.json:
        payload = {
            "terms": terms,
            "mode": "any" if args.any else "all",
            "total_hits": len(ranked),
            "returned": len(shown),
            "hits": [
                {
                    "product": h.product,
                    "path": h.path,
                    "title": h.title,
                    "heading": h.heading,
                    "score": h.score,
                    "matched": h.matched,
                    "excerpt": h.excerpt,
                }
                for h in shown
            ],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    mode = "any of" if args.any else "all of"
    scope = ", ".join(p.key for p in targets) or "(no products)"
    print(f"# Search: {mode} {', '.join(repr(t) for t in terms)}\n")
    print(f"{len(ranked)} topics matched in {scope}; showing {len(shown)}.\n")
    for i, h in enumerate(shown, 1):
        print(f"{i}. **{h.title}** (`{h.product}`)")
        print(f"   - path: `{h.path}`")
        if h.heading and h.heading != h.title:
            print(f"   - section: {h.heading}")
        print(f"   - {h.excerpt}")
    if len(ranked) > len(shown):
        print(f"\n[{len(ranked) - len(shown)} more; raise --limit or refine the terms]")
    if shown:
        print("\nRead a topic with: ibmdoc show <product> <path>")
    return 0


def _cmd_install_skill(args: argparse.Namespace) -> int:
    home = Path.home()
    agents = skills.select_agents(args.target, home)
    if not agents:
        names = ", ".join(f"~/{a.marker_dir}" for a in skills.AGENTS)
        print(f"No coding agent folder found ({names}). Use --target to choose explicitly.")
        return 1
    results = skills.install(agents, home, args.dry_run)
    for r in results:
        print(f"{r.action:14} {r.agent.label}: {r.path}")
    if not args.dry_run:
        print("\nRestart the agent (or start a new session) if it does not list the skill yet.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ibmdoc",
        description="Read product manuals imported into IBM Documentation Offline.",
    )
    parser.add_argument("--version", action="version", version=f"ibmdoc {__version__}")
    parser.add_argument(
        "--data-dir",
        metavar="PATH",
        help=(
            "IBM Documentation Offline data folder "
            f"(overrides ${settings.ENV_VAR} and the config file)"
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_config = sub.add_parser("config", help="show the resolved data folder and where it came from")
    p_config.add_argument("--json", action="store_true", help="output JSON instead of Markdown")
    p_config.set_defaults(func=_cmd_config)

    p_products = sub.add_parser("products", help="list imported products")
    p_products.add_argument("--json", action="store_true", help="output JSON instead of Markdown")
    p_products.set_defaults(func=_cmd_products)

    p_toc = sub.add_parser("toc", help="show a product's table of contents")
    p_toc.add_argument("product", help="product key, URL key, or name (see 'ibmdoc products')")
    p_toc.add_argument(
        "--depth",
        type=int,
        metavar="N",
        help="show only N levels (1 = top level); deeper entries are summarized",
    )
    p_toc.add_argument("--json", action="store_true", help="output JSON instead of Markdown")
    p_toc.set_defaults(func=_cmd_toc)

    p_show = sub.add_parser("show", help="show one topic as Markdown")
    p_show.add_argument("product", help="product key, URL key, or name (see 'ibmdoc products')")
    p_show.add_argument("path", help="topic path relative to the product (as shown by toc)")
    p_show.add_argument(
        "--max-chars",
        type=int,
        default=DEFAULT_MAX_CHARS,
        metavar="N",
        help=f"maximum characters to print (default {DEFAULT_MAX_CHARS}; 0 = no limit)",
    )
    p_show.add_argument(
        "--offset", type=int, default=0, metavar="N", help="start at character N (for paging)"
    )
    p_show.add_argument("--json", action="store_true", help="output JSON instead of Markdown")
    p_show.set_defaults(func=_cmd_show)

    p_search = sub.add_parser(
        "search",
        help="full-text search (all terms must match; quote a phrase)",
        description=(
            "Search topic text. Each argument is one term (use quotes for a phrase). "
            "A topic must contain every term unless --any is given. Case-insensitive."
        ),
    )
    p_search.add_argument("terms", nargs="+", metavar="TERM", help="search term or phrase")
    p_search.add_argument(
        "-p",
        "--product",
        metavar="PRODUCT",
        help="limit to one product (key, URL key, or name); default: all imported products",
    )
    p_search.add_argument("--any", action="store_true", help="match topics containing any term")
    p_search.add_argument(
        "--limit", type=int, default=DEFAULT_LIMIT, metavar="N", help="max results (default 10)"
    )
    p_search.add_argument("--json", action="store_true", help="output JSON instead of Markdown")
    p_search.set_defaults(func=_cmd_search)

    p_skill = sub.add_parser(
        "install-skill",
        help="install the agent skill for Claude Code, Codex and IBM Bob",
        description=(
            "Copy the bundled SKILL.md into each agent's user-level skills folder: "
            "~/.claude/skills, ~/.agents/skills (Codex), ~/.bob/skills. By default only "
            "agents whose folder (~/.claude, ~/.codex, ~/.bob) exists are used. "
            "Re-run after upgrading ibmdoc to update the skill."
        ),
    )
    p_skill.add_argument(
        "--target",
        action="append",
        metavar="AGENT",
        help="claude, codex, bob, or all (repeatable); default: detected agents",
    )
    p_skill.add_argument("--dry-run", action="store_true", help="show what would be done")
    p_skill.set_defaults(func=_cmd_install_skill)
    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (
        settings.SettingsError,
        products.ProductError,
        toc.TocError,
        topics.TopicError,
        skills.SkillError,
    ) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
