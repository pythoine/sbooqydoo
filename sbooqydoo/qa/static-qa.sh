#!/usr/bin/env bash
set -Eeuo pipefail
export PYTHONDONTWRITEBYTECODE=1
PROGRAM_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
ROOT="$(cd -- "$PROGRAM_DIR/.." && pwd -P)"
TMP_ROOT="$(mktemp -d)"
TMP_CACHE="$TMP_ROOT/pycache"
trap 'rm -rf "$TMP_ROOT"' EXIT
fail(){ printf 'Static QA failure: %s\n' "$*" >&2; exit 1; }

printf '==> Checking canonical five-item outer tree\n'
mapfile -t outer < <(find "$ROOT" -mindepth 1 -maxdepth 1 -printf '%f\n' | LC_ALL=C sort)
expected=(LICENSE README.md main.py sbooqydoo suite-pythoine-component.json)
[[ "${outer[*]}" == "${expected[*]}" ]] || fail "outer tree mismatch: ${outer[*]}"
[[ -x "$ROOT/main.py" ]] || fail "root main.py is not executable"
head -n 1 "$ROOT/main.py" | grep -Fxq '#!/usr/bin/env python3' || fail "root main.py shebang mismatch"

for path in \
  "$ROOT/LICENSE" "$ROOT/README.md" "$ROOT/main.py" "$ROOT/suite-pythoine-component.json" \
  "$PROGRAM_DIR/__init__.py" "$PROGRAM_DIR/sbooqydoo.py" "$PROGRAM_DIR/bookmark_engine.py" \
  "$PROGRAM_DIR/sbooqydoo.json" "$PROGRAM_DIR/SOURCE_MANIFEST.sha256" \
  "$PROGRAM_DIR/assets/sbooqydoo.png" "$PROGRAM_DIR/assets/sbooqydoo.ico" \
  "$PROGRAM_DIR/portable/run-sbooqydoo.sh"; do
  [[ -f "$path" ]] || fail "missing required file: $path"
done
[[ ! -f "$PROGRAM_DIR/README.md" ]] || fail "internal README competes with authoritative root README"
[[ ! -f "$PROGRAM_DIR/LICENSE" ]] || fail "package-level LICENSE competes with canonical root LICENSE"
[[ -f "$PROGRAM_DIR/docs/README-0.1.2-technical.md" ]] || fail "archived 0.1.2 root README missing"
[[ "$(sha256sum "$PROGRAM_DIR/docs/README-0.1.2-technical.md" | awk '{print $1}')" == 'eb54ec9a4477a53f7e4fc8e844610f8790f08a10dccd04aaa2a08e1575fd5def' ]] || fail "archived 0.1.2 root README changed"
grep -Fq 'Current release: **0.1.5**' "$ROOT/README.md" || fail "public README release identity mismatch"
grep -Fq 'Repository: <https://github.com/pythoine/sbooqydoo>' "$ROOT/README.md" || fail "public README repository mismatch"
grep -Fq '**Friendly. Fast. Focused.**' "$ROOT/README.md" || fail "public README slogan mismatch"
grep -Fq -- '- Sbooqydoo: <https://github.com/pythoine/sbooqydoo>' "$ROOT/README.md" || fail "README Sbooqydoo link mismatch"
grep -Fq -- '- Issues: <https://github.com/pythoine/sbooqydoo/issues>' "$ROOT/README.md" || fail "README Issues link mismatch"
grep -Fq -- '- Suite Pythoine: <https://github.com/pythoine/suite>' "$ROOT/README.md" || fail "README Suite Pythoine link mismatch"
grep -Fq -- '- Publisher: <https://github.com/brunonlinespace/>' "$ROOT/README.md" || fail "README Publisher link mismatch"
grep -Fq 'Publisher: **brunonlinespace**' "$ROOT/README.md" || fail "public README publisher mismatch"
[[ ! -d "$PROGRAM_DIR/packaging" ]] || fail "application-owned packaging directory must not be shipped"
[[ ! -d "$PROGRAM_DIR/windows" ]] || fail "Windows packaging directory must not be shipped"
[[ ! -d "$PROGRAM_DIR/assets/toolbar-icons" ]] || fail "toolbar icon family unexpectedly packaged"
[[ ! -d "$PROGRAM_DIR/assets/ribbon-icons" ]] || fail "ribbon icon family unexpectedly packaged"
if find "$ROOT" -type f \( -name '*.spec' -o -name 'AppRun' -o -name 'build-appimage.sh' -o -name 'build-windows*.ps1' -o -name 'version-info.txt' \) -print -quit | grep -q .; then
  fail "packaging/build payload detected in canonical source"
fi

printf '==> Compiling Python source\n'
PYTHONPYCACHEPREFIX="$TMP_CACHE" python3 -m py_compile \
  "$ROOT/main.py" "$PROGRAM_DIR/__init__.py" "$PROGRAM_DIR/sbooqydoo.py" \
  "$PROGRAM_DIR/bookmark_engine.py" "$PROGRAM_DIR/qa/test-bookmark-engine.py"

printf '==> Checking universal root entry and dependency-free version interface\n'
! grep -Eq '(^|[^A-Za-z])runpy([^A-Za-z]|$)' "$ROOT/main.py" || fail "root main.py uses runpy forwarding"
! grep -Fq 'sys.path.insert' "$ROOT/main.py" || fail "root main.py injects sys.path"
grep -Fq 'from sbooqydoo.sbooqydoo import main as application_main' "$ROOT/main.py" || fail "root main.py does not import the application package normally"
grep -Fq 'from .bookmark_engine import (' "$PROGRAM_DIR/sbooqydoo.py" || fail "GUI does not use package-relative engine import"
! grep -Fq 'from bookmark_engine import (' "$PROGRAM_DIR/sbooqydoo.py" || fail "legacy flat bookmark_engine import remains"

VERSION_HOME="$TMP_ROOT/version-home"
mkdir -p "$VERSION_HOME"
before="$(find "$VERSION_HOME" -mindepth 1 -print | LC_ALL=C sort)"
version_out="$(HOME="$VERSION_HOME" XDG_CONFIG_HOME="$VERSION_HOME/.config" python3 -S "$ROOT/main.py" --version)" || fail "dependency-free --version exited non-zero"
[[ "$version_out" == 'Sbooqydoo 0.1.5' ]] || fail "dependency-free --version mismatch: $version_out"
after="$(find "$VERSION_HOME" -mindepth 1 -print | LC_ALL=C sort)"
[[ "$before" == "$after" ]] || fail "--version created user-state files"
(
  cd "$TMP_ROOT"
  out="$(HOME="$VERSION_HOME" XDG_CONFIG_HOME="$VERSION_HOME/.config" python3 -S "$ROOT/main.py" --version)"
  [[ "$out" == 'Sbooqydoo 0.1.5' ]]
) || fail "--version failed from alternate working directory"

printf '==> Checking application identity and metadata\n'
grep -Fq 'APP_NAME = "Sbooqydoo"' "$PROGRAM_DIR/sbooqydoo.py" || fail "APP_NAME mismatch"
grep -Fq 'APP_ID = "sbooqydoo"' "$PROGRAM_DIR/sbooqydoo.py" || fail "APP_ID mismatch"
grep -Fq 'APP_VERSION = "0.1.5"' "$PROGRAM_DIR/sbooqydoo.py" || fail "APP_VERSION mismatch"
grep -Fq 'APP_VERSION = "0.1.5"' "$ROOT/main.py" || fail "root version mismatch"
grep -Fq 'DESKTOP_ID = "io.github.brunonlinespace.sbooqydoo"' "$PROGRAM_DIR/sbooqydoo.py" || fail "desktop ID mismatch"
grep -Fq 'Sbooqydoo/0.1.5' "$PROGRAM_DIR/bookmark_engine.py" || fail "engine User-Agent identity mismatch"
grep -Fq 'QLabel("<b>Friendly. Fast. Focused.</b>", dialog)' "$PROGRAM_DIR/sbooqydoo.py" || fail "About slogan mismatch"
grep -Fq 'f"<b>Configuration:</b> {preferences_path}<br><br>"' "$PROGRAM_DIR/sbooqydoo.py" || fail "About Configuration label missing"
grep -Fq "Bruno Machado (<a href='{profile_url}'>brunonlinespace</a>)" "$PROGRAM_DIR/sbooqydoo.py" || fail "About author/publisher link mismatch"
grep -Fq 'DEFAULT_REPORT_FOLDER = Path.home() / "Downloads" / "Sbooqydoo"' "$PROGRAM_DIR/sbooqydoo.py" || fail "report path mismatch"
grep -Fq 'CONFIG_DIRECTORY = Path.home() / ".config" / ORGANISATION / "sbooqydoo"' "$PROGRAM_DIR/sbooqydoo.py" || fail "config path mismatch"
grep -Fq 'SPOOKYLINDO_CONFIG_FILE' "$PROGRAM_DIR/sbooqydoo.py" || fail "Spookylindo preference migration missing"
grep -Fq 'LEGACY_CONFIG_CANDIDATES = (SPOOKYLINDO_CONFIG_FILE, SBOOKYPAD_CONFIG_FILE, BOOKMARKCHECKER_LEGACY_CONFIG_FILE)' "$PROGRAM_DIR/sbooqydoo.py" || fail "predecessor preference migration order mismatch"
grep -Fq 'APP_ICON = ASSET_DIR / "sbooqydoo.png"' "$PROGRAM_DIR/sbooqydoo.py" || fail "icon identity mismatch"
grep -Fq 'CRASH_LOG = CONFIG_DIRECTORY / "sbooqydoo-crash.log"' "$PROGRAM_DIR/sbooqydoo.py" || fail "crash-log identity mismatch"
grep -Fq 'smoke_test = "--sbooqydoo-smoke-test" in args' "$PROGRAM_DIR/sbooqydoo.py" || fail "smoke-test identity mismatch"

python3 - "$PROGRAM_DIR/sbooqydoo.json" "$ROOT/suite-pythoine-component.json" <<'PY'
import json, sys
from pathlib import Path
internal=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
expected_internal={
    'name':'Sbooqydoo','id':'sbooqydoo','version':'0.1.5',
    'publisher_id':'brunonlinespace','desktop_id':'io.github.brunonlinespace.sbooqydoo',
    'status':'release',
}
for key,value in expected_internal.items():
    assert internal.get(key)==value,(key,internal.get(key),value)
suite=json.loads(Path(sys.argv[2]).read_text(encoding='utf-8'))
expected_suite={
    'id':'sbooqydoo','name':'Sbooqydoo','component_kind':'extension','version':'0.1.5',
    'portable_command':['main.py'],'extensions':['.html','.htm','.csv'],
    'desktop_id':'io.github.brunonlinespace.sbooqydoo',
    'appstream_id':'io.github.brunonlinespace.sbooqydoo',
    'publisher':'brunonlinespace','publisher_id':'brunonlinespace',
    'tagline':'Friendly. Fast. Focused.',
    'capabilities':{'routing':False,'open':False,'create':False},
}
for key,value in expected_suite.items():
    assert suite.get(key)==value,(key,suite.get(key),value)
assert suite.get('icon')=='sbooqydoo/assets/sbooqydoo.png'
assert suite.get('repository')=='https://github.com/pythoine/sbooqydoo'
assert isinstance(suite.get('description'), str) and suite['description'].strip()
PY

printf '==> Checking package-relative resource contract\n'
! grep -Eq 'Path\.cwd\(|os\.getcwd\(' "$PROGRAM_DIR/sbooqydoo.py" || fail "runtime resource logic depends on current working directory"
grep -Fq 'PROGRAM_DIR = Path(__file__).resolve().parent' "$PROGRAM_DIR/sbooqydoo.py" || fail "package-relative program directory missing"
grep -Fq 'ASSET_DIR = PROGRAM_DIR / "assets"' "$PROGRAM_DIR/sbooqydoo.py" || fail "package-relative asset directory missing"
grep -Fq 'PROGRAM_DIR.parent / "README.md"' "$PROGRAM_DIR/sbooqydoo.py" || fail "source README lookup missing"
grep -Fq 'share" / "doc" / APP_ID / "README.md"' "$PROGRAM_DIR/sbooqydoo.py" || fail "installed README fallback missing"

printf '==> Checking application-owned appearance independence\n'
! grep -RqiE --exclude='static-qa.sh' 'factory[^\n]*(qss|stylesheet|iconset)|SBOOQYDOO_(THEME|STYLE)|QT_STYLE_OVERRIDE' "$PROGRAM_DIR/sbooqydoo.py" "$PROGRAM_DIR/portable" || fail "factory/application-specific appearance injection detected"
[[ "$(sha256sum "$PROGRAM_DIR/assets/sbooqydoo.png" | awk '{print $1}')" == 'c99e4f05464f01c0b7e95b583c055ed07e0fd6ab7852b39f43ccbd0369a3c781' ]] || fail "approved PNG artwork changed"
[[ "$(sha256sum "$PROGRAM_DIR/assets/sbooqydoo.ico" | awk '{print $1}')" == 'fcd7de028587b2a990ce9974295c1381303e5e20cd61583359ba431b6a4c9575' ]] || fail "approved ICO artwork changed"

printf '==> Checking preserved workflow contracts\n'
for text in \
  '1  SOURCE' '2  ACTION' '3  REVIEW' \
  'Open Bookmark File…' 'Import Saved Report(s)…' 'Run Bookmark File' 'Re-analyse Saved Report(s)' \
  'BOOKMARKS · HTML' 'BOOKMARKS · CSV' 'SAVED REPORT' \
  'Find Duplicates by URL' 'Extract / Export Results…' 'HTTP / Errno Code Guide'; do
  grep -Fq "$text" "$PROGRAM_DIR/sbooqydoo.py" || fail "workflow contract missing: $text"
done
grep -Fq 'self.log_tabs.addTab(self.summary_page, "Results")' "$PROGRAM_DIR/sbooqydoo.py" || fail "Results tab contract missing"
grep -Fq 'self.log_tabs.addTab(self.error_page, "Errors")' "$PROGRAM_DIR/sbooqydoo.py" || fail "Errors tab contract missing"
grep -Fq 'self.log_tabs.addTab(self.log, "Activity")' "$PROGRAM_DIR/sbooqydoo.py" || fail "Activity tab contract missing"
grep -Fq 'self.result_tree.setHeaderLabels(["Name", "Organisation", "Domain", "URL", "Result", "Code", "Meaning"])' "$PROGRAM_DIR/sbooqydoo.py" || fail "result columns changed"
grep -Fq 'self.error_tree.setHeaderLabels(["Errno / Type", "Meaning", "URL", "Detail"])' "$PROGRAM_DIR/sbooqydoo.py" || fail "error columns changed"
! grep -Fq '_custom_icon(' "$PROGRAM_DIR/sbooqydoo.py" || fail "custom action icon helper reintroduced"

printf '==> Checking engine/report contract\n'
for text in \
  'COMBINED_REPORT_NAME = "deadoralive.csv"' \
  'ALIVE_REPORT_NAME = "alive.csv"' \
  'DEAD_REPORT_NAME = "dead.csv"' \
  'def classify_input_file(' \
  'def load_analysis_reports(' \
  'def duplicate_groups(' \
  'def _extract_site_metadata('; do
  grep -Fq "$text" "$PROGRAM_DIR/bookmark_engine.py" || fail "engine contract missing: $text"
done

printf '==> Checking menus/layouts/documentation\n'
python3 - "$PROGRAM_DIR/sbooqydoo.py" <<'PY'
from pathlib import Path
import sys
src=Path(sys.argv[1]).read_text(encoding='utf-8')
assert 'self.choose_target_action = self._action("Open Bookmark File…", self.choose_target_file, "Ctrl+N")' in src
file_menu=src[src.index('    def _make_file_menu'):src.index('    def _make_bookmarks_menu')]
assert 'reports_menu = menu.addMenu("Analysis Reports")' in file_menu
assert file_menu.index('reports_menu.addAction(self.import_report_action)') < file_menu.index('reports_menu.addSeparator()') < file_menu.index('reports_menu.addAction(self.open_folder_action)') < file_menu.index('reports_menu.addAction(self.choose_folder_action)')
help_menu=src[src.index('    def _make_help_menu'):src.index('    def set_layout_mode')]
assert 'menu.addAction(self.documentation_action)\n        menu.addSeparator()\n        menu.addAction(self.code_guide_action)' in help_menu
layout=src[src.index('        layout_menu = menu.addMenu("Layout")'):src.index('    def _make_help_menu')]
for label in ('Workflow Panel — Top','Workflow Panel — Bottom','Workflow Panel — Left','Workflow Panel — Right'):
    assert label in layout
apply=src[src.index('    def apply_layout_mode'):src.index('    def show_workers_dialog')]
assert 'self.sidebar_splitter.addWidget(self.retro_toolbar)' in apply
assert 'self.sidebar_splitter.addWidget(self.log_frame)' in apply
assert 'self.retro_layout.setAlignment(Qt.AlignmentFlag.AlignTop)' in apply
assert 'QTimer.singleShot(0, self._apply_sidebar_width)' in apply
assert 'def _sidebar_splitter_moved' in src and 'def _apply_sidebar_width' in src
assert 'self.settings.setValue("sidebar_width", int(self.sidebar_width))' in src
PY

printf '==> Checking portable source launcher\n'
bash -n "$PROGRAM_DIR/portable/run-sbooqydoo.sh"
grep -Fq 'exec python3 "$ROOT/main.py" "$@"' "$PROGRAM_DIR/portable/run-sbooqydoo.sh" || fail "portable launcher does not enter root main.py"

printf '==> Verifying complete source manifest\n'
python3 - "$ROOT" <<'PY'
from pathlib import Path, PurePosixPath
import hashlib, sys
root=Path(sys.argv[1]).resolve()
manifest=root/'sbooqydoo'/'SOURCE_MANIFEST.sha256'
seen={}
for line_no,line in enumerate(manifest.read_text(encoding='utf-8').splitlines(),1):
    if not line.strip():
        continue
    parts=line.split('  ',1)
    assert len(parts)==2, (line_no,'format')
    digest,rel=parts
    assert len(digest)==64 and all(c in '0123456789abcdef' for c in digest), (line_no,'digest')
    posix=PurePosixPath(rel)
    assert not posix.is_absolute() and '..' not in posix.parts and rel not in seen, (line_no,rel)
    seen[rel]=digest
expected={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file() and p != manifest and '__pycache__' not in p.parts and p.suffix not in {'.pyc','.pyo'}}
assert set(seen)==expected, ('coverage', sorted(expected-set(seen)), sorted(set(seen)-expected))
for rel,digest in seen.items():
    actual=hashlib.sha256((root/rel).read_bytes()).hexdigest()
    assert actual==digest, (rel,actual,digest)
PY
(cd "$ROOT" && sha256sum --check --status sbooqydoo/SOURCE_MANIFEST.sha256) || fail "source manifest verification failed"

printf '==> Checking disposable tamper rejection\n'
TAMPER="$TMP_ROOT/tamper"
cp -a "$ROOT" "$TAMPER"
printf '\n<!-- deliberate QA tamper -->\n' >> "$TAMPER/README.md"
if (cd "$TAMPER" && sha256sum --check --status sbooqydoo/SOURCE_MANIFEST.sha256); then
  fail "tampered source unexpectedly passed manifest verification"
fi

printf 'Static QA: PASS\n'
