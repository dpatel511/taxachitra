"""Converter study: Kraken-style reports through the nf-core/taxprofiler chart path and through taxachitra.

The chart path is KrakenTools' kreport2krona.py (v1.2.1, the version the nf-core module pins) followed by
Krona's ktImportText, both with their default arguments. For each report the script prints the report's own
total (the sum of its top-level rows) and unclassified count, the sum of the counts in Krona's text file,
the total and the unclassified wedge of the Krona chart (read from the XML embedded in the chart), whether
kreport2krona.py succeeded, and the status and total from `taxachitra check --json -`. The results are
recorded in docs/research.md, section 11 ("Converter study, 2026-12-02").

Usage, on Linux or under WSL, from the repository root:

    python3 -I docs/audits/converter_study.py DATA KTIMPORTTEXT [--fetch]

DATA          Directory for the inputs and outputs. An input is read from DATA/<owner>_<repo>/<path>;
              with --fetch, a missing input is downloaded from the pinned URL below. Every input, and
              kreport2krona.py, is checked against its SHA-256 before use. Outputs go to DATA/study_out.
KTIMPORTTEXT  Krona 2.8.1's ktImportText: KronaTools-2.8.1.tar from the v2.8.1 release of
              github.com/marbl/Krona (852,992 bytes, SHA-256 f3ab44bf172e1f846e8977c7443d2e0c9676b421b26c50e91fa996d70a6bfd10),
              installed with ./install.pl --prefix DIR.

taxachitra is run from this checkout's src directory with the Python running this script. The inputs are
not committed; their sources and licences are listed in docs/research.md and docs/centrifuge-design.md.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

SOURCES = {  # owner/repo: full commit
    "MultiQC/test-data": "76d68e699f4d54fbd9825ec2530c74c04f84b009",
    "taxprofiler/taxpasta": "a9b2e581a0a97fc5e836b21a6bc4ae7cd94a96ad",
    "jenniferlu717/Bracken": "8732ef52306cf17b742033881f8e9e9a48059287",
    "jenniferlu717/KrakenTools": "3199bea2b4768b2bb435f04483f5af3d8e51d4ae",  # tag v1.2.1
}
K2K = ("jenniferlu717/KrakenTools", "kreport2krona.py",
       "c1b76d6c01257ba1c1571baef9c0a1cf74c783dc6bc0bc403d6ac579bb3dcc94")
KRAKEN = "data/modules/kraken/"
INPUTS = [  # (label, owner/repo or None for synthetic, path, SHA-256, taxachitra --format)
    ("synthetic: 100% on one leaf", None, "single_leaf.kreport", None, "kraken2"),
    ("synthetic: single leaf, Bracken-style", None, "single_leaf_bracken.kreport", None, "bracken"),
    ("Bracken sample report", "jenniferlu717/Bracken", "sample_output_bracken.report",
     "334a923c7f6fb53bda8ea64f43eaedc7d6b2123918f5b3e82857f279a77f475d", "bracken"),
    ("Bracken 2.6.0 (MultiQC)", "MultiQC/test-data", KRAKEN + "bracken/v2.6.0/bracken_report.txt",
     "536dcd15e19110899f6bc57c31a2b8b5f816fea86b7f2a1dd9ff6809a5654725", "bracken"),
    ("Bracken issue 2731 (MultiQC)", "MultiQC/test-data", KRAKEN + "bracken/issue_2731/report_5p_5.breport.txt",
     "412972eafdefc5243f98434a57b9f955c6168528c25e7e1bcaba2ae06149b2fe", "bracken"),
    ("Kraken2 v2.0.8 sample1", "MultiQC/test-data", KRAKEN + "v2.0.8_beta/sample1.kraken2.report.txt",
     "1269c40799f51955036e14a3fe6beb394216b956be75895ac5bd05e256ecd952", "kraken2"),
    ("Kraken2 v2.0.8 sample2", "MultiQC/test-data", KRAKEN + "v2.0.8_beta/sample2.kraken2.report.txt",
     "44b5e4270b373619fc7e60272bcf0252705ef2fa9d43aa3f5a2610166ab17a84", "kraken2"),
    ("Kraken2 issue 1428", "MultiQC/test-data", KRAKEN + "issue_1428/GSR-SWIFT-2021-5-04-FF08511340.kraken2.report.txt",
     "6d9fa59942f80df0de51633e2f64963cca68576c9731b2660e5a8bcd345eb9df", "kraken2"),
    ("Kraken2 issue 1440", "MultiQC/test-data", KRAKEN + "issue_1440/test.kraken2.report.txt",
     "c088d90c6aef9449aa4fb75c4bf2360185264b7dc344ad7bef968cfe565ce646", "kraken2"),
    ("Kraken2 issue 2825 (no unclassified)", "MultiQC/test-data",
     KRAKEN + "issue_2825_no_unassigned/SRR27145089.kraken2.report.txt",
     "1f6fad56cf7aad4c948630a5b5f40fc2e8b1c481353cc85df400cca24d2f728d", "kraken2"),
    ("Kraken2 2.1.1 minimizer columns", "MultiQC/test-data", KRAKEN + "v2.1.1/metagenome-with-minimizers.kreport.txt",
     "a61d9bee210239786134901ea349e2347b9d163bf6c76c5f7323c931cec51d5b", "kraken2"),
    ("Centrifuge AD_pe (taxpasta)", "taxprofiler/taxpasta", "tests/data/centrifuge/AD_pe-db1.centrifuge.txt",
     "6a4bff437f1c2b0a93ae60874393437bf807e6afcd329401ad02d1319b81d58d", "centrifuge"),
    ("Centrifuge barcode52 (taxpasta)", "taxprofiler/taxpasta", "tests/data/centrifuge/barcode52_se-db1.centrifuge.txt",
     "82ef3ccc14abb98b34480ce510ab10749ca53c5a3b610648fa94ff1a960b8926", "centrifuge"),
]


def local(data, repo, path, sha256, fetch):
    """Return the checked local copy of a pinned file, downloading it first with --fetch."""
    dest = data / repo.replace("/", "_") / path
    if not dest.exists():
        if not fetch:
            sys.exit(f"missing {dest}; run with --fetch to download it")
        url = f"https://raw.githubusercontent.com/{repo}/{SOURCES[repo]}/{path}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(urllib.request.urlopen(url).read())
    found = hashlib.sha256(dest.read_bytes()).hexdigest()
    if found != sha256:
        sys.exit(f"{dest}: SHA-256 {found}, expected {sha256}")
    return dest


def report_rows(path):
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        f = line.split("\t")
        if len(f) not in (6, 8) or not f[1].strip().isdigit():
            continue
        name = f[-1]
        rows.append({"depth": (len(name) - len(name.lstrip(" "))) // 2, "clade": int(f[1]), "direct": int(f[2]),
                     "rank": f[-3], "taxid": f[-2]})
    return rows


def krona_magnitudes(html):
    xml = re.search(r"<krona.*?</krona>", html, re.S).group(0)
    top = ET.fromstring(xml).find("node")
    total = float(top.find("magnitude/val").text) if top.find("magnitude/val") is not None else None
    children = {c.get("name"): float(c.find("magnitude/val").text) for c in top.findall("node")}
    return total, children


def main():
    if len(sys.argv) not in (3, 4) or sys.argv[3:] not in ([], ["--fetch"]):
        sys.exit(__doc__)
    data, kt, fetch = Path(sys.argv[1]), sys.argv[2], sys.argv[3:] == ["--fetch"]
    out = data / "study_out"
    out.mkdir(parents=True, exist_ok=True)
    k2k = local(data, *K2K, fetch)

    # KrakenTools #110: all reads on one species. Total 100, no unclassified row.
    single = ("100.00\t100\t0\tR\t1\troot\n100.00\t100\t0\tD\t2\t  Bacteria\n100.00\t100\t0\tP\t1224\t    Pseudomonadota\n"
              "100.00\t100\t0\tG\t561\t      Escherichia\n100.00\t100\t100\tS\t562\t        Escherichia coli\n")
    (out / "single_leaf.kreport").write_text(single)
    # The same with an unclassified row of 0, as Bracken writes it.
    (out / "single_leaf_bracken.kreport").write_text("0.00\t0\t0\tU\t0\tunclassified\n" + single)

    print(f"{'input':40s} {'report total':>12s} {'report U':>9s} | {'krona text':>10s} {'krona total':>11s} "
          f"{'krona U':>8s} {'k2k':>5s} | {'taxachitra':>10s}")
    for label, repo, path, sha256, fmt in INPUTS:
        src = out / path if repo is None else local(data, repo, path, sha256, fetch)
        rows = report_rows(src)
        total = sum(r["clade"] for r in rows if r["depth"] == 0)
        unc = next((r["clade"] for r in rows if r["taxid"] == "0"), None)
        stem = out / re.sub(r"[^A-Za-z0-9]+", "_", label)
        k = subprocess.run([sys.executable, "-I", str(k2k), "-r", str(src), "-o", f"{stem}.txt"],
                           capture_output=True, text=True)
        text_sum = ktotal = kunc = None
        if k.returncode == 0:
            text_sum = sum(float(l.split("\t")[0]) for l in Path(f"{stem}.txt").read_text().splitlines() if l.strip())
            subprocess.run([kt, f"{stem}.txt", "-o", f"{stem}.krona.html"], capture_output=True, text=True)
            ktotal, kchildren = krona_magnitudes(Path(f"{stem}.krona.html").read_text())
            kunc = kchildren.get("Unclassified", kchildren.get("unclassified"))
        t = subprocess.run([sys.executable, "-m", "taxachitra", "check", "--format", fmt, "--json", "-", str(src)],
                           capture_output=True, text=True, env=dict(os.environ, PYTHONPATH=str(REPO / "src")))
        entry = json.loads(t.stdout)["inputs"][0]
        tx = f"{entry['status']} {entry['total']}"
        fmtn = lambda v: "-" if v is None else f"{v:,.0f}"
        print(f"{label:40s} {total:>12,} {fmtn(unc):>9s} | {fmtn(text_sum):>10s} {fmtn(ktotal):>11s} {fmtn(kunc):>8s} "
              f"{'ok' if k.returncode == 0 else 'FAIL':>5s} | {tx:>10s}")
        if k.returncode:
            print("    kreport2krona:", k.stderr.strip().splitlines()[-1][:150])

    tool = subprocess.run([sys.executable, "-m", "taxachitra", "--version"], capture_output=True, text=True,
                          env=dict(os.environ, PYTHONPATH=str(REPO / "src"))).stdout.strip()
    krona = next((l.strip(" _/\\") for l in subprocess.run([kt], capture_output=True, text=True).stdout.splitlines()
                  if "KronaTools" in l), "ktImportText: no version line")
    print(f"versions: kreport2krona.py SHA-256 {K2K[2]} (KrakenTools v1.2.1); {krona}; {tool}; "
          f"Python {sys.version.split()[0]}")


if __name__ == "__main__":
    main()
