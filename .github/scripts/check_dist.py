"""Check built distributions before release: contents, install, command and output.

Usage: python .github/scripts/check_dist.py DIST_DIR   (run from the repository root)

1. The wheel and the sdist hold every file the page is built from (src/taxachitra/web/*),
   the licence, and the `taxachitra` console script.
2. The wheel installs into a fresh virtual environment with no other package.
3. The installed `taxachitra --version` prints the version in src/taxachitra/__init__.py.
4. The installed `taxachitra chart` writes, for each test report, a file byte-identical to the
   one written from the source tree, with no http:// or https:// reference other than the SVG
   namespace.
Exits 1 and says why on the first failure.
"""

import os
import re
import subprocess
import sys
import tarfile
import tempfile
import venv
import zipfile
from pathlib import Path

ROOT = Path.cwd()
DIST = Path(sys.argv[1]).resolve()
VERSION = re.search(r'__version__ = "([^"]+)"', (ROOT / "src/taxachitra/__init__.py").read_text()).group(1)
WEB = sorted(p.name for p in (ROOT / "src/taxachitra/web").iterdir() if p.is_file())
REPORTS = [("kraken2", "synthetic_basic.kreport"), ("centrifuge", "synthetic_basic.centrifuge"),
           ("metaphlan", "synthetic_basic.metaphlan")]


def fail(message):
    print(f"check_dist: {message}", file=sys.stderr)
    sys.exit(1)


def one(pattern):
    found = sorted(DIST.glob(pattern))
    if len(found) != 1:
        fail(f"expected one {pattern} in {DIST}, found {[p.name for p in found]}")
    return found[0]


wheel, sdist = one("taxachitra-*.whl"), one("taxachitra-*.tar.gz")
for path in (wheel, sdist):
    if f"-{VERSION}" not in path.name:
        fail(f"{path.name} does not carry version {VERSION}")

with zipfile.ZipFile(wheel) as z:
    names = set(z.namelist())
    info = f"taxachitra-{VERSION}.dist-info"
    need = {f"taxachitra/web/{w}" for w in WEB} | {"taxachitra/__init__.py", "taxachitra/cli.py",
                                                   f"{info}/licenses/LICENSE", f"{info}/entry_points.txt"}
    if need - names:
        fail(f"wheel lacks {sorted(need - names)}")
    if "taxachitra = taxachitra.cli:main" not in z.read(f"{info}/entry_points.txt").decode():
        fail("wheel has no taxachitra console script")
with tarfile.open(sdist) as t:
    top = f"taxachitra-{VERSION}"
    names = {m.name for m in t.getmembers()}
    need = {f"{top}/src/taxachitra/web/{w}" for w in WEB} | {f"{top}/LICENSE", f"{top}/pyproject.toml"}
    if need - names:
        fail(f"sdist lacks {sorted(need - names)}")
print(f"check_dist: {wheel.name} and {sdist.name} hold the {len(WEB)} web files, LICENSE and the script")

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    venv.create(tmp / "env", with_pip=True)
    bindir = tmp / "env" / ("Scripts" if os.name == "nt" else "bin")
    py = bindir / ("python.exe" if os.name == "nt" else "python")
    subprocess.run([py, "-m", "pip", "install", "--quiet", "--no-index", str(wheel)], check=True)
    exe = bindir / ("taxachitra.exe" if os.name == "nt" else "taxachitra")
    out = subprocess.run([exe, "--version"], capture_output=True, text=True, cwd=tmp)
    if (out.returncode, out.stdout) != (0, f"taxachitra {VERSION}\n"):
        fail(f"installed --version gave {out.returncode} {out.stdout!r} {out.stderr!r}")
    source_env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    for fmt, name in REPORTS:
        report = ROOT / "tests" / "data" / name
        installed, source = tmp / f"{name}.installed.html", tmp / f"{name}.source.html"
        subprocess.run([exe, "chart", "--format", fmt, "--quiet", "-o", str(installed), str(report)],
                       check=True, cwd=tmp)
        subprocess.run([sys.executable, "-m", "taxachitra", "chart", "--format", fmt, "--quiet", "-o", str(source),
                        str(report)], check=True, env=source_env, cwd=tmp)
        if installed.read_bytes() != source.read_bytes():
            fail(f"{name}: the installed chart differs from the source tree's")
        refs = set(re.findall(rb"https?://[^\s\"'<>)]+", installed.read_bytes())) - {b"http://www.w3.org/2000/svg"}
        if refs:
            fail(f"{name}: outside references {sorted(refs)}")
    print(f"check_dist: installed taxachitra {VERSION} writes charts identical to the source tree "
          f"for {len(REPORTS)} formats, with no outside references")
