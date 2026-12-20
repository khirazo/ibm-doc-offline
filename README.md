# ibmdoc

English | [日本語](README.ja.md)

Read IBM product manuals from the command line, offline. `ibmdoc` works with the
manuals that you import into the
[IBM Documentation Offline](https://www.ibm.com/docs/en/offline) desktop app. It also
ships a skill so that coding agents (Claude Code, Codex, IBM Bob) can look things up in
those manuals.

- Lists imported products, shows tables of contents, and searches the full text.
- Renders topics as Markdown (headings, lists, code blocks, tables, notes, links).
- Works from any directory and never modifies the app's data.
- Uses only the Python standard library.

Online IBM Docs pages are often unreachable for automated clients. This tool reads the
local copy instead.

## Requirements

- Python 3.11 or later
- [uv](https://docs.astral.sh/uv/) (recommended for installation)
- IBM Documentation Offline, with at least one product imported
- Windows, macOS or Linux. Only Windows has been tested so far.

## Installation

Install it from a checkout of this repository:

```sh
git clone https://github.com/khirazo/ibm-doc-offline.git
cd ibm-doc-offline
uv tool install .
```

This puts an `ibmdoc` command in uv's tool folder (`~/.local/bin` by default). If the
command is not found, run `uv tool update-shell` and open a new terminal.

To update to a newer version, pull the changes and reinstall:

```sh
git pull
uv tool install . --force
ibmdoc install-skill   # refresh the agent skill, if you use it
```

## Quick start

```sh
ibmdoc config                       # check that the data folder is found
ibmdoc products                     # list imported products
ibmdoc search "load balancer" kmip  # search all products
ibmdoc show SSACX68_2.1.x Planning-and-prerequisites/gcm-load-balancer-requirements.html
```

## Commands

Add `--json` to any command to get JSON instead of Markdown.

| Command | Purpose |
|---|---|
| `ibmdoc config` | Show the data folder in use, where the setting came from, and whether it is valid |
| `ibmdoc products` | List imported products with their keys and URL keys |
| `ibmdoc toc <product> [--depth N]` | Show the table of contents |
| `ibmdoc search <term> [<term> ...] [-p <product>] [--any] [--limit N]` | Search the full text |
| `ibmdoc show <product> <path> [--max-chars N] [--offset N]` | Show one topic as Markdown |
| `ibmdoc install-skill [--target AGENT] [--dry-run]` | Install the coding-agent skill |

### Naming a product

You can refer to a product by any of these:

- Product key, for example `SSACX68_2.1.x`
- URL key, the part of the online docs URL after `/docs/<lang>/`, for example
  `quantum-safe-cm/2.1.x`
- Old URL key, for example `guardium-cm/2.1.x`
- A unique part of the product name, for example `Guardium`

If a name matches several products (for example a product family that has several
versions), `ibmdoc` fails and lists the keys to choose from.

### Searching

- Search is case-insensitive.
- Each argument is one term. Quote a phrase: `"load balancer"`.
- By default every term must appear in a topic. Use `--any` to match topics that
  contain at least one term.
- Results are ranked: matches in the title, headings and path count more than matches
  in the body. Each result shows the best-matching section and an excerpt.
- Without `-p`, all imported products are searched.

Some topics appear under more than one path with the same content, so a search can
return near-duplicate results.

### Reading a topic

- `<path>` is the `path` shown by `search` or `toc`, relative to the product.
- Long topics are cut at 20,000 characters, at a line break. The last line shows the
  command to read the next part (`--offset N`). Use `--max-chars 0` to print everything.
- Links to other topics are rewritten as paths that you can pass to `ibmdoc show`.
  External links keep their URLs.
- Images are shown as `[image: caption] (path)`. Image content is not read.

## Configuring the data folder

`ibmdoc` needs the data folder of IBM Documentation Offline. To find it, open the app
and choose **Products > Get user data location**. Use that folder as it is; do not add
`products` to it.

Settings are checked in this order. The first one that is set is used.

1. The command-line option `--data-dir <path>`
2. The environment variable `IBMDOC_DATA_DIR`
3. `data_dir` in the config file
4. The default location for your platform

If a setting is present but points to the wrong place, `ibmdoc` stops with an error.
It does not fall back to the next setting.

Config file location:

| Platform | Path |
|---|---|
| Windows | `%APPDATA%\ibmdoc\config.toml` |
| macOS and Linux | `~/.config/ibmdoc/config.toml` (or `$XDG_CONFIG_HOME/ibmdoc/config.toml`) |

```toml
# config.toml
data_dir = "C:/Users/<user>/AppData/Roaming/IBM Documentation Offline"
```

In TOML, a backslash starts an escape sequence. Use forward slashes, or a literal string
in single quotes such as `'C:\Users\<user>\...'`.

Default locations:

| Platform | Default |
|---|---|
| Windows | `%APPDATA%\IBM Documentation Offline` |
| macOS | `~/Library/Application Support/IBM Documentation Offline` |
| Linux | `~/.config/IBM Documentation Offline` |

The macOS and Linux defaults are inferred from how Electron apps usually store data and
have not been checked. If `ibmdoc config` reports a problem, set the folder that the app
shows.

## Using with coding agents

`ibmdoc install-skill` installs a skill named `ibm-docs` that tells an agent how to use
`ibmdoc`. The same `SKILL.md` is copied to each agent's user-level skills folder:

| Agent | Skill folder |
|---|---|
| Claude Code | `~/.claude/skills/ibm-docs/` |
| Codex | `~/.agents/skills/ibm-docs/` |
| IBM Bob | `~/.bob/skills/ibm-docs/` |

```sh
ibmdoc install-skill --dry-run    # show what would be written
ibmdoc install-skill              # install for the agents found on this machine
ibmdoc install-skill --target all # install for all three
```

- By default the skill is installed only for agents whose home folder (`~/.claude`,
  `~/.codex`, `~/.bob`) exists. Use `--target` to choose.
- The command writes only `ibm-docs/SKILL.md`. Running it again changes nothing unless
  the skill has been updated.
- Start a new agent session after installing.
- IBM Bob asks for approval before using a skill, unless you set it to approve
  automatically.
- To remove the skill, delete the `ibm-docs` folder.

Once the skill is installed, ask the agent a question about an imported product. The
agent searches the manual and reads the topics it finds. The manuals are in English; the
skill tells the agent to translate questions in other languages into English search
terms.

## Limitations

- Read-only. `ibmdoc` never changes the app's data.
- Only English content is supported.
- Tables with merged cells (`rowspan`, `colspan`) lose their layout; the cell text is
  kept.
- There is no search index: every search scans all topics. This takes about a second
  for a few hundred topics.

## Development

```sh
uv run --with pytest python -m pytest   # run the tests
ruff check .                            # lint
ruff format .                           # format
uv tool install --editable . --force    # install the working copy as the ibmdoc command
```

The code lives in `src/ibmdoc/`, and the skill's source is `src/ibmdoc/skill/SKILL.md`.
