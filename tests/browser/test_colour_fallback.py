"""Colour follows a row's phylum; where it has none above it, its class, then its order.

A sample without phylum rows (for example a virus-only Centrifuge report) is otherwise one colour.
"""

import pytest

pytest.importorskip("playwright.sync_api")

# Lines: 1 root, 2 Bacteria (D), 3 Pseudomonadota (P), 4 E. coli (S), 5 Viruses (D),
# 6 Caudoviricetes (C), 7 Siphoviridae (F), 8 Picornavirales (O, no class above it), 9 Enterovirus (G).
# Pseudomonadota, Caudoviricetes and Picornavirales each hold 5 of their own, so none shares a box
# with the row beneath it (rows with the same value are drawn as one box; docs/chain-design.md).
REPORT = ("100.00\t100\t0\tR\t1\troot\n"
          "40.00\t40\t0\tD\t2\t  Bacteria\n"
          "40.00\t40\t5\tP\t1224\t    Pseudomonadota\n"
          "35.00\t35\t35\tS\t562\t      Escherichia coli\n"
          "60.00\t60\t0\tD\t10239\t  Viruses\n"
          "35.00\t35\t5\tC\t2731619\t    Caudoviricetes\n"
          "30.00\t30\t30\tF\t10699\t      Siphoviridae\n"
          "25.00\t25\t5\tO\t464095\t    Picornavirales\n"
          "20.00\t20\t20\tG\t12059\t      Enterovirus\n")
NEUTRAL = "#B8B8B8"


def hues(page):
    pairs = page.evaluate("""() => Array.from(document.querySelectorAll('#icicle g[data-kind="taxon"]'))
        .map(g => [Number(g.dataset.line), g.style.getPropertyValue('--hue')])""")
    return dict(pairs)


def test_class_then_order_colour_rows_without_a_phylum(open_chart):
    h = hues(open_chart({"v.kreport": REPORT}))
    assert h[6] == h[7] and h[8] == h[9]              # each lineage keeps its colour downwards
    assert h[6] != h[8]                                # Caudoviricetes (class) and Picornavirales (order) differ
    assert h[3] == h[4] and h[3] not in (h[6], h[8])   # the phylum still decides for Bacteria
    assert h[1] == NEUTRAL
