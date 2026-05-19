from __future__ import annotations

from urllib.parse import urlparse


EXCLUDED_DOMAINS = {
    "vrcmtg.jp",
    "udx.jp",
    "polygontailor.co.jp",
    "skeb.jp",
    "ouraivr.com",
}

RESERVED_X_PATHS = {
    "home",
    "i",
    "intent",
    "search",
    "share",
    "settings",
}


def normalize_url(url: str) -> str:
    value = url.strip().rstrip(".,)")
    if value.startswith("//"):
        return f"https:{value}"
    if "://" not in value:
        return f"https://{value}"
    return value


def hostname(url: str) -> str:
    parsed = urlparse(normalize_url(url))
    return (parsed.hostname or "").lower().removeprefix("www.")


def is_allowed_external_url(url: str) -> bool:
    host = hostname(url)
    if not host:
        return False
    return not any(host == domain or host.endswith(f".{domain}") for domain in EXCLUDED_DOMAINS)


def detect_platform(url: str) -> tuple[str, str]:
    parsed = urlparse(normalize_url(url))
    host = (parsed.hostname or "").lower().removeprefix("www.")
    parts = [part for part in parsed.path.split("/") if part]

    if host in {"x.com", "twitter.com", "mobile.twitter.com"} and parts:
        account = parts[0].lstrip("@")
        if account.lower() in RESERVED_X_PATHS:
            return "x", ""
        return "x", account
    if host.endswith("booth.pm"):
        return "booth", host.split(".")[0]
    if host == "bsky.app" and len(parts) >= 2 and parts[0] == "profile":
        return "bluesky", parts[1]
    if host == "misskey.io" and parts:
        return "misskey", parts[0].lstrip("@")
    return host or "unknown", parts[0].lstrip("@") if parts else ""
