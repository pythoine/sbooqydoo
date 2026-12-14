# Sbooqydoo 0.1.5 — canonical source

Sbooqydoo 0.1.5 is a narrow repository-identity and source-layout corrective from canonical 0.1.4. The canonical repository is corrected and the existing GPL license is placed at the source root. Bookmark-analysis, report, workflow, appearance, configuration, migration and packaging-free source behavior are unchanged.

The canonical outer source tree contains exactly:

```text
LICENSE
README.md
main.py
sbooqydoo/
suite-pythoine-component.json
```

The root `README.md` is the authoritative public-facing project README and follows the established Suite Pythoine application README style. The exact former 0.1.2 root README is retained for reference at `sbooqydoo/docs/README-0.1.2-technical.md`.

The canonical repository identity is:

```text
https://github.com/pythoine/sbooqydoo
```

The publisher remains **brunonlinespace**.

The root `main.py` remains the supported Portable Python and generic-freezer analysis entry point. `python -S main.py --version` reports `Sbooqydoo 0.1.5` without importing PyQt6 or other runtime-only dependencies. Normal launch imports the `sbooqydoo` package and enters the existing GUI.

Application-owned AppImage, PyInstaller, Fedora, Windows and other platform packaging/build infrastructure remains intentionally absent from the canonical source tree. Packaging is external to the source release and consumes the generic root `main.py` plus `suite-pythoine-component.json` contract.

Sbooqydoo 0.1.5 remains bookmark-focused. OPML/RSS, arbitrary link-list, active review queue and triage expansion are not part of this release.

The interface retains the accepted **SOURCE → ACTION → REVIEW** direction, explicit separation between bookmark files and saved reports, Results/Errors/Activity review order, text-first controls, and Top/Bottom plus resizable remembered Left/Right workflow layouts.

Existing Spookylindo and Sbookypad analysis reports remain compatible. Sbooqydoo uses its own configuration, report and crash-log paths. On first launch only, if no Sbooqydoo configuration exists, an existing Spookylindo preference file is preferred as the migration source, followed by older Sbookypad / Bookmark Checker preferences; predecessor files remain untouched.
