# video-fact-check

Fact-check the spoken claims in any video from the command line.

## Quickstart

```bash
pip install .
# local transcription when OPENAI_API_KEY is unset:
pip install '.[local]'

vfc "https://www.youtube.com/watch?v=VIDEO_ID" -o report
# or a local file
vfc path/to/clip.mp4 --max-claims 5 --model gpt-4o-mini
```

Outputs `report/report.html`, `report/report.md`, and `report/report.json`.

`vfc INPUT --dry-run` prints the estimated transcription, model, search, and page-fetch calls and does not contact those services. Re-runs read transcripts, search results, and fetched pages from `--cache` (default `.vfc-cache`).

## Keys

| Variable | Used for |
| --- | --- |
| `OPENAI_API_KEY` | Whisper transcription and, by default, claim extraction and verdicts |
| `ANTHROPIC_API_KEY` | Claim extraction and verdicts when OpenAI is unset, or with `--provider anthropic` |
| `TAVILY_API_KEY` | Web search (preferred when set) |
| `BRAVE_API_KEY` or `BRAVE_SEARCH_API_KEY` | Web search when Tavily is unset |

With no search key, search uses DuckDuckGo's HTML results. With no OpenAI key, transcription uses local `faster-whisper` (`pip install '.[local]'`). Claim extraction and verdicts always need `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`. Choose the chat model with `--model`.

## Verdicts and limits

Each atomic claim is labeled:

- **supported** — a fetched page states the claim
- **contradicted** — a fetched page states the opposite
- **misleading** — the wording mixes accurate details with a false implication
- **unverifiable** — the retrieved pages do not settle it, or every proposed quote failed the verbatim check

A confidence score between 0 and 1 sits next to the label. Quotes are copied from fetched page text and dropped in code when they are not present (whitespace is folded; the words must still match). The tool does not treat a missing source as proof that a claim is false. It can miss claims, follow weak pages, and misread context. It is a research aid, not a determination of truth.

## Example

No API keys were available when this repository was assembled, so there is no report generated from a live video. `examples/fixture/` holds a short synthetic transcript and a page excerpt used to show the shape of the inputs. Unit tests render a report from an in-memory fixture without the network.

## License

MIT. See [LICENSE](LICENSE).
