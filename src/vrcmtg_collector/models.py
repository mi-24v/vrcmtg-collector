from __future__ import annotations

from dataclasses import dataclass, field


POST_COLUMNS = [
    "circle_name",
    "space_no",
    "source_profile_url",
    "platform",
    "account_id",
    "post_url",
    "posted_at",
    "text",
    "hashtags",
    "image_urls",
    "local_image_paths",
    "matched_keywords",
    "notes",
]

PROFILE_COLUMNS = [
    "circle_name",
    "space_no",
    "source_profile_url",
    "platform",
    "account_id",
    "notes",
]


def join_list(values: list[str]) -> str:
    return "|".join(value for value in values if value)


@dataclass(frozen=True)
class CreatorProfile:
    circle_name: str
    space_no: str
    source_profile_url: str
    platform: str
    account_id: str
    notes: str = ""

    def to_row(self) -> dict[str, str]:
        return {
            "circle_name": self.circle_name,
            "space_no": self.space_no,
            "source_profile_url": self.source_profile_url,
            "platform": self.platform,
            "account_id": self.account_id,
            "notes": self.notes,
        }


@dataclass(frozen=True)
class CollectedPost:
    circle_name: str
    space_no: str
    source_profile_url: str
    platform: str
    account_id: str
    post_url: str
    posted_at: str
    text: str
    hashtags: list[str] = field(default_factory=list)
    image_urls: list[str] = field(default_factory=list)
    local_image_paths: list[str] = field(default_factory=list)
    matched_keywords: list[str] = field(default_factory=list)
    notes: str = ""

    def to_row(self) -> dict[str, str]:
        return {
            "circle_name": self.circle_name,
            "space_no": self.space_no,
            "source_profile_url": self.source_profile_url,
            "platform": self.platform,
            "account_id": self.account_id,
            "post_url": self.post_url,
            "posted_at": self.posted_at,
            "text": self.text,
            "hashtags": join_list(self.hashtags),
            "image_urls": join_list(self.image_urls),
            "local_image_paths": join_list(self.local_image_paths),
            "matched_keywords": join_list(self.matched_keywords),
            "notes": self.notes,
        }
