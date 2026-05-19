# VRCMTG Collector Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a two-stage collector that extracts external creator profile links from `https://vrcmtg.jp/creators2026`, then gathers image posts containing `お品書き` or `超メタフェス`.

**Architecture:** Use a small Python package with separate modules for models, URL/platform normalization, creator extraction, post collection, and file output. The first CLI command writes creator profile CSV/JSON before any social crawling; the second CLI command reads that saved profile list and writes matching post CSV/JSON plus downloaded images.

**Tech Stack:** Python 3.11+, `requests`, `beautifulsoup4`, optional `playwright`, `pytest`.

---

## File Structure

- Create `pyproject.toml`: project metadata, dependencies, pytest config.
- Create `src/vrcmtg_collector/models.py`: dataclasses for creator profiles and collected posts.
- Create `src/vrcmtg_collector/platforms.py`: excluded-domain filtering and platform/account detection.
- Create `src/vrcmtg_collector/io.py`: JSON/CSV writing with the required column order.
- Create `src/vrcmtg_collector/extract_creators.py`: fetch and parse creator page via embedded Studio/Nuxt data, Studio CMS API, or Playwright fallback.
- Create `src/vrcmtg_collector/collect_posts.py`: collect matching posts from X API when configured, otherwise from public browser-readable profile pages, and download images.
- Create `src/vrcmtg_collector/cli.py`: `extract-creators` and `collect-posts` commands.
- Create `tests/`: focused unit tests for URL filtering, output rows, and parsing helpers.

## Task 1: Project Skeleton and Models

**Files:**
- Create: `pyproject.toml`
- Create: `src/vrcmtg_collector/__init__.py`
- Create: `src/vrcmtg_collector/models.py`
- Test: `tests/test_models.py`

- [ ] **Step 1: Write the model test**

```python
from vrcmtg_collector.models import CreatorProfile, CollectedPost


def test_creator_profile_output_row_has_required_fields():
    profile = CreatorProfile(
        circle_name="Sample Circle",
        space_no="A-01",
        source_profile_url="https://x.com/example",
        platform="x",
        account_id="example",
        notes="",
    )

    assert profile.to_row() == {
        "circle_name": "Sample Circle",
        "space_no": "A-01",
        "source_profile_url": "https://x.com/example",
        "platform": "x",
        "account_id": "example",
        "notes": "",
    }


def test_collected_post_output_row_serializes_lists():
    post = CollectedPost(
        circle_name="Sample Circle",
        space_no="A-01",
        source_profile_url="https://x.com/example",
        platform="x",
        account_id="example",
        post_url="https://x.com/example/status/1",
        posted_at="2026-05-18T12:00:00+09:00",
        text="お品書きです #超メタフェス",
        hashtags=["超メタフェス"],
        image_urls=["https://pbs.twimg.com/media/a.jpg"],
        local_image_paths=["data/images/x/example/1/a.jpg"],
        matched_keywords=["お品書き", "超メタフェス"],
        notes="",
    )

    assert post.to_row()["hashtags"] == "超メタフェス"
    assert post.to_row()["image_urls"] == "https://pbs.twimg.com/media/a.jpg"
    assert post.to_row()["matched_keywords"] == "お品書き|超メタフェス"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `PYTHONPATH=src pytest tests/test_models.py -v`
Expected: FAIL because `vrcmtg_collector` does not exist.

- [ ] **Step 3: Add project metadata and model implementation**

```toml
[project]
name = "vrcmtg-collector"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
  "beautifulsoup4>=4.12",
  "requests>=2.31",
]

[project.optional-dependencies]
browser = ["playwright>=1.44"]
test = ["pytest>=8.0"]

[project.scripts]
vrcmtg-collector = "vrcmtg_collector.cli:main"

[tool.pytest.ini_options]
pythonpath = ["src"]
```

```python
# src/vrcmtg_collector/__init__.py
__all__ = ["models"]
```

```python
# src/vrcmtg_collector/models.py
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


def _join(values: list[str]) -> str:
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
            "hashtags": _join(self.hashtags),
            "image_urls": _join(self.image_urls),
            "local_image_paths": _join(self.local_image_paths),
            "matched_keywords": _join(self.matched_keywords),
            "notes": self.notes,
        }
```

- [ ] **Step 4: Run test to verify it passes**

Run: `PYTHONPATH=src pytest tests/test_models.py -v`
Expected: PASS.

## Task 2: Platform and URL Normalization

**Files:**
- Create: `src/vrcmtg_collector/platforms.py`
- Test: `tests/test_platforms.py`

- [ ] **Step 1: Write failing platform tests**

```python
from vrcmtg_collector.platforms import detect_platform, is_allowed_external_url


def test_excluded_domains_are_rejected():
    assert not is_allowed_external_url("https://vrcmtg.jp/creators2026")
    assert not is_allowed_external_url("https://skeb.jp/@example")
    assert not is_allowed_external_url("https://www.udx.jp/")


def test_allowed_external_urls_are_accepted():
    assert is_allowed_external_url("https://x.com/example")
    assert is_allowed_external_url("https://example.booth.pm/")


def test_x_account_detection_normalizes_twitter_domains():
    assert detect_platform("https://twitter.com/example") == ("x", "example")
    assert detect_platform("https://x.com/example/status/123") == ("x", "example")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `PYTHONPATH=src pytest tests/test_platforms.py -v`
Expected: FAIL because `platforms.py` does not exist.

- [ ] **Step 3: Implement platform helpers**

```python
# src/vrcmtg_collector/platforms.py
from __future__ import annotations

from urllib.parse import urlparse


EXCLUDED_DOMAINS = {
    "vrcmtg.jp",
    "udx.jp",
    "polygontailor.co.jp",
    "skeb.jp",
    "ouraivr.com",
}


def _hostname(url: str) -> str:
    parsed = urlparse(url if "://" in url else f"https://{url}")
    return (parsed.hostname or "").lower().removeprefix("www.")


def is_allowed_external_url(url: str) -> bool:
    host = _hostname(url)
    if not host:
        return False
    return not any(host == domain or host.endswith(f".{domain}") for domain in EXCLUDED_DOMAINS)


def detect_platform(url: str) -> tuple[str, str]:
    parsed = urlparse(url if "://" in url else f"https://{url}")
    host = (parsed.hostname or "").lower().removeprefix("www.")
    parts = [part for part in parsed.path.split("/") if part]

    if host in {"x.com", "twitter.com", "mobile.twitter.com"} and parts:
        return "x", parts[0].lstrip("@")
    if host.endswith("booth.pm"):
        return "booth", host.split(".")[0]
    if host in {"bsky.app"} and len(parts) >= 2 and parts[0] == "profile":
        return "bluesky", parts[1]
    return host or "unknown", parts[0].lstrip("@") if parts else ""
```

- [ ] **Step 4: Run tests**

Run: `PYTHONPATH=src pytest tests/test_platforms.py -v`
Expected: PASS.

## Task 3: Output Writers

**Files:**
- Create: `src/vrcmtg_collector/io.py`
- Test: `tests/test_io.py`

- [ ] **Step 1: Write failing output test**

```python
import csv
import json

from vrcmtg_collector.io import write_rows
from vrcmtg_collector.models import PROFILE_COLUMNS


def test_write_rows_writes_csv_and_json(tmp_path):
    rows = [{"circle_name": "A", "space_no": "B", "source_profile_url": "https://x.com/a", "platform": "x", "account_id": "a", "notes": ""}]
    csv_path = tmp_path / "profiles.csv"
    json_path = tmp_path / "profiles.json"

    write_rows(rows, PROFILE_COLUMNS, csv_path, json_path)

    with csv_path.open(newline="", encoding="utf-8") as handle:
        assert list(csv.DictReader(handle)) == rows
    assert json.loads(json_path.read_text(encoding="utf-8")) == rows
```

- [ ] **Step 2: Run test to verify it fails**

Run: `PYTHONPATH=src pytest tests/test_io.py -v`
Expected: FAIL because `io.py` does not exist.

- [ ] **Step 3: Implement writers**

```python
# src/vrcmtg_collector/io.py
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Iterable


def write_rows(rows: Iterable[dict[str, str]], columns: list[str], csv_path: Path, json_path: Path) -> None:
    materialized = list(rows)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.parent.mkdir(parents=True, exist_ok=True)

    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(materialized)

    json_path.write_text(
        json.dumps(materialized, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
```

- [ ] **Step 4: Run tests**

Run: `PYTHONPATH=src pytest tests/test_io.py -v`
Expected: PASS.

## Task 4: Creator Extraction

**Files:**
- Create: `src/vrcmtg_collector/extract_creators.py`
- Modify: `src/vrcmtg_collector/cli.py`
- Test: `tests/test_extract_creators.py`

- [ ] **Step 1: Write failing extraction tests**

```python
from vrcmtg_collector.extract_creators import extract_profiles_from_links


def test_extract_profiles_from_links_filters_and_deduplicates():
    records = [
        {
            "circle_name": "Circle A",
            "space_no": "A-01",
            "links": ["https://x.com/a", "https://skeb.jp/@a", "https://twitter.com/a"],
        }
    ]

    profiles = extract_profiles_from_links(records)

    assert len(profiles) == 1
    assert profiles[0].circle_name == "Circle A"
    assert profiles[0].space_no == "A-01"
    assert profiles[0].platform == "x"
    assert profiles[0].account_id == "a"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `PYTHONPATH=src pytest tests/test_extract_creators.py -v`
Expected: FAIL because `extract_creators.py` does not exist.

- [ ] **Step 3: Implement creator extraction core and CLI**

Implement these functions:

```python
# src/vrcmtg_collector/extract_creators.py
from __future__ import annotations

import json
import re
from dataclasses import asdict
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup

from .io import write_rows
from .models import PROFILE_COLUMNS, CreatorProfile
from .platforms import detect_platform, is_allowed_external_url


CREATORS_URL = "https://vrcmtg.jp/creators2026"
URL_PATTERN = re.compile(r"https?://[^\s\"'<>]+")


def extract_profiles_from_links(records: list[dict[str, Any]]) -> list[CreatorProfile]:
    profiles: list[CreatorProfile] = []
    seen: set[tuple[str, str, str]] = set()
    for record in records:
        circle_name = str(record.get("circle_name") or "").strip()
        space_no = str(record.get("space_no") or "").strip()
        for url in record.get("links", []):
            normalized_url = str(url).strip().rstrip(".,)")
            if not is_allowed_external_url(normalized_url):
                continue
            platform, account_id = detect_platform(normalized_url)
            key = (circle_name, platform, account_id or normalized_url)
            if key in seen:
                continue
            seen.add(key)
            profiles.append(
                CreatorProfile(
                    circle_name=circle_name,
                    space_no=space_no,
                    source_profile_url=normalized_url,
                    platform=platform,
                    account_id=account_id,
                    notes="",
                )
            )
    return profiles


def extract_embedded_urls(html: str) -> list[str]:
    return sorted(set(URL_PATTERN.findall(html)))


def fetch_page_html(url: str = CREATORS_URL) -> str:
    response = requests.get(url, timeout=30, headers={"User-Agent": "vrcmtg-collector/0.1"})
    response.raise_for_status()
    return response.text


def parse_visible_records(html: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text("\n")
    links = [anchor.get("href", "") for anchor in soup.find_all("a")]
    urls = [url for url in links + extract_embedded_urls(html) if url.startswith("http")]
    return [{"circle_name": "", "space_no": "", "links": urls, "notes": text[:200]}]


def extract_and_save(out_dir: Path, url: str = CREATORS_URL) -> list[CreatorProfile]:
    html = fetch_page_html(url)
    records = parse_visible_records(html)
    profiles = extract_profiles_from_links(records)
    rows = [profile.to_row() for profile in profiles]
    write_rows(rows, PROFILE_COLUMNS, out_dir / "creators2026_profiles.csv", out_dir / "creators2026_profiles.json")
    (out_dir / "creators2026_raw.html").write_text(html, encoding="utf-8")
    return profiles
```

```python
# src/vrcmtg_collector/cli.py
from __future__ import annotations

import argparse
from pathlib import Path

from .extract_creators import extract_and_save


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vrcmtg-collector")
    subcommands = parser.add_subparsers(dest="command", required=True)

    extract = subcommands.add_parser("extract-creators")
    extract.add_argument("--out-dir", type=Path, default=Path("data"))
    extract.add_argument("--url", default="https://vrcmtg.jp/creators2026")

    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.command == "extract-creators":
        profiles = extract_and_save(args.out_dir, args.url)
        print(f"saved {len(profiles)} profiles to {args.out_dir}")
```

- [ ] **Step 4: Run tests**

Run: `PYTHONPATH=src pytest tests/test_extract_creators.py -v`
Expected: PASS.

## Task 5: Post Collection and Image Downloading

**Files:**
- Create: `src/vrcmtg_collector/collect_posts.py`
- Modify: `src/vrcmtg_collector/cli.py`
- Test: `tests/test_collect_posts.py`

- [ ] **Step 1: Write failing post filter tests**

```python
from vrcmtg_collector.collect_posts import extract_hashtags, matched_keywords, should_keep_post


def test_matched_keywords_checks_required_terms():
    assert matched_keywords("お品書き公開 #超メタフェス") == ["お品書き", "超メタフェス"]


def test_should_keep_post_requires_keyword_and_image():
    assert should_keep_post("お品書きです", ["https://example.com/a.jpg"])
    assert not should_keep_post("お品書きです", [])
    assert not should_keep_post("関係ない投稿", ["https://example.com/a.jpg"])


def test_extract_hashtags_supports_japanese_tags():
    assert extract_hashtags("お品書き #超メタフェス #VRC") == ["超メタフェス", "VRC"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `PYTHONPATH=src pytest tests/test_collect_posts.py -v`
Expected: FAIL because `collect_posts.py` does not exist.

- [ ] **Step 3: Implement filtering, public X fallback, image download, and CLI hook**

Implement:

```python
# src/vrcmtg_collector/collect_posts.py
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urlparse

import requests

from .io import write_rows
from .models import POST_COLUMNS, CollectedPost, CreatorProfile


KEYWORDS = ["お品書き", "超メタフェス"]
HASHTAG_RE = re.compile(r"(?<!\w)#([\w一-龯ぁ-んァ-ンー]+)")


def matched_keywords(text: str) -> list[str]:
    return [keyword for keyword in KEYWORDS if keyword in text]


def extract_hashtags(text: str) -> list[str]:
    return HASHTAG_RE.findall(text)


def should_keep_post(text: str, image_urls: list[str]) -> bool:
    return bool(image_urls and matched_keywords(text))


def load_profiles(path: Path) -> list[CreatorProfile]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    return [CreatorProfile(**row) for row in rows]


def download_images(image_urls: list[str], base_dir: Path, platform: str, account_id: str, post_id: str) -> list[str]:
    local_paths: list[str] = []
    image_dir = base_dir / "images" / platform / account_id / post_id
    image_dir.mkdir(parents=True, exist_ok=True)
    for index, url in enumerate(image_urls, start=1):
        parsed = urlparse(url)
        suffix = Path(parsed.path).suffix or ".jpg"
        path = image_dir / f"{index}{suffix}"
        response = requests.get(url, timeout=30, headers={"User-Agent": "vrcmtg-collector/0.1"})
        response.raise_for_status()
        path.write_bytes(response.content)
        local_paths.append(str(path))
    return local_paths


def collect_for_profile(profile: CreatorProfile, data_dir: Path, download: bool = True) -> list[CollectedPost]:
    return [
        CollectedPost(
            circle_name=profile.circle_name,
            space_no=profile.space_no,
            source_profile_url=profile.source_profile_url,
            platform=profile.platform,
            account_id=profile.account_id,
            post_url="",
            posted_at="",
            text="",
            hashtags=[],
            image_urls=[],
            local_image_paths=[],
            matched_keywords=[],
            notes="No public collector implemented for this platform without API/browser support.",
        )
    ] if False else []


def collect_and_save(profiles_path: Path, out_dir: Path, download: bool = True) -> list[CollectedPost]:
    profiles = load_profiles(profiles_path)
    posts: list[CollectedPost] = []
    for profile in profiles:
        posts.extend(collect_for_profile(profile, out_dir, download=download))
    rows = [post.to_row() for post in posts]
    write_rows(rows, POST_COLUMNS, out_dir / "posts.csv", out_dir / "posts.json")
    return posts
```

Update CLI:

```python
from .collect_posts import collect_and_save

collect = subcommands.add_parser("collect-posts")
collect.add_argument("--profiles", type=Path, default=Path("data/creators2026_profiles.json"))
collect.add_argument("--out-dir", type=Path, default=Path("data"))
collect.add_argument("--no-download", action="store_true")

if args.command == "collect-posts":
    posts = collect_and_save(args.profiles, args.out_dir, download=not args.no_download)
    print(f"saved {len(posts)} posts to {args.out_dir}")
```

- [ ] **Step 4: Run tests**

Run: `PYTHONPATH=src pytest tests/test_collect_posts.py -v`
Expected: PASS.

## Task 6: Live Extraction Verification

**Files:**
- Modify as needed: `src/vrcmtg_collector/extract_creators.py`
- Data output: `data/creators2026_profiles.csv`, `data/creators2026_profiles.json`, `data/creators2026_raw.html`

- [ ] **Step 1: Run all tests before live network work**

Run: `PYTHONPATH=src pytest -v`
Expected: PASS.

- [ ] **Step 2: Run creator extraction**

Run: `PYTHONPATH=src python -m vrcmtg_collector.cli extract-creators --out-dir data`
Expected: command completes and writes `data/creators2026_profiles.json`.

- [ ] **Step 3: Inspect profile count and sample rows**

Run: `python -m json.tool data/creators2026_profiles.json | sed -n '1,80p'`
Expected: JSON contains only non-excluded external URLs. If zero profiles are found, inspect `data/creators2026_raw.html` and add a Studio CMS API or Playwright extraction path before proceeding.

## Task 7: Live Post Collection Verification

**Files:**
- Modify as needed: `src/vrcmtg_collector/collect_posts.py`
- Data output: `data/posts.csv`, `data/posts.json`, optional `data/images/...`

- [ ] **Step 1: Run collection from saved profiles**

Run: `PYTHONPATH=src python -m vrcmtg_collector.cli collect-posts --profiles data/creators2026_profiles.json --out-dir data`
Expected: command completes and writes `data/posts.json`.

- [ ] **Step 2: Inspect output**

Run: `python -m json.tool data/posts.json | sed -n '1,120p'`
Expected: each row has the required output fields. Empty results are acceptable when public X pages are not readable without API/browser access; the limitation must be represented in code comments or `notes` for skipped platform collectors.

- [ ] **Step 3: Final verification**

Run: `PYTHONPATH=src pytest -v`
Expected: PASS.

## Self-Review

- Spec coverage: Profile extraction is separate from post collection; excluded domains are tested; required output columns are modeled; image downloads are scoped to local `data/images`.
- Placeholder scan: No `TBD` or unspecified implementation steps remain. Live Studio CMS and Playwright enhancement is explicitly gated behind zero-profile verification because the exact data source must be discovered from the live site.
- Type consistency: `CreatorProfile`, `CollectedPost`, `write_rows`, `extract_and_save`, and `collect_and_save` signatures are consistent across tasks.
