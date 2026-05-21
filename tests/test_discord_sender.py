import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import requests

from vrcmtg_collector.cli import build_parser, main
from vrcmtg_collector.discord_sender import (
    DiscordWebhookClient,
    SentPostStore,
    format_message,
    load_posts,
    load_posts_from_rows,
)
from vrcmtg_collector.discord_sender import SendResult, send_unsent_posts


def test_send_discord_parser_defaults():
    args = build_parser().parse_args(["send-discord"])

    assert args.command == "send-discord"
    assert args.posts == Path("data/posts.json")
    assert args.state_db == Path("data/discord_sent.sqlite3")
    assert args.message_format == "embed"
    assert not args.dry_run


def test_send_discord_parser_accepts_text_message_format():
    args = build_parser().parse_args(["send-discord", "--message-format", "text"])

    assert args.message_format == "text"


def test_send_discord_main_requires_webhook_url(monkeypatch):
    monkeypatch.setattr("sys.argv", ["vrcmtg-collector", "send-discord"])
    monkeypatch.delenv("DISCORD_WEBHOOK_URL", raising=False)

    try:
        main()
    except SystemExit as exc:
        assert str(exc) == "DISCORD_WEBHOOK_URL is required"
    else:
        raise AssertionError("Expected SystemExit")


def test_send_discord_main_dispatches_and_prints_summary(monkeypatch, capsys):
    created_clients = []
    send_calls = []

    class FakeDiscordWebhookClient:
        def __init__(self, webhook_url, *, message_format):
            self.webhook_url = webhook_url
            self.message_format = message_format
            created_clients.append(self)

    def fake_send_unsent_posts(posts, state_db, client, *, dry_run):
        send_calls.append(
            {
                "posts": posts,
                "state_db": state_db,
                "client": client,
                "dry_run": dry_run,
            }
        )
        return SendResult(sent=1, skipped=2, failed=3, planned=6)

    monkeypatch.setattr(
        "sys.argv",
        [
            "vrcmtg-collector",
            "send-discord",
            "--posts",
            "custom/posts.json",
            "--state-db",
            "custom/sent.sqlite3",
            "--dry-run",
            "--message-format",
            "text",
        ],
    )
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "https://discord.example/webhook")
    monkeypatch.setattr(
        "vrcmtg_collector.cli.DiscordWebhookClient",
        FakeDiscordWebhookClient,
    )
    monkeypatch.setattr("vrcmtg_collector.cli.send_unsent_posts", fake_send_unsent_posts)

    main()

    assert len(created_clients) == 1
    assert created_clients[0].webhook_url == "https://discord.example/webhook"
    assert created_clients[0].message_format == "text"
    assert send_calls == [
        {
            "posts": Path("custom/posts.json"),
            "state_db": Path("custom/sent.sqlite3"),
            "client": created_clients[0],
            "dry_run": True,
        }
    ]
    assert (
        "discord send complete: planned=6 sent=1 skipped=2 failed=3"
        in capsys.readouterr().out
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


def test_sent_post_store_persists_schema_json_timestamp_and_upserts(tmp_path):
    db_path = tmp_path / "discord_sent.sqlite3"
    store = SentPostStore(db_path)
    post_url = "https://x.com/example/status/1"

    store.mark_sent(
        post_url=post_url,
        message_id="first-message",
        image_paths=["data/images/x/example/1/old.jpg"],
    )
    store.mark_sent(
        post_url=post_url,
        message_id="second-message",
        image_paths=[
            "data/images/x/example/1/new-1.jpg",
            "data/images/x/example/1/new-2.jpg",
        ],
    )

    with sqlite3.connect(db_path) as connection:
        schema_rows = connection.execute("pragma table_info(sent_posts)").fetchall()
        rows = connection.execute(
            """
            select post_url, sent_at, message_id, image_paths
            from sent_posts
            where post_url = ?
            """,
            (post_url,),
        ).fetchall()
        row_count = connection.execute("select count(*) from sent_posts").fetchone()[0]

    assert [
        (row[1], row[2], row[3], row[5])
        for row in schema_rows
    ] == [
        ("post_url", "TEXT", 0, 1),
        ("sent_at", "TEXT", 1, 0),
        ("message_id", "TEXT", 0, 0),
        ("image_paths", "TEXT", 1, 0),
    ]
    assert row_count == 1
    assert len(rows) == 1

    stored_post_url, sent_at, message_id, image_paths = rows[0]
    parsed_sent_at = datetime.fromisoformat(sent_at)

    assert stored_post_url == post_url
    assert parsed_sent_at.tzinfo == timezone.utc
    assert message_id == "second-message"
    assert json.loads(image_paths) == [
        "data/images/x/example/1/new-1.jpg",
        "data/images/x/example/1/new-2.jpg",
    ]


def test_unsent_posts_filters_empty_post_urls(tmp_path):
    db_path = tmp_path / "discord_sent.sqlite3"
    store = SentPostStore(db_path)
    posts = load_posts_from_rows(
        [
            {
                "circle_name": "Circle A",
                "space_no": "A-01",
                "platform": "x",
                "account_id": "example",
                "post_url": "",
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


def test_unsent_posts_uses_one_database_connection(tmp_path):
    db_path = tmp_path / "discord_sent.sqlite3"
    store = SentPostStore(db_path)
    store.mark_sent(
        post_url="https://x.com/example/status/1",
        message_id="12345",
        image_paths=["data/images/x/example/1/1.jpg"],
    )
    original_connect = store._connect
    connect_count = 0

    def counted_connect():
        nonlocal connect_count
        connect_count += 1
        return original_connect()

    store._connect = counted_connect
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
    assert connect_count == 1


class FakeClient:
    def __init__(self):
        self.calls = []

    def send_post(self, post):
        self.calls.append(post)
        return "message-1"


class RaisesOSErrorClient:
    def __init__(self):
        self.calls = []

    def send_post(self, post):
        self.calls.append(post)
        raise OSError("cannot open attachment")


def test_send_unsent_posts_dry_run_does_not_call_client_or_update_state(tmp_path):
    image_path = tmp_path / "1.jpg"
    image_path.write_bytes(b"image")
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
                "local_image_paths": str(image_path),
            }
        ],
    )
    db_path = tmp_path / "discord_sent.sqlite3"
    client = FakeClient()

    result = send_unsent_posts(posts_path, db_path, client, dry_run=True)

    assert result == SendResult(sent=0, skipped=0, failed=0, planned=1)
    assert client.calls == []
    assert not db_path.exists()


def test_send_unsent_posts_sends_duplicate_post_url_once(tmp_path):
    image_path = tmp_path / "1.jpg"
    image_path.write_bytes(b"image")
    posts_path = tmp_path / "posts.json"
    post_url = "https://x.com/example/status/1"
    write_posts(
        posts_path,
        [
            {
                "circle_name": "Circle A",
                "space_no": "A-01",
                "platform": "x",
                "account_id": "example",
                "post_url": post_url,
                "local_image_paths": str(image_path),
            },
            {
                "circle_name": "Circle A",
                "space_no": "A-01",
                "platform": "x",
                "account_id": "example",
                "post_url": post_url,
                "local_image_paths": str(image_path),
            },
        ],
    )
    db_path = tmp_path / "discord_sent.sqlite3"
    client = FakeClient()

    result = send_unsent_posts(posts_path, db_path, client)

    assert result == SendResult(sent=1, skipped=1, failed=0, planned=1)
    assert [post.post_url for post in client.calls] == [post_url]
    assert SentPostStore(db_path).has_sent(post_url)


def test_send_unsent_posts_skips_missing_images_without_recording(tmp_path):
    posts_path = tmp_path / "posts.json"
    missing_image = tmp_path / "missing.jpg"
    write_posts(
        posts_path,
        [
            {
                "circle_name": "Circle A",
                "space_no": "A-01",
                "platform": "x",
                "account_id": "example",
                "post_url": "https://x.com/example/status/1",
                "local_image_paths": str(missing_image),
            }
        ],
    )
    db_path = tmp_path / "discord_sent.sqlite3"
    client = FakeClient()

    result = send_unsent_posts(posts_path, db_path, client)

    assert result == SendResult(sent=0, skipped=0, failed=1, planned=1)
    assert client.calls == []
    assert not SentPostStore(db_path).has_sent("https://x.com/example/status/1")


def test_send_unsent_posts_skips_posts_without_local_images(tmp_path):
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
                "local_image_paths": "",
            }
        ],
    )
    db_path = tmp_path / "discord_sent.sqlite3"
    client = FakeClient()

    result = send_unsent_posts(posts_path, db_path, client)

    assert result == SendResult(sent=0, skipped=0, failed=1, planned=1)
    assert client.calls == []
    assert not SentPostStore(db_path).has_sent("https://x.com/example/status/1")


def test_send_unsent_posts_records_success_after_client_returns_message_id(tmp_path):
    image_path = tmp_path / "1.jpg"
    image_path.write_bytes(b"image")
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
                "local_image_paths": str(image_path),
            }
        ],
    )
    db_path = tmp_path / "discord_sent.sqlite3"
    client = FakeClient()

    result = send_unsent_posts(posts_path, db_path, client)

    assert result == SendResult(sent=1, skipped=0, failed=0, planned=1)
    assert [post.post_url for post in client.calls] == ["https://x.com/example/status/1"]
    assert SentPostStore(db_path).has_sent("https://x.com/example/status/1")


def test_send_unsent_posts_treats_attachment_oserror_as_post_failure(tmp_path):
    image_path = tmp_path / "1.jpg"
    image_path.write_bytes(b"image")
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
                "local_image_paths": str(image_path),
            }
        ],
    )
    db_path = tmp_path / "discord_sent.sqlite3"
    client = RaisesOSErrorClient()

    result = send_unsent_posts(posts_path, db_path, client)

    assert result == SendResult(sent=0, skipped=0, failed=1, planned=1)
    assert [post.post_url for post in client.calls] == ["https://x.com/example/status/1"]
    assert not SentPostStore(db_path).has_sent("https://x.com/example/status/1")


def test_discord_webhook_client_posts_message_and_images_without_network(
    tmp_path,
    monkeypatch,
):
    first_image = tmp_path / "1.jpg"
    second_image = tmp_path / "2.jpg"
    first_image.write_bytes(b"first")
    second_image.write_bytes(b"second")
    post = load_posts_from_rows(
        [
            {
                "circle_name": "Circle A",
                "space_no": "A-01",
                "platform": "x",
                "account_id": "example",
                "post_url": "https://x.com/example/status/1",
                "local_image_paths": f"{first_image}|{second_image}",
            }
        ]
    )[0]
    request = {}
    response = FakeResponse()

    def fake_post(url, params, data, files, timeout, headers):
        request["url"] = url
        request["params"] = params
        request["data"] = data
        request["files"] = files
        request["timeout"] = timeout
        request["headers"] = headers
        return response

    monkeypatch.setattr(requests, "post", fake_post)

    message_id = DiscordWebhookClient("https://discord.example/webhook").send_post(post)

    assert message_id == "message-1"
    assert request["url"] == "https://discord.example/webhook"
    assert request["params"] == {"wait": "true"}
    assert request["timeout"] == 30
    assert request["headers"] == {"User-Agent": "vrcmtg-collector/0.1"}
    payload = json.loads(request["data"]["payload_json"])
    assert "content" not in payload
    assert payload["embeds"] == [
        {
            "title": "Circle A / A-01",
            "description": "x: @example",
            "url": "https://x.com/example/status/1",
        }
    ]
    assert payload["allowed_mentions"] == {"parse": []}
    assert [
        (field_name, filename, handle.closed)
        for field_name, (filename, handle) in request["files"]
    ] == [
        ("files[0]", "1.jpg", True),
        ("files[1]", "2.jpg", True),
    ]
    assert response.raised


def test_discord_webhook_client_can_post_text_message_without_network(
    tmp_path,
    monkeypatch,
):
    image = tmp_path / "1.jpg"
    image.write_bytes(b"first")
    post = load_posts_from_rows(
        [
            {
                "circle_name": "Circle A",
                "space_no": "A-01",
                "platform": "x",
                "account_id": "example",
                "post_url": "https://x.com/example/status/1",
                "local_image_paths": str(image),
            }
        ]
    )[0]
    request = {}
    response = FakeResponse()

    def fake_post(url, params, data, files, timeout, headers):
        request["data"] = data
        return response

    monkeypatch.setattr(requests, "post", fake_post)

    DiscordWebhookClient(
        "https://discord.example/webhook",
        message_format="text",
    ).send_post(post)

    payload = json.loads(request["data"]["payload_json"])
    assert payload["content"] == format_message(post)
    assert "embeds" not in payload
    assert payload["allowed_mentions"] == {"parse": []}


def test_send_unsent_posts_continues_after_request_exception_and_records_success(
    tmp_path,
):
    first_image = tmp_path / "1.jpg"
    second_image = tmp_path / "2.jpg"
    first_image.write_bytes(b"first")
    second_image.write_bytes(b"second")
    posts_path = tmp_path / "posts.json"
    first_url = "https://x.com/example/status/1"
    second_url = "https://x.com/sample/status/2"
    write_posts(
        posts_path,
        [
            {
                "circle_name": "Circle A",
                "space_no": "A-01",
                "platform": "x",
                "account_id": "example",
                "post_url": first_url,
                "local_image_paths": str(first_image),
            },
            {
                "circle_name": "Circle B",
                "space_no": "B-02",
                "platform": "x",
                "account_id": "sample",
                "post_url": second_url,
                "local_image_paths": str(second_image),
            },
        ],
    )
    db_path = tmp_path / "discord_sent.sqlite3"
    client = RaisesThenSucceedsClient()

    result = send_unsent_posts(posts_path, db_path, client)

    assert result == SendResult(sent=1, skipped=0, failed=1, planned=2)
    assert [post.post_url for post in client.calls] == [first_url, second_url]
    store = SentPostStore(db_path)
    assert not store.has_sent(first_url)
    assert store.has_sent(second_url)


class FakeResponse:
    content = b'{"id": "message-1"}'

    def __init__(self):
        self.raised = False

    def raise_for_status(self):
        self.raised = True

    def json(self):
        return {"id": "message-1"}


class RaisesThenSucceedsClient:
    def __init__(self):
        self.calls = []

    def send_post(self, post):
        self.calls.append(post)
        if len(self.calls) == 1:
            raise requests.RequestException("first failed")
        return "message-2"
