#!/usr/bin/env python3
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import csv
import sys

sys.dont_write_bytecode = True
SOURCE_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SOURCE_ROOT))
from sbooqydoo.bookmark_engine import (  # noqa: E402
    ALIVE_REPORT_NAME,
    COMBINED_REPORT_NAME,
    DEAD_REPORT_NAME,
    REPORT_MODE_COMBINED,
    REPORT_MODE_SPLIT,
    BookmarkChecker,
    BookmarkResult,
    classify_input_file,
    domain_from_url,
    duplicate_groups,
    errno_explanation,
    http_code_explanation,
    load_analysis_reports,
    parse_bookmarks,
    parse_bookmark_sources,
    write_results_csv,
)


class DeterministicChecker(BookmarkChecker):
    def _check_one(self, bookmark, stop_event):
        table = {
            "alive": BookmarkResult(bookmark.index, bookmark.name, bookmark.url, "Preserved", 200, final_url=bookmark.url, explanation=http_code_explanation(200), organisation="Example Organisation", domain="example.test", website_title="Example Home"),
            "missing": BookmarkResult(bookmark.index, bookmark.name, bookmark.url, "Lost", 404, final_url=bookmark.url, explanation=http_code_explanation(404)),
            "cdn": BookmarkResult(bookmark.index, bookmark.name, bookmark.url, "Lost", 530, final_url=bookmark.url, explanation=http_code_explanation(530)),
            "dns": BookmarkResult(bookmark.index, bookmark.name, bookmark.url, "Lost", "Error", error="ConnectionError: [Errno -2] Name or service not known", error_kind="errno", errno=-2, explanation=errno_explanation(-2)),
            "refused": BookmarkResult(bookmark.index, bookmark.name, bookmark.url, "Lost", "Error", error="ConnectionError: [Errno 111] Connection refused", error_kind="errno", errno=111, explanation=errno_explanation(111)),
            "timeout": BookmarkResult(bookmark.index, bookmark.name, bookmark.url, "Lost", "Timeout", error="ReadTimeout: timed out", error_kind="timeout", explanation="The request exceeded the configured connection/read timeout."),
            "generic": BookmarkResult(bookmark.index, bookmark.name, bookmark.url, "Lost", "Error", error="SSLError: certificate problem", error_kind="generic", explanation="A technical network/operating-system error occurred without a numeric errno."),
        }
        key = bookmark.url.rsplit("/", 1)[-1]
        result = table[key]
        if not result.domain:
            result.domain = domain_from_url(bookmark.url)
        return result


def write_source(path: Path) -> None:
    path.write_text(
        '''<!DOCTYPE NETSCAPE-Bookmark-file-1>
        <DL><p>
          <DT><A HREF="https://example.test/alive">Alive A</A>
          <DT><A HREF="https://example.test/missing">Missing</A>
          <DT><A HREF="https://example.test/cdn">CDN</A>
          <DT><A HREF="https://example.test/dns">DNS</A>
          <DT><A HREF="https://example.test/refused">Refused</A>
          <DT><A HREF="https://example.test/timeout">Timeout</A>
          <DT><A HREF="https://example.test/generic">Generic</A>
          <DT><A HREF="https://example.test/alive">Alive duplicate</A>
          <DT><A HREF="file:///tmp/local.txt">Local file</A>
          <DT><A>Empty target</A>
        </DL><p>''',
        encoding="utf-8",
    )



def write_csv_source(path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=["Title", "URL"])
        writer.writeheader()
        writer.writerow({"Title": "Alive CSV", "URL": "https://example.test/alive"})
        writer.writerow({"Title": "Missing CSV", "URL": "https://example.test/missing"})
        writer.writerow({"Title": "Local CSV", "URL": "file:///tmp/local"})


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))




class MetadataHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = (
            b'<html><head><meta property="og:site_name" content="Local Metadata Organisation">'
            b'<title>Local Metadata Title</title></head><body>ok</body></html>'
        )
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, _format, *args):
        pass


def metadata_integration_test(root: Path) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), MetadataHandler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_port}/metadata"
        source = root / "metadata-bookmarks.html"
        source.write_text(f'<a href="{url}">Metadata target</a>', encoding="utf-8")
        received = []
        summary = BookmarkChecker(source, root / "metadata-output", max_workers=1).check(on_result=received.append)
        assert summary.preserved == 1
        result = received[0]
        assert result.organisation == "Local Metadata Organisation"
        assert result.website_title == "Local Metadata Title"
        assert result.domain == "127.0.0.1"
    finally:
        server.shutdown()
        server.server_close()


def main() -> int:
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        source = root / "bookmarks.html"
        write_source(source)

        parsed, skipped = parse_bookmarks(source)
        assert len(parsed) == 8, parsed
        assert skipped == 2, skipped
        dups = duplicate_groups(parsed)
        assert len(dups) == 1, dups
        assert dups[0].url == "https://example.test/alive"
        assert len(dups[0].bookmarks) == 2
        assert classify_input_file(source) == "html"

        csv_source = root / "bookmarks.csv"
        write_csv_source(csv_source)
        assert classify_input_file(csv_source) == "bookmark_csv"
        csv_bookmarks, csv_skipped = parse_bookmarks(csv_source)
        assert [item.name for item in csv_bookmarks] == ["Alive CSV", "Missing CSV"]
        assert csv_skipped == 1
        merged, merged_skipped, merged_paths = parse_bookmark_sources((source, csv_source))
        assert len(merged) == 10
        assert merged_skipped == 3
        assert merged_paths == (source.resolve(), csv_source.resolve())

        combined_dir = root / "combined"
        combined_results: list[dict] = []
        combined = DeterministicChecker(source, combined_dir, max_workers=4, report_mode=REPORT_MODE_COMBINED)
        summary = combined.check(on_result=lambda result: combined_results.append(result.to_dict()))
        assert summary.total == 8
        assert summary.preserved == 2
        assert summary.lost == 6
        assert summary.errors == 4
        assert summary.duplicate_groups == 1
        assert summary.duplicate_entries == 1
        assert Path(summary.report_files[0]).name == COMBINED_REPORT_NAME
        assert (combined_dir / COMBINED_REPORT_NAME).is_file()
        assert not (combined_dir / ALIVE_REPORT_NAME).exists()
        assert not (combined_dir / DEAD_REPORT_NAME).exists()

        rows = read_rows(combined_dir / COMBINED_REPORT_NAME)
        assert len(rows) == 8
        lost_codes = [row["HTTP Code"] for row in rows if row["Status"] == "Lost"]
        assert lost_codes == ["404", "530", "Timeout", "Error", "Error", "Error"], lost_codes
        duplicate_rows = [row for row in rows if row["URL"] == "https://example.test/alive"]
        assert {row["Duplicate Count"] for row in duplicate_rows} == {"2"}
        assert {row["Organisation"] for row in duplicate_rows} == {"Example Organisation"}
        assert {row["Domain"] for row in duplicate_rows} == {"example.test"}
        assert {row["Website Title"] for row in duplicate_rows} == {"Example Home"}
        assert classify_input_file(combined_dir / COMBINED_REPORT_NAME) == "report_csv"
        imported, imported_paths = load_analysis_reports((combined_dir / COMBINED_REPORT_NAME,))
        assert imported_paths == ((combined_dir / COMBINED_REPORT_NAME).resolve(),)
        assert len(imported) == 8
        assert sum(item.status == "Preserved" for item in imported) == 2
        assert sum(item.status == "Lost" for item in imported) == 6
        assert [item.http_code for item in imported if item.status == "Lost"] == [404, 530, "Timeout", "Error", "Error", "Error"]
        assert {item.duplicate_count for item in imported if item.url == "https://example.test/alive"} == {2}
        assert {item.organisation for item in imported if item.url == "https://example.test/alive"} == {"Example Organisation"}
        assert {item.domain for item in imported} == {"example.test"}

        extract_path = root / "only-404.csv"
        write_results_csv(extract_path, [item for item in imported if item.http_code == 404])
        extract_rows = read_rows(extract_path)
        assert len(extract_rows) == 1
        assert extract_rows[0]["HTTP Code"] == "404"
        assert extract_rows[0]["Domain"] == "example.test"

        error_text = Path(summary.error_report).read_text(encoding="utf-8")
        positions = [
            error_text.index("[Errno -2"),
            error_text.index("[Errno 111"),
            error_text.index("[Timeout"),
            error_text.index("[Generic Error"),
        ]
        assert positions == sorted(positions), error_text
        assert "DNS/name resolution failed" in error_text

        split_dir = root / "split"
        split = DeterministicChecker(source, split_dir, max_workers=4, report_mode=REPORT_MODE_SPLIT)
        split_summary = split.check()
        assert {Path(item).name for item in split_summary.report_files} == {ALIVE_REPORT_NAME, DEAD_REPORT_NAME}
        alive_rows = read_rows(split_dir / ALIVE_REPORT_NAME)
        dead_rows = read_rows(split_dir / DEAD_REPORT_NAME)
        assert len(alive_rows) == 2
        assert all(row["Status"] == "Preserved" for row in alive_rows)
        assert [row["HTTP Code"] for row in dead_rows] == ["404", "530", "Timeout", "Error", "Error", "Error"]
        imported_split, imported_split_paths = load_analysis_reports((split_dir / ALIVE_REPORT_NAME, split_dir / DEAD_REPORT_NAME))
        assert len(imported_split_paths) == 2
        assert len(imported_split) == 8
        assert sum(item.status == "Preserved" for item in imported_split) == 2
        assert sum(item.status == "Lost" for item in imported_split) == 6

        recheck_dir = root / "recheck-from-reports"
        recheck = DeterministicChecker(imported_split_paths, recheck_dir, max_workers=3, report_mode=REPORT_MODE_COMBINED)
        recheck_summary = recheck.check()
        assert recheck_summary.total == 8
        assert recheck_summary.preserved == 2
        assert recheck_summary.lost == 6
        assert (recheck_dir / COMBINED_REPORT_NAME).is_file()

        assert "Not Found" in http_code_explanation(404)
        assert "Origin/DNS" in http_code_explanation(530)
        assert "DNS/name resolution" in errno_explanation(-2)
        assert domain_from_url("https://WWW.Example.COM/path") == "www.example.com"
        metadata_integration_test(root)

    print("Bookmark engine QA: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
