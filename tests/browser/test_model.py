"""The browser-side counting and layout model (web/model.js), run in Chromium.

Expected numbers are written by hand from the inputs. Heights are chosen so that one
count is a whole number of pixels where possible.
"""

from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")

BASIC = (Path(__file__).parents[1] / "data" / "synthetic_basic.kreport").read_text(encoding="utf-8")
MISMATCH = "100.00\t100\t0\tR\t1\troot\n97.00\t97\t97\tS\t562\t  Escherichia coli\n"
OVER = "100.00\t10\t0\tR\t1\troot\n100.00\t12\t12\tS\t562\t  Escherichia coli\n"
# The parent's shown children (9 + 2) plus a hidden row's unaccounted 3 exceed its clade 10.
HIDDEN_UNACCOUNTED = ("100.00\t10\t0\tR\t1\troot\n"
                      "90.00\t9\t9\tS\t10\t  A\n"
                      "50.00\t5\t0\tR1\t20\t  H\n"
                      "20.00\t2\t2\tS\t30\t    B\n")
# A hidden row whose child exceeds it (delta -2); the parent has delta +7.
HIDDEN_OVER = ("100.00\t10\t0\tR\t1\troot\n"
               "30.00\t3\t0\tR1\t20\t  H\n"
               "50.00\t5\t5\tS\t30\t    B\n")
ZERO = "0.00\t0\t0\tU\t0\tunclassified\n0.00\t0\t0\tR\t1\troot\n"
# sub (G1) has count 0 and is hidden into genus; zs1 (S1) has count 0 and is hidden into zspec.
ZERO_NUMBERED = ("100.00\t10\t0\tG\t5\tgenus\n"
                 "100.00\t10\t10\tS\t6\t  alpha\n"
                 "0.00\t0\t0\tG1\t7\t  sub\n"
                 "0.00\t0\t0\tS\t8\t    zspec\n"
                 "0.00\t0\t0\tS1\t9\t      zs1\n")

# Plain projections only: view nodes are cyclic through parent and children.
JS = """
window.T = {
  view: function (mainOnly) {
    var s = JSON.parse(document.getElementById("data").textContent).samples[0];
    return Model.viewTree(Model.buildTree(s), mainOnly);
  },
  nodes: function (view) {
    var out = [], stack = view.roots.slice();
    while (stack.length) {
      var v = stack.pop();
      var childClade = 0;
      for (var i = 0; i < v.children.length; i++) { childClade += v.children[i].clade; stack.push(v.children[i]); }
      out.push({line: v.line, clade: v.clade, direct: v.direct, delta: v.delta,
                unaccounted: v.unaccounted, over: v.over, hiddenDirect: v.hiddenDirect,
                hiddenUnaccounted: v.hiddenUnaccounted, hiddenOver: v.hiddenOver,
                hiddenWarnings: v.hiddenWarnings.length, warnings: v.warnings.length,
                hiddenZero: v.hiddenZero,
                size: Model.size(v), childClade: childClade,
                children: v.children.map(function (c) { return c.line; }),
                parent: v.parent ? v.parent.line : null});
    }
    return out;
  },
  // Problems: non-finite numbers, overlaps within a column, and children plus remainder
  // areas that do not exactly fill their parent's height.
  check: function (view, boxes, columns) {
    var bad = [], eps = 1e-6;
    boxes.forEach(function (b) {
      ["x", "y", "w", "h", "value", "over"].forEach(function (k) {
        if (!Number.isFinite(b[k])) bad.push("non-finite " + k + " in " + JSON.stringify(b));
      });
    });
    var cols = {};
    boxes.forEach(function (b) { (cols[b.x] = cols[b.x] || []).push(b); });
    Object.keys(cols).forEach(function (x) {
      var c = cols[x].slice().sort(function (a, b) { return a.y - b.y; });
      for (var i = 1; i < c.length; i++)
        if (c[i - 1].y + c[i - 1].h > c[i].y + eps) bad.push("overlap at x=" + x + " y=" + c[i].y);
    });
    boxes.forEach(function (b) {
      if (b.kind !== "taxon" || b.x + b.w >= b.w * columns - eps) return;
      var inner = boxes.filter(function (o) {
        if (Math.abs(o.x - (b.x + b.w)) > eps) return false;
        // A chain box (docs/chain-design.md) sits under the parent of its first member.
        if (o.kind === "taxon") { var p = view.byLine[o.chain ? o.chain[0] : o.line].parent; return !!p && p.line === b.line; }
        return o.line === b.line;
      }).sort(function (a, c) { return a.y - c.y; });
      var y = b.y;
      inner.forEach(function (o) {
        if (Math.abs(o.y - y) > eps) bad.push("gap under line " + b.line + " at y=" + o.y);
        y = o.y + o.h;
      });
      if (inner.length && Math.abs(y - (b.y + b.h)) > eps) bad.push("line " + b.line + " not filled");
    });
    return bad;
  },
  plain: function (boxes) {
    return boxes.map(function (b) {
      return [b.line, b.kind, b.x, b.y, b.h, b.value, b.over, b.more];
    });
  }
};
"""


def setup(page):
    page.evaluate(JS)


def boxes(page, main_only=False, focus=None, columns=6, width=600, height=1000):
    return page.evaluate(
        "([m, f, c, w, h]) => T.plain(Model.layout(T.view(m), f, {columns: c, width: w, height: h, minPx: 2}).boxes)",
        [main_only, focus, columns, width, height])


def problems(page, main_only=False, focus=None, columns=6, width=600, height=1000):
    return page.evaluate(
        "([m, f, c, w, h]) => { var v = T.view(m);"
        " return T.check(v, Model.layout(v, f, {columns: c, width: w, height: h, minPx: 2}).boxes, c); }",
        [main_only, focus, columns, width, height])


def nodes(page, main_only=False):
    return {n["line"]: n for n in page.evaluate("m => T.nodes(T.view(m))", main_only)}


def rounded(bs):
    return sorted([[round(v, 6) if isinstance(v, float) else v for v in b] for b in bs], key=str)


@pytest.fixture
def basic(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    setup(page)
    return page


def test_sizes_and_box_heights_on_the_synthetic_file(basic):
    n = nodes(basic)
    assert {line: v["size"] for line, v in n.items()} == {
        1: 200, 2: 800, 3: 790, 4: 600, 5: 400, 6: 400, 7: 300, 8: 100, 9: 150, 10: 190}
    # [line, kind, x, y, h, value, over, more]; height 1000 px for 1000 fragments. Rows with nothing
    # beneath them (1, 9, 10) have no separate direct box.
    assert rounded(boxes(basic)) == rounded([
        [2, "taxon", 0, 0, 800, 800, 0, False],
        [1, "taxon", 0, 800, 200, 200, 0, False],
        [3, "taxon", 100, 0, 790, 790, 0, False],
        [2, "direct", 100, 790, 10, 10, 0, False],
        [4, "taxon", 200, 0, 600, 600, 0, False],
        [10, "taxon", 200, 600, 190, 190, 0, False],
        [6, "taxon", 300, 0, 400, 400, 0, False],   # Pseudomonadota (5) and Escherichia (6): one box
        [9, "taxon", 300, 400, 150, 150, 0, False],
        [4, "direct", 300, 550, 50, 50, 0, False],
        [7, "taxon", 400, 0, 300, 300, 0, False],
        [6, "direct", 400, 300, 100, 100, 0, False],
        [8, "taxon", 500, 0, 100, 100, 0, False],
        [7, "direct", 500, 100, 200, 200, 0, False],
    ])
    assert problems(basic) == []


def test_remainder_areas_root_and_bacteria(basic):
    direct = {b[0]: b for b in boxes(basic) if b[1] == "direct"}
    assert (direct[2][5], direct[2][4]) == (10, 10)
    assert (direct[4][5], direct[4][4]) == (50, 50)


def test_children_ordered_by_clade_then_taxid(basic):
    n = nodes(basic)
    assert n[3]["children"] == [4, 10]   # Bacteria 600, Eukaryota 190
    assert n[4]["children"] == [5, 9]    # Pseudomonadota 400, Bacillota 150


def test_focus_shows_the_node_and_its_descendants(basic):
    assert rounded(boxes(basic, focus=4, columns=3, width=300, height=600)) == rounded([
        [4, "taxon", 0, 0, 600, 600, 0, False],
        [6, "taxon", 100, 0, 400, 400, 0, False],   # Pseudomonadota (5) and Escherichia (6): one box
        [9, "taxon", 100, 400, 150, 150, 0, False],
        [4, "direct", 100, 550, 50, 50, 0, False],
        [7, "taxon", 200, 0, 300, 300, 0, True],
        [6, "direct", 200, 300, 100, 100, 0, False],
    ])
    assert problems(basic, focus=4, columns=3, width=300, height=600) == []


def test_focus_not_in_the_view_is_treated_as_none(basic):
    # Line 3 (R1) is hidden in the main-ranks view; line 99 does not exist.
    top = boxes(basic, main_only=True)
    assert boxes(basic, main_only=True, focus=3) == top
    assert boxes(basic, main_only=True, focus=99) == top


def test_main_ranks_on_the_synthetic_file(basic):
    assert basic.evaluate("T.view(true).hidden") == 2
    assert basic.evaluate("T.view(false).hidden") == 0
    n = nodes(basic, main_only=True)
    assert 3 not in n and 8 not in n
    assert n[2]["hiddenDirect"] == 0 and n[2]["children"] == [4, 10]
    assert n[7]["hiddenDirect"] == 100 and n[7]["children"] == []
    assert n[7]["size"] == 300 and n[2]["size"] == 800
    assert problems(basic, main_only=True) == []
    # E. coli moves up to column 3 (cellular organisms is hidden; Pseudomonadota and Escherichia
    # share one box); its direct 200 and the hidden K-12's 100 follow in column 4.
    assert [b for b in boxes(basic, main_only=True) if b[0] == 7] == [
        [7, "taxon", 300, 0, 300, 300, 0, False],
        [7, "direct", 400, 0, 200, 200, 0, False],
        [7, "hidden-direct", 400, 200, 100, 100, 0, False],
    ]


def test_hidden_rows_of_count_0_are_counted_in_their_shown_ancestor(open_chart):
    page = open_chart({"z.kreport": ZERO_NUMBERED})
    setup(page)
    n = nodes(page, main_only=True)
    assert sorted(n) == [1, 2, 4]
    assert (n[1]["hiddenZero"], n[2]["hiddenZero"], n[4]["hiddenZero"]) == (1, 0, 1)
    assert all(v["hiddenZero"] == 0 for v in nodes(page).values())
    assert page.evaluate("T.view(true).hidden") == 2


def test_view_tree_does_not_change_the_tree(basic):
    assert basic.evaluate("""() => {
        var s = JSON.parse(document.getElementById("data").textContent).samples[0];
        var t = Model.buildTree(s);
        var before = JSON.stringify(t.order.map(function (n) {
            return [n.line, n.clade, n.direct, n.delta, n.children.length]; }));
        Model.viewTree(t, true); Model.viewTree(t, false);
        return before === JSON.stringify(t.order.map(function (n) {
            return [n.line, n.clade, n.direct, n.delta, n.children.length]; }));
    }""")


def test_bracken_positive_delta_gives_an_unaccounted_box(open_chart):
    page = open_chart({"mm": MISMATCH}, fmt="bracken")
    setup(page)
    n = nodes(page)
    assert (n[1]["delta"], n[1]["unaccounted"], n[1]["over"], n[1]["warnings"]) == (3, 3, 0, 1)
    assert rounded(boxes(page, height=100)) == rounded([
        [1, "taxon", 0, 0, 100, 100, 0, False],
        [2, "taxon", 100, 0, 97, 97, 0, False],
        [1, "unaccounted", 100, 97, 3, 3, 0, False],
    ])
    assert problems(page, height=100) == []


def test_children_exceeding_the_parent_set_its_size(open_chart):
    page = open_chart({"over": OVER}, fmt="bracken")
    setup(page)
    n = nodes(page)
    assert (n[1]["delta"], n[1]["over"], n[1]["unaccounted"], n[1]["size"]) == (-2, 2, 0, 12)
    assert rounded(boxes(page, height=1200)) == rounded([
        [1, "taxon", 0, 0, 1200, 10, 2, False],
        [2, "taxon", 100, 0, 1200, 12, 0, False],
    ])
    assert problems(page, height=1200) == []


def test_hidden_unaccounted_cannot_make_boxes_overlap(open_chart):
    page = open_chart({"hu": HIDDEN_UNACCOUNTED}, fmt="bracken")
    setup(page)
    n = nodes(page, main_only=True)
    r = n[1]
    assert (r["delta"], r["over"], r["hiddenUnaccounted"], r["hiddenOver"], r["size"]) == (-4, 4, 3, 0, 14)
    assert r["children"] == [2, 4] and r["hiddenWarnings"] == 1
    assert rounded(boxes(page, main_only=True, columns=2, width=200, height=1400)) == rounded([
        [1, "taxon", 0, 0, 1400, 10, 4, False],
        [2, "taxon", 100, 0, 900, 9, 0, False],
        [4, "taxon", 100, 900, 200, 2, 0, False],
        [1, "hidden-unaccounted", 100, 1100, 300, 3, 0, False],
    ])
    for main_only in (False, True):
        assert problems(page, main_only=main_only, height=1400) == []
    assert nodes(page)[1]["size"] == 14


def test_hidden_over_adds_to_the_box_over(open_chart):
    page = open_chart({"ho": HIDDEN_OVER}, fmt="bracken")
    setup(page)
    r = nodes(page, main_only=True)[1]
    assert (r["unaccounted"], r["over"], r["hiddenOver"], r["size"]) == (7, 0, 2, 12)
    top = [b for b in boxes(page, main_only=True, height=1200) if b[2] == 0]
    assert top == [[1, "taxon", 0, 0, 1200, 10, 2, False]]
    assert problems(page, main_only=True, height=1200) == []


@pytest.mark.parametrize("text, fmt", [(BASIC, "kraken2"), (MISMATCH, "bracken"), (OVER, "bracken"),
                                       (HIDDEN_UNACCOUNTED, "bracken"), (HIDDEN_OVER, "bracken")],
                         ids=["basic", "mismatch", "over", "hidden_unaccounted", "hidden_over"])
def test_every_view_node_accounts_for_its_counts(open_chart, text, fmt):
    page = open_chart({"r": text}, fmt=fmt)
    setup(page)
    for main_only in (False, True):
        for v in nodes(page, main_only).values():
            assert (v["clade"] + v["hiddenOver"] + v["over"]
                    == v["direct"] + v["hiddenDirect"] + v["unaccounted"]
                    + v["hiddenUnaccounted"] + v["childClade"]), v


def test_tiny_siblings_merge_into_one_small_box(open_chart):
    rows = ["100.00\t1001000\t0\tR\t1\troot\n", "99.90\t1000000\t1000000\tS\t2\t  big\n"]
    rows += [f"0.00\t1\t1\tS\t{1000 + i}\t  tiny {i}\n" for i in range(1000)]
    page = open_chart({"tiny": "".join(rows)})
    setup(page)
    bs = boxes(page, columns=2, width=200, height=1000)
    small = [b for b in bs if b[1] == "small"]
    assert len(small) == 1 and small[0][0] == 1 and small[0][5] == 1000
    counts = page.evaluate("() => Model.layout(T.view(false), null,"
                           " {columns: 2, width: 200, height: 1000, minPx: 2}).boxes"
                           ".filter(function (b) { return b.kind === 'small'; }).map(function (b) { return b.count; })")
    assert counts == [1000]
    assert [b[0] for b in bs if b[1] == "taxon"] == [1, 2]
    assert problems(page, columns=2, width=200, height=1000) == []
    merged = page.evaluate("() => Model.layout(T.view(false), null,"
                           " {columns: 2, width: 200, height: 1000, minPx: 2}).boxes"
                           ".filter(function (b) { return b.kind === 'small'; })"
                           ".map(function (b) { return [b.lines, b.over, b.unaccounted]; })")
    assert merged == [[list(range(3, 1003)), 0, 0]]


# Under a large sibling, X (children exceed it by 2), Z (unaccounted 2), Q (its hidden child
# Q1 is exceeded by 2) and Rr (its hidden child R1 has unaccounted 2) are all merged.
MERGED_MISMATCH = ("100.00\t1000\t0\tR\t1\troot\n"
                   "99.00\t990\t990\tS\t2\t  big\n"
                   "1.00\t10\t0\tS\t30\t  X\n"
                   "1.20\t12\t12\tS\t40\t    Y\n"
                   "0.50\t5\t0\tS\t50\t  Z\n"
                   "0.30\t3\t3\tS\t60\t    W\n"
                   "0.40\t4\t0\tS\t70\t  Q\n"
                   "0.40\t4\t0\tS1\t80\t    Q1\n"
                   "0.60\t6\t6\tS2\t90\t      Q2\n"
                   "0.30\t3\t0\tS\t100\t  Rr\n"
                   "0.30\t3\t1\tS1\t110\t    R1\n")


def test_merged_rows_keep_their_mismatches(open_chart):
    page = open_chart({"mm": MERGED_MISMATCH}, fmt="bracken")
    setup(page)
    n = nodes(page)
    assert (n[3]["over"], n[5]["unaccounted"], n[1]["over"], n[1]["size"]) == (2, 2, 12, 1016)
    assert n[3]["warnings"] == 1 and n[5]["warnings"] == 1
    for main_only, over, unaccounted in ((False, 2, 2), (True, 4, 4)):
        small = page.evaluate(
            "m => Model.layout(T.view(m), null, {columns: 2, width: 200, height: 100, minPx: 2}).boxes"
            ".filter(function (b) { return b.kind === 'small'; })"
            ".map(function (b) { return [b.line, b.value, b.count, b.lines, b.over, b.unaccounted]; })",
            main_only)
        assert small == [[1, 22, 4, [3, 5, 7, 10], over, unaccounted]]
        assert problems(page, main_only=main_only, columns=2, width=200, height=100) == []


def test_zero_total_gives_finite_numbers(open_chart):
    page = open_chart({"zero": ZERO})
    setup(page)
    for main_only in (False, True):
        for focus in (None, 2):
            assert problems(page, main_only=main_only, focus=focus) == []
    assert all(b[4] == 0 for b in boxes(page))


def test_percent(basic):
    assert basic.evaluate("Model.percent(0, 0)") is None
    assert basic.evaluate("Model.percent(5, 0)") is None
    assert basic.evaluate("Model.percent(1, 4)") == 25
    assert basic.evaluate("Model.percent(12, 10)") == 120


def test_deep_chain_does_not_recurse(basic):
    # 100,000 nested rows, alternating main and numbered ranks.
    assert basic.evaluate("""() => {
        var n = 100000, nodes = [];
        for (var i = 0; i < n; i++)
            nodes.push([i + 1, "n" + i, i % 2 ? "S1" : "S", i ? i : null, 1, i === n - 1 ? 1 : 0, i + 1]);
        var t = Model.buildTree({nodes: nodes, warnings: []});
        var out = [];
        [false, true].forEach(function (m) {
            var v = Model.viewTree(t, m);
            out.push(Model.size(v.roots[0]), v.hidden,
                     Model.layout(v, n - 1, {columns: 6, width: 600, height: 600, minPx: 2}).boxes.length);
        });
        return out;
    }""") == [1, 0, 1, 1, 50000, 2]  # rows n-1 and n hold the same 1 and share one box
