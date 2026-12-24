"""End-to-end fact-check pipeline."""

from __future__ import annotations

import errno
import hashlib
import json
import math
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlsplit, urlunsplit

from vfc.cache import DiskCache
from vfc.claims import _field_text, first_json_object, parse_claims, transcript_text
from vfc.display import show_one_line, show_path
from vfc.keys import env_key
from vfc.llm import CutOffError, complete, default_model, missing_key, resolve_provider
from vfc.llm import provider_name as llm_provider_name
from vfc.quotes import filter_quotes
from vfc.report import render_html, render_json, render_markdown
from vfc.search import fetch_page, is_fetchable_url, resolve_search, search
from vfc.search import normalize_url as page_key
from vfc.timestamps import youtube_video_id
from vfc.transcribe import (
    CHUNK_OVERLAP_SECONDS,
    CHUNK_SECONDS,
    backslash_host_message,
    folder_input_message,
    media_duration,
    normalize_url,
    prepare_audio,
    timed_words,
    transcribe,
)

CLAIM_SYSTEM = """You extract atomic, checkable factual claims from a transcript.
Return JSON only: {"claims": [{"text": "...", "transcript_span": "exact words from the transcript", "start": 0.0, "end": 1.0, "kind": "fact"}]}.
Include numbers, dates, events, quotes, and scientific statements.
Skip opinions, predictions, jokes, and vague praise. kind must be "fact" or "opinion".
transcript_span must be copied verbatim from the transcript, including word order.
"""

VERDICT_SYSTEM = """You describe what the supplied sources say about one claim. Do not judge the speaker.
Return JSON only:
{"verdict": "supported|contradicted|misleading|unverifiable", "confidence": 0.0, "reasoning": "...", "evidence": [{"url": "...", "quote": "verbatim passage", "title": "..."}]}
Rules:
- supported: the passages state the claim.
- contradicted: the passages state the opposite.
- misleading: the passages show that the claim mixes true details with a false implication.
- unverifiable: the passages do not settle it.
- reasoning must describe what the sources say about the claim, not a judgment of the speaker.
- Every quote must be copied verbatim from a passage. Use that passage's url.
- Do not invent URLs or quotations. If nothing applies, evidence is [].
confidence is between 0 and 1.
"""

VERDICTS = {"supported", "contradicted", "misleading", "unverifiable"}
NO_SOURCES_REASONING = "No source page could be read for this claim."
# When the search itself found nothing, no page was there to read.
NO_RESULTS_REASONING = "The search found no pages for this claim."
# A verdict cut off at the model's output limit is not used or cached. It
# ended the whole run, after the paid calls, and every rerun the same way.
CUT_OFF_REASONING = (
    "The model's verdict was cut off at its output limit, so it was not used."
)


def transcript_cache_key(source: str) -> str:
    """URLs key on themselves; local files on resolved path, size and mtime."""
    url = normalize_url(source)
    if url:
        return _youtube_key(url) or url
    path = Path(source)
    try:
        stat = path.stat()
    except OSError:
        return source
    return f"file:{path.resolve()}:{stat.st_size}:{stat.st_mtime_ns}"


def _youtube_key(url: str) -> str | None:
    """A YouTube link without its share, time and playlist parameters.

    The share button adds a new "si=" to every link it gives, and "t=",
    "feature=" or "list=" do not change the video, so each of them would
    download and transcribe the same video again. Only "v=" is kept.
    """
    video_id = youtube_video_id(url)
    if not video_id:
        return None
    parsed = urlsplit(url)
    query = f"v={video_id}" if parse_qs(parsed.query).get("v") else ""
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, query, ""))


def transcript_cache_keys(source: str) -> list[str]:
    """Every key the source's transcript is kept under, its own key first.

    youtu.be, youtube.com, m.youtube.com and /shorts/ links of one video
    each have a key of their own, so a video run once from a share link and
    again from the address bar was downloaded and transcribed twice. A
    YouTube transcript is also kept under the video's watch link, which any
    form of its link finds. A local file is kept under the hash of its
    bytes as well, which comes first. The own key still finds older caches.
    """
    key = transcript_cache_key(source)
    url = normalize_url(source)
    if not url:
        # The path and time in a file's own key change when it is renamed,
        # moved or copied, which transcribed the same video again.
        content = _file_content_key(source)
        return [content, key] if content else [key]
    video_id = youtube_video_id(url)
    if not video_id:
        return [key]
    shared = f"https://www.youtube.com/watch?v={video_id}"
    return [key] if shared == key else [key, shared]


def _file_content_key(source: str) -> str | None:
    """"file-sha256:" and the hash of a local file's bytes, or None."""
    path = Path(source)
    try:
        if not path.is_file():
            return None
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
    except OSError:
        return None
    return f"file-sha256:{digest.hexdigest()}"


def _readable_transcript(value: Any) -> bool:
    """Whether a cached transcript has the shape vfc writes.

    That is a dict with a "text" string, a "words" list of word objects, or
    both. Any other JSON value, from a hand edit or another tool's file,
    ended the run with AttributeError, or as {"segments": ...} gave "No
    speech found" for a video full of speech. So did a words list of plain
    strings, as its entries were left out as unreadable. Such an entry counts
    as missing, so the video is transcribed again and the new transcript
    takes its place.
    """
    if not isinstance(value, dict):
        return False
    text = value.get("text")
    words = value.get("words")
    if text is not None and not isinstance(text, str):
        return False
    if words is not None and not isinstance(words, list):
        return False
    if isinstance(words, list) and not all(isinstance(word, dict) for word in words):
        return False
    return isinstance(text, str) or isinstance(words, list)


def _readable_hits(value: Any) -> bool:
    """Whether cached search results have the shape vfc writes.

    That is a list of result objects, each with a "url" string. A dict, a
    list of plain links or a URL that is not text, from a hand edit or
    another tool's file, ended the run with AttributeError after the paid
    calls. Such an entry counts as missing, so the claim is searched again
    and the new results take its place. An empty list was never kept, as
    no results is often a passing outage, so it is searched again too.
    """
    if not isinstance(value, list) or not value:
        return False
    return all(isinstance(hit, dict) and isinstance(hit.get("url"), str) for hit in value)


def _transcript_at(cache: DiskCache, key: str) -> Any | None:
    transcript = cache.get("transcript", key)
    return transcript if _readable_transcript(transcript) else None


def _cached_transcript(cache: DiskCache, keys: list[str]) -> Any | None:
    for key in keys:
        transcript = _transcript_at(cache, key)
        if transcript is not None:
            return transcript
    return None


def _find_transcript(
    cache: DiskCache, source: str, remember: bool = False
) -> tuple[Any | None, list[str]]:
    """The cached transcript, or None, and every key to keep a new one under.

    Hashing reads the whole file, which takes a while for a long video, so a
    local file's own key is tried first: a rerun of a file that was not
    moved is found with one stat, as before the hash key came in. With
    remember, a transcript found by the hash of a moved or copied file is
    kept under its own key too, so its next rerun needs one stat as well.
    """
    own = None
    if not normalize_url(source):
        own = transcript_cache_key(source)
        transcript = _transcript_at(cache, own)
        if transcript is not None:
            return transcript, [own]
    keys = transcript_cache_keys(source)
    transcript = _cached_transcript(cache, keys)
    if transcript is not None and remember and own is not None:
        # A transcript cached before word times were checked may hold a
        # NaN or infinite one, which json.dump writes as bare NaN or
        # Infinity, not JSON. The copy leaves such words out.
        transcript = timed_words(transcript)
        # Only saves time on the next run, so a cache that cannot be
        # written is passed over without the warning a paid result gets.
        cache.set("transcript", own, transcript, warn=False)
    return transcript, keys


PER_CHUNK_NOTE = "1 call per 10 minutes of audio"

# Search results asked for per claim, and the pages with text that are
# sent to the model. The extra results stand in for pages that fail.
SEARCH_RESULTS = 5
SOURCES_PER_CLAIM = 3

# Cache folder for the text of fetched pages. Raise its number when a
# change to fetch_page or html_to_text gives cached pages other text, as
# reading a page by its byte order mark and more block tags did (v2),
# leaving out hidden elements did (v3) and reading a text/plain page as
# written, not as HTML, did (v4), so they are fetched again. Search
# results, transcripts and replies stay.
PAGE_CACHE = "page-v4"


def estimate_calls(
    *,
    transcript_cached: bool,
    max_claims: int,
    use_api_transcription: bool,
    audio_seconds: float | None = None,
) -> dict[str, int | str]:
    """Count the calls a run would make.

    The Whisper API gets one upload per ten-minute chunk. When the length
    of the audio is unknown, the API count is given as a rate instead.
    """
    claims = max(0, max_claims)
    api: int | str = 0
    if use_api_transcription and not transcript_cached:
        if audio_seconds:
            api = max(
                1, math.ceil((audio_seconds - CHUNK_OVERLAP_SECONDS) / CHUNK_SECONDS)
            )
        else:
            api = PER_CHUNK_NOTE
    return {
        "transcription_api": api,
        "transcription_local": 0 if transcript_cached or use_api_transcription else 1,
        "claim_extraction_llm": 1,
        "searches": claims,
        "page_fetches_max": claims * SEARCH_RESULTS,
        "verdict_llm": claims,
    }


TIME_MARK_SECONDS = 30
TIME_MARK_WORDS = 6


def time_marks(words: Any) -> list[list]:
    """[start, "first few words"] about every 30 seconds of the transcript.

    Every word with its times makes the claim request about 2 MB for a
    three-hour video, over the model's context limit. The exact times are
    found in code from the words, so for a long video the model only needs
    a rough position.
    """
    marks: list[list] = []
    if not isinstance(words, list):
        return marks
    next_at: float | None = None
    for index, word in enumerate(words):
        if not isinstance(word, dict):
            continue
        try:
            start = float(word.get("start"))
        except (TypeError, ValueError, OverflowError):
            continue
        if not math.isfinite(start) or (next_at is not None and start < next_at):
            continue
        following = words[index : index + TIME_MARK_WORDS]
        text = " ".join(
            str(item.get("word") or "").strip() for item in following if isinstance(item, dict)
        ).strip()
        if text:
            marks.append([round(start, 1), text])
            next_at = start + TIME_MARK_SECONDS
    return marks


# Largest word-level claim request, in characters. Timed-word JSON runs at
# about 3 characters a token, so this is roughly 150k tokens: room in a
# 200k-token context for the system prompt and the reply (up to 16k tokens,
# see llm._ANTHROPIC_MAX_TOKENS). That is about an hour of speech; a
# three-hour video comes to about 2 MB.
WORDS_PAYLOAD_LIMIT = 450_000

TIME_MARKS_NOTE = (
    "Each time mark is [seconds, the words said from then on]. "
    "Estimate start and end in seconds from the nearest marks."
)


def claim_request(transcript: dict, max_claims: int) -> str:
    """The claim-extraction request: the text with every timed word, or,
    when that would be over WORDS_PAYLOAD_LIMIT, the text with time_marks."""
    text = transcript.get("text")
    words = {"transcript": text, "words": transcript.get("words"), "max_claims": max_claims}
    # The size is judged on the escaped form, as before: a Chinese or Russian
    # letter counts six characters there, which keeps a transcript in those
    # scripts, at more tokens per letter, inside the model's context.
    if len(json.dumps(words)) <= WORDS_PAYLOAD_LIMIT:
        return model_json(words)
    return model_json(
        {
            "transcript": text,
            "time_marks": time_marks(transcript.get("words")),
            # CLAIM_SYSTEM stays the same for both requests, so the long
            # one says here how to read its marks.
            "time_marks_note": TIME_MARKS_NOTE,
            "max_claims": max_claims,
        }
    )


def model_json(data: Any, indent: int | None = None) -> str:
    """JSON for a model request, with letters as written, not \\u escapes.

    Escaped, "Москва" reached the model as "\\u041c\\u043e..." and the
    transcript of a Japanese video likewise: several times the tokens, and
    the transcript and page quotes the model must copy word for word were
    in a form it had to decode first. The HTTP body is still escaped JSON.
    """
    return json.dumps(data, indent=indent, ensure_ascii=False)


def _extract_json_object(raw: str) -> dict:
    text = (raw or "").strip()
    # A passage the model showed as JSON may come in a ``` block before the
    # verdict's: the first fenced object with a "verdict" key is the reply.
    for start in re.finditer(r"```(?:json)?\s*(?=\{)", text):
        try:
            data = first_json_object(text[start.end():])
        except ValueError:
            continue
        if isinstance(data, dict) and "verdict" in data:
            return data
    # The block that holds the object, as for claims: the first ``` block
    # may be a passage the model showed, and a quote may hold "```".
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    data = first_json_object(text)
    if not isinstance(data, dict):
        raise ValueError("expected JSON object")
    return data


def parse_confidence(value: Any) -> float:
    """0..1 from 0.85, "0.85", "0,85", 85, or "85%"; 0.0 when unreadable."""
    if isinstance(value, bool):
        return 0.0
    percent = False
    if isinstance(value, str):
        value = value.strip()
        if value.endswith("%"):
            percent = True
            value = value[:-1].strip()
        # A decimal comma, as in "0,85"; float() reads it as nothing.
        if re.fullmatch(r"\d+,\d+", value):
            value = value.replace(",", ".")
    try:
        confidence = float(value or 0)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    if not math.isfinite(confidence):
        return 0.0
    # Above 1 the model meant a percentage (85 means 0.85).
    if percent or 1.0 < confidence <= 100.0:
        confidence /= 100.0
    return max(0.0, min(1.0, confidence))


def _passes(check: Callable[[str], Any] | None, raw: str) -> bool:
    """Whether check, if any, takes raw without a ValueError."""
    try:
        if check is not None:
            check(raw)
    except ValueError:
        return False
    return True


def cached_complete(
    cache: DiskCache | None,
    provider: str,
    model: str,
    system: str,
    user: str,
    check: Callable[[str], Any] | None = None,
) -> str:
    """complete(), with each readable reply kept in the cache.

    A run stopped late, by Ctrl-C or a failed call, then costs no model
    calls for the claims and verdicts it already has. A reply that check
    rejects with ValueError is returned but not kept, so a rerun asks again.
    A cached reply that check rejects, kept by an older vfc or a hand edit,
    counts as missing the same way, and the new reply takes its place.
    """
    key = json.dumps([provider, model, system, user])
    if cache is not None:
        raw = cache.get("llm", key)
        if isinstance(raw, str) and _passes(check, raw):
            return raw
    raw = complete(provider, model, system, user)
    if cache is None or not _passes(check, raw):
        return raw
    cache.set("llm", key, raw)
    return raw


def _require_claims(raw: str, transcript: dict, max_claims: int) -> None:
    """Raise ValueError unless raw reads as at least one claim.

    A reply with no claims is not kept, so a rerun asks the model again.
    """
    if not parse_claims(raw, transcript, max_claims=max_claims):
        raise ValueError("the model's reply holds no claims")


def _verdict_text(value: Any) -> str:
    """Text from a verdict field; a list of strings is joined, other types give ""."""
    if isinstance(value, list) and value and all(isinstance(part, str) for part in value):
        return " ".join(part.strip() for part in value if part.strip())
    return _field_text(value)


def judge_claim(
    provider: str,
    model: str,
    claim_text: str,
    passages: list[dict],
    cache: DiskCache | None = None,
) -> dict:
    user = model_json({"claim": claim_text, "passages": passages}, indent=2)
    try:
        raw = cached_complete(
            cache, provider, model, VERDICT_SYSTEM, user, check=_extract_json_object
        )
    except CutOffError:
        return {
            "verdict": "unverifiable",
            "confidence": 0.0,
            "reasoning": CUT_OFF_REASONING,
            "evidence": [],
        }
    try:
        data = _extract_json_object(raw)
    except ValueError:
        return {
            "verdict": "unverifiable",
            "confidence": 0.0,
            "reasoning": "The model's verdict response could not be parsed.",
            "evidence": [],
        }
    # Models often bold or quote the label, or end it with a full stop:
    # "**Contradicted**", "Supported.". Only the marks around it are dropped.
    verdict = re.sub(r"^[\W_]+|[\W_]+$", "", _verdict_text(data.get("verdict")).lower())
    confidence = parse_confidence(data.get("confidence"))
    if verdict not in VERDICTS:
        verdict = "unverifiable"
        # The confidence was for a verdict that is not kept ("false" at 0.95).
        confidence = 0.0
    evidence = data.get("evidence") or []
    # One source is often written as an object, not a list of one.
    if isinstance(evidence, dict):
        evidence = [evidence]
    if not isinstance(evidence, list):
        evidence = []
    evidence = [item for item in evidence if isinstance(item, dict)]
    return {
        "verdict": verdict,
        "confidence": confidence,
        "reasoning": _verdict_text(data.get("reasoning")),
        "evidence": evidence,
    }


def match_evidence_urls(evidence: list[dict], pages: dict[str, str]) -> list[dict]:
    """Point each quote at the fetched page its URL names.

    The model often copies a passage URL with a trailing slash added or
    dropped, a #fragment, http for https, a utm_* parameter, or another
    case in the scheme or host. That is
    still the same page, so the quote is checked against it (and the report
    links the URL that was fetched) instead of being thrown out.
    """
    by_key: dict[str, str] = {}
    for url in pages:
        by_key.setdefault(page_key(url), url)
    matched = []
    for item in evidence:
        url = item.get("url")
        if isinstance(url, str) and url not in pages:
            fetched = by_key.get(page_key(url))
            if fetched is not None:
                item = {**item, "url": fetched}
        matched.append(item)
    return matched


def run(
    source: str,
    *,
    out_dir: Path,
    cache_dir: Path,
    model: str | None,
    provider: str | None,
    max_claims: int,
    dry_run: bool,
    search_choice: str | None = None,
) -> dict[str, Any]:
    import os

    source = normalize_url(source) or source
    # Before any cache lookup or download: see backslash_host_message.
    if normalize_url(source) and (message := backslash_host_message(source)):
        raise SystemExit(message)

    cache = _open_cache(cache_dir)
    provider_name = None
    model_name = model
    if not dry_run:
        provider_name = resolve_provider(provider)
        model_name = model or default_model(provider_name)
    elif provider:
        # A dry run needs no keys, so a missing one is shown, not an error.
        provider_name = llm_provider_name(provider)
        model_name = model or default_model(provider_name)

    use_api = bool(env_key("OPENAI_API_KEY"))
    if dry_run:
        cached_transcript = _find_transcript(cache, source)[0] is not None
        # Only a local file's length is probed. Looking up a URL's length
        # would need the network, so its count stays a rate.
        audio_seconds = None
        if not cached_transcript and not normalize_url(source) and not Path(source).exists():
            # The same message a real run gives, instead of estimates for nothing.
            raise SystemExit(f"file not found: {show_path(source)}")
        if not cached_transcript and not normalize_url(source) and Path(source).is_dir():
            raise SystemExit(folder_input_message(source))
        if use_api and not cached_transcript and not normalize_url(source):
            audio_seconds = media_duration(Path(source))
        calls = estimate_calls(
            transcript_cached=cached_transcript,
            max_claims=max_claims,
            use_api_transcription=use_api,
            audio_seconds=audio_seconds,
        )
        # A dry run needs no keys: a missing search key is shown, as a
        # missing model key is, instead of ending the run half printed.
        try:
            backend_name = resolve_search(search_choice)
        except SystemExit as exc:
            backend_name = f"(not available: {exc.code})"
        print("Dry run. Estimated calls if nothing else is cached:")
        for name, count in calls.items():
            print(f"  {name}: {count}")
        shown_model = model_name
        if provider_name and missing_key(provider_name):
            shown_model = f"{shown_model} (needs {missing_key(provider_name)})"
        if provider_name is None:
            # Name the model a real run would pick, so a set key is not
            # reported as missing. A --model with no key at all is shown
            # with the keys it needs, as a real run would stop on it.
            try:
                picked = default_model(resolve_provider(None))
            except SystemExit:
                needs = "(needs OPENAI_API_KEY or ANTHROPIC_API_KEY)"
                shown_model = f"{shown_model} {needs}" if shown_model else needs
            else:
                shown_model = shown_model or picked
        print(f"  search backend: {backend_name}")
        # The name is typed by the user or a script, so an escape code, a
        # bidi control or a line break in it is shown as it is in the
        # "Report:" line.
        print(f"  claim model: {show_one_line(shown_model)}")
        return {"dry_run": True, "estimates": calls}

    # Pick the search backend before the slow download and transcription,
    # so a missing search key is reported straight away.
    backend = resolve_search(search_choice)
    # Likewise an output folder that cannot be written, which would
    # otherwise fail only after every paid call has been made.
    _check_out_dir(out_dir)

    # Found only now, as hashing a long local file takes a while.
    transcript, transcript_keys = _find_transcript(cache, source, remember=True)
    if transcript is None:
        # A fresh folder per run, so audio left over from another video
        # can never be picked up and cached under this one's key.
        with tempfile.TemporaryDirectory(prefix="vfc-") as work:
            audio = prepare_audio(source, Path(work))
            transcript = transcribe(audio, cache=cache)
        for key in transcript_keys:
            cache.set("transcript", key, transcript)
    else:
        transcript = timed_words(transcript)

    skipped: list[dict] = []
    # A silent or music-only video has no words to check. Asking the model
    # anyway costs a call on every run, as a reply without claims is not
    # cached, and any claims it makes up would be listed as left out.
    no_speech = not transcript_text(transcript).strip()
    if no_speech:
        claims = []
    else:
        raw_claims = cached_complete(
            cache,
            provider_name,
            model_name,
            CLAIM_SYSTEM,
            claim_request(transcript, max_claims),
            check=lambda raw: _require_claims(raw, transcript, max_claims),
        )
        claims = parse_claims(raw_claims, transcript, max_claims=max_claims, skipped=skipped)
        # The model does not always list claims in the order they are said,
        # and the reports number them, so they go in video order. The sort is
        # stable and comes after the --max-claims cut, which keeps the
        # model's own choice of claims.
        claims.sort(key=lambda claim: (claim.start, claim.end))
    judged: list[dict] = []
    for claim in claims:
        query = claim.text
        # Results from one backend must not answer for another one.
        search_key = f"{backend}\n{query}"
        hits = cache.get("search", search_key)
        if not _readable_hits(hits):
            hits = search(query, limit=SEARCH_RESULTS, backend=backend)
            # No results is often a rate limit or a passing outage, so it
            # is not kept: a rerun searches again instead of reusing nothing.
            if hits:
                cache.set("search", search_key, hits)
        passages = []
        pages: dict[str, str] = {}
        titles: dict[str, str] = {}
        # Up to SOURCES_PER_CLAIM pages with text. A result that cannot be
        # fetched or has no text gives its place to the next one, so a
        # single blocked site does not leave the claim with fewer sources.
        for hit in hits or []:
            if len(passages) >= SOURCES_PER_CLAIM:
                break
            url = hit.get("url") or ""
            if not is_fetchable_url(url):
                continue
            page = cache.get(PAGE_CACHE, url)
            # A page without text is often a block page or a passing error,
            # so it is fetched again instead of read from the cache. Older
            # runs did cache such pages, so a blank entry counts as missing.
            if not isinstance(page, str) or not page.strip():
                try:
                    page = fetch_page(url)
                except Exception:
                    continue
                if not isinstance(page, str) or not page.strip():
                    continue
                cache.set(PAGE_CACHE, url, page)
            pages[url] = page
            titles[url] = " ".join(_verdict_text(hit.get("title")).split())
            passages.append(
                {
                    "url": url,
                    "title": titles[url],
                    "text": page[:6000],
                }
            )
        if passages:
            verdict = judge_claim(provider_name, model_name, claim.text, passages, cache)
        else:
            # With no page to quote, any verdict would be downgraded below,
            # so asking the model only costs a call.
            verdict = {
                "verdict": "unverifiable",
                "confidence": 0.0,
                "reasoning": NO_SOURCES_REASONING if hits else NO_RESULTS_REASONING,
                "evidence": [],
            }
        verified = [
            # The title is the search result's, not the model's: the model
            # could put a trusted name on any page. Other keys it adds are dropped.
            {"url": item["url"], "title": titles.get(item["url"], ""), "quote": item["quote"]}
            for item in filter_quotes(match_evidence_urls(verdict["evidence"], pages), pages)
        ]
        reasoning = verdict["reasoning"]
        label = verdict["verdict"]
        confidence = verdict["confidence"]
        if label != "unverifiable" and not verified:
            label = "unverifiable"
            # The old confidence belonged to the discarded verdict.
            confidence = 0.0
            reasoning = (
                reasoning + " Verdict downgraded: no quote survived verbatim checks."
            ).strip()
        judged.append(
            {
                **claim.to_dict(),
                "verdict": label,
                "confidence": confidence,
                "reasoning": reasoning,
                "evidence": verified,
            }
        )

    report = {
        "input": source,
        "video_id": youtube_video_id(source),
        "model": model_name,
        "provider": provider_name,
        "claims": judged,
        # Claims the model listed that were left out, each with its reason.
        "skipped_claims": skipped,
        # Always written, so readers of report.json see false, not a missing key.
        "no_speech": no_speech,
    }
    write_report(report, out_dir)
    return report


def _open_cache(cache_dir: Path) -> DiskCache:
    """The cache, or one line saying why its folder cannot be used."""
    if cache_dir.exists() and not cache_dir.is_dir():
        raise SystemExit(f"Cannot use cache folder {show_path(cache_dir)}: it is a file, not a folder")
    try:
        return DiskCache(cache_dir)
    except OSError as exc:
        reason = exc.strerror or str(exc)
        raise SystemExit(f"Cannot use cache folder {show_path(cache_dir)}: {reason}") from None


def _out_dir_error(out_dir: Path, exc: OSError) -> SystemExit:
    reason = exc.strerror or str(exc)
    return SystemExit(f"Cannot write reports to {show_path(out_dir)}: {reason}")


def _check_out_dir(out_dir: Path) -> None:
    if out_dir.exists() and not out_dir.is_dir():
        raise SystemExit(f"Cannot write reports to {show_path(out_dir)}: it is a file, not a folder")
    # Nothing is created here: a run that fails later, such as on a
    # mistyped input file, must not leave an empty folder behind.
    # write_report makes the folder; this checks the nearest existing one.
    existing = out_dir.absolute()
    while not existing.exists() and existing != existing.parent:
        # A link to nothing makes the folder's mkdir fail with "File
        # exists" once the reports are written, after every paid call.
        if existing.is_symlink():
            where = "it" if existing == out_dir.absolute() else show_path(existing)
            raise SystemExit(f"Cannot write reports to {show_path(out_dir)}: {where} is a broken link")
        existing = existing.parent
    if not existing.is_dir():
        raise SystemExit(f"Cannot write reports to {show_path(out_dir)}: Not a directory")
    if not os.access(existing, os.W_OK | os.X_OK):
        raise SystemExit(f"Cannot write reports to {show_path(out_dir)}: Permission denied")
    # A folder in a report's place is refused by _write_report as well, but
    # only at the end. A link to a folder is not refused, as there.
    if existing == out_dir.absolute():
        for name in REPORT_NAMES:
            final = out_dir / name
            if final.is_dir() and not final.is_symlink():
                raise SystemExit(
                    f"Cannot write reports to {show_path(out_dir)}: {name} is a folder, not a file"
                )


REPORT_NAMES = ("report.html", "report.md", "report.json")


def write_report(report: dict, out_dir: Path) -> None:
    try:
        _write_report(report, out_dir)
    except OSError as exc:
        raise _out_dir_error(out_dir, exc) from None


# Half of a surrogate pair, such as a model reply's "\ud83d" escape with the
# other half missing. UTF-8 cannot hold one, so writing it would fail.
_LONE_SURROGATE = re.compile("[\ud800-\udfff]")


def _utf8_text(text: str) -> str:
    """The text with each lone surrogate shown as U+FFFD."""
    return _LONE_SURROGATE.sub("\ufffd", text)


def _write_report(report: dict, out_dir: Path) -> None:
    """Write all three reports, or none of them.

    Each file goes to a temporary name in the same folder first and is moved
    into place only once all of them are written, so a failure or Ctrl-C never
    leaves a new report next to older ones from a previous run.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    texts = {
        "report.html": lambda: render_html(report),
        "report.md": lambda: render_markdown(report),
        # Letters as written, not \u escapes: "Köln", not "K\u00f6ln".
        # render_json has turned every NaN and infinity into null, so one
        # that gets through is a bug and stops the run here.
        "report.json": lambda: json.dumps(
            render_json(report), indent=2, ensure_ascii=False, allow_nan=False
        ),
    }
    written: list[tuple[Path, Path]] = []
    try:
        for name, text in texts.items():
            tmp = out_dir / f".{name}.{os.getpid()}.tmp"
            written.append((tmp, out_dir / name))
            tmp.write_text(_utf8_text(text()), encoding="utf-8")
        # A folder in a report's place makes its os.replace fail. Checked for
        # all three first, so no report is replaced when one of them cannot be.
        # A symlink to a folder is not refused: os.replace renames over the
        # link itself, as it does over a link to a file.
        for _, final in written:
            if final.is_dir() and not final.is_symlink():
                raise IsADirectoryError(errno.EISDIR, f"{final.name} is a folder, not a file")
        for tmp, final in written:
            os.replace(tmp, final)
    except BaseException:
        for tmp, _ in written:
            try:
                tmp.unlink()
            except OSError:
                pass
        raise
