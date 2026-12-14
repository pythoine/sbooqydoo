# Sbooqydoo 0.1.5 QA test plan

## Source architecture and identity

1. Confirm the outer source root contains exactly `LICENSE`, `README.md`, `main.py`, `sbooqydoo/`, and `suite-pythoine-component.json`.
2. Confirm there is no application-owned `packaging/` or `windows/` directory in the canonical source tree.
3. Run `python3 -S main.py --version` from the source root and another working directory; require exactly `Sbooqydoo 0.1.5`, exit 0, no GUI and no configuration/report/crash-log side effects.
4. Confirm root `main.py` imports `sbooqydoo.sbooqydoo` normally and contains no `runpy`, subprocess handoff or `sys.path` injection.
5. Confirm `sbooqydoo.py` uses the package-relative `bookmark_engine` import and resource paths do not depend on the current working directory.
6. Confirm `suite-pythoine-component.json`, internal `sbooqydoo.json`, root `main.py`, GUI constants and engine User-Agent agree on Sbooqydoo 0.1.5 identity.
7. Confirm component kind remains `extension`, routing/open/create capabilities remain false, and declared source extensions remain `.html`, `.htm`, `.csv`.
8. Confirm the repository is `https://github.com/pythoine/sbooqydoo`, the publisher remains `brunonlinespace`, and desktop/AppStream IDs and icon path retain the Sbooqydoo identity.

## Rebrand migration and preservation

9. Confirm Sbooqydoo uses new report/config/crash paths under its own identity.
10. Confirm first-run preference migration checks Spookylindo first, then Sbookypad, then Bookmark Checker, and never alters predecessor files.
11. Confirm approved PNG/ICO hashes remain identical to the accepted predecessor artwork.
12. Confirm the bookmark engine feature/function inventory remains unchanged from Spookylindo 0.1.1 apart from identity/version strings.
13. Confirm the GUI window method inventory remains unchanged apart from the class/identity rename.

## Functional contracts

14. Run bookmark-engine QA.
15. Confirm bookmark HTML and raw bookmark CSV validation/import behavior.
16. Confirm saved combined/split reports load offline with no network requests.
17. Confirm explicit re-analysis is the only report path that performs fresh checks.
18. Confirm combined/split report delivery, technical error output, exact-URL duplicate grouping, metadata enrichment and filtered extraction remain intact.
19. Confirm SOURCE → ACTION → REVIEW direction, Results/Errors/Activity order and Top/Bottom/Left/Right layouts remain intact.
20. Confirm Left/Right workflow sidebars remain top-aligned, resizable and remembered.
21. Run the real Qt GUI smoke probe where PyQt6 is available.

## Source integrity

22. Confirm `SOURCE_MANIFEST.sha256` covers every issued source file except itself, with no duplicate, absolute, escaping or transient-cache paths.
23. Verify every digest and prove deliberate tampering is rejected.
24. Re-extract the finished ZIP and rerun static QA and bookmark-engine QA against the extracted tree.
25. Confirm no packaging/build payload is reintroduced into the finished ZIP.
26. Confirm `docs/README-0.1.2-technical.md` is byte-identical to the former 0.1.2 root README and the new root README is the public-facing documentation target.

## Native/factory acceptance

Generic AppImage/EXE/other native packaging is external to this source release. Native artifact testing is performed by the applicable external factory/target-platform workstream and is not inferred from source QA.
