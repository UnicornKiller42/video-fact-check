# video-fact-check

You watch a video, someone says a number or a "fact" with a lot of confidence, and you start to wonder if it's actually true. Checking it by hand means scrubbing back to the moment, writing the sentence down and searching for every claim one by one. I built vfc to do that part for me.

You give it a YouTube link or a video file. It transcribes what is said, pulls out the claims that can be checked, searches the web for each one and writes a report. Every claim gets a verdict (supported, contradicted, misleading or unverifiable), the time it is said in the video, and for YouTube a link that jumps right to that second. The sources come with quotes copied word for word from the pages it found. If a quote is not really on the page, the code throws it out, so the model can't just make up a source.

![A sample report with one misleading and one supported claim](docs/sample-report.png)

*This sample is rendered from the synthetic fixture in `examples/`, and the verdicts were written by hand to show the format, no model was run for it. The full sample is in [examples/sample/report.html](examples/sample/report.html) and [report.md](examples/sample/report.md), and `python examples/make_sample.py` builds it again.*

It's a research aid, not a judge. Please open the sources yourself before you share a result. There is also a Claude Code skill in [`skills/fact-check-video`](skills/fact-check-video/SKILL.md) that runs vfc and sums up the report for you.

## Quickstart

Needs Python 3.10+ and ffmpeg (with ffprobe) on your PATH; pip does not install ffmpeg. `pip install .` installs yt-dlp 2026.07.04 or newer into the same environment as vfc, so you need no copy of your own. For links vfc runs the first `yt-dlp` command on your PATH, so run vfc with that environment active; if the yt-dlp it finds is older, vfc warns (`pip install -U yt-dlp` updates the one in the active environment). A stream that is still live is not recorded: vfc stops and asks you to run it again once the stream has ended.

```bash
pip install .
# local transcription when OPENAI_API_KEY is unset:
pip install '.[local]'

vfc "https://www.youtube.com/watch?v=VIDEO_ID" -o report
# or a local file
vfc path/to/clip.mp4 --max-claims 5 --model gpt-6-luna
```

Outputs `report/report.html`, `report/report.md`, and `report/report.json`. When the run finishes, vfc prints how many claims it checked with the count for each verdict, for example `Checked 4 claims: 1 supported, 1 contradicted, 0 misleading, 2 unverifiable.`, or `No checkable claims found.` when there were none, and the path of the HTML report. A video with no speech in its transcript is not sent to the model: the summary and reports say `No speech found in the audio, so no claims were checked.`, and `report.json` has `"no_speech": true` (it is `false` for every other run). The three files are written together: if one cannot be written, or you press Ctrl-C while they are written, the reports from an earlier run stay as they were. Ctrl-C at any point ends the run with `Stopped by Ctrl-C.` and exit status 130. Output piped into a command that stops reading early, such as `| head -1`, ends the run quietly with status 0. Any other error that stops a run, such as a missing key, an input file that is not found or a `--max-claims` value below 1, prints one message on stderr and ends with exit status 1; an unknown option or an option without its value prints the usage and ends with status 2. Status 0 means a finished run or dry run, `--help` or `--version`, or output piped into a command that stopped reading early, as above; a run that stops with an error leaves the reports from an earlier run in `-o` as they were. An `-o` path that is a file or a folder you cannot write to stops the run with one line before anything is transcribed. A `--cache` path that is a file or cannot be created stops even a dry run the same way. A leading `~` in the input file, `-o` and `--cache` is read as your home folder, even when quoted.

| Option | Default |
| --- | --- |
| `-o`, `--output` | `vfc-out` |
| `--max-claims` | 8 |
| `--search tavily\|brave\|duckduckgo` | Tavily if `TAVILY_API_KEY` is set, else Brave if `BRAVE_API_KEY` or `BRAVE_SEARCH_API_KEY` is set, else DuckDuckGo if `VFC_ALLOW_DDG=1`; with none of them a run stops and asks for a key |
| `--provider openai\|anthropic` | OpenAI if `OPENAI_API_KEY` is set, else Anthropic if `ANTHROPIC_API_KEY` is set; with neither a run stops and asks for a key |
| `--model` | `gpt-6-luna` for OpenAI, `claude-haiku-5-5` for Anthropic |
| `--cache` | `.vfc-cache` |
| `--version` | Prints `vfc` and its version, then exits |

A local file can have any name, spaces and colons included (`talk: part 1.mp4`); vfc hands it to ffmpeg as a plain file, not as a protocol such as `http:`. A `.wav` file is used as it is, unless its path holds a colon, in the file name or in a folder name: then vfc first copies it through ffmpeg, because the local Whisper model would read the name as a protocol.

For a YouTube input each timestamp links to that second of the video. A video ID can only hold letters, digits, `-` and `_`. If the link's ID holds anything else, the report shows plain timestamps without a link. Watch, youtu.be, shorts, live and embed links work, from youtube.com, m., music. and youtube-nocookie.com; a playlist or channel embed (`embed/videoseries`, `embed/live_stream`) gives no links, since it names no single video.

Text from the transcript, the model and the fetched pages is escaped in both reports. A `<script>` tag, a `[link](...)`, an entity such as `&copy;`, `~~strikethrough~~` or a table row such as `| a | b |` spoken in the video or copied from a page shows up as plain text in `report.md` and `report.html`. Bidi controls such as U+202E, which can make "invoice" + U+202E + "fdp.exe" look like "invoiceexe.pdf", and terminal control characters are shown as `[U+202E]` and so on in both reports, the run summary and error messages; `report.json` keeps them as they are. A quoted line that starts with `+ `, `- `, `#`, `1969. ` or a row of `=` or `-` stays a line of the quote instead of turning into a list or a heading. A bare link such as `https://example.org/page?a=1&b=2` or `www.example.org` and an e-mail address are written as `<...>` links in `report.md`, so their `&`, `#`, `_` and `~` are not escaped and the link still opens; a full stop, comma, closing bracket or punctuation outside ASCII, such as `”` or `。`, right after the link is left out of it, unless the bracket closes one opened inside the link, as in `_(film)` or `（曖昧さ回避）`.

`vfc INPUT --dry-run` prints the estimated transcription, model, search, and page-fetch calls and does not contact those services. It needs no API keys: a missing search or model key is shown in the estimate instead of stopping it. The Whisper API takes one upload per ten minutes of audio, so for a local file the dry run reads its length with ffprobe and counts the uploads. For a URL it does not look up the length and shows the count per 10 minutes instead. If a local file does not exist, the dry run stops with the same `file not found` error as a real run instead of printing estimates. Re-runs read transcripts, search results, fetched pages, and the model's claim lists and verdicts from `--cache` (default `.vfc-cache`, in the folder you run vfc from). Each is saved as soon as it arrives, so a run stopped by Ctrl-C or a failed call can be started again with the same command, and it pays only for the claims it had not finished. Each ten-minute Whisper API upload is saved too, so when a later upload of a long video fails, for example with HTTP 429, the rerun uploads only the parts not yet transcribed. A passing rate limit or overload (HTTP 429, 503 or 529) is asked again up to twice, after the wait its Retry-After header names or after 1 and 2 seconds. A Retry-After of more than a minute, or a 429 for an account out of credit, is not asked again: the run ends with the error. A failed DNS lookup, a TLS certificate that cannot be verified or a timeout is named as such in the error, with what to check. A model reply that could not be read, a claim list with no claims in it, a search that found nothing, or a page that came back without text is not saved, so a rerun asks again. If the cache cannot be written during a run, for example because the disk is full, vfc says so once on stderr and finishes the run without caching. Nothing in the cache expires, and a transcript is kept under the link, or a local file's path, size and modification time, whichever transcription made it: a rerun months later reuses the same search results, pages and verdicts, and a transcript made by local faster-whisper is still used after you set `OPENAI_API_KEY`. To search, fetch and transcribe afresh, delete the cache folder or pass another `--cache`.

Each Whisper upload runs two seconds into the next ten minutes, so a word said across the boundary is heard whole once. vfc keeps one copy of the words in that overlap, even when the two uploads time a word at the seam a little differently or a word such as "the" is said twice there. The number of uploads stays the same, except that audio ending within those two seconds of a boundary needs one upload fewer.

## Keys

| Variable | Used for |
| --- | --- |
| `OPENAI_API_KEY` | Whisper transcription and, by default, claim extraction and verdicts |
| `ANTHROPIC_API_KEY` | Claim extraction and verdicts when OpenAI is unset, or with `--provider anthropic` |
| `TAVILY_API_KEY` | Web search (preferred when set) |
| `BRAVE_API_KEY` or `BRAVE_SEARCH_API_KEY` | Web search when Tavily is unset |

With no OpenAI key, transcription uses local `faster-whisper` (`pip install '.[local]'`). Claim extraction and verdicts always need `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`. Choose the chat model with `--model`. A provider chosen with `--provider` needs its own key: without it a run stops with one line before anything is downloaded or transcribed, and a dry run shows the missing key next to the claim model. Spaces and line breaks around a key, such as the carriage return a key file saved on Windows leaves behind, are dropped, and a key that is only spaces counts as unset. A key the service refuses with HTTP 401 or 403 ends the run with an error that names the variable it was read from, such as `OPENAI_API_KEY`, which the Whisper API uses even with `--provider anthropic`.

Search uses Tavily when `TAVILY_API_KEY` is set, otherwise Brave when `BRAVE_API_KEY` or `BRAVE_SEARCH_API_KEY` is set. DuckDuckGo is not used unless you pass `--search duckduckgo` or set `VFC_ALLOW_DDG=1`. DuckDuckGo search reads DuckDuckGo's HTML results page. This is an unofficial method, not a DuckDuckGo API, it is subject to DuckDuckGo's terms of use, and you use it at your own risk.

Each claim is searched as written, cut to its first 50 words and 400 characters, the most Brave and Tavily take. It gets up to three different pages from the first five search results: a result that is skipped, cannot be fetched or has no text gives its place to the next one. Search results that differ only in `http` or `https`, a default port (`:80` for http, `:443` for https), a trailing slash, the `#fragment`, the order of query parameters, or tracking parameters such as `utm_source`, `fbclid` or `gclid` count as the same page, and the https link is the one kept. Each page is fetched only from a public address: a link or redirect to localhost or a private IP address is skipped, though host names are not looked up first. The first 6,000 characters of each page go to the model, with letters such as "é", "ж" or "東" as written rather than as `\u` escapes, as is the transcript.

Downloading videos: vfc uses yt-dlp to download audio from URLs. You are responsible for complying with the terms of service of the sites you download from and with copyright law, and you should only process videos you have the right to download. vfc does not bypass DRM.

## Verdicts and limits

Each atomic claim is labeled:

- **supported** — a fetched page states the claim
- **contradicted** — a fetched page states the opposite
- **misleading** — the wording mixes accurate details with a false implication
- **unverifiable** — the retrieved pages do not settle it, or every proposed quote failed the verbatim check

When the model lists the same claim twice in nearby words, vfc keeps the fuller one. This works for claims in any script, Cyrillic, Hebrew, Arabic, Hindi and Thai included; two claims that only share a number stay separate, and digits such as `٣٨٤`, `३८४` or `３８４` count as the figure 384. Two claims also stay separate when one of them says "not", "never", "no" or a similar word (German "nicht", Russian "не", Hindi "नहीं" and a few more) and the other does not, or when a word was swapped for another and one of those words is capitalised, such as "Delhi" and "Mumbai". Which negation word is used does not matter, so "cannot", "can't", "no" and "never" merge with "not", and "No. 10" is read as a number, not a negation. A common word that is capitalised only because it starts a sentence, such as "Studies", "Research", "Experts" or "The", does not count as a name, so "Studies show ..." and "Research shows ..." merge; "China" or "NASA" at the start of a sentence still count, and so do words that change the claim, such as "Most" and "Few", "Before" and "After" or "We" and "They". Two claims with the same words also stay separate when two names swap places ("Germany beat Brazil" and "Brazil beat Germany", or "Brazil said Germany beat Brazil" and "Brazil said Brazil beat Germany"; "NASA and ESA" is the same as "ESA and NASA", and "NASA, ESA, and JAXA" as "JAXA, NASA, and ESA", but "Germany beat Brazil, Argentina beat Chile" is not "Germany beat Argentina, Brazil beat Chile"), when "not" moved to another word ("not safe, but effective" and "safe, but not effective"), or when a figure has a different short scale ("$2.5bn" and "$2.5m"; after a space only "bn", "mn" and "tn" count, so "2.5 m" is a length). In scripts without capital letters, such as Hindi or Arabic, any swapped word counts, so a claim is sometimes checked twice rather than dropped. A claim that only adds words, such as "actually" or "NASA", still merges into the fuller one, and so does one that names someone again ("Germany beat Brazil" and "Germany beat Brazil, a result Germany celebrated"), but not one that reverses it ("Germany said Brazil beat Germany"). A comma followed by more or fewer than three digits is a decimal comma, so "1,5 Mio" is 1.5 and not 15; "1,500" is still 1500. A figure such as "2.500" is 2.5 in English and 2500 in German, so it is compared as written and does not merge with "2,50".

The model gets the transcript text and every word with its times. For long videos, where that request would pass about 450,000 characters (roughly 150k tokens, about an hour of speech), it gets the text with a time mark about every 30 seconds instead, so a three-hour video needs about 160 KB instead of 2 MB; the exact times are still found in the words. A quote in Chinese, Japanese or Thai, written without spaces, is matched letter by letter against the timed words, keeping decimal points and percent signs, so "3.5亿" is not "35亿". When a quote is in the text but not in the timed words, the model's own time is used, kept inside the video and with the end never before the start. That time may be written as seconds (`12.5` or `12,5`), as `1:02:03.5`, or with units such as `1m30s` or `1h2m3s`. When the model lists a claim whose quoted words are not in the transcript, or leaves out the quote, or no time in the video is found for it, the claim is left out. The terminal summary says how many were left out and why, and report.md and report.html also list which, grouped by reason; `report.json` lists them under `skipped_claims` with their `text` and `reason` (`quote_not_found`, `no_quote`, `no_time` or `no_text`).

A confidence score sits next to the label: a number between 0 and 1, such as `0.85`, in `report.md` and `report.json`, and a percentage, such as 85%, in `report.html`. Quotes are copied from fetched page text and dropped in code when they are not present (whitespace is folded; the words must still match). When the model copies a page's URL with a trailing slash, a #fragment, http for https, tracking parameters such as utm_source, query parameters in another order, or other capital letters in the scheme or host, the quote is still checked against that page, and the report links the URL that was fetched; a URL with another path or other query parameters counts as another page. A source's title is the one the search returned for that page, not one the model wrote, so the model can't give a random page a trusted name; each source in `report.json` has just `url`, `title` and `quote`. When no source quote is kept for a claim, both report.md and report.html say "No verified source quote." under it. The tool does not treat a missing source as proof that a claim is false. It can miss claims, follow weak pages, and misread context. It is a research aid, not a determination of truth.

The model gets the `--max-claims` number with the transcript and is told to skip opinions; a claim it marks as an opinion is dropped without a note. After nearby repeats are merged, vfc keeps the first `--max-claims` claims in the order the model listed them, and the reports list those in the order they are said in the video, whatever order the model gave them in. A claim past the limit is neither checked nor listed in `skipped_claims`, which holds only the claims left out for the reasons above.

## Disclaimer

Verdicts are generated automatically by AI models from web pages retrieved at run time. They can be wrong or incomplete, and they are not a statement of fact by the authors of this tool. A "supported", "contradicted" or "misleading" label means only that the sources found appear to support, contradict or cast doubt on the claim. Before publishing, sharing or relying on a report, open and check every cited source yourself, and consider the context and the law that applies to statements about identifiable people or organisations.

## Example

`examples/fixture/` holds a short synthetic transcript and a page excerpt used to show the shape of the inputs. Unit tests render a report from an in-memory fixture without the network.

## License

MIT. See [LICENSE](LICENSE).
