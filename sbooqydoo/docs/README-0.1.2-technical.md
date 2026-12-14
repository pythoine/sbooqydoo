<p align="center">
  <a href="https://github.com/brunonlinespace/sbooqydoo">
    <img
      src="sbooqydoo/assets/sbooqydoo.png"
      alt="Sbooqydoo"
      width="256"
    >
  </a>
</p>

# Sbooqydoo

**Simple. Fast. Focused.**

Sbooqydoo is a focused standalone bookmark inspection and cleanup utility for the **brunonlinespace / Pythoine** application family. It checks browser-exported bookmark collections, separates healthy and lost links, explains HTTP and network failures, finds duplicate URLs, collects conservative website metadata, and saves analysis reports that can be reopened later.

Current release: **0.1.2**

Repository: <https://github.com/brunonlinespace/sbooqydoo>

## What Sbooqydoo is

Sbooqydoo is designed for people who have accumulated large bookmark collections and want a clear desktop workflow for checking their condition without modifying the original browser export.

The application follows a simple direction:

```text
SOURCE → ACTION → REVIEW
```

A bookmark source can be checked online. A previously saved analysis report can instead be restored offline and re-analysed only when the user explicitly requests it.

Sbooqydoo 0.1.2 is the direct rebrand of Spookylindo 0.1.1. It preserves the accepted bookmark-analysis workflow and Pythoine Universal source architecture while removing application-owned packaging/build infrastructure from the canonical source archive.

## Highlights

- Browser-exported **HTML / HTM** bookmark input.
- Raw bookmark **CSV** input where URL/title-style columns can be identified.
- Offline import of saved combined or split analysis reports.
- Explicit re-analysis of imported reports; importing alone performs no network checks.
- Concurrent bookmark checks with adjustable worker count.
- Combined `deadoralive.csv` output by default, or split `alive.csv` + `dead.csv` delivery.
- Lost-link grouping by HTTP result and technical-error grouping by errno/type.
- Plain-language **HTTP / Errno Code Guide**.
- Duplicate detection by exact URL.
- Conservative organisation metadata, domain and website-title enrichment.
- Filtered extraction/export by result, code, error, organisation, domain and duplicate state.
- Right-click copy/open actions for URLs and metadata.
- Drag-and-drop source/report classification.
- Persistent crash diagnostics.
- Text-first workflow controls so bookmark sources, reports and actions remain explicit.

## Workflow

### 1 · SOURCE

Use **Open Bookmark File…** (`Ctrl+N`) for an exported `.html`, `.htm`, or bookmark `.csv` file.

Use **File → Analysis Reports → Import Saved Report(s)…** to restore Sbooqydoo-compatible `deadoralive.csv`, `alive.csv`, `dead.csv`, or filtered report subsets offline.

The active source is classified visibly as `BOOKMARKS · HTML`, `BOOKMARKS · CSV`, `SAVED REPORT`, or `NO SOURCE`.

### 2 · ACTION

The primary action adapts to the source:

- bookmark source → **Run Bookmark File**
- saved report → **Re-analyse Saved Report(s)**

Secondary actions include **Find Duplicates by URL**, **Extract / Export Results…**, worker count, CSV delivery mode and report-folder controls.

### 3 · REVIEW

The review area is ordered as:

1. **Results** — preserved/lost links, metadata, duplicates, search and context actions.
2. **Errors** — technical failures grouped and sorted by errno/type.
3. **Activity** — chronological processing events.

## Layouts

**View → Layout** provides:

- **Workflow Panel — Top**
- **Workflow Panel — Bottom**
- **Workflow Panel — Left**
- **Workflow Panel — Right**

Left and Right are genuine resizable sidebars. Their controls remain one continuous top-aligned stack and the chosen sidebar width is remembered. Top and Bottom retain the compact horizontal workflow arrangement.

## Reports and compatibility

Fresh checks create timestamped job folders under:

```text
~/Downloads/Sbooqydoo/
```

Sbooqydoo retains the existing combined/split CSV report schema. Saved reports created by Spookylindo and Sbookypad remain importable.

The original bookmark source is not modified by analysis or report import.

## Useful keyboard shortcuts

| Command | Shortcut |
| --- | --- |
| Open Bookmark File… | `Ctrl+N` |
| Import Saved Report(s)… | `Ctrl+I` |
| Open Reports Folder | `Ctrl+O` |
| Choose Reports Folder… | `Ctrl+Shift+O` |
| Run / re-analyse source | `F5` / contextual action |
| Re-analyse Saved Report(s) | `Ctrl+R` |
| Documentation | `F1` |
| Exit | `Ctrl+Q` |

The complete shortcut inventory is available from **Help → Keyboard Shortcuts**.

## Running from source

Sbooqydoo uses the current Pythoine source-portable layout:

```text
README.md
main.py
suite-pythoine-component.json
sbooqydoo/
```

Core runtime requirements:

- Python 3
- PyQt6 `>=6.9,<7`
- Requests
- Beautiful Soup 4

From the extracted source root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r sbooqydoo/requirements.txt
python3 main.py
```

Useful checks:

```bash
bash sbooqydoo/qa/static-qa.sh
python3 sbooqydoo/qa/test-bookmark-engine.py
python3 -S main.py --version
python3 main.py --sbooqydoo-smoke-test
```

## Packaging policy

Canonical Sbooqydoo source releases do **not** include application-owned AppImage, PyInstaller, Fedora, Windows, or other platform packaging/build infrastructure.

The source tree exposes the generic Pythoine application contract through root `main.py`, `suite-pythoine-component.json`, application-owned assets and QA. Platform packaging is external to the canonical source tree.

## Configuration

Linux preferences are stored at:

```text
~/.config/brunonlinespace/sbooqydoo/sbooqydoo.conf
```

Crash diagnostics are written, when possible, to:

```text
~/.config/brunonlinespace/sbooqydoo/sbooqydoo-crash.log
```

On first launch only, when the Sbooqydoo preference file does not yet exist, the application first looks for an existing Spookylindo preference file, then older Sbookypad / Bookmark Checker preferences. Any predecessor preference file used for migration is copied and left untouched.

## Suite Pythoine

Sbooqydoo is described to Suite Pythoine as an **extension**. It remains a fully standalone application and is not registered as an OS file-routing editor/reader component.

## License

Sbooqydoo is distributed under **GPL-3.0-or-later**.

Copyright Bruno Machado / **brunonlinespace**.
