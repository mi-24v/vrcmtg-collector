import json

from vrcmtg_collector.discord_sender import format_message, load_posts, load_posts_from_rows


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
