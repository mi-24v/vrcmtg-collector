from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Literal, Protocol

import requests

MessageFormat = Literal["embed", "text"]


@dataclass(frozen=True)
class DiscordPost:
    circle_name: str
    space_no: str
    platform: str
    account_id: str
    post_url: str
    local_image_paths: list[str]


@dataclass(frozen=True)
class SendResult:
    sent: int
    skipped: int
    failed: int
    planned: int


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


def format_embed(post: DiscordPost) -> dict[str, str]:
    return {
        "title": f"{post.circle_name} / {post.space_no}",
        "description": f"{post.platform}: @{post.account_id}",
        "url": post.post_url,
    }


def build_payload(post: DiscordPost, message_format: MessageFormat) -> dict[str, object]:
    payload: dict[str, object] = {"allowed_mentions": {"parse": []}}
    if message_format == "text":
        payload["content"] = format_message(post)
    else:
        payload["embeds"] = [format_embed(post)]
    return payload


def filter_unsent_posts(
    posts: list[DiscordPost],
    has_sent: Callable[[str], bool] = lambda post_url: False,
) -> list[DiscordPost]:
    unsent: list[DiscordPost] = []
    seen: set[str] = set()
    for post in posts:
        if not post.post_url or post.post_url in seen:
            continue
        seen.add(post.post_url)
        if not has_sent(post.post_url):
            unsent.append(post)
    return unsent


class SentPostStore:
    def __init__(self, path: Path, initialize: bool = True) -> None:
        self.path = path
        if initialize:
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
            try:
                row = connection.execute(
                    "select 1 from sent_posts where post_url = ?",
                    (post_url,),
                ).fetchone()
            except sqlite3.OperationalError as exc:
                if "no such table" in str(exc):
                    return False
                raise
        return row is not None

    def sent_post_urls(self) -> set[str]:
        with self._connect() as connection:
            try:
                rows = connection.execute("select post_url from sent_posts").fetchall()
            except sqlite3.OperationalError as exc:
                if "no such table" in str(exc):
                    return set()
                raise
        return {row[0] for row in rows}

    def unsent_posts(self, posts: list[DiscordPost]) -> list[DiscordPost]:
        sent_urls = self.sent_post_urls()
        return filter_unsent_posts(posts, sent_urls.__contains__)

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


class DiscordClient(Protocol):
    def send_post(self, post: DiscordPost) -> str | None:
        ...


class DiscordWebhookClient:
    def __init__(self, webhook_url: str, *, message_format: MessageFormat = "embed") -> None:
        self.webhook_url = webhook_url
        self.message_format = message_format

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
                data={
                    "payload_json": json.dumps(
                        build_payload(post, self.message_format),
                        ensure_ascii=False,
                    )
                },
                files=files,
                headers={"User-Agent": "vrcmtg-collector/0.1"},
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
    if dry_run and not state_db_path.exists():
        store = None
        unsent = filter_unsent_posts(posts)
    else:
        store = SentPostStore(state_db_path, initialize=not dry_run)
        unsent = store.unsent_posts(posts)
    sent = 0
    failed = 0

    for post in unsent:
        if not post.local_image_paths:
            print(f"no local images for {post.post_url}")
            failed += 1
            continue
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
        except (OSError, requests.RequestException) as exc:
            print(f"failed to send {post.post_url}: {exc}")
            failed += 1
            continue
        assert store is not None
        store.mark_sent(post.post_url, message_id, post.local_image_paths)
        sent += 1

    return SendResult(
        sent=sent,
        skipped=len(posts) - len(unsent),
        failed=failed,
        planned=len(unsent),
    )
