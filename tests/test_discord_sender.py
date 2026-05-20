import json

from vrcmtg_collector.discord_sender import (
    SentPostStore,
    format_message,
    load_posts,
    load_posts_from_rows,
)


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
