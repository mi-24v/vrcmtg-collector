from vrcmtg_collector.models import CollectedPost, CreatorProfile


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

    row = post.to_row()
    assert row["hashtags"] == "超メタフェス"
    assert row["image_urls"] == "https://pbs.twimg.com/media/a.jpg"
    assert row["matched_keywords"] == "お品書き|超メタフェス"
