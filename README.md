<p align="center">
  <a href="https://github.com/pythoine/sbooqydoo">
    <img
      src="sbooqydoo/assets/sbooqydoo.png"
      alt="Sbooqydoo"
      width="256"
    >
  </a>
</p>

# Sbooqydoo

**Friendly. Fast. Focused.**

Sbooqydoo is a focused standalone bookmark inspection and cleanup utility for checking browser-exported bookmark collections, separating preserved and lost links, explaining HTTP and network failures, finding duplicate URLs, collecting conservative website metadata, and saving analysis reports that can be reopened later.

Current release: **0.1.5**

Repository: <https://github.com/pythoine/sbooqydoo>

Publisher: **brunonlinespace**

## What Sbooqydoo is

Sbooqydoo is designed for people who have accumulated bookmark collections and want a clear desktop workflow for checking their condition without turning the application into a browser, bookmark manager, or automatic deletion tool.

The source bookmark file remains authoritative. Sbooqydoo reads supported bookmark exports, checks HTTP(S) destinations, records the result, and writes separate analysis reports under the user's chosen report folder. Importing a saved analysis report is offline; fresh network checking happens only when the user explicitly runs or re-analyses a source.

The application follows a simple direction:

```text
SOURCE → ACTION → REVIEW
```

Supported source files are browser-style `.html` / `.htm` bookmark exports and bookmark `.csv` files with a recognisable URL column. Sbooqydoo reports are also CSV files and are detected separately from raw bookmark CSV input.

## Highlights

- Browser-exported **HTML / HTM** bookmark analysis.
- Raw bookmark **CSV** input with recognised URL/title-style columns.
- Offline import of saved combined or split Sbooqydoo analysis reports.
- Explicit **re-analysis** of imported reports; importing alone performs no network requests.
- Concurrent HTTP(S) checking with configurable worker count.
- Combined `deadoralive.csv` output by default, or separate `alive.csv` + `dead.csv` delivery.
- Clear **preserved / lost** result grouping with HTTP status and plain-language meaning.
- Separate **Errors** view for technical network / operating-system failures grouped by errno or type.
- Built-in **HTTP / Errno Code Guide**, including common provider/CDN error codes.
- Exact-URL **duplicate detection** without silently removing entries.
- Conservative **Organisation**, **Domain**, and **Website Title** enrichment.
- Filtered **Extract / Export Results…** workflow for selected result subsets.
- Context actions for copying names, URLs and metadata, opening the original link, and opening a final redirected link when available.
- Drag-and-drop source/report classification.
- Persistent crash diagnostics outside the source tree.
- Four workflow layouts including resizable, remembered Left and Right sidebars.
- Searchable **Keyboard Shortcuts**, bundled documentation, and Pad-family About presentation.

## Interface

Sbooqydoo keeps its command structure intentionally compact:

**File · Analyse · View · Help**

The workflow panel provides the main source and analysis controls while the review area remains dedicated to Results, Errors, and Activity.

### File

- **Open Bookmark File…**
- **Analysis Reports**
  - Import Saved Report(s)…
  - Open Reports Folder
  - Choose Reports Folder…
- **Exit**

### Analyse

- **Run Bookmark File**
- **Re-analyse Saved Report(s)**
- **Stop Check**
- **Find Duplicates by URL**
- **Extract / Export Results…**
- **Workers…**
- **CSV Delivery**
  - Combined — `deadoralive.csv`
  - Separate — `dead.csv + alive.csv`
- **Clear Activity Log**
- **Export Activity Log…**

### View

- **Status Bar**
- **Default**
  - Results
  - Errors
  - Activity
- **Layout**
  - Workflow Panel — Top
  - Workflow Panel — Bottom
  - Workflow Panel — Left
  - Workflow Panel — Right

### Help

- **Documentation**
- **HTTP / Errno Code Guide**
- **Keyboard Shortcuts**
- **About Sbooqydoo**

## Source and analysis workflow

### SOURCE

Use **Open Bookmark File…** (`Ctrl+N`) for a bookmark `.html`, `.htm`, or supported raw bookmark `.csv` file.

Use **File → Analysis Reports → Import Saved Report(s)…** for an existing combined or split analysis report. Saved reports are restored offline so they can be searched, reviewed, filtered, or exported without automatically checking the network again.

The current source classification is shown directly in the workflow panel, including `BOOKMARKS · HTML`, `BOOKMARKS · CSV`, and `SAVED REPORT`.

### ACTION

For a bookmark source, **Run Bookmark File** starts the check. For an imported analysis report, **Re-analyse Saved Report(s)** explicitly starts a fresh check using the URLs restored from that report.

The same workflow area also controls worker count, report delivery, duplicate discovery, filtered extraction, and the destination reports folder.

### REVIEW

The review area is organised as:

1. **Results** — bookmark name, organisation, domain, URL, result, code, and meaning.
2. **Errors** — technical failures grouped by errno/type with their explanation and detail.
3. **Activity** — chronological processing events.

This separation keeps ordinary HTTP results distinct from lower-level network or operating-system errors.

## Results, errors, and redirects

Sbooqydoo follows redirects during a fresh check and records the final URL when available. HTTP responses below 400 are treated as preserved; HTTP failures and network exceptions are retained as lost results rather than removed from the source collection.

HTTP failures are grouped by code. Technical failures such as DNS resolution, connection refusal, timeout, or other operating-system/network errors are additionally represented in **Errors** with their errno/type and explanation.

A failed check is therefore an analysis result, not an automatic instruction to delete a bookmark.

## Duplicates

**Find Duplicates by URL** groups entries whose URL text matches exactly after the normal source parsing step.

Duplicates are reported, not removed. Sbooqydoo deliberately leaves the final cleanup decision to the user instead of silently rewriting the bookmark collection.

## Website metadata

Fresh checks can retain a small amount of website metadata alongside the URL result:

- **Domain** is derived locally from the URL.
- **Website Title** is taken from the checked page when available.
- **Organisation** is recorded only when the website advertises a suitable site/application/organisation identity through supported metadata.

Sbooqydoo does not infer an organisation merely from the domain name. Metadata failure does not change whether the URL itself is preserved or lost.

## Extract and export

**Extract / Export Results…** creates a selected subset from the current result set.

Available filters include result/status information, HTTP or error values, organisation, domain, and duplicate state. Exported CSV subsets remain suitable for later analysis-report import where the retained report fields support it.

The original bookmark source is never modified by extraction or report export.

## Reports

Fresh checks create a timestamped job folder beneath the configured reports folder. The default location is:

```text
~/Downloads/Sbooqydoo/
```

The default report delivery is a combined:

```text
deadoralive.csv
```

The optional split delivery writes:

```text
alive.csv
dead.csv
```

Technical error detail can additionally be written to `errors.txt` by the analysis engine.

Saved reports from the immediately preceding Spookylindo/Sbookypad lineage remain import-compatible with the retained report schema.

## Drag and drop

Supported bookmark files and saved analysis reports can be dropped onto Sbooqydoo.

The file is classified before the next action is chosen: a bookmark source becomes the current source to run, while a recognised saved report is restored for offline review and can be re-analysed explicitly later.

## Layouts

**View → Layout** provides four persistent workflow placements:

- **Workflow Panel — Top**
- **Workflow Panel — Bottom**
- **Workflow Panel — Left**
- **Workflow Panel — Right**

Left and Right are genuine resizable sidebars. Their workflow controls remain top-aligned as one continuous stack, and the selected sidebar width is remembered. Top and Bottom retain the compact horizontal workflow presentation.

## Useful keyboard shortcuts

| Command | Shortcut |
| --- | --- |
| Open Bookmark File… | `Ctrl+N` |
| Import Saved Report(s)… | `Ctrl+I` |
| Open Reports Folder | `Ctrl+O` |
| Choose Reports Folder… | `Ctrl+Shift+O` |
| Run Bookmark File | `F5` |
| Stop Check | `Shift+F5` |
| Re-analyse Saved Report(s) | `Ctrl+R` |
| Find Duplicates by URL | `Ctrl+D` |
| Extract / Export Results… | `Ctrl+Shift+E` |
| Clear Activity Log | `Ctrl+Del` |
| Export Activity Log… | `Ctrl+E` |
| Documentation | `F1` |
| Keyboard Shortcuts | `Ctrl+Shift+/` |
| Exit | `Ctrl+Q` |

The searchable **Help → Keyboard Shortcuts** dialog is the authoritative in-application reference for the complete current shortcut set.

## Running from source

Sbooqydoo uses the common Pythoine source-portable layout:

```text
README.md
main.py
suite-pythoine-component.json
sbooqydoo/
```

Runtime requirements are Python 3 with:

- PyQt6 `>=6.9,<7`
- Requests `>=2.32,<3`
- Beautiful Soup 4 `>=4.13,<5`

From the extracted source root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r sbooqydoo/requirements.txt
python3 main.py
```

Other useful launch forms include:

```bash
python3 main.py --version
python3 main.py --sbooqydoo-smoke-test
```

`main.py` is the canonical source-portable entry point. Canonical Sbooqydoo source releases intentionally do not contain application-owned AppImage, PyInstaller, Fedora, Windows, or other platform packaging infrastructure; platform packaging is handled externally from the generic Pythoine source contract.

## Validation

Run the source release gate with:

```bash
bash sbooqydoo/qa/static-qa.sh
python3 sbooqydoo/qa/test-bookmark-engine.py
```

The retained QA covers application identity, the dependency-free root version interface, package-relative resources, bookmark/report workflow contracts, report and duplicate behavior, approved artwork, packaging-free source structure, and complete source-manifest integrity.

The Qt GUI smoke probe can additionally be run where PyQt6 is available:

```bash
python3 main.py --sbooqydoo-smoke-test
```

## Configuration

Sbooqydoo stores per-user preferences outside bookmark sources and analysis reports.

On Linux, the configuration file is:

```text
~/.config/brunonlinespace/sbooqydoo/sbooqydoo.conf
```

Crash diagnostics are written, when possible, to:

```text
~/.config/brunonlinespace/sbooqydoo/sbooqydoo-crash.log
```

On first launch only, when no Sbooqydoo preferences exist, the application can copy preferences from the preceding Spookylindo configuration and then older Sbookypad / Bookmark Checker locations. The predecessor file used for migration is left untouched.

## Scope

Sbooqydoo is a **standalone bookmark inspection and cleanup utility**.

Its intended scope is checking bookmark destinations, explaining their condition, identifying duplicates, enriching results with conservative website metadata, reviewing saved analysis reports, and exporting useful result subsets.

It deliberately does not modify the original browser bookmark export, automatically delete broken bookmarks, act as a web browser, or become a general bookmark-sync service. OPML/RSS, arbitrary link-list, active review-queue, and triage functionality are not part of the current release.

## License

Sbooqydoo is licensed under the **GNU General Public License v3.0 or later**.

See `LICENSE` for the complete license text.

## Links

- Sbooqydoo: <https://github.com/pythoine/sbooqydoo>
- Issues: <https://github.com/pythoine/sbooqydoo/issues>
- Suite Pythoine: <https://github.com/pythoine/suite>
- Publisher: <https://github.com/brunonlinespace/>

Copyright © 2026 Bruno Machado.
