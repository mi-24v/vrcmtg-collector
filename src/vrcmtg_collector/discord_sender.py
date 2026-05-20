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
