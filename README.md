## 超メタフェスサークルチェックリスト

超メタフェスに参加するサークルの外部プロフィールを読み取り、X上の告知投稿から「お品書き」「超メタフェス」を含む投稿と画像を集めるための個人用チェック補助ツールです。

主な用途:

- サークル一覧ページから外部プロフィールURLを抽出する
- Xの公開投稿またはX API v2から、条件に合う告知投稿を収集する
- 投稿情報を JSON/CSV に保存し、画像をローカルに保存する
- 未送信の投稿画像を Discord Webhook に送る

### ライセンス

このリポジトリのソースコードは 0BSD ライセンスで公開しています。詳細は `LICENSE` を参照してください。

ただし、このツールで取得・保存される投稿本文、画像、プロフィール情報などの第三者コンテンツは、このリポジトリのライセンス対象ではありません。各コンテンツの権利者、各サービスの利用規約、イベントやコミュニティのルールに従って、利用者自身の責任で扱ってください。

このツールは個人のサークルチェック用途を想定しています。0BSD ライセンスはソースコードの利用、改変、再配布を妨げませんが、取得・保存した第三者コンテンツの再配布、転載、公開、商用利用などを許可するものではありません。

### セットアップ

このリポジトリは `uv` で実行します。`uv` は `mise.toml` で管理し、キャッシュはワークスペース内の `.uv-cache` を使います。

```bash
mise exec -- uv sync --extra browser
```

### 実行

サークル一覧の外部プロフィール抽出:

```bash
PYTHONPATH=src mise exec -- uv run python -m vrcmtg_collector.cli extract-creators --out-dir data
```

投稿収集:

```bash
PYTHONPATH=src mise exec -- uv run python -m vrcmtg_collector.cli collect-posts --profiles data/creators2026_profiles.json --out-dir data
```

既知の投稿URLを追加で読む場合:

```bash
PYTHONPATH=src mise exec -- uv run python -m vrcmtg_collector.cli collect-posts --profiles data/creators2026_profiles.json --out-dir data --seed-post-urls data/seed_post_urls.txt
```

既知の投稿URLだけを処理してプロフィール巡回を省く場合:

```bash
PYTHONPATH=src mise exec -- uv run python -m vrcmtg_collector.cli collect-posts --profiles data/creators2026_profiles.json --out-dir data --seed-post-urls data/seed_post_urls.txt --seed-only
```

`data/seed_post_urls.txt` は1行1URLです。

```text
https://x.com/jingo_1016/status/2055262712561840423
```

`collect-posts` で収集するもの:

- `extract-creators` が保存した `data/creators2026_profiles.json` を入力にします。
- 現状の収集対象は `platform` が `x` のプロフィールです。
- `X_BEARER_TOKEN` が環境変数にある場合は X API v2 で直近投稿を取得します。
- `X_BEARER_TOKEN` がない場合は、通常ブラウザで読める公開HTMLの範囲だけを試します。
- `--seed-post-urls` を指定した場合は、既知のX投稿URLを直接開いて解析します。
- 投稿本文に `お品書き` または `超メタフェス` を含み、かつ画像URLがある投稿だけを保存します。
- 保存先は `data/posts.json` と `data/posts.csv` です。
- 画像ダウンロード有効時は `data/images/<platform>/<account_id>/<post_id>/` に保存します。

Discord Webhookへ未送信の投稿画像を送る:

```bash
DISCORD_WEBHOOK_URL='https://discord.com/api/webhooks/...' \
PYTHONPATH=src mise exec -- uv run python -m vrcmtg_collector.cli send-discord \
  --posts data/posts.json \
  --state-db data/discord_sent.sqlite3
```

送信予定だけ確認する場合:

```bash
DISCORD_WEBHOOK_URL='https://discord.com/api/webhooks/...' \
PYTHONPATH=src mise exec -- uv run python -m vrcmtg_collector.cli send-discord --dry-run
```

`send-discord` は `posts.json` の `post_url` をキーにして、送信成功後だけ SQLite の `sent_posts` に記録します。Discord にはサークル名・スペース番号・アカウント・元投稿URLを embed 形式で送り、画像は同じメッセージに添付します。`--state-db` の SQLite ファイルと親ディレクトリは、通常送信時に存在しない場合は自動作成されます。`--dry-run` は Discord 送信も状態更新も行わないため、状態DBが存在しない場合でも作成しません。再実行時は記録済みの投稿を送信しません。

デフォルトは embed 形式です。以前のテキスト形式で送りたい場合は `--message-format text` を指定してください。

`local_image_paths` が空の投稿は送信しません。`collect-posts --no-download` で作った `posts.json` を送る場合は、先に画像ダウンロードありで再収集してください。

制限:

- Xのログイン済みCookieやブラウザプロファイルは使いません。
- X APIの権限、公開HTMLの表示可否、レート制限により、該当投稿があっても取得できない場合があります。
- 画像は個人のサークルチェック用途でのローカル保存を想定しています。再配布用の収集ではありません。

テスト:

```bash
mise exec -- uv run pytest -v
```

GitHub Actions でも pull request と push 時に同じ pytest を実行します。
