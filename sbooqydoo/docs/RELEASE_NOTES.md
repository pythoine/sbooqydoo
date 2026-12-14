# Sbooqydoo 0.1.5 — repository identity and root LICENSE corrective

Sbooqydoo 0.1.5 is a narrow corrective from canonical 0.1.4. No bookmark-analysis, report, workflow, UI, configuration, artwork or packaging-free source behavior is intentionally changed.

## 0.1.5 changes

- canonical repository corrected to `https://github.com/pythoine/sbooqydoo`;
- public README Sbooqydoo and Issues links corrected to that repository;
- existing GPL `LICENSE` moved from the application package directory to the canonical source root;
- source QA/manifest updated for the five-item outer tree;
- application/source version advanced to `0.1.5`.

---

# Sbooqydoo 0.1.4 — repository and presentation corrective

Sbooqydoo 0.1.4 is a narrow identity/presentation corrective from canonical 0.1.3. No bookmark-analysis, report, workflow, configuration, artwork or packaging-free source behavior is intentionally changed.

## 0.1.4 changes

- canonical repository changed to `https://github.com/pythoine/sbooqypad`;
- public README Links order is Sbooqypad, Issues, Suite Pythoine, Publisher;
- public/application slogan corrected to `Friendly. Fast. Focused.`;
- About relabels `Preferences` to `Configuration`;
- About author line is `Bruno Machado (brunonlinespace)` with only `brunonlinespace` linked to the publisher profile;
- dedicated personal-profile lines are removed from About.

---

# Sbooqydoo 0.1.3 — public README and repository alignment

Sbooqydoo 0.1.3 is a documentation/identity corrective from canonical 0.1.2. No bookmark-analysis, report, workflow, appearance, configuration or source-packaging behavior is intentionally changed.

## Public README

- Replaces the technical/release-style root README with a public-facing README matching the established Suite Pythoine application structure and tone.
- Preserves the exact former 0.1.2 root README at `docs/README-0.1.2-technical.md`.
- Keeps the authoritative public README at the source root so Help → Documentation continues to open the public project documentation.

## Repository and publisher

- canonical repository: `https://github.com/suite-pythoine/sbooqydoo`
- publisher remains: `brunonlinespace`
- Suite component metadata and source QA are aligned to the canonical repository.

## Version

- application/source version advances from `0.1.2` to `0.1.3` because the canonical source tree changed.
- runtime behavior is otherwise preserved.

---

# Sbooqydoo 0.1.2 — rebrand and packaging-free source policy

Sbooqydoo 0.1.2 is the direct successor to canonical Spookylindo 0.1.1. This release is intentionally narrow: it rebrands the application and canonical source identity to **Sbooqydoo** and removes application-owned platform packaging/build infrastructure from source. Bookmark-analysis, report, workflow and appearance behavior is otherwise preserved.

## Identity

- application/display name: **Sbooqydoo**
- application/package ID: `sbooqydoo`
- version: `0.1.2`
- desktop/AppStream identity: `io.github.brunonlinespace.sbooqydoo`
- repository identity: `https://github.com/brunonlinespace/sbooqydoo`
- Suite Pythoine component kind remains `extension`
- root `main.py` remains the dependency-free metadata and normal application entry point
- package namespace is now `sbooqydoo`

## Source policy

The canonical source tree remains the four-item Pythoine layout:

```text
README.md
main.py
sbooqydoo/
suite-pythoine-component.json
```

Application-owned AppImage, PyInstaller, Fedora and Windows packaging/build payloads are no longer included. Packaging is external to canonical source releases. The source-facing contract remains root `main.py`, `suite-pythoine-component.json`, application-owned assets, runtime requirements and QA.

The portable source launcher remains because it launches the source tree directly and is not platform packaging infrastructure.

## Migration and compatibility

Sbooqydoo uses its own report/config/crash namespaces. On first launch, if no Sbooqydoo preferences exist, the application checks for Spookylindo preferences first, then Sbookypad and the older Bookmark Checker configuration. Any predecessor configuration used for migration is copied and left untouched.

Saved analysis reports remain schema-compatible with Spookylindo and Sbookypad.

## Preserved behavior

The accepted **SOURCE → ACTION → REVIEW** interface, text-first controls, Results/Errors/Activity order, duplicate detection, HTTP/errno classification, metadata enrichment, report import/re-analysis, combined/split report output, filtered extraction and four workflow-panel layouts are unchanged apart from application identity strings.

The approved ghost/notebook PNG and ICO artwork is retained byte-for-byte and renamed only to the Sbooqydoo filenames.

---

# Spookylindo 0.1.1 — Pythoine Universal Technical Standards alignment

Spookylindo 0.1.1 is a corrective source/packaging release from canonical 0.1.0. No bookmark-analysis, report, workflow or appearance feature is intentionally changed.

## Universal entry point

- Root `main.py` is now the actual supported Portable/freezer analysis entry instead of a `runpy` forwarding launcher.
- `python -S main.py --version` reports `Spookylindo 0.1.1` before importing PyQt6, requests or other runtime-only dependencies.
- `spookylindo/` is an explicit Python package and the GUI imports `bookmark_engine` through the package namespace.
- The PyInstaller specification analyses root `main.py` and keeps assets at their package-relative logical path.

## Identity and source integrity

- Version identity is synchronised at `0.1.1` across application, engine User-Agent, Suite/internal manifests, AppStream metadata and builders.
- The Suite component manifest explicitly declares `appstream_id` while preserving the existing desktop ID and Suite extension capabilities.
- Windows application-owned version metadata is provided for Product/File identity and the full textual `0.1.1` version.
- Static QA now enforces complete source-manifest coverage, dependency-free version reporting, root freezer entry, package imports, stable artwork hashes and metadata consistency.

## Appearance

- No appearance redesign was made.
- The approved PNG/ICO are preserved byte-for-byte.
- Spookylindo remains independent of factory QSS, factory iconsets and app-specific factory theme variables.

## Native validation status

Source/static and bookmark-engine verification are included in the release gate. Fedora/Linux Mint AppImage, Windows OneDir/OneFile and generic-factory native acceptance remain separate platform checks and must not be inferred from source QA.

---

# Spookylindo 0.1.0 — release notes

Spookylindo 0.1.0 establishes the canonical Spookylindo baseline from accepted Sbookypad 0.2.0.

## Identity and structure

- Renames the application, executable/package identity and desktop/AppStream identity to **Spookylindo**.
- Resets the application version to **0.1.0**.
- Uses the current four-item Pythoine source-portable root: `README.md`, `main.py`, `spookylindo/`, and `suite-pythoine-component.json`.
- Adds the Suite Pythoine component manifest and classifies Spookylindo as an **extension** with routing/open/create capabilities disabled for Suite routing purposes.
- Makes the new root `README.md` the authoritative public-facing project README.
- Retains the approved ghost/notebook application artwork under Spookylindo filenames.

## Preserved bookmark workflow

The Sbookypad 0.2.0 bookmark-analysis functionality is retained:

- **SOURCE → ACTION → REVIEW** workflow.
- Separate bookmark-file and saved-report entry points.
- Explicit offline report import and explicit re-analysis.
- Combined or split CSV report delivery.
- HTTP/errno grouping and explanations.
- Exact-URL duplicate discovery.
- Organisation/domain/title metadata.
- Filtered extraction and context-menu actions.
- Results / Errors / Activity review order.
- Top/Bottom plus resizable, remembered Left/Right workflow layouts.
- Text-first workflow controls.

## Paths and compatibility

Spookylindo uses:

- reports: `~/Downloads/Spookylindo/`
- preferences: `~/.config/brunonlinespace/spookylindo/spookylindo.conf`
- crash log: `~/.config/brunonlinespace/spookylindo/spookylindo-crash.log`

Existing Sbookypad analysis reports remain importable. On first launch only, an existing Sbookypad preference file can be copied when Spookylindo has no preferences of its own; the original remains untouched.

This release does **not** add the proposed OPML/RSS, arbitrary-link-list, active review queue or triage functionality.
