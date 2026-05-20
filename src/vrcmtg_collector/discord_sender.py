from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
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
