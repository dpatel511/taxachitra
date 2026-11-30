"""Two walkthrough findings: a row with nothing beneath it is drawn once, not again as an identical
"direct" box beside it; MetaPhlAn box labels carry "%".

Expected numbers are written by hand from the inputs.
"""

import pytest

pytest.importorskip("playwright.sync_api")

T = 2000


def kinds(page, line):
    return page.evaluate(f"""() => Array.from(document.querySelectorAll('#icicle g[data-line="{line}"]'))
                             .map(g => g.dataset.kind).sort()""")


def test_leaf_has_no_duplicate_direct_box(open_chart):
    # unclassified (1) and A (3) have nothing beneath them; root (2) has a direct count of 2.
    report = ("20.00\t2\t2\tU\t0\tunclassified\n"
              "80.00\t8\t2\tR\t1\troot\n"
              "60.00\t6\t6\tS\t10\t  A\n")
    page = open_chart({"r.kreport": report})
    assert kinds(page, 1) == ["taxon"]
    assert kinds(page, 3) == ["taxon"]
    assert kinds(page, 2) == ["direct", "taxon"]


def test_bracken_leaf_that_does_not_add_up_keeps_its_parts(open_chart):
    # A is 10 with a direct count of 7 and nothing beneath it: 3 unaccounted.
    report = ("100.00\t10\t0\tR\t1\troot\n"
              "100.00\t10\t7\tS\t10\t  A\n")
    page = open_chart({"b.bracken": report}, fmt="bracken")
    assert kinds(page, 2) == ["direct", "taxon", "unaccounted"]


def test_leaf_with_hidden_rows_keeps_its_direct_box(open_chart):
    # In the main-ranks view, A's strain (S1) is hidden, so A shows its own direct count and the
    # count at hidden levels.
    report = ("100.00\t10\t0\tR\t1\troot\n"
              "100.00\t10\t6\tS\t10\t  A\n"
              "40.00\t4\t4\tS1\t11\t    A strain\n")
    page = open_chart({"h.kreport": report})
    page.locator("#main-ranks").set_checked(True, timeout=T)
    assert kinds(page, 2) == ["direct", "hidden-direct", "taxon"]


def test_metaphlan_box_labels_carry_percent(open_chart):
    text = ("#mpa_vTest\n#SampleID\tm\n#clade_name\tNCBI_tax_id\trelative_abundance\tadditional_species\n"
            "k__Bacteria\t2\t100.0\t\nk__Bacteria|p__Firmicutes\t2|1239\t100.0\t\n")
    page = open_chart({"m.metaphlan": text}, fmt="metaphlan")
    labels = page.evaluate("() => Array.from(document.querySelectorAll('#icicle g[data-kind=\"taxon\"] text'))"
                           ".map(t => t.textContent)")
    assert "100.0%" in labels and "100.0" not in labels
