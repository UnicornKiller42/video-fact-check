import json

import vfc.pipeline as pipeline
from vfc.pipeline import WORDS_PAYLOAD_LIMIT, claim_request, judge_claim

VERDICT = '{"verdict": "supported", "confidence": 0.9, "reasoning": "x", "evidence": []}'


def test_verdict_request_sends_letters_as_written(monkeypatch):
    sent = []
    monkeypatch.setattr(pipeline, "complete", lambda *args: sent.append(args[3]) or VERDICT)
    passage = {"url": "https://ru.example/", "title": "Москва", "text": "Москва — столица России."}
    judge_claim("openai", "model", "Москва — столица России", [passage])
    (user,) = sent
    assert "Москва — столица России." in user
    assert "\\u" not in user
    assert json.loads(user)["passages"][0]["text"] == passage["text"]


def test_claim_request_sends_letters_as_written():
    transcript = {"text": "東京は日本の首都です", "words": [{"word": "東京", "start": 0.0, "end": 1.0}]}
    request = claim_request(transcript, 5)
    assert '"東京は日本の首都です"' in request
    assert "\\u" not in request
    assert json.loads(request)["words"] == transcript["words"]


def test_long_unspaced_transcript_still_switches_to_time_marks():
    # 80,000 kanji are under the limit as letters but, at more tokens per
    # letter, too much for the model, so the size is judged as before.
    words = [{"word": "東", "start": float(i), "end": i + 0.5} for i in range(80_000)]
    transcript = {"text": "東" * 80_000, "words": words}
    request = json.loads(claim_request(transcript, 5))
    assert "time_marks" in request and "words" not in request
    assert len(json.dumps(transcript)) > WORDS_PAYLOAD_LIMIT


def test_ascii_requests_are_unchanged():
    transcript = {"text": "The Moon landing was in 1969.", "words": []}
    assert claim_request(transcript, 3) == json.dumps(
        {"transcript": transcript["text"], "words": [], "max_claims": 3}
    )
