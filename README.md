## 超メタフェスサークルチェックリスト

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

制限:

- Xのログイン済みCookieやブラウザプロファイルは使いません。
- X APIの権限、公開HTMLの表示可否、レート制限により、該当投稿があっても取得できない場合があります。
- 画像は個人のサークルチェック用途でのローカル保存を想定しています。再配布用の収集ではありません。

テスト:

```bash
mise exec -- uv run pytest -v
```

GitHub Actions でも pull request と push 時に同じ pytest を実行します。
