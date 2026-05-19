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
