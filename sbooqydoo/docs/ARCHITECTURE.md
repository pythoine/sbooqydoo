# Sbooqydoo architecture

## Canonical entry point and package namespace

Root `main.py` is the supported public Python entry point and the generic freezer-analysis entry. It handles dependency-free `--version` reporting before importing the GUI package, then imports `sbooqydoo.sbooqydoo` through the normal package namespace. The application package uses package-relative imports and does not depend on caller working-directory or manual `sys.path` injection.

Runtime application artwork resolves relative to the `sbooqydoo` package. Writable preferences, reports and crash diagnostics remain outside immutable application resources. Platform packagers are expected to preserve the package-relative asset namespace and the authoritative root README when producing native artifacts.

## Source/package boundary

Canonical Sbooqydoo source is intentionally packaging-free. The source tree contains application source, authoritative metadata, assets, documentation, QA and the portable source launcher; it does not include application-owned AppImage, PyInstaller, Fedora, Windows or other platform build infrastructure.

The packaging-neutral contract is root `main.py` plus `suite-pythoine-component.json`. External Pythoine factories or other packagers consume that contract rather than relying on an application-specific build script.

## Separation

`sbooqydoo.py` owns the PyQt6 UI, drag-and-drop routing, offline report restoration, result extraction, context menus and worker-thread bridge. `bookmark_engine.py` is GUI-independent and owns HTML/CSV parsing, report recognition/import, duplicate-by-URL discovery, URL checks, metadata extraction, outcome classification and report generation.

## Input classification

Supported local inputs are `.html`, `.htm` and `.csv`.

- HTML is parsed as a browser bookmark export.
- CSV with a supported URL column is parsed as a bookmark source.
- CSV with URL plus analysis fields such as Status/HTTP Code/Errno is recognized as a saved analysis report.

A report import never performs network requests. One combined report or multiple split report files can be restored into one UI analysis set.

## Results and metadata

A successful HTTP response below 400 is **Preserved**. HTTP 400+ is **Lost** and remains an HTTP result, not a technical error. Request exceptions are also Lost, but carry `error_kind`, optional numeric `errno`, and a plain-language explanation.

Every result derives a Domain from its source URL. For HTML/XHTML responses, metadata extraction reads no more than a capped prefix and attempts `og:site_name`, application-name metadata and schema.org/JSON-LD organisation-like structures. Website Title is retained independently. Metadata is best-effort and cannot alter network classification.

Lost links are grouped by numeric HTTP code first, followed by Timeout and Generic/network failure. The Errors tree independently sorts numeric errno groups, then Timeout, then Generic Error.

## Duplicate detection

Duplicate matching is by exact HTTP(S) URL after surrounding whitespace is removed. Duplicate entries are preserved; the tool reports rather than deletes them. Duplicate discovery works on raw inputs and imported reports without network access.

## Reports, extraction and re-analysis

`report_mode=combined` writes `deadoralive.csv` and is the default. `report_mode=split` writes `alive.csv` plus `dead.csv`. Technical failures additionally produce `errors.txt`, grouped/sorted by errno.

The normal CSV schema includes Organisation, Domain and Website Title in addition to the existing status/error fields. Older reports remain importable; Domain is derived locally when the column is absent.

The UI keeps an in-memory snapshot of current result rows. **Extract / Export Results…** snapshots that list, provides checkable categories, and writes the matching subset through the same report writer. Extracted files are therefore re-importable.

Saved CSV reports are intentionally re-importable. Their rows reconstruct the analysis tree directly. **Re-analyse Saved Report(s)** treats the URL rows in the imported report set as a fresh bookmark source and performs a new check into a new timestamped job folder.

## Workflow layout architecture

The main window owns a `workflowWorkspace` host with a `QBoxLayout`. Top and Bottom modes use a vertical workspace direction. Left and Right modes switch the workspace to horizontal and constrain the workflow panel to sidebar width while reflowing source/action/options control rows vertically. This is a presentation-only change: the same widgets and signal handlers are reused in all four layouts.

The File menu treats raw bookmark input and saved analysis reports as different directions: **Open Bookmark File…** remains top-level, while report import and report-folder management live under **Analysis Reports**.

## GUI stability

Live result insertion does not recursively filter the full result tree after every worker signal. Search filtering is single-shot/debounced; importing reports batches row insertion before a final filter. This avoids quadratic GUI work as the result count rises.

The About path is intentionally small: one retained non-modal dialog, plain/selectable labels, no runtime icon-to-pixmap conversion, no external-link QLabel behavior, and no nested `dialog.exec()` event loop. The real GUI smoke probe opens and closes About before continuing its control checks.

`sbooqydoo-crash.log` is enabled at application startup when possible. It records uncaught Python exceptions and enables `faulthandler` for fatal interpreter signals/all-thread tracebacks.

## Preferences

Preferences are isolated at `~/.config/brunonlinespace/sbooqydoo/sbooqydoo.conf`. On first Sbooqydoo launch only, when that file is absent, an existing Spookylindo preference file is preferred as the migration source; Sbookypad and the older Bookmark Checker experimental preference file remain subsequent fallbacks. Any source preference file remains untouched. Importing a report does not overwrite the remembered raw target path.
