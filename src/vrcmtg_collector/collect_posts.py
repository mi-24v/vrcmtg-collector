from __future__ import annotations

import json
import os
import re
from pathlib import Path
from urllib.parse import urlparse

import requests

from .extract_creators import fetch_chromium_dump
from .io import write_rows
from .models import POST_COLUMNS, CollectedPost, CreatorProfile


KEYWORDS = ["お品書き", "超メタフェス"]
HASHTAG_RE = re.compile(r"(?<!\w)#([\w一-龯ぁ-んァ-ンー]+)")
TWITTER_IMAGE_RE = re.compile(r"https://pbs\.twimg\.com/media/[A-Za-z0-9_?=&.\-]+")


def matched_keywords(text: str) -> list[str]:
    return [keyword for keyword in KEYWORDS if keyword in text]


def extract_hashtags(text: str) -> list[str]:
    return HASHTAG_RE.findall(text)


def should_keep_post(text: str, image_urls: list[str]) -> bool:
    return bool(image_urls and matched_keywords(text))


def load_profiles(path: Path) -> list[CreatorProfile]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    return [CreatorProfile(**row) for row in rows]


def post_id_from_url(url: str) -> str:
    parts = [part for part in urlparse(url).path.split("/") if part]
    if "status" in parts:
        index = parts.index("status")
        if index + 1 < len(parts):
            return parts[index + 1]
    return parts[-1] if parts else "unknown"


def canonical_post_url(url: str) -> str:
    parsed = urlparse(url)
    parts = [part for part in parsed.path.split("/") if part]
    if "status" not in parts:
        return url
    index = parts.index("status")
    if index == 0 or index + 1 >= len(parts):
        return url
    return f"https://x.com/{parts[index - 1]}/status/{parts[index + 1]}"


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


def collect_x_api(profile: CreatorProfile, data_dir: Path, download: bool) -> list[CollectedPost]:
    bearer = os.environ.get("X_BEARER_TOKEN")
    if not bearer or not profile.account_id:
        return []

    headers = {"Authorization": f"Bearer {bearer}", "User-Agent": "vrcmtg-collector/0.1"}
    user_response = requests.get(
        f"https://api.x.com/2/users/by/username/{profile.account_id}",
        params={"user.fields": "id,username"},
        headers=headers,
        timeout=30,
    )
    user_response.raise_for_status()
    user_id = user_response.json()["data"]["id"]
    timeline_response = requests.get(
        f"https://api.x.com/2/users/{user_id}/tweets",
        params={
            "max_results": "50",
            "tweet.fields": "created_at,attachments,entities",
            "expansions": "attachments.media_keys",
            "media.fields": "url,preview_image_url,type",
        },
        headers=headers,
        timeout=30,
    )
    timeline_response.raise_for_status()
    payload = timeline_response.json()
    media_by_key = {media["media_key"]: media for media in payload.get("includes", {}).get("media", [])}

    posts: list[CollectedPost] = []
    for tweet in payload.get("data", []):
        media_keys = tweet.get("attachments", {}).get("media_keys", [])
        image_urls = [
            media_by_key[key].get("url") or media_by_key[key].get("preview_image_url", "")
            for key in media_keys
            if media_by_key.get(key, {}).get("type") == "photo"
        ]
        image_urls = [url for url in image_urls if url]
        text = tweet.get("text", "")
        if not should_keep_post(text, image_urls):
            continue
        post_url = f"https://x.com/{profile.account_id}/status/{tweet['id']}"
        local_paths = download_images(image_urls, data_dir, "x", profile.account_id, tweet["id"]) if download else []
        posts.append(
            CollectedPost(
                circle_name=profile.circle_name,
                space_no=profile.space_no,
                source_profile_url=profile.source_profile_url,
                platform=profile.platform,
                account_id=profile.account_id,
                post_url=post_url,
                posted_at=tweet.get("created_at", ""),
                text=text,
                hashtags=extract_hashtags(text),
                image_urls=image_urls,
                local_image_paths=local_paths,
                matched_keywords=matched_keywords(text),
                notes="x api",
            )
        )
    return posts


def collect_x_public_html(profile: CreatorProfile, data_dir: Path, download: bool) -> list[CollectedPost]:
    if not profile.account_id:
        return []
    url = f"https://nitter.net/{profile.account_id}"
    try:
        response = requests.get(url, timeout=30, headers={"User-Agent": "vrcmtg-collector/0.1"})
        response.raise_for_status()
    except requests.RequestException:
        return []

    try:
        from bs4 import BeautifulSoup
    except ImportError:
        return []

    soup = BeautifulSoup(response.text, "html.parser")
    posts: list[CollectedPost] = []
    for item in soup.select(".timeline-item"):
        text = item.get_text(" ", strip=True)
        images = []
        for img in item.select("img"):
            src = img.get("src", "")
            if "/pic/" in src or "pbs.twimg.com/media" in src:
                images.append(src if src.startswith("http") else f"https://nitter.net{src}")
        if not should_keep_post(text, images):
            continue
        link = item.select_one("a.tweet-link")
        post_url = f"https://x.com/{profile.account_id}"
        if link and link.get("href"):
            post_url = f"https://x.com{link['href']}"
        post_id = post_id_from_url(post_url)
        local_paths = download_images(images, data_dir, "x", profile.account_id, post_id) if download else []
        posts.append(
            CollectedPost(
                circle_name=profile.circle_name,
                space_no=profile.space_no,
                source_profile_url=profile.source_profile_url,
                platform=profile.platform,
                account_id=profile.account_id,
                post_url=post_url,
                posted_at="",
                text=text,
                hashtags=extract_hashtags(text),
                image_urls=images,
                local_image_paths=local_paths,
                matched_keywords=matched_keywords(text),
                notes="public html fallback",
            )
        )
    return posts


def parse_x_rendered_posts(
    profile: CreatorProfile,
    html: str,
    download: bool,
    data_dir: Path | None,
) -> list[CollectedPost]:
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        return []

    soup = BeautifulSoup(html, "html.parser")
    posts: list[CollectedPost] = []
    seen_posts: set[str] = set()
    for article in soup.select('article[data-testid="tweet"]'):
        text_node = article.select_one('[data-testid="tweetText"]')
        text = text_node.get_text(" ", strip=True) if text_node else article.get_text(" ", strip=True)
        image_urls: list[str] = []
        for image in article.select("img"):
            src = image.get("src", "")
            if "pbs.twimg.com/media/" in src and src not in image_urls:
                image_urls.append(src)
        if not should_keep_post(text, image_urls):
            continue

        status_link = article.select_one('a[href*="/status/"]')
        if not status_link or not status_link.get("href"):
            continue
        href = status_link["href"]
        post_url = canonical_post_url(href if href.startswith("http") else f"https://x.com{href}")
        post_id = post_id_from_url(post_url)
        if post_id in seen_posts:
            continue
        seen_posts.add(post_id)

        time_node = article.select_one("time")
        posted_at = time_node.get("datetime", "") if time_node else ""
        local_paths = (
            download_images(image_urls, data_dir, "x", profile.account_id, post_id)
            if download and data_dir is not None
            else []
        )
        posts.append(
            CollectedPost(
                circle_name=profile.circle_name,
                space_no=profile.space_no,
                source_profile_url=profile.source_profile_url,
                platform=profile.platform,
                account_id=profile.account_id,
                post_url=post_url,
                posted_at=posted_at,
                text=text,
                hashtags=extract_hashtags(text),
                image_urls=image_urls,
                local_image_paths=local_paths,
                matched_keywords=matched_keywords(text),
                notes="x public browser",
            )
        )
    return posts


def collect_x_public_browser(profile: CreatorProfile, data_dir: Path, download: bool) -> list[CollectedPost]:
    if not profile.account_id:
        return []
    try:
        html = fetch_chromium_dump(f"https://x.com/{profile.account_id}", timeout=90)
    except Exception:
        return []
    return parse_x_rendered_posts(profile, html, download=download, data_dir=data_dir)


def profile_for_post_url(url: str, profiles: list[CreatorProfile]) -> CreatorProfile | None:
    parsed = urlparse(url)
    parts = [part for part in parsed.path.split("/") if part]
    account_id = parts[0].lower() if parts else ""
    for profile in profiles:
        if profile.platform == "x" and profile.account_id.lower() == account_id:
            return profile
    return None


def collect_seed_post_urls(
    post_urls: list[str],
    profiles: list[CreatorProfile],
    data_dir: Path,
    download: bool,
) -> list[CollectedPost]:
    posts: list[CollectedPost] = []
    seen: set[str] = set()
    for post_url in post_urls:
        canonical_url = canonical_post_url(post_url.strip())
        if not canonical_url or canonical_url in seen:
            continue
        seen.add(canonical_url)
        profile = profile_for_post_url(canonical_url, profiles)
        if profile is None:
            continue
        try:
            html = fetch_chromium_dump(canonical_url, timeout=90)
        except Exception:
            continue
        posts.extend(parse_x_rendered_posts(profile, html, download=download, data_dir=data_dir))
    return posts


def collect_for_profile(profile: CreatorProfile, data_dir: Path, download: bool = True) -> list[CollectedPost]:
    if profile.platform == "x":
        posts = collect_x_api(profile, data_dir, download)
        if posts:
            return posts
        posts = collect_x_public_html(profile, data_dir, download)
        if posts:
            return posts
        return collect_x_public_browser(profile, data_dir, download)
    return []


def read_seed_post_urls(path: Path | None) -> list[str]:
    if path is None:
        return []
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")]


def collect_and_save(
    profiles_path: Path,
    out_dir: Path,
    download: bool = True,
    seed_post_urls_path: Path | None = None,
    seed_only: bool = False,
) -> list[CollectedPost]:
    profiles = load_profiles(profiles_path)
    posts: list[CollectedPost] = []
    posts.extend(collect_seed_post_urls(read_seed_post_urls(seed_post_urls_path), profiles, out_dir, download=download))
    if not seed_only:
        for profile in profiles:
            posts.extend(collect_for_profile(profile, out_dir, download=download))
    rows = [post.to_row() for post in posts]
    write_rows(rows, POST_COLUMNS, out_dir / "posts.csv", out_dir / "posts.json")
    return posts
