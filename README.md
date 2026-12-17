# video-fact-check

You watch a video, someone says a number or a "fact" with a lot of confidence, and you start to wonder if it's actually true. Checking it by hand means scrubbing back to the moment, writing the sentence down and searching for every claim one by one. I built vfc to do that part for me.

You give it a YouTube link or a video file. It transcribes what is said, pulls out the claims that can be checked, searches the web for each one and writes a report. Every claim gets a verdict (supported, contradicted, misleading or unverifiable), the time it is said in the video, and for YouTube a link that jumps right to that second. The sources come with quotes copied word for word from the pages it found. If a quote is not really on the page, the code throws it out, so the model can't just make up a source.

![A sample report with one misleading and one supported claim](docs/sample-report.png)

*This sample is rendered from the synthetic fixture in `examples/`, and the verdicts were written by hand to show the format, no model was run for it. The full sample is in [examples/sample/report.html](examples/sample/report.html) and [report.md](examples/sample/report.md), and `python examples/make_sample.py` builds it again.*

It's a research aid, not a judge. Please open the sources yourself before you share a result. There is also a Claude Code skill in [`skills/fact-check-video`](skills/fact-check-video/SKILL.md) that runs vfc and sums up the report for you.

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

`vfc INPUT --dry-run` prints the estimated transcription, model, search, and page-fetch calls and does not contact those services. The Whisper API takes one upload per ten minutes of audio, so for a local file the dry run reads its length with ffprobe and counts the uploads. For a URL it does not look up the length and shows the count per 10 minutes instead. Re-runs read transcripts, search results, and fetched pages from `--cache` (default `.vfc-cache`).

## Keys

| Variable | Used for |
| --- | --- |
| `OPENAI_API_KEY` | Whisper transcription and, by default, claim extraction and verdicts |
| `ANTHROPIC_API_KEY` | Claim extraction and verdicts when OpenAI is unset, or with `--provider anthropic` |
| `TAVILY_API_KEY` | Web search (preferred when set) |
| `BRAVE_API_KEY` or `BRAVE_SEARCH_API_KEY` | Web search when Tavily is unset |

With no OpenAI key, transcription uses local `faster-whisper` (`pip install '.[local]'`). Claim extraction and verdicts always need `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`. Choose the chat model with `--model`.

Search uses Tavily when `TAVILY_API_KEY` is set, otherwise Brave when `BRAVE_API_KEY` or `BRAVE_SEARCH_API_KEY` is set. DuckDuckGo is not used unless you pass `--search duckduckgo` or set `VFC_ALLOW_DDG=1`. DuckDuckGo search reads DuckDuckGo's HTML results page. This is an unofficial method, not a DuckDuckGo API, it is subject to DuckDuckGo's terms of use, and you use it at your own risk.

Downloading videos: vfc uses yt-dlp to download audio from URLs. You are responsible for complying with the terms of service of the sites you download from and with copyright law, and you should only process videos you have the right to download. vfc does not bypass DRM.

## Verdicts and limits

Each atomic claim is labeled:

- **supported** — a fetched page states the claim
- **contradicted** — a fetched page states the opposite
- **misleading** — the wording mixes accurate details with a false implication
- **unverifiable** — the retrieved pages do not settle it, or every proposed quote failed the verbatim check

A confidence score between 0 and 1 sits next to the label. Quotes are copied from fetched page text and dropped in code when they are not present (whitespace is folded; the words must still match). The tool does not treat a missing source as proof that a claim is false. It can miss claims, follow weak pages, and misread context. It is a research aid, not a determination of truth.

## Disclaimer

Verdicts are generated automatically by AI models from web pages retrieved at run time. They can be wrong or incomplete, and they are not a statement of fact by the authors of this tool. A "supported", "contradicted" or "misleading" label means only that the sources found appear to support, contradict or cast doubt on the claim. Before publishing, sharing or relying on a report, open and check every cited source yourself, and consider the context and the law that applies to statements about identifiable people or organisations.

## Example

`examples/fixture/` holds a short synthetic transcript and a page excerpt used to show the shape of the inputs. Unit tests render a report from an in-memory fixture without the network.

## License

MIT. See [LICENSE](LICENSE).
