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
- `--search tavily|brave|duckduckgo` picks the search backend instead of the one the keys below choose.
- `--cache DIR` reuses transcripts, search hits, fetched pages, and model replies (default `.vfc-cache` in the current folder). Nothing in it expires, so a rerun with the same options gives the same sources and verdicts. Another `--search` searches again, another `--provider` or `--model` asks the model again for claims and verdicts, and another `--max-claims` asks again for the claims. For fresh searches, delete the folder or pass another `--cache`.

Requires one of `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` for claim extraction and verdicts. Search uses `TAVILY_API_KEY`, else `BRAVE_API_KEY` or `BRAVE_SEARCH_API_KEY`. DuckDuckGo HTML search is opt-in only: pass `--search duckduckgo` or set `VFC_ALLOW_DDG=1`. Without a search key and without that opt-in, vfc exits and asks for a key or the opt-in. DuckDuckGo search reads DuckDuckGo's HTML results page. This is an unofficial method, not a DuckDuckGo API, it is subject to DuckDuckGo's terms of use, and you use it at your own risk.

If vfc exits with a non-zero status (1 when it cannot run, such as a missing key or input file, 2 for a bad option), report its stderr message and do not read `report.json`: a file there is from an earlier run.

## Summarize

Read `report/report.json` (and `report.html` if a person will open it).

For each claim, report:

- the claim text
- start and end timestamps, and the YouTube link when `video_id` or a YouTube input is present
- verdict and confidence
- the transcript span
- each evidence quote with its URL

`claims` holds at most `--max-claims` claims, the first ones the model listed; claims past that limit and claims the model marked as opinions are not in the JSON at all, so do not call the list complete. `skipped_claims` lists the other claims the model gave that were left out, each with `text` and `reason`: `quote_not_found` (the quoted words are not in the transcript), `no_time` (no time in the video was found for them), `no_quote` (the model gave no quote from the transcript) or `no_text` (the model gave a quote but no claim, so `text` is that quote); name them. If `no_speech` is true, say the video had no speech, not that it made no checkable claims.

State the counts of supported, contradicted, misleading, and unverifiable claims. Note that unverifiable means the tool did not confirm or refute the claim, not that it is false: the pages may not settle it, or the search may have found no page that could be read, so give the claim's `reasoning`. Do not add sources that are not in the JSON. If `evidence` is empty, say that no verbatim quote was kept.
