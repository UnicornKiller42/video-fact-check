from vfc.report import DISCLAIMER, render_html, render_json, render_markdown

REPORT = {
    "input": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    "video_id": "dQw4w9WgXcQ",
    "claims": [
        {
            "text": "Twelve astronauts walked on the Moon.",
            "transcript_span": "landed twelve astronauts on the Moon",
            "start": 12.0,
            "end": 18.2,
            "verdict": "supported",
            "confidence": 0.82,
            "reasoning": "Matches the fetched NASA passage.",
            "evidence": [
                {
                    "url": "https://example.test/apollo",
                    "quote": "twelve astronauts walked on the Moon",
                    "title": "Apollo",
                }
            ],
        },
        {
            "text": "The program cost one dollar.",
            "transcript_span": "cost 25 billion dollars.",
            "start": 40.0,
            "end": 44.0,
            "verdict": "contradicted",
            "confidence": 0.7,
            "reasoning": "The page states about 25.4 billion dollars.",
            "evidence": [],
        },
    ],
}


def test_html_has_verdict_colors_and_youtube_link():
    html = render_html(REPORT)
    assert "supported" in html
    assert "#1b7f4a" in html or "verdict-supported" in html
    assert "t=12s" in html
    assert "twelve astronauts walked on the Moon" in html
    assert "https://example.test/apollo" in html
    assert "contradicted" in html


def test_markdown_and_json_round_trip_fields():
    md = render_markdown(REPORT)
    assert "Twelve astronauts walked on the Moon." in md
    assert "supported" in md
    assert "https://example.test/apollo" in md
    data = render_json(REPORT)
    assert data["claims"][0]["verdict"] == "supported"
    assert data["claims"][0]["start"] == 12.0
    assert data["disclaimer"] == DISCLAIMER
    assert DISCLAIMER in md
    assert DISCLAIMER in render_html(REPORT)


def test_disclaimer_when_no_claims():
    empty = {"input": "clip.mp4", "claims": []}
    assert DISCLAIMER in render_html(empty)
    assert DISCLAIMER in render_markdown(empty)
    assert render_json(empty)["disclaimer"] == DISCLAIMER
    assert render_json(empty)["claims"] == []
