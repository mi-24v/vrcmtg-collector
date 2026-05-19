from vrcmtg_collector.collect_posts import (
    collect_and_save,
    collect_seed_post_urls,
    extract_hashtags,
    matched_keywords,
    parse_x_rendered_posts,
    should_keep_post,
)
from vrcmtg_collector.models import CreatorProfile


def test_matched_keywords_checks_required_terms():
    assert matched_keywords("お品書き公開 #超メタフェス") == ["お品書き", "超メタフェス"]


def test_should_keep_post_requires_keyword_and_image():
    assert should_keep_post("お品書きです", ["https://example.com/a.jpg"])
    assert not should_keep_post("お品書きです", [])
    assert not should_keep_post("関係ない投稿", ["https://example.com/a.jpg"])


def test_extract_hashtags_supports_japanese_tags():
    assert extract_hashtags("お品書き #超メタフェス #VRC") == ["超メタフェス", "VRC"]


def test_parse_x_rendered_posts_extracts_matching_image_post():
    profile = CreatorProfile(
        circle_name="Circle A",
        space_no="A-01",
        source_profile_url="https://x.com/example",
        platform="x",
        account_id="example",
    )
    html = """
    <article data-testid="tweet">
      <a href="/example/status/123"><time datetime="2026-05-20T01:02:03.000Z">May 20</time></a>
      <div data-testid="tweetText">お品書き公開です #超メタフェス</div>
      <img src="https://pbs.twimg.com/media/sample.jpg?format=jpg&amp;name=small">
    </article>
    """

    posts = parse_x_rendered_posts(profile, html, download=False, data_dir=None)

    assert len(posts) == 1
    assert posts[0].circle_name == "Circle A"
    assert posts[0].space_no == "A-01"
    assert posts[0].post_url == "https://x.com/example/status/123"
    assert posts[0].posted_at == "2026-05-20T01:02:03.000Z"
    assert posts[0].image_urls == ["https://pbs.twimg.com/media/sample.jpg?format=jpg&name=small"]


def test_collect_seed_post_urls_uses_matching_profile(monkeypatch, tmp_path):
    profile = CreatorProfile("Circle A", "A-01", "https://x.com/example", "x", "example")
    html = """
    <article data-testid="tweet">
      <a href="/example/status/123/photo/1"><time datetime="2026-05-20T01:02:03.000Z">May 20</time></a>
      <div data-testid="tweetText">超メタフェス お品書き</div>
      <img src="https://pbs.twimg.com/media/sample.jpg">
    </article>
    """

    monkeypatch.setattr("vrcmtg_collector.collect_posts.fetch_chromium_dump", lambda url, timeout=90: html)

    posts = collect_seed_post_urls(
        ["https://x.com/example/status/123"],
        [profile],
        tmp_path,
        download=False,
    )

    assert len(posts) == 1
    assert posts[0].circle_name == "Circle A"
    assert posts[0].post_url == "https://x.com/example/status/123"


def test_collect_and_save_seed_only_skips_profile_crawl(monkeypatch, tmp_path):
    profiles_path = tmp_path / "profiles.json"
    profiles_path.write_text(
        '[{"circle_name":"Circle A","space_no":"A-01","source_profile_url":"https://x.com/example","platform":"x","account_id":"example","notes":""}]',
        encoding="utf-8",
    )
    seed_path = tmp_path / "seed.txt"
    seed_path.write_text("https://x.com/example/status/123\n", encoding="utf-8")
    html = """
    <article data-testid="tweet">
      <a href="/example/status/123"><time datetime="2026-05-20T01:02:03.000Z">May 20</time></a>
      <div data-testid="tweetText">超メタフェス お品書き</div>
      <img src="https://pbs.twimg.com/media/sample.jpg">
    </article>
    """

    monkeypatch.setattr("vrcmtg_collector.collect_posts.fetch_chromium_dump", lambda url, timeout=90: html)
    monkeypatch.setattr("vrcmtg_collector.collect_posts.collect_for_profile", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("profile crawl should be skipped")))

    posts = collect_and_save(profiles_path, tmp_path, download=False, seed_post_urls_path=seed_path, seed_only=True)

    assert len(posts) == 1
