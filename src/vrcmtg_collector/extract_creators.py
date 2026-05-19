from __future__ import annotations

import re
import subprocess
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import requests

from .io import write_rows
from .models import PROFILE_COLUMNS, CreatorProfile
from .platforms import detect_platform, is_allowed_external_url, normalize_url


CREATORS_URL = "https://vrcmtg.jp/creators2026"
URL_PATTERN = re.compile(r"https?://[^\s\"'<>\\]+")
SPACE_PATTERN = re.compile(r"\b[A-Z]-\d{1,3}\b")
LIST_ITEM_PATTERN = re.compile(r"<li\b(?P<body>.*?href=[\"']https?://.*?</li>)", re.DOTALL)
HREF_PATTERN = re.compile(r"href=[\"'](?P<href>https?://[^\"']+)[\"']")
TAG_PATTERN = re.compile(r"<[^>]+>")


def clean_url(url: str) -> str:
    return normalize_url(url).rstrip(".,);]")


def extract_profiles_from_links(records: list[dict[str, Any]]) -> list[CreatorProfile]:
    profiles: list[CreatorProfile] = []
    seen: set[tuple[str, str, str]] = set()
    for record in records:
        circle_name = str(record.get("circle_name") or "").strip()
        space_no = str(record.get("space_no") or "").strip()
        for url in record.get("links", []):
            normalized_url = clean_url(str(url))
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
                    notes="" if circle_name or space_no else "circle metadata unavailable from static source",
                )
            )
    return profiles


def extract_embedded_urls(html: str) -> list[str]:
    return sorted(set(clean_url(url) for url in URL_PATTERN.findall(html)))


def fetch_page_html(url: str = CREATORS_URL) -> str:
    response = requests.get(url, timeout=30, headers={"User-Agent": "vrcmtg-collector/0.1"})
    response.raise_for_status()
    return response.text


class AnchorParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "a":
            return
        attrs_dict = dict(attrs)
        href = attrs_dict.get("href")
        if href:
            self.links.append(href)


def extract_anchor_hrefs(html: str) -> list[str]:
    parser = AnchorParser()
    parser.feed(html)
    return parser.links


def text_from_html_fragment(fragment: str) -> str:
    fragment = re.sub(r"<br\s*/?>", " ", fragment, flags=re.IGNORECASE)
    text = TAG_PATTERN.sub(" ", fragment)
    return " ".join(unescape(text).split())


def parse_circle_records_regex(html: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for match in LIST_ITEM_PATTERN.finditer(html):
        body = match.group("body")
        hrefs = [clean_url(href) for href in HREF_PATTERN.findall(body)]
        hrefs = [href for href in hrefs if href.startswith(("http://", "https://"))]
        if not hrefs:
            continue
        text = text_from_html_fragment(body)
        space_match = re.search(r"\b([VRCHAT])\s+(\d{1,3})\b", text)
        paragraphs = [text_from_html_fragment(part) for part in re.findall(r"<p\b[^>]*>(.*?)</p>", body, re.DOTALL)]
        paragraphs = [part for part in paragraphs if part and part != "link"]
        circle_name = ""
        space_no = ""
        if space_match:
            space_no = f"{space_match.group(1)}-{int(space_match.group(2)):02d}"
            for paragraph in paragraphs:
                if paragraph.replace(" ", "") == f"{space_match.group(1)}{space_match.group(2)}":
                    continue
                circle_name = paragraph
                break
        records.append({"circle_name": circle_name, "space_no": space_no, "links": hrefs})
    return records


def infer_record_from_element(anchor: Any) -> dict[str, Any]:
    container = anchor
    for _ in range(5):
        if container.parent is None:
            break
        container = container.parent
        text = " ".join(container.get_text(" ", strip=True).split())
        space_match = SPACE_PATTERN.search(text)
        if space_match and len(text) <= 300:
            circle_name = text.replace(space_match.group(0), " ").strip()
            return {
                "circle_name": circle_name,
                "space_no": space_match.group(0),
                "links": [anchor.get("href", "")],
            }
    return {"circle_name": "", "space_no": "", "links": [anchor.get("href", "")]}


def parse_visible_records(html: str) -> list[dict[str, Any]]:
    circle_records = parse_circle_records_regex(html)
    if circle_records:
        return circle_records

    try:
        from bs4 import BeautifulSoup
    except ImportError:
        links = [
            clean_url(href)
            for href in extract_anchor_hrefs(html)
            if href.startswith(("http://", "https://", "//"))
        ]
        return [{"circle_name": "", "space_no": "", "links": sorted(set(links))}] if links else []

    soup = BeautifulSoup(html, "html.parser")
    records: list[dict[str, Any]] = []
    seen_links: set[str] = set()
    for anchor in soup.find_all("a"):
        href = anchor.get("href")
        if not href or not href.startswith(("http://", "https://", "//")):
            continue
        href = clean_url(href)
        seen_links.add(href)
        records.append(infer_record_from_element(anchor))

    return records


def fetch_chromium_dump(url: str = CREATORS_URL, timeout: int = 60) -> str:
    command = [
        "/usr/bin/chromium",
        "--headless",
        "--disable-gpu",
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--virtual-time-budget=10000",
        "--dump-dom",
        url,
    ]
    result = subprocess.run(command, check=True, capture_output=True, text=True, timeout=timeout)
    return result.stdout


def fetch_rendered_html(url: str = CREATORS_URL, wait_ms: int = 5000) -> str:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("Playwright is not installed. Install with `pip install .[browser]` and `playwright install chromium`.") from exc

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(locale="ja-JP")
        page.goto(url, wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(wait_ms)
        html = page.content()
        browser.close()
    return html


def extract_and_save(out_dir: Path, url: str = CREATORS_URL, use_browser: bool = True) -> list[CreatorProfile]:
    out_dir.mkdir(parents=True, exist_ok=True)
    html = fetch_page_html(url)
    (out_dir / "creators2026_raw.html").write_text(html, encoding="utf-8")

    records = parse_visible_records(html)
    profiles = extract_profiles_from_links(records)

    if use_browser and not profiles:
        try:
            rendered_html = fetch_chromium_dump(url)
        except (FileNotFoundError, subprocess.SubprocessError):
            rendered_html = fetch_rendered_html(url)
        (out_dir / "creators2026_rendered.html").write_text(rendered_html, encoding="utf-8")
        profiles = extract_profiles_from_links(parse_visible_records(rendered_html))

    rows = [profile.to_row() for profile in profiles]
    write_rows(rows, PROFILE_COLUMNS, out_dir / "creators2026_profiles.csv", out_dir / "creators2026_profiles.json")
    return profiles
