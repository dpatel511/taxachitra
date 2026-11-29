"""The browser model (web/model.js) on MetaPhlAn page data, run in Chromium.

The MetaPhlAn sample is built by the Python side and handed to the model directly, on a
page written from a Kraken2 report, so these tests depend only on model.js.
Expected numbers are written by hand from the synthetic inputs.
"""

from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")

from taxachitra.chart import build_data  # noqa: E402
from taxachitra.metaphlan import parse_profile, read_profile  # noqa: E402

DATA = Path(__file__).parents[1] / "data"
KRAKEN = (DATA / "synthetic_basic.kreport").read_text(encoding="utf-8")
MPA = DATA / "synthetic_basic.metaphlan"
HEADER = "#mpa_vTest\n#SampleID\tsyn\n#clade_name\tNCBI_tax_id\trelative_abundance\tadditional_species\n"
# k__A exceeds its row beneath by 0.5 (50000 units); k__C falls short by 0.25 (25000 units).
DELTAS = HEADER + ("k__A\t1\t50.50000\t\nk__A|p__B\t1|2\t50.00000\t\n"
                   "k__C\t3\t49.50000\t\nk__C|p__D\t3|4\t49.75000\t\n")

# Plain projections only: view nodes are cyclic through parent and children.
JS = """
(sample) => {
  var tree = Model.buildTree(sample, "metaphlan");
  var view = Model.viewTree(tree, true);
  var nodes = [], stack = view.roots.slice();
  while (stack.length) {
    var v = stack.pop();
    v.children.forEach(function (c) { stack.push(c); });
    nodes.push({line: v.line, fileLine: v.node.fileLine, key: v.node.key, clade: v.clade, direct: v.direct,
                delta: v.delta, size: Model.size(v), placeholder: v.node.placeholder, status: v.node.status,
                text: v.node.text, parent: v.parent ? v.parent.node.key : null,
                children: v.children.map(function (c) { return c.node.key; })});
  }
  var boxes = Model.layout(view, null, {columns: 6, width: 600, height: 1000}).boxes;
  return {hidden: view.hidden, roots: view.roots.map(function (r) { return r.node.key; }), nodes: nodes,
          kinds: boxes.map(function (b) { return b.kind; }),
          remainders: boxes.filter(function (b) { return b.kind !== "taxon"; })
                           .map(function (b) { return [b.kind, b.value]; }),
          over: boxes.filter(function (b) { return b.over > 0; }).map(function (b) { return b.over; })};
}
"""


def sample(prof):
    return build_data([("syn", prof)], "metaphlan")["samples"][0]


@pytest.fixture
def host(open_chart):
    return open_chart({"k.kreport": KRAKEN})


def test_fixture_tree_and_sizes(host):
    out = host.evaluate(JS, sample(read_profile(MPA)))
    nodes = {n["key"]: n for n in out["nodes"]}
    assert out["hidden"] == 0
    assert set(out["roots"]) == {"UNCLASSIFIED", "k__Bacteria", "k__Archaea"}
    assert out["roots"][0] == "k__Bacteria"
    bacteria = nodes["k__Bacteria"]
    assert (bacteria["clade"], bacteria["size"], bacteria["delta"], bacteria["direct"]) == (8900000, 8900001, 0, 0)
    assert bacteria["children"] == ["k__Bacteria|p__Firmicutes", "k__Bacteria|p__Bacteroidetes"]
    placeholder = nodes["k__Archaea|p__Euryarchaeota"]
    assert (placeholder["clade"], placeholder["size"], placeholder["placeholder"]) == (None, 100000, True)
    assert (placeholder["line"], placeholder["fileLine"], placeholder["parent"]) == (13, None, "k__Archaea")
    bacilli = nodes["k__Bacteria|p__Firmicutes|c__Bacilli"]
    assert (bacilli["line"], bacilli["fileLine"], bacilli["text"], bacilli["status"]) == (10, 10, "60.0", "leaf")
    assert (bacilli["size"], bacilli["delta"]) == (6000000, 0)
    assert nodes["UNCLASSIFIED"]["status"] == "unclassified"
    assert set(out["kinds"]) == {"taxon"} and out["over"] == []


def test_mismatch_draws_unaccounted_and_over(host):
    out = host.evaluate(JS, sample(parse_profile(DELTAS.splitlines(keepends=True))))
    nodes = {n["key"]: n for n in out["nodes"]}
    assert (nodes["k__A"]["delta"], nodes["k__A"]["status"]) == (50000, "mismatch")
    assert (nodes["k__C"]["delta"], nodes["k__C"]["size"]) == (-25000, 4975000)
    assert out["remainders"] == [["unaccounted", 50000]]
    assert out["over"] == [25000]


def test_rounding_and_leaves_draw_no_remainder(host):
    out = host.evaluate(JS, sample(read_profile(MPA)))
    assert out["remainders"] == []


def test_format_units(host):
    assert host.evaluate("[Model.format(-247, 5), Model.format(10000000, 5), Model.format(0, 5), Model.format(42, 0)]") \
        == ["-0.00247", "100.00000", "0.00000", "42"]


def test_kraken_tree_gains_key_and_file_line(host):
    out = host.evaluate("""() => {
      var s = JSON.parse(document.getElementById("data").textContent).samples[0];
      var n = Model.buildTree(s, "kraken2").byLine[7];
      return [n.key, n.line, n.fileLine, n.placeholder, n.status];
    }""")
    assert out == ["562", 7, 7, False, None]
