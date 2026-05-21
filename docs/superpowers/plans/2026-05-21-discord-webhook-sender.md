# Discord Webhook Sender Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a `send-discord` CLI command that sends unsent collected post images and source URLs to Discord through a webhook.

**Architecture:** Keep collection and Discord sending separate. Add a focused `discord_sender.py` module that loads `posts.json`, tracks sent posts in SQLite, builds Discord messages, and sends through a small webhook client boundary that can later be replaced by a Bot Token client.

**Tech Stack:** Python 3.11 standard library (`json`, `sqlite3`, `datetime`, `pathlib`), existing `requests` dependency, existing argparse CLI, pytest with monkeypatch/tmp_path.

---

## File Structure

- Create `src/vrcmtg_collector/discord_sender.py`
  - Defines `DiscordPost`, `DiscordWebhookClient`, SQLite sent-state helpers, post loading, message formatting, and `send_unsent_posts`.
- Modify `src/vrcmtg_collector/cli.py`
  - Adds the `send-discord` subcommand and wires it to `send_unsent_posts`.
- Create `tests/test_discord_sender.py`
  - Unit tests for post loading, SQLite state, dry-run, missing images, successful send recording, and message content.
- Modify `README.md`
  - Documents `send-discord`, `DISCORD_WEBHOOK_URL`, SQLite state creation, and dry-run.

### Task 1: Post Loading And Message Formatting

**Files:**
- Create: `src/vrcmtg_collector/discord_sender.py`
- Test: `tests/test_discord_sender.py`

- [ ] **Step 1: Write failing tests for loading posts and formatting content**

Add `tests/test_discord_sender.py`:

```python
import json

from vrcmtg_collector.discord_sender import format_message, load_posts


def write_posts(path, rows):
    path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")


def test_load_posts_splits_local_image_paths(tmp_path):
    posts_path = tmp_path / "posts.json"
    write_posts(
        posts_path,
        [
            {
                "circle_name": "Circle A",
                "space_no": "A-01",
                "platform": "x",
                "account_id": "example",
                "post_url": "https://x.com/example/status/1",
                "local_image_paths": "data/images/x/example/1/1.jpg|data/images/x/example/1/2.jpg",
            }
        ],
    )

    posts = load_posts(posts_path)

    assert len(posts) == 1
    assert posts[0].circle_name == "Circle A"
    assert posts[0].space_no == "A-01"
    assert posts[0].account_id == "example"
    assert posts[0].post_url == "https://x.com/example/status/1"
    assert posts[0].local_image_paths == [
        "data/images/x/example/1/1.jpg",
        "data/images/x/example/1/2.jpg",
    ]


def test_format_message_includes_metadata_and_source_url():
    post = load_posts_from_rows(
        [
            {
                "circle_name": "Circle A",
                "space_no": "A-01",
                "platform": "x",
                "account_id": "example",
                "post_url": "https://x.com/example/status/1",
                "local_image_paths": "data/images/x/example/1/1.jpg",
            }
        ]
    )[0]

    assert format_message(post) == (
        "Circle A / A-01\n"
        "x: @example\n"
        "https://x.com/example/status/1"
    )
```

The second test uses a helper that will be added in Step 3.

- [ ] **Step 2: Run the tests to verify they fail**

Run:

```bash
PYTHONPATH=src mise exec -- uv run pytest tests/test_discord_sender.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'vrcmtg_collector.discord_sender'`.

- [ ] **Step 3: Implement post loading and message formatting**

Create `src/vrcmtg_collector/discord_sender.py`:

```python
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DiscordPost:
    circle_name: str
    space_no: str
    platform: str
    account_id: str
    post_url: str
    local_image_paths: list[str]


def split_paths(value: str) -> list[str]:
    return [item for item in value.split("|") if item]


def load_posts_from_rows(rows: list[dict[str, str]]) -> list[DiscordPost]:
    posts: list[DiscordPost] = []
    for row in rows:
        posts.append(
            DiscordPost(
                circle_name=row.get("circle_name", ""),
                space_no=row.get("space_no", ""),
                platform=row.get("platform", ""),
                account_id=row.get("account_id", ""),
                post_url=row.get("post_url", ""),
                local_image_paths=split_paths(row.get("local_image_paths", "")),
            )
        )
    return posts


def load_posts(path: Path) -> list[DiscordPost]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    return load_posts_from_rows(rows)


def format_message(post: DiscordPost) -> str:
    return "\n".join(
        [
            f"{post.circle_name} / {post.space_no}",
            f"{post.platform}: @{post.account_id}",
            post.post_url,
        ]
    )
```

Update `tests/test_discord_sender.py` imports:

```python
from vrcmtg_collector.discord_sender import format_message, load_posts, load_posts_from_rows
```

- [ ] **Step 4: Run the tests to verify they pass**

Run:

```bash
PYTHONPATH=src mise exec -- uv run pytest tests/test_discord_sender.py -v
```

Expected: PASS for the 2 tests in `tests/test_discord_sender.py`.

- [ ] **Step 5: Commit**

Run:

```bash
git add src/vrcmtg_collector/discord_sender.py tests/test_discord_sender.py
git commit -m "feat: load discord sender posts" -m "Co-authored-by: Codex <noreply@openai.com>"
```

### Task 2: SQLite Sent-State Tracking

**Files:**
- Modify: `src/vrcmtg_collector/discord_sender.py`
- Test: `tests/test_discord_sender.py`

- [ ] **Step 1: Write failing tests for SQLite state**

Append to `tests/test_discord_sender.py`:

```python
from vrcmtg_collector.discord_sender import SentPostStore


def test_sent_post_store_creates_db_and_tracks_urls(tmp_path):
    db_path = tmp_path / "nested" / "discord_sent.sqlite3"
    store = SentPostStore(db_path)
    post_url = "https://x.com/example/status/1"

    assert not store.has_sent(post_url)

    store.mark_sent(
        post_url=post_url,
        message_id="12345",
        image_paths=["data/images/x/example/1/1.jpg"],
    )

    assert db_path.exists()
    assert store.has_sent(post_url)


def test_unsent_posts_filters_already_sent_urls(tmp_path):
    db_path = tmp_path / "discord_sent.sqlite3"
    store = SentPostStore(db_path)
    store.mark_sent(
        post_url="https://x.com/example/status/1",
        message_id="12345",
        image_paths=["data/images/x/example/1/1.jpg"],
    )
    posts = load_posts_from_rows(
        [
            {
                "circle_name": "Circle A",
                "space_no": "A-01",
                "platform": "x",
                "account_id": "example",
                "post_url": "https://x.com/example/status/1",
                "local_image_paths": "data/images/x/example/1/1.jpg",
            },
            {
                "circle_name": "Circle B",
                "space_no": "B-02",
                "platform": "x",
                "account_id": "sample",
                "post_url": "https://x.com/sample/status/2",
                "local_image_paths": "data/images/x/sample/2/1.jpg",
            },
        ]
    )

    unsent = store.unsent_posts(posts)

    assert [post.post_url for post in unsent] == ["https://x.com/sample/status/2"]
```

- [ ] **Step 2: Run the tests to verify they fail**

Run:

```bash
PYTHONPATH=src mise exec -- uv run pytest tests/test_discord_sender.py -v
```

Expected: FAIL with `ImportError` or `AttributeError` for `SentPostStore`.

- [ ] **Step 3: Implement SQLite sent-state store**

Add to `src/vrcmtg_collector/discord_sender.py`:

```python
import sqlite3
from datetime import datetime, timezone
```

Add after `format_message`:

```python
class SentPostStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                create table if not exists sent_posts (
                  post_url text primary key,
                  sent_at text not null,
                  message_id text,
                  image_paths text not null
                )
                """
            )

    def has_sent(self, post_url: str) -> bool:
        with self._connect() as connection:
            row = connection.execute(
                "select 1 from sent_posts where post_url = ?",
                (post_url,),
            ).fetchone()
        return row is not None

    def unsent_posts(self, posts: list[DiscordPost]) -> list[DiscordPost]:
        return [post for post in posts if post.post_url and not self.has_sent(post.post_url)]

    def mark_sent(self, post_url: str, message_id: str | None, image_paths: list[str]) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                insert into sent_posts (post_url, sent_at, message_id, image_paths)
                values (?, ?, ?, ?)
                on conflict(post_url) do update set
                  sent_at = excluded.sent_at,
                  message_id = excluded.message_id,
                  image_paths = excluded.image_paths
                """,
                (
                    post_url,
                    datetime.now(timezone.utc).isoformat(),
                    message_id,
                    json.dumps(image_paths, ensure_ascii=False),
                ),
            )
```

- [ ] **Step 4: Run the tests to verify they pass**

Run:

```bash
PYTHONPATH=src mise exec -- uv run pytest tests/test_discord_sender.py -v
```

Expected: PASS for the 4 tests in `tests/test_discord_sender.py`.

- [ ] **Step 5: Commit**

Run:

```bash
git add src/vrcmtg_collector/discord_sender.py tests/test_discord_sender.py
git commit -m "feat: track sent discord posts" -m "Co-authored-by: Codex <noreply@openai.com>"
```

### Task 3: Webhook Client And Send Orchestration

**Files:**
- Modify: `src/vrcmtg_collector/discord_sender.py`
- Test: `tests/test_discord_sender.py`

- [ ] **Step 1: Write failing tests for dry-run, missing images, and successful sends**

Append to `tests/test_discord_sender.py`:

```python
from vrcmtg_collector.discord_sender import SendResult, send_unsent_posts


class FakeClient:
    def __init__(self):
        self.calls = []

    def send_post(self, post):
        self.calls.append(post)
        return "message-1"


def test_send_unsent_posts_dry_run_does_not_call_client_or_update_state(tmp_path):
    image_path = tmp_path / "1.jpg"
    image_path.write_bytes(b"image")
    posts_path = tmp_path / "posts.json"
    write_posts(
        posts_path,
        [
            {
                "circle_name": "Circle A",
                "space_no": "A-01",
                "platform": "x",
                "account_id": "example",
                "post_url": "https://x.com/example/status/1",
                "local_image_paths": str(image_path),
            }
        ],
    )
    db_path = tmp_path / "discord_sent.sqlite3"
    client = FakeClient()

    result = send_unsent_posts(posts_path, db_path, client, dry_run=True)

    assert result == SendResult(sent=0, skipped=0, failed=0, planned=1)
    assert client.calls == []
    assert not SentPostStore(db_path).has_sent("https://x.com/example/status/1")


def test_send_unsent_posts_skips_missing_images_without_recording(tmp_path):
    posts_path = tmp_path / "posts.json"
    missing_image = tmp_path / "missing.jpg"
    write_posts(
        posts_path,
        [
            {
                "circle_name": "Circle A",
                "space_no": "A-01",
                "platform": "x",
                "account_id": "example",
                "post_url": "https://x.com/example/status/1",
                "local_image_paths": str(missing_image),
            }
        ],
    )
    db_path = tmp_path / "discord_sent.sqlite3"
    client = FakeClient()

    result = send_unsent_posts(posts_path, db_path, client)

    assert result == SendResult(sent=0, skipped=0, failed=1, planned=1)
    assert client.calls == []
    assert not SentPostStore(db_path).has_sent("https://x.com/example/status/1")


def test_send_unsent_posts_records_success_after_client_returns_message_id(tmp_path):
    image_path = tmp_path / "1.jpg"
    image_path.write_bytes(b"image")
    posts_path = tmp_path / "posts.json"
    write_posts(
        posts_path,
        [
            {
                "circle_name": "Circle A",
                "space_no": "A-01",
                "platform": "x",
                "account_id": "example",
                "post_url": "https://x.com/example/status/1",
                "local_image_paths": str(image_path),
            }
        ],
    )
    db_path = tmp_path / "discord_sent.sqlite3"
    client = FakeClient()

    result = send_unsent_posts(posts_path, db_path, client)

    assert result == SendResult(sent=1, skipped=0, failed=0, planned=1)
    assert [post.post_url for post in client.calls] == ["https://x.com/example/status/1"]
    assert SentPostStore(db_path).has_sent("https://x.com/example/status/1")
```

- [ ] **Step 2: Run the tests to verify they fail**

Run:

```bash
PYTHONPATH=src mise exec -- uv run pytest tests/test_discord_sender.py -v
```

Expected: FAIL because `SendResult` and `send_unsent_posts` do not exist.

- [ ] **Step 3: Implement webhook client and send orchestration**

Add to the existing imports in `src/vrcmtg_collector/discord_sender.py`:

```python
from typing import Protocol

import requests
```

Add after `DiscordPost`:

```python
@dataclass(frozen=True)
class SendResult:
    sent: int
    skipped: int
    failed: int
    planned: int
```

Add after `SentPostStore`:

```python
class DiscordClient(Protocol):
    def send_post(self, post: DiscordPost) -> str | None:
        ...


class DiscordWebhookClient:
    def __init__(self, webhook_url: str) -> None:
        self.webhook_url = webhook_url

    def send_post(self, post: DiscordPost) -> str | None:
        files = []
        handles = []
        try:
            for index, image_path in enumerate(post.local_image_paths, start=1):
                path = Path(image_path)
                handle = path.open("rb")
                handles.append(handle)
                files.append((f"files[{index - 1}]", (path.name, handle)))
            response = requests.post(
                self.webhook_url,
                params={"wait": "true"},
                data={"payload_json": json.dumps({"content": format_message(post)}, ensure_ascii=False)},
                files=files,
                timeout=30,
            )
            response.raise_for_status()
            if response.content:
                payload = response.json()
                return payload.get("id")
            return None
        finally:
            for handle in handles:
                handle.close()


def missing_image_paths(post: DiscordPost) -> list[str]:
    return [image_path for image_path in post.local_image_paths if not Path(image_path).is_file()]


def send_unsent_posts(
    posts_path: Path,
    state_db_path: Path,
    client: DiscordClient,
    dry_run: bool = False,
) -> SendResult:
    posts = load_posts(posts_path)
    store = SentPostStore(state_db_path)
    unsent = store.unsent_posts(posts)
    sent = 0
    failed = 0

    for post in unsent:
        missing_paths = missing_image_paths(post)
        if missing_paths:
            print(f"missing images for {post.post_url}: {', '.join(missing_paths)}")
            failed += 1
            continue
        if dry_run:
            print(f"would send {post.post_url}")
            continue
        try:
            message_id = client.send_post(post)
        except requests.RequestException as exc:
            print(f"failed to send {post.post_url}: {exc}")
            failed += 1
            continue
        store.mark_sent(post.post_url, message_id, post.local_image_paths)
        sent += 1

    return SendResult(
        sent=sent,
        skipped=len(posts) - len(unsent),
        failed=failed,
        planned=len(unsent),
    )
```

- [ ] **Step 4: Run the tests to verify they pass**

Run:

```bash
PYTHONPATH=src mise exec -- uv run pytest tests/test_discord_sender.py -v
```

Expected: PASS for the 7 tests in `tests/test_discord_sender.py`.

- [ ] **Step 5: Commit**

Run:

```bash
git add src/vrcmtg_collector/discord_sender.py tests/test_discord_sender.py
git commit -m "feat: send collected posts to discord webhook" -m "Co-authored-by: Codex <noreply@openai.com>"
```

### Task 4: CLI Integration

**Files:**
- Modify: `src/vrcmtg_collector/cli.py`
- Test: `tests/test_discord_sender.py`

- [ ] **Step 1: Write failing CLI parser test**

Append to `tests/test_discord_sender.py`:

```python
from pathlib import Path

from vrcmtg_collector.cli import build_parser


def test_send_discord_parser_defaults():
    args = build_parser().parse_args(["send-discord"])

    assert args.command == "send-discord"
    assert args.posts == Path("data/posts.json")
    assert args.state_db == Path("data/discord_sent.sqlite3")
    assert not args.dry_run
```

- [ ] **Step 2: Run the test to verify it fails**

Run:

```bash
PYTHONPATH=src mise exec -- uv run pytest tests/test_discord_sender.py::test_send_discord_parser_defaults -v
```

Expected: FAIL because `send-discord` is not a valid subcommand.

- [ ] **Step 3: Add CLI command and environment handling**

Modify `src/vrcmtg_collector/cli.py` imports:

```python
import argparse
import os
from pathlib import Path

from .collect_posts import collect_and_save
from .discord_sender import DiscordWebhookClient, send_unsent_posts
from .extract_creators import extract_and_save
```

Add this parser block before `return parser`:

```python
    send_discord = subcommands.add_parser("send-discord")
    send_discord.add_argument("--posts", type=Path, default=Path("data/posts.json"))
    send_discord.add_argument("--state-db", type=Path, default=Path("data/discord_sent.sqlite3"))
    send_discord.add_argument("--dry-run", action="store_true")
```

Add this branch in `main()` after the `collect-posts` branch:

```python
    elif args.command == "send-discord":
        webhook_url = os.environ.get("DISCORD_WEBHOOK_URL")
        if not webhook_url:
            raise SystemExit("DISCORD_WEBHOOK_URL is required")
        result = send_unsent_posts(
            args.posts,
            args.state_db,
            DiscordWebhookClient(webhook_url),
            dry_run=args.dry_run,
        )
        print(
            "discord send complete: "
            f"planned={result.planned} sent={result.sent} "
            f"skipped={result.skipped} failed={result.failed}"
        )
```

- [ ] **Step 4: Run parser and sender tests**

Run:

```bash
PYTHONPATH=src mise exec -- uv run pytest tests/test_discord_sender.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

Run:

```bash
git add src/vrcmtg_collector/cli.py tests/test_discord_sender.py
git commit -m "feat: add send-discord cli" -m "Co-authored-by: Codex <noreply@openai.com>"
```

### Task 5: README And Full Verification

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Add README usage**

Add after the `collect-posts` section in `README.md`:

````markdown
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

`send-discord` は `posts.json` の `post_url` をキーにして、送信成功後だけ SQLite の `sent_posts` に記録します。`--state-db` の SQLite ファイルと親ディレクトリは、存在しない場合に自動作成されます。再実行時は記録済みの投稿を送信しません。
````

- [ ] **Step 2: Run full test suite**

Run:

```bash
PYTHONPATH=src mise exec -- uv run pytest -v
```

Expected: PASS for all tests.

- [ ] **Step 3: Run dry-run CLI smoke test**

Create a tiny posts file and image in a temp directory with shell commands or by using existing fixtures, then run:

```bash
DISCORD_WEBHOOK_URL='https://discord.example.invalid/webhook' \
PYTHONPATH=src mise exec -- uv run python -m vrcmtg_collector.cli send-discord \
  --posts /tmp/vrcmtg-discord-smoke/posts.json \
  --state-db /tmp/vrcmtg-discord-smoke/state/discord_sent.sqlite3 \
  --dry-run
```

Expected: command exits 0 and prints `would send ...` plus `discord send complete: planned=1 sent=0 skipped=0 failed=0`.

- [ ] **Step 4: Commit docs**

Run:

```bash
git add README.md
git commit -m "docs: document discord webhook sender" -m "Co-authored-by: Codex <noreply@openai.com>"
```

- [ ] **Step 5: Final status check**

Run:

```bash
git status --short
```

Expected: no uncommitted files from this implementation.

## Self-Review

- Spec coverage: The plan implements `send-discord`, `DISCORD_WEBHOOK_URL`, SQLite state with auto-created parent directory, one post per message, all local images attached, `wait=true` message id recording, dry-run, per-post missing-image failures, and a transport boundary for future Bot Token support.
- Placeholder scan: No deferred implementation placeholders are intentionally left in the plan.
- Type consistency: `DiscordPost`, `SentPostStore`, `DiscordWebhookClient`, `SendResult`, and `send_unsent_posts` are introduced before use in later tasks.
