from pathlib import Path

from pipeline.audience_review import validate_review_file


def test_audience_review_requires_three_complete_records(tmp_path: Path):
    from pipeline.audience_review import save_reviews

    path = tmp_path / "audience_reviews.json"
    save_reviews(path, {
        "test": "Test 3",
        "participants": [
            {
                "participant_id": f"participant_{index}",
                "audience_segment": "audience",
                "consent_to_quote": True,
                "formats_seen": ["16:9"],
                "what_worked": "clear",
                "what_to_change": "pacing",
                "storyboard_change": "none",
                "quote": "review quote",
            }
            for index in range(1, 4)
        ],
    })
    assert validate_review_file(path) == []
