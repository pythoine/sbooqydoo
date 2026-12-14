"""Concurrent local-bookmark checking and report-import engine."""
from __future__ import annotations

from collections import Counter, defaultdict
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import asdict, dataclass
from http import HTTPStatus
from pathlib import Path
from threading import Event
from typing import Callable, Iterable, Sequence
import csv
import errno as errno_module
import json
import os
import re
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup, SoupStrainer

APP_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/115.0 Safari/537.36 Sbooqydoo/0.1.5"
)
REPORT_MODE_COMBINED = "combined"
REPORT_MODE_SPLIT = "split"
COMBINED_REPORT_NAME = "deadoralive.csv"
ALIVE_REPORT_NAME = "alive.csv"
DEAD_REPORT_NAME = "dead.csv"
ERROR_REPORT_NAME = "errors.txt"
SUPPORTED_INPUT_SUFFIXES = {".html", ".htm", ".csv"}

_NONSTANDARD_HTTP = {
    520: ("Web Server Returned an Unknown Error", "A proxy/CDN received an unexpected response from the origin server."),
    521: ("Web Server Is Down", "The origin server refused the proxy/CDN connection."),
    522: ("Connection Timed Out", "A proxy/CDN could not establish a timely connection to the origin server."),
    523: ("Origin Is Unreachable", "A proxy/CDN could not reach the origin server."),
    524: ("A Timeout Occurred", "The origin accepted a connection but did not answer in time."),
    525: ("SSL Handshake Failed", "A secure connection to the origin server could not be negotiated."),
    526: ("Invalid SSL Certificate", "The origin server presented an invalid TLS certificate."),
    527: ("Proxy/CDN Error", "A provider-specific proxy/CDN error was reported."),
    530: ("Origin/DNS Error", "A provider-specific origin or DNS failure was reported."),
}

_ERRNO_EXPLANATIONS = {
    -5: "No address is associated with the host name.",
    -3: "Temporary DNS/name-resolution failure; retrying later may work.",
    -2: "DNS/name resolution failed; the host name could not be resolved.",
    13: "Permission denied by the operating system.",
    32: "Broken pipe; the remote side closed the connection unexpectedly.",
    101: "The network is unreachable from this computer.",
    104: "The connection was reset by the remote side.",
    110: "The operating-system network operation timed out.",
    111: "The remote host actively refused the connection.",
    113: "The destination host is unreachable from this computer.",
}

_URL_FIELDS = ("url", "href", "link", "address", "location")
_NAME_FIELDS = ("name", "title", "bookmark", "label", "description")
_REPORT_MARKERS = {"status", "http code", "meaning", "final url", "errno", "error", "duplicate count", "organisation", "organization", "domain", "website title"}


@dataclass(slots=True, frozen=True)
class Bookmark:
    index: int
    name: str
    url: str


@dataclass(slots=True, frozen=True)
class DuplicateGroup:
    url: str
    bookmarks: tuple[Bookmark, ...]

    def to_dict(self) -> dict:
        return {"url": self.url, "bookmarks": [asdict(item) for item in self.bookmarks]}


@dataclass(slots=True)
class BookmarkResult:
    index: int
    name: str
    url: str
    status: str
    http_code: int | str
    final_url: str = ""
    error: str = ""
    error_kind: str = ""
    errno: int | None = None
    explanation: str = ""
    duplicate_count: int = 1
    organisation: str = ""
    domain: str = ""
    website_title: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(slots=True)
class BookmarkSummary:
    source_file: str
    output_dir: str
    report_mode: str
    total: int = 0
    checked: int = 0
    preserved: int = 0
    lost: int = 0
    errors: int = 0
    skipped: int = 0
    duplicate_groups: int = 0
    duplicate_entries: int = 0
    stopped: bool = False
    report_files: tuple[str, ...] = ()
    error_report: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def validate_bookmark_file(value: str | Path) -> Path:
    text = str(value).strip()
    if not text:
        raise ValueError("Choose a local bookmarks HTML or CSV file first.")
    path = Path(text).expanduser()
    try:
        path = path.resolve(strict=True)
    except FileNotFoundError as exc:
        raise ValueError(f"The target file does not exist:\n{path}") from exc
    except OSError as exc:
        raise ValueError(f"The target file could not be resolved:\n{exc}") from exc
    if not path.is_file():
        raise ValueError(f"The target is not a file:\n{path}")
    if path.suffix.lower() not in SUPPORTED_INPUT_SUFFIXES:
        raise ValueError("Choose a bookmarks .html/.htm file or a .csv bookmark/report file.")
    return path


def _normalise_header(value: str | None) -> str:
    return " ".join(str(value or "").strip().casefold().replace("_", " ").split())


def _csv_headers(path: Path) -> tuple[list[str], dict[str, str]]:
    try:
        with path.open("r", newline="", encoding="utf-8-sig") as stream:
            reader = csv.DictReader(stream)
            headers = list(reader.fieldnames or [])
    except (OSError, UnicodeError, csv.Error) as exc:
        raise ValueError(f"Could not read CSV file {path.name}:\n{exc}") from exc
    if not headers:
        raise ValueError(f"CSV file {path.name} does not contain a header row.")
    mapping = {_normalise_header(header): header for header in headers}
    return headers, mapping


def classify_input_file(value: str | Path) -> str:
    """Return 'html', 'bookmark_csv', or 'report_csv'."""
    path = validate_bookmark_file(value)
    if path.suffix.lower() in {".html", ".htm"}:
        return "html"
    _headers, mapping = _csv_headers(path)
    if not any(field in mapping for field in _URL_FIELDS):
        raise ValueError(
            f"CSV file {path.name} has no URL column. Expected one of: URL, HREF, Link, Address, Location."
        )
    normalised = set(mapping)
    if "status" in normalised and bool(normalised & _REPORT_MARKERS):
        return "report_csv"
    return "bookmark_csv"


def is_analysis_report(value: str | Path) -> bool:
    try:
        return classify_input_file(value) == "report_csv"
    except ValueError:
        return False


def _pick_field(mapping: dict[str, str], candidates: Sequence[str]) -> str | None:
    for candidate in candidates:
        if candidate in mapping:
            return mapping[candidate]
    return None


def _parse_html_bookmarks(path: Path) -> tuple[list[Bookmark], int]:
    try:
        payload = path.read_bytes()
    except OSError as exc:
        raise ValueError(f"Could not read the target file:\n{exc}") from exc
    soup = BeautifulSoup(payload, "html.parser", parse_only=SoupStrainer("a"))
    bookmarks: list[Bookmark] = []
    skipped = 0
    for anchor in soup.find_all("a"):
        href = str(anchor.get("href") or "").strip()
        if not href.lower().startswith(("http://", "https://")):
            skipped += 1
            continue
        name = anchor.get_text(" ", strip=True) or href
        bookmarks.append(Bookmark(len(bookmarks), name, href))
    return bookmarks, skipped


def _parse_csv_bookmarks(path: Path) -> tuple[list[Bookmark], int]:
    _headers, mapping = _csv_headers(path)
    url_field = _pick_field(mapping, _URL_FIELDS)
    name_field = _pick_field(mapping, _NAME_FIELDS)
    if url_field is None:
        raise ValueError(f"CSV file {path.name} has no supported URL column.")
    bookmarks: list[Bookmark] = []
    skipped = 0
    try:
        with path.open("r", newline="", encoding="utf-8-sig") as stream:
            reader = csv.DictReader(stream)
            for row in reader:
                url = str(row.get(url_field, "") or "").strip()
                if not url.lower().startswith(("http://", "https://")):
                    skipped += 1
                    continue
                name = str(row.get(name_field, "") or "").strip() if name_field else ""
                bookmarks.append(Bookmark(len(bookmarks), name or url, url))
    except (OSError, UnicodeError, csv.Error) as exc:
        raise ValueError(f"Could not parse CSV file {path.name}:\n{exc}") from exc
    return bookmarks, skipped


def parse_bookmarks(source_file: str | Path) -> tuple[list[Bookmark], int]:
    path = validate_bookmark_file(source_file)
    if path.suffix.lower() in {".html", ".htm"}:
        return _parse_html_bookmarks(path)
    return _parse_csv_bookmarks(path)


def parse_bookmark_sources(source_files: Iterable[str | Path]) -> tuple[list[Bookmark], int, tuple[Path, ...]]:
    paths = tuple(validate_bookmark_file(value) for value in source_files)
    if not paths:
        raise ValueError("Choose at least one bookmark or report file.")
    merged: list[Bookmark] = []
    skipped = 0
    for path in paths:
        items, count = parse_bookmarks(path)
        skipped += count
        for item in items:
            merged.append(Bookmark(len(merged), item.name, item.url))
    return merged, skipped, paths


def duplicate_groups(bookmarks: Iterable[Bookmark]) -> list[DuplicateGroup]:
    by_url: dict[str, list[Bookmark]] = defaultdict(list)
    for bookmark in bookmarks:
        by_url[bookmark.url].append(bookmark)
    groups = [DuplicateGroup(url, tuple(items)) for url, items in by_url.items() if len(items) > 1]
    return sorted(groups, key=lambda group: (group.url.casefold(), group.bookmarks[0].index))


def find_duplicate_groups(source_file: str | Path | Iterable[str | Path]) -> tuple[list[DuplicateGroup], int]:
    if isinstance(source_file, (str, Path)):
        bookmarks, skipped = parse_bookmarks(source_file)
    else:
        bookmarks, skipped, _paths = parse_bookmark_sources(source_file)
    return duplicate_groups(bookmarks), skipped




def domain_from_url(url: str) -> str:
    """Return a stable lower-case host name for grouping/export."""
    try:
        return (urlsplit(str(url or "").strip()).hostname or "").rstrip(".").casefold()
    except (TypeError, ValueError):
        return ""


def _metadata_text(value: object, *, limit: int = 240) -> str:
    text = " ".join(str(value or "").replace("\x00", " ").split())
    return text[:limit]


def _jsonld_organisation(value: object) -> str:
    """Best-effort organisation name from schema.org JSON-LD structures."""
    if isinstance(value, list):
        for item in value:
            found = _jsonld_organisation(item)
            if found:
                return found
        return ""
    if not isinstance(value, dict):
        return ""
    raw_type = value.get("@type")
    types = raw_type if isinstance(raw_type, list) else [raw_type]
    organisation_types = {
        "organization", "corporation", "newsmediaorganization", "educationalorganization",
        "governmentorganization", "ngo", "localbusiness", "professionalservice", "librarysystem",
    }
    if any(str(item or "").casefold() in organisation_types for item in types):
        name = _metadata_text(value.get("name"))
        if name:
            return name
    for key in ("publisher", "provider", "author", "copyrightHolder", "sourceOrganization", "@graph"):
        if key in value:
            found = _jsonld_organisation(value[key])
            if found:
                return found
    return ""


def _extract_site_metadata(response: requests.Response, *, max_bytes: int = 192 * 1024) -> tuple[str, str]:
    """Return (organisation, website_title) without allowing metadata failures to fail a link check."""
    content_type = str(response.headers.get("Content-Type", "") or "").casefold()
    if "html" not in content_type and "xhtml" not in content_type:
        return "", ""
    try:
        chunks: list[bytes] = []
        size = 0
        for chunk in response.iter_content(chunk_size=16 * 1024):
            if not chunk:
                continue
            remaining = max_bytes - size
            if remaining <= 0:
                break
            part = chunk[:remaining]
            chunks.append(part)
            size += len(part)
            if size >= max_bytes:
                break
        if not chunks:
            return "", ""
        soup = BeautifulSoup(b"".join(chunks), "html.parser")
        title = _metadata_text(soup.title.get_text(" ", strip=True) if soup.title else "")

        organisation = ""
        for attribute, key in (("property", "og:site_name"), ("name", "application-name"), ("name", "apple-mobile-web-app-title")):
            meta = soup.find("meta", attrs={attribute: re.compile(rf"^{re.escape(key)}$", re.IGNORECASE)})
            if meta is not None:
                organisation = _metadata_text(meta.get("content"))
                if organisation:
                    break
        if not organisation:
            for script in soup.find_all("script", attrs={"type": re.compile(r"application/ld\+json", re.IGNORECASE)}, limit=12):
                payload = script.string or script.get_text("", strip=True)
                if not payload or len(payload) > 256 * 1024:
                    continue
                try:
                    organisation = _jsonld_organisation(json.loads(payload))
                except (TypeError, ValueError, json.JSONDecodeError):
                    continue
                if organisation:
                    break
        return organisation, title
    except Exception:
        return "", ""


def http_code_explanation(code: int) -> str:
    try:
        status = HTTPStatus(int(code))
    except ValueError:
        if int(code) in _NONSTANDARD_HTTP:
            phrase, detail = _NONSTANDARD_HTTP[int(code)]
            return f"{phrase} — {detail}"
        if 400 <= int(code) < 500:
            return "Client/request error — the server rejected or could not satisfy the request."
        if 500 <= int(code):
            return "Server/proxy error — the remote service could not complete the request."
        return "HTTP response status."
    detail = status.description.rstrip(".")
    return f"{status.phrase} — {detail}."


def errno_explanation(value: int | None) -> str:
    if value is None:
        return "A technical network/operating-system error occurred without a numeric errno."
    if value in _ERRNO_EXPLANATIONS:
        return _ERRNO_EXPLANATIONS[value]
    if value > 0:
        try:
            message = os.strerror(value)
        except (ValueError, OverflowError):
            message = "Unknown operating-system error"
        symbolic = errno_module.errorcode.get(value)
        if symbolic:
            return f"{symbolic}: {message}."
        return f"{message}."
    return "A resolver/network library reported this platform-specific negative errno."


def _extract_errno(exc: BaseException) -> int | None:
    seen: set[int] = set()
    pending: list[object] = [exc]
    pattern = re.compile(r"\[Errno\s+(-?\d+)\]", re.IGNORECASE)
    while pending:
        current = pending.pop(0)
        ident = id(current)
        if ident in seen:
            continue
        seen.add(ident)
        if isinstance(current, OSError) and current.errno is not None:
            return int(current.errno)
        match = pattern.search(str(current))
        if match:
            try:
                return int(match.group(1))
            except ValueError:
                pass
        for attr in ("reason", "__cause__", "__context__"):
            nested = getattr(current, attr, None)
            if nested is not None:
                pending.append(nested)
        for arg in getattr(current, "args", ()):
            if isinstance(arg, BaseException):
                pending.append(arg)
    return None


def error_sort_key(result: BookmarkResult) -> tuple[int, int, str, int]:
    if result.errno is not None:
        return (0, int(result.errno), result.url.casefold(), result.index)
    if result.error_kind == "timeout":
        return (1, 0, result.url.casefold(), result.index)
    return (2, 0, result.url.casefold(), result.index)


def lost_sort_key(result: BookmarkResult) -> tuple[int, int, str, int]:
    if isinstance(result.http_code, int):
        return (0, result.http_code, result.url.casefold(), result.index)
    if str(result.http_code).casefold() == "timeout":
        return (1, 0, result.url.casefold(), result.index)
    return (2, 0, result.url.casefold(), result.index)


def _parse_int(value: object) -> int | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        return None


def _canonical_status(value: object, http_code: int | str) -> str:
    text = str(value or "").strip().casefold()
    if text in {"preserved", "alive", "live", "ok", "success"}:
        return "Preserved"
    if text in {"lost", "dead", "broken", "failed", "error"}:
        return "Lost"
    if isinstance(http_code, int):
        return "Preserved" if http_code < 400 else "Lost"
    return "Lost"


def load_analysis_reports(report_files: Iterable[str | Path]) -> tuple[list[BookmarkResult], tuple[Path, ...]]:
    """Load one or more app-generated CSV reports without performing network checks."""
    paths = tuple(validate_bookmark_file(value) for value in report_files)
    if not paths:
        raise ValueError("Choose at least one CSV report.")
    results: list[BookmarkResult] = []
    for path in paths:
        if classify_input_file(path) != "report_csv":
            raise ValueError(f"{path.name} is a bookmark source CSV, not an analysis report.")
        _headers, mapping = _csv_headers(path)
        url_field = _pick_field(mapping, _URL_FIELDS)
        name_field = _pick_field(mapping, _NAME_FIELDS)
        status_field = mapping.get("status")
        code_field = mapping.get("http code")
        meaning_field = mapping.get("meaning")
        final_url_field = mapping.get("final url")
        errno_field = mapping.get("errno")
        error_field = mapping.get("error")
        duplicate_field = mapping.get("duplicate count")
        organisation_field = mapping.get("organisation") or mapping.get("organization")
        domain_field = mapping.get("domain")
        website_title_field = mapping.get("website title")
        try:
            with path.open("r", newline="", encoding="utf-8-sig") as stream:
                reader = csv.DictReader(stream)
                for row in reader:
                    url = str(row.get(url_field, "") or "").strip() if url_field else ""
                    if not url.lower().startswith(("http://", "https://")):
                        continue
                    name = str(row.get(name_field, "") or "").strip() if name_field else ""
                    code_text = str(row.get(code_field, "") or "").strip() if code_field else ""
                    numeric_code = _parse_int(code_text)
                    http_code: int | str = numeric_code if numeric_code is not None else (code_text or "Error")
                    errno_value = _parse_int(row.get(errno_field, "")) if errno_field else None
                    error = str(row.get(error_field, "") or "").strip() if error_field else ""
                    status = _canonical_status(row.get(status_field, "") if status_field else "", http_code)
                    explanation = str(row.get(meaning_field, "") or "").strip() if meaning_field else ""
                    if not explanation:
                        if isinstance(http_code, int):
                            explanation = http_code_explanation(http_code)
                        elif errno_value is not None:
                            explanation = errno_explanation(errno_value)
                        elif str(http_code).casefold() == "timeout":
                            explanation = "The request exceeded the configured connection/read timeout."
                        else:
                            explanation = errno_explanation(None)
                    if errno_value is not None:
                        error_kind = "errno"
                    elif str(http_code).casefold() == "timeout":
                        error_kind = "timeout"
                    elif error:
                        error_kind = "generic"
                    else:
                        error_kind = ""
                    duplicate_count = _parse_int(row.get(duplicate_field, "")) if duplicate_field else None
                    results.append(
                        BookmarkResult(
                            index=len(results),
                            name=name or url,
                            url=url,
                            status=status,
                            http_code=http_code,
                            final_url=str(row.get(final_url_field, "") or "").strip() if final_url_field else "",
                            error=error,
                            error_kind=error_kind,
                            errno=errno_value,
                            explanation=explanation,
                            duplicate_count=max(1, duplicate_count or 1),
                            organisation=str(row.get(organisation_field, "") or "").strip() if organisation_field else "",
                            domain=((str(row.get(domain_field, "") or "").strip().casefold() or domain_from_url(url)) if domain_field else domain_from_url(url)),
                            website_title=str(row.get(website_title_field, "") or "").strip() if website_title_field else "",
                        )
                    )
        except (OSError, UnicodeError, csv.Error) as exc:
            raise ValueError(f"Could not import report {path.name}:\n{exc}") from exc
    duplicate_counts = Counter(item.url for item in results)
    for result in results:
        result.duplicate_count = duplicate_counts.get(result.url, 1)
    return results, paths


class BookmarkChecker:
    """Check HTTP(S) bookmarks from one or more local HTML/CSV sources."""

    def __init__(
        self,
        source_file: str | Path | Iterable[str | Path],
        output_dir: str | Path,
        *,
        max_workers: int = 10,
        report_mode: str = REPORT_MODE_COMBINED,
        connect_timeout: float = 8.0,
        read_timeout: float = 10.0,
        user_agent: str = APP_USER_AGENT,
    ) -> None:
        if isinstance(source_file, (str, Path)):
            raw_sources = (source_file,)
        else:
            raw_sources = tuple(source_file)
        if not raw_sources:
            raise ValueError("Choose at least one bookmark or report file.")
        self.source_files = tuple(validate_bookmark_file(value) for value in raw_sources)
        self.source_file = self.source_files[0]
        self.output_dir = Path(output_dir).expanduser().resolve()
        self.max_workers = max(1, min(int(max_workers), 32))
        self.report_mode = report_mode if report_mode in {REPORT_MODE_COMBINED, REPORT_MODE_SPLIT} else REPORT_MODE_COMBINED
        self.timeout = (max(1.0, float(connect_timeout)), max(1.0, float(read_timeout)))
        self.user_agent = user_agent

    def check(
        self,
        *,
        stop_event: Event | None = None,
        on_log: Callable[[str], None] | None = None,
        on_progress: Callable[[BookmarkSummary], None] | None = None,
        on_result: Callable[[BookmarkResult], None] | None = None,
    ) -> BookmarkSummary:
        stop_event = stop_event or Event()
        log = on_log or (lambda _message: None)
        progress = on_progress or (lambda _summary: None)
        result_callback = on_result or (lambda _result: None)

        self.output_dir.mkdir(parents=True, exist_ok=True)
        bookmarks, skipped, paths = parse_bookmark_sources(self.source_files)
        duplicates = duplicate_groups(bookmarks)
        duplicate_counts = Counter(bookmark.url for bookmark in bookmarks)
        summary = BookmarkSummary(
            source_file="; ".join(str(path) for path in paths),
            output_dir=str(self.output_dir),
            report_mode=self.report_mode,
            total=len(bookmarks),
            skipped=skipped,
            duplicate_groups=len(duplicates),
            duplicate_entries=sum(len(group.bookmarks) - 1 for group in duplicates),
        )
        progress(summary)

        for path in paths:
            log(f"Target file: {path}")
        log(f"Report folder: {self.output_dir}")
        log(f"Found {summary.total} web bookmark(s).")
        if skipped:
            log(f"Skipped {skipped} non-web or empty bookmark entr{'y' if skipped == 1 else 'ies'}.")
        if duplicates:
            log(f"Duplicates by URL: {summary.duplicate_groups} group(s), {summary.duplicate_entries} extra entr{'y' if summary.duplicate_entries == 1 else 'ies'}.")
        else:
            log("Duplicates by URL: none.")
        delivery = COMBINED_REPORT_NAME if self.report_mode == REPORT_MODE_COMBINED else f"{ALIVE_REPORT_NAME} + {DEAD_REPORT_NAME}"
        log(f"CSV delivery: {delivery}")
        log(f"Concurrent workers: {self.max_workers}")

        results: list[BookmarkResult] = []
        futures: dict[Future[BookmarkResult], Bookmark] = {}
        executor = ThreadPoolExecutor(max_workers=self.max_workers, thread_name_prefix="bookmark-check")
        try:
            for bookmark in bookmarks:
                if stop_event.is_set():
                    break
                future = executor.submit(self._check_one, bookmark, stop_event)
                futures[future] = bookmark

            while futures and not stop_event.is_set():
                done, _pending = wait(tuple(futures), timeout=0.20, return_when=FIRST_COMPLETED)
                if not done:
                    continue
                for future in done:
                    bookmark = futures.pop(future)
                    try:
                        result = future.result()
                    except Exception as exc:
                        err_no = _extract_errno(exc)
                        result = BookmarkResult(
                            bookmark.index,
                            bookmark.name,
                            bookmark.url,
                            "Lost",
                            "Error",
                            error=f"Worker failure: {type(exc).__name__}: {exc}",
                            error_kind="errno" if err_no is not None else "generic",
                            errno=err_no,
                            explanation=errno_explanation(err_no),
                            domain=domain_from_url(bookmark.url),
                        )
                    if result.http_code == "Stopped":
                        continue
                    result.duplicate_count = duplicate_counts.get(result.url, 1)
                    results.append(result)
                    summary.checked += 1
                    if result.status == "Preserved":
                        summary.preserved += 1
                        log(f"PRESERVED: {result.name} — HTTP {result.http_code} — {result.url}")
                    else:
                        summary.lost += 1
                        if result.error:
                            summary.errors += 1
                            errno_label = f"Errno {result.errno}" if result.errno is not None else ("Timeout" if result.error_kind == "timeout" else "Generic error")
                            log(f"ERROR: {errno_label} — {result.name} — {result.url} — {result.error}")
                        else:
                            log(f"LOST: {result.name} — HTTP {result.http_code} — {result.url}")
                    result_callback(result)
                    progress(summary)
        finally:
            if stop_event.is_set():
                summary.stopped = True
                for future in futures:
                    future.cancel()
            executor.shutdown(wait=True, cancel_futures=True)

        results.sort(key=lambda item: item.index)
        summary.report_files = tuple(str(path) for path in self._write_reports(results))
        error_results = sorted((item for item in results if item.error), key=error_sort_key)
        if error_results:
            error_path = self.output_dir / ERROR_REPORT_NAME
            self._write_error_report(error_path, error_results)
            summary.error_report = str(error_path)
        progress(summary)

        if summary.stopped:
            log(f"Check stopped — {summary.checked} of {summary.total} bookmark(s) completed; completed results were saved.")
        else:
            log(f"Finished — {summary.preserved} preserved, {summary.lost} lost, {summary.errors} technical error(s).")
        for report_file in summary.report_files:
            log(f"CSV report: {report_file}")
        if summary.error_report:
            log(f"Error report: {summary.error_report}")
        return summary

    def _check_one(self, bookmark: Bookmark, stop_event: Event) -> BookmarkResult:
        domain = domain_from_url(bookmark.url)
        if stop_event.is_set():
            return BookmarkResult(bookmark.index, bookmark.name, bookmark.url, "Lost", "Stopped", domain=domain)
        response: requests.Response | None = None
        try:
            response = requests.get(
                bookmark.url,
                headers={
                    "User-Agent": self.user_agent,
                    "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
                },
                timeout=self.timeout,
                allow_redirects=True,
                stream=True,
            )
            code = int(response.status_code)
            status = "Preserved" if code < 400 else "Lost"
            organisation, website_title = _extract_site_metadata(response)
            return BookmarkResult(
                bookmark.index,
                bookmark.name,
                bookmark.url,
                status,
                code,
                final_url=str(response.url or bookmark.url),
                explanation=http_code_explanation(code),
                organisation=organisation,
                domain=domain,
                website_title=website_title,
            )
        except requests.exceptions.Timeout as exc:
            return BookmarkResult(
                bookmark.index,
                bookmark.name,
                bookmark.url,
                "Lost",
                "Timeout",
                error=f"{type(exc).__name__}: {exc}",
                error_kind="timeout",
                explanation="The request exceeded the configured connection/read timeout.",
                domain=domain,
            )
        except requests.exceptions.RequestException as exc:
            err_no = _extract_errno(exc)
            return BookmarkResult(
                bookmark.index,
                bookmark.name,
                bookmark.url,
                "Lost",
                "Error",
                error=f"{type(exc).__name__}: {exc}",
                error_kind="errno" if err_no is not None else "generic",
                errno=err_no,
                explanation=errno_explanation(err_no),
                domain=domain,
            )
        finally:
            if response is not None:
                response.close()

    def _write_reports(self, results: list[BookmarkResult]) -> list[Path]:
        for name in (COMBINED_REPORT_NAME, ALIVE_REPORT_NAME, DEAD_REPORT_NAME):
            try:
                (self.output_dir / name).unlink(missing_ok=True)
            except OSError:
                pass
        if self.report_mode == REPORT_MODE_SPLIT:
            alive = [item for item in results if item.status == "Preserved"]
            dead = sorted((item for item in results if item.status == "Lost"), key=lost_sort_key)
            alive_path = self.output_dir / ALIVE_REPORT_NAME
            dead_path = self.output_dir / DEAD_REPORT_NAME
            self._write_csv(alive_path, alive)
            self._write_csv(dead_path, dead)
            return [alive_path, dead_path]
        combined_path = self.output_dir / COMBINED_REPORT_NAME
        preserved = [item for item in results if item.status == "Preserved"]
        lost = sorted((item for item in results if item.status == "Lost"), key=lost_sort_key)
        self._write_csv(combined_path, preserved + lost)
        return [combined_path]

    @staticmethod
    def _write_csv(path: Path, results: Iterable[BookmarkResult]) -> None:
        temp = path.with_suffix(path.suffix + ".tmp")
        try:
            with temp.open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(
                    stream,
                    fieldnames=["Name", "URL", "Organisation", "Domain", "Website Title", "Status", "HTTP Code", "Meaning", "Final URL", "Errno", "Error", "Duplicate Count"],
                )
                writer.writeheader()
                for result in results:
                    writer.writerow(
                        {
                            "Name": result.name,
                            "URL": result.url,
                            "Organisation": result.organisation,
                            "Domain": result.domain or domain_from_url(result.url),
                            "Website Title": result.website_title,
                            "Status": result.status,
                            "HTTP Code": result.http_code,
                            "Meaning": result.explanation,
                            "Final URL": result.final_url,
                            "Errno": "" if result.errno is None else result.errno,
                            "Error": result.error,
                            "Duplicate Count": result.duplicate_count,
                        }
                    )
            temp.replace(path)
        except OSError as exc:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass
            raise RuntimeError(f"Could not write CSV report {path.name}: {exc}") from exc

    @staticmethod
    def _write_error_report(path: Path, results: list[BookmarkResult]) -> None:
        temp = path.with_suffix(path.suffix + ".tmp")
        try:
            with temp.open("w", encoding="utf-8", newline="\n") as stream:
                stream.write("Sbooqydoo — technical errors\n")
                stream.write("Errors are ordered by numeric errno, then Timeout, then Generic Error.\n\n")
                last_group: tuple[str, int | None] | None = None
                for result in results:
                    if result.errno is not None:
                        group = ("errno", result.errno)
                        heading = f"Errno {result.errno} — {errno_explanation(result.errno)}"
                    elif result.error_kind == "timeout":
                        group = ("timeout", None)
                        heading = "Timeout — The request exceeded the configured timeout."
                    else:
                        group = ("generic", None)
                        heading = "Generic Error — No numeric errno was available."
                    if group != last_group:
                        if last_group is not None:
                            stream.write("\n")
                        stream.write(f"[{heading}]\n")
                        last_group = group
                    stream.write(f"{result.url}\n  {result.error}\n")
            temp.replace(path)
        except OSError as exc:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass
            raise RuntimeError(f"Could not write technical error report: {exc}") from exc


def write_results_csv(path: str | Path, results: Iterable[BookmarkResult | dict]) -> Path:
    """Write a user-selected subset using the same durable report schema as normal runs."""
    destination = Path(path).expanduser()
    prepared: list[BookmarkResult] = []
    for index, value in enumerate(results):
        if isinstance(value, BookmarkResult):
            prepared.append(value)
            continue
        raw_code = value.get("http_code", "Error")
        numeric = _parse_int(raw_code)
        http_code: int | str = numeric if numeric is not None else str(raw_code or "Error")
        errno_value = _parse_int(value.get("errno"))
        url = str(value.get("url") or "").strip()
        prepared.append(
            BookmarkResult(
                index=int(value.get("index", index) or index),
                name=str(value.get("name") or url),
                url=url,
                status=_canonical_status(value.get("status", ""), http_code),
                http_code=http_code,
                final_url=str(value.get("final_url") or ""),
                error=str(value.get("error") or ""),
                error_kind=str(value.get("error_kind") or ""),
                errno=errno_value,
                explanation=str(value.get("explanation") or ""),
                duplicate_count=max(1, _parse_int(value.get("duplicate_count")) or 1),
                organisation=str(value.get("organisation") or value.get("organization") or ""),
                domain=str(value.get("domain") or domain_from_url(url)).casefold(),
                website_title=str(value.get("website_title") or ""),
            )
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    BookmarkChecker._write_csv(destination, prepared)
    return destination
