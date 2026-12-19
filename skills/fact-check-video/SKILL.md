---
name: fact-check-video
description: Run the vfc command-line tool on a video URL or local file and summarize report.json. Use when fact-checking spoken claims in a video.
---

# Fact-check a video

## Run

From a checkout or install of video-fact-check:

```bash
vfc "URL_OR_PATH" -o report --max-claims 8
```

Optional flags:

- `--model MODEL` and `--provider openai|anthropic` select the chat model. Transcription uses the OpenAI Whisper API when `OPENAI_API_KEY` is set, otherwise local faster-whisper.
- `--dry-run` prints estimated calls and does not transcribe, search, or call a model.
- `--cache DIR` reuses transcripts, search hits, fetched pages, and model replies.

Requires one of `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` for claim extraction and verdicts. Search uses `TAVILY_API_KEY`, else `BRAVE_API_KEY` or `BRAVE_SEARCH_API_KEY`. DuckDuckGo HTML search is opt-in only: pass `--search duckduckgo` or set `VFC_ALLOW_DDG=1`. Without a search key and without that opt-in, vfc exits and asks for a key or the opt-in. DuckDuckGo search reads DuckDuckGo's HTML results page. This is an unofficial method, not a DuckDuckGo API, it is subject to DuckDuckGo's terms of use, and you use it at your own risk.

## Summarize

Read `report/report.json` (and `report.html` if a person will open it).

For each claim, report:

- the claim text
- start and end timestamps, and the YouTube link when `video_id` or a YouTube input is present
- verdict and confidence
- the transcript span
- each evidence quote with its URL

State the counts of supported, contradicted, misleading, and unverifiable claims. Note that unverifiable means the pages did not confirm the claim. Do not add sources that are not in the JSON. If `evidence` is empty, say that no verbatim quote was kept.
