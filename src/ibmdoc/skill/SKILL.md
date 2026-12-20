---
name: ibm-docs
description: Look up IBM product documentation that is installed offline in IBM Documentation Offline, using the `ibmdoc` command. Use when the user asks about an IBM product's installation, configuration, APIs, release notes, troubleshooting or concepts and the manual may be available locally (for example IBM Quantum Safe Cryptography Manager / Guardium Cryptography Manager), or asks to search, read or list IBM manuals. Prefer this over fetching ibm.com/docs, which blocks automated clients. Manuals are English; translate Japanese questions into English search terms.
---

# IBM Documentation (offline) via `ibmdoc`

`ibmdoc` reads the product manuals imported into the IBM Documentation Offline app.
It is read-only and works from any directory. Output is Markdown (add `--json` for JSON).
The manuals are in English only.

## Workflow

1. **See what is available**: `ibmdoc products`
   Lists imported products with their key (e.g. `SSACX68_2.1.x`), URL key
   (`quantum-safe-cm/2.1.x`), and old URL keys. A product can be named by key, URL key,
   old URL key, or a unique part of its name. A family name with several versions
   (e.g. `guardium-cm`) is ambiguous: the error lists the exact keys to choose from.
2. **Find topics**: `ibmdoc search <term> [<term> ...] [-p <product>]`
   - Every term must appear in a topic; add `--any` for "any term".
   - Quote a phrase: `ibmdoc search "load balancer" kmip`.
   - Use English terms, product vocabulary, and distinctive words (option names, error text).
   - Results show title, `path`, best-matching section, and an excerpt. Default 10 results;
     raise with `--limit N`.
   - Without `-p`, all products are searched. The same topic can appear under several
     paths or products (versions); check the product key shown with each result.
3. **Read a topic**: `ibmdoc show <product> <path>`
   - `<path>` is the `path` from search or toc results.
   - Long topics are cut at 20000 characters; the last line gives the exact command to
     continue (`--offset N`). Use `--max-chars N` to change the size (0 = no limit).
   - Links in the output such as `[text](Installing/foo.html)` are paths you can pass
     directly to `ibmdoc show <product> <path>`. External links are full URLs.
4. **Browse structure**: `ibmdoc toc <product> [--depth N]`
   `--depth 1` gives the top-level chapters with `[+N below]` counts; increase it to drill
   down.

## Tips

- Pass `-p <product>` once you know the version; versions differ in behavior and wording.
- Prefer `search` then `show` over reading `toc` for the whole manual.
- Cite the product key, version, and topic title when answering from these manuals.
- Do not guess product details that the manual does not state; say so if a search finds nothing.

## Setup and troubleshooting

- `ibmdoc config` shows which data folder is used and why, and whether it is valid.
- If the folder is wrong or missing, ask the user for the path shown in the app under
  Products > Get user data location, and set it with the `IBMDOC_DATA_DIR` environment
  variable, `--data-dir <path>`, or `data_dir = "..."` in the config file that
  `ibmdoc config` prints.
- If the command is not found, ibmdoc is not installed: from a checkout of the ibm-doc-offline
  repository run `uv tool install .` (add `uv tool update-shell` if `~/.local/bin` is not on PATH).
- A product that should be listed but is missing was not imported in the app yet.
