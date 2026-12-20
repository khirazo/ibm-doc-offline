# ibmdoc

[English](README.md) | 日本語

IBM 製品のマニュアルを、オフラインでコマンドラインから読むためのツールです。
[IBM Documentation Offline](https://www.ibm.com/docs/en/offline) デスクトップアプリにインポートしたマニュアルを読みます。
コーディングエージェント(Claude Code、Codex、IBM Bob)がマニュアルを調べられるよう、スキルも付属しています。

- インポート済みの製品の一覧、目次の表示、全文検索ができます。
- トピックを Markdown で表示します(見出し、リスト、コードブロック、表、注記、リンク)。
- どのディレクトリからでも使え、アプリのデータは変更しません。
- Python の標準ライブラリだけを使います。

オンラインの IBM Docs のページは、自動化されたクライアントからは取得できないことがよくあります。このツールは、代わりにローカルのコピーを読みます。

## 必要なもの

- Python 3.11 以降
- [uv](https://docs.astral.sh/uv/)(インストールに使います。推奨)
- IBM Documentation Offline と、インポート済みの製品 1 つ以上
- Windows、macOS、Linux のいずれか。動作を確認しているのは、今のところ Windows だけです。

## インストール

このリポジトリを取得して、インストールします。

```sh
git clone https://github.com/khirazo/ibm-doc-offline.git
cd ibm-doc-offline
uv tool install .
```

uv のツール用フォルダー(既定では `~/.local/bin`)に `ibmdoc` コマンドが入ります。
コマンドが見つからない場合は、`uv tool update-shell` を実行し、ターミナルを開き直してください。

新しい版に更新するには、変更を取得して、インストールし直します。

```sh
git pull
uv tool install . --force
ibmdoc install-skill   # エージェント用のスキルを使っている場合は、これも更新する
```

## クイックスタート

```sh
ibmdoc config                       # データフォルダーが見つかるか確認する
ibmdoc products                     # インポート済みの製品を一覧する
ibmdoc search "load balancer" kmip  # 全製品を検索する
ibmdoc show SSACX68_2.1.x Planning-and-prerequisites/gcm-load-balancer-requirements.html
```

## コマンド

どのコマンドも、`--json` を付けると、Markdown の代わりに JSON を出力します。

| コマンド | 用途 |
|---|---|
| `ibmdoc config` | 使用中のデータフォルダー、その設定の出所、有効かどうかを表示する |
| `ibmdoc products` | インポート済みの製品を、製品キーと URL キー付きで一覧する |
| `ibmdoc toc <製品> [--depth N]` | 目次を表示する |
| `ibmdoc search <語> [<語> ...] [-p <製品>] [--any] [--limit N]` | 全文検索する |
| `ibmdoc show <製品> <パス> [--max-chars N] [--offset N]` | 1 つのトピックを Markdown で表示する |
| `ibmdoc install-skill [--target AGENT] [--dry-run]` | コーディングエージェント用のスキルを配置する |

### 製品の指定

製品は、次のいずれでも指定できます。

- 製品キー。例: `SSACX68_2.1.x`
- URL キー。オンライン版の URL で `/docs/<言語>/` の後に続く部分です。例: `quantum-safe-cm/2.1.x`
- 旧 URL キー。例: `guardium-cm/2.1.x`
- 製品名の一部(1 つの製品に絞れる場合)。例: `Guardium`

複数の製品に当てはまる場合(例: 複数の版がある製品ファミリーの名前)は、エラーになり、選べる製品キーが一覧されます。

### 検索

- 大文字と小文字は区別しません。
- 引数 1 つが 1 語です。フレーズは引用符で囲みます(例: `"load balancer"`)。
- 既定では、すべての語を含むトピックだけを返します。`--any` を付けると、どれか 1 語を含むトピックも返します。
- 結果は順位付けされます。タイトル、見出し、パスに一致すると、本文での一致より高く評価されます。各結果には、最もよく一致した節と抜粋が付きます。
- `-p` を付けなければ、インポート済みのすべての製品を検索します。

同じ内容のトピックが複数のパスにあることがあり、検索結果に似た結果が並ぶ場合があります。

### トピックを読む

- `<パス>` には、`search` や `toc` が表示する `path`(製品からの相対パス)を指定します。
- 長いトピックは、20,000 文字で、改行の位置で切ります。最後の行に、続きを読むコマンド(`--offset N`)が表示されます。全文を表示するには `--max-chars 0` を指定します。
- 他のトピックへのリンクは、`ibmdoc show` にそのまま渡せるパスに書き換えます。外部リンクは URL のままです。
- 画像は `[image: キャプション] (パス)` と表示します。画像の内容は読みません。

## データフォルダーの設定

`ibmdoc` は、IBM Documentation Offline のデータフォルダーを使います。
アプリで **Products > Get user data location** を選ぶと、フォルダーの場所が表示されます。
表示されたフォルダーをそのまま使ってください。`products` を付け足す必要はありません。

設定は次の順に確認され、最初に設定されているものが使われます。

1. コマンドラインのオプション `--data-dir <パス>`
2. 環境変数 `IBMDOC_DATA_DIR`
3. 設定ファイルの `data_dir`
4. OS ごとの既定の場所

設定されている値が正しくない場所を指している場合は、エラーで止まります。次の候補には切り替えません。

設定ファイルの場所:

| OS | パス |
|---|---|
| Windows | `%APPDATA%\ibmdoc\config.toml` |
| macOS、Linux | `~/.config/ibmdoc/config.toml`(または `$XDG_CONFIG_HOME/ibmdoc/config.toml`) |

```toml
# config.toml
data_dir = "C:/Users/<user>/AppData/Roaming/IBM Documentation Offline"
```

TOML では、バックスラッシュはエスケープの始まりになります。`/` を使うか、`'C:\Users\<user>\...'` のように単一引用符のリテラル文字列にしてください。

既定の場所:

| OS | 既定の場所 |
|---|---|
| Windows | `%APPDATA%\IBM Documentation Offline` |
| macOS | `~/Library/Application Support/IBM Documentation Offline` |
| Linux | `~/.config/IBM Documentation Offline` |

macOS と Linux の既定の場所は、Electron アプリの一般的なデータの置き場所から推定したもので、確認はしていません。
`ibmdoc config` で問題が出る場合は、アプリが表示するフォルダーを設定してください。

## コーディングエージェントでの利用

`ibmdoc install-skill` は、`ibm-docs` というスキルを配置します。これは、エージェントに `ibmdoc` の使い方を伝えるものです。
同じ `SKILL.md` を、各エージェントのユーザーレベルのスキル用フォルダーにコピーします。

| エージェント | スキルのフォルダー |
|---|---|
| Claude Code | `~/.claude/skills/ibm-docs/` |
| Codex | `~/.agents/skills/ibm-docs/` |
| IBM Bob | `~/.bob/skills/ibm-docs/` |

```sh
ibmdoc install-skill --dry-run    # 書き込む内容を表示するだけにする
ibmdoc install-skill              # この PC で見つかったエージェントに配置する
ibmdoc install-skill --target all # 3 つすべてに配置する
```

- 既定では、ホームにエージェントのフォルダー(`~/.claude`、`~/.codex`、`~/.bob`)があるエージェントだけに配置します。`--target` で配置先を選べます。
- 書き込むのは `ibm-docs/SKILL.md` だけです。スキルが更新されていなければ、再実行しても何も変わりません。
- 配置した後は、エージェントで新しいセッションを始めてください。
- IBM Bob は、自動承認を設定していない場合、スキルを使う前に承認を求めます。
- スキルを削除するには、`ibm-docs` フォルダーを削除します。

スキルを配置したら、インポート済みの製品について、エージェントに質問してください。
エージェントがマニュアルを検索し、見つけたトピックを読みます。
マニュアルは英語です。スキルは、他の言語の質問を英語の検索語に直すよう、エージェントに指示しています。

## 制約

- 読み取り専用です。アプリのデータは変更しません。
- 英語のコンテンツにのみ対応しています。
- 結合セル(`rowspan`、`colspan`)を含む表は、レイアウトが崩れます。セルの文字は失われません。
- 検索用のインデックスはありません。検索のたびに全トピックを走査します。数百トピックで約 1 秒です。

## 開発

```sh
uv run --with pytest python -m pytest   # テストを実行する
ruff check .                            # lint
ruff format .                           # 整形
uv tool install --editable . --force    # 作業中のコードを ibmdoc コマンドとして入れる
```

コードは `src/ibmdoc/` にあり、スキルのソースは `src/ibmdoc/skill/SKILL.md` です。
