// Counting and layout model for the chart page. No DOM access.
// Counts are never changed: sizes are drawing values only, and every box value is
// a number from the report or a stated sum of such numbers.
// No walk recurses on report depth: rows arrive in file order, parents before children.
var Model = (function () {
  "use strict";

  // Not a main rank: a numbered rank (Kraken2, "G1") or Centrifuge's "-" for every other rank.
  function notMainRank(rank) {
    return /[0-9]/.test(rank) || rank === "-";
  }

  // Larger first; a placeholder (no value) by its drawn size; then taxid, then key.
  function byCladeThenTaxid(a, b) {
    var av = a.clade === null ? a.size : a.clade, bv = b.clade === null ? b.size : b.clade;
    return bv - av || (a.taxid || 0) - (b.taxid || 0) || (a.key < b.key ? -1 : a.key > b.key ? 1 : 0);
  }

  // Every node, whatever the format: line is the row's id in the page (the report line,
  // or for a MetaPhlAn placeholder an id after the file's last line); fileLine is the
  // report line, or null for a placeholder; key joins rows across samples (the taxid for
  // Kraken2 and Bracken, the full clade name for MetaPhlAn).
  // Kraken2/Bracken rows: [taxid, name, rank, parentLine, clade, direct, line].
  // MetaPhlAn rows: [id, line, key, taxid, name, rank, parentId, value, delta, status, text,
  //   taxidPath, additionalSpecies]; delta and status come from the check, so only a
  //   mismatch draws a remainder: rounding differences and whole leaves do not.
  function buildTree(sample, format) {
    if (format === "metaphlan") return buildMpaTree(sample);
    var byLine = {};
    var roots = [];
    var order = [];
    sample.nodes.forEach(function (r) {
      var node = {
        taxid: r[0], key: String(r[0]), name: r[1], rank: r[2], line: r[6], fileLine: r[6],
        clade: r[4], direct: r[5], placeholder: false, status: null, text: null,
        parent: r[3] === null ? null : byLine[r[3]], children: [], delta: 0, warnings: []
      };
      byLine[node.line] = node;
      order.push(node);
      if (node.parent) node.parent.children.push(node); else roots.push(node);
    });
    order.forEach(function (n) {
      var sum = 0;
      for (var i = 0; i < n.children.length; i++) sum += n.children[i].clade;
      n.delta = n.clade - n.direct - sum;
    });
    return attachWarnings(sample, { roots: roots, byLine: byLine, order: order });
  }

  function buildMpaTree(sample) {
    var byLine = {};
    var roots = [];
    var made = sample.nodes.map(function (r) {
      var node = {
        line: r[0], fileLine: r[1], key: r[2], taxid: r[3], name: r[4], rank: r[5],
        clade: r[7], direct: 0, delta: r[9] === "mismatch" ? r[8] : 0, checkDelta: r[8], status: r[9], text: r[10],
        taxidPath: r[11], additionalSpecies: r[12], placeholder: r[9] === "placeholder",
        parent: null, children: [], warnings: []
      };
      byLine[node.line] = node;
      return node;
    });
    // Placeholders follow their children in the data, so link after every node exists.
    sample.nodes.forEach(function (r, i) {
      var node = made[i];
      node.parent = r[6] === null ? null : byLine[r[6]];
      if (node.parent) node.parent.children.push(node); else roots.push(node);
    });
    // Parents before children, as the Kraken2 file order gives, without recursion.
    var order = [], stack = roots.slice().reverse();
    while (stack.length) {
      var n = stack.pop();
      order.push(n);
      for (var j = n.children.length - 1; j >= 0; j--) stack.push(n.children[j]);
    }
    return attachWarnings(sample, { roots: roots, byLine: byLine, order: order });
  }

  function attachWarnings(sample, tree) {
    var byLine = tree.byLine;
    sample.warnings.forEach(function (w) {
      if (byLine[w.line]) byLine[w.line].warnings.push(w);
    });
    return tree;
  }

  // A view node copies its row and adds the counts of hidden rows absorbed into it;
  // hiddenZero is the number of those rows whose clade and direct counts are both 0.
  // unaccounted = max(delta, 0); over = max(-delta, 0), which includes the row's direct count.
  // overDirect: over > 0 and the row has a direct count; hiddenOverDirect: the same for any
  // hidden row summed into hiddenOver. The tree is not modified. In every view, numbered is the
  // number of rows that main ranks only hides; hidden is the number hidden in this view.
  function viewTree(tree, mainOnly) {
    var shownOf = {};
    var byLine = {};
    var roots = [];
    var order = [];
    var numbered = 0;
    tree.order.forEach(function (n) {
      var up = n.parent ? shownOf[n.parent.line] : null;
      var skip = up && notMainRank(n.rank);
      if (skip) numbered++;
      if (mainOnly && skip) {
        shownOf[n.line] = up;
        up.hiddenDirect += n.direct;
        up.hiddenUnaccounted += Math.max(n.delta, 0);
        up.hiddenOver += Math.max(-n.delta, 0);
        if (n.delta < 0 && n.direct > 0) up.hiddenOverDirect = true;
        if (n.clade === 0 && n.direct === 0) up.hiddenZero++;
        for (var i = 0; i < n.warnings.length; i++) up.hiddenWarnings.push(n.warnings[i]);
        return;
      }
      var v = {
        node: n, taxid: n.taxid, key: n.key, name: n.name, rank: n.rank, line: n.line,
        clade: n.clade, direct: n.direct, delta: n.delta, warnings: n.warnings,
        unaccounted: Math.max(n.delta, 0), over: Math.max(-n.delta, 0), overDirect: n.delta < 0 && n.direct > 0,
        hiddenDirect: 0, hiddenUnaccounted: 0, hiddenOver: 0, hiddenOverDirect: false, hiddenWarnings: [], hiddenZero: 0,
        parent: up, children: [], size: 0
      };
      shownOf[n.line] = v;
      byLine[n.line] = v;
      order.push(v);
      if (up) up.children.push(v); else roots.push(v);
    });
    for (var k = order.length - 1; k >= 0; k--) {
      var v = order[k];
      v.children.sort(byCladeThenTaxid);
      var inner = v.direct + v.hiddenDirect + v.unaccounted + v.hiddenUnaccounted;
      for (var j = 0; j < v.children.length; j++) inner += v.children[j].size;
      v.size = Math.max(v.clade, inner);  // a placeholder has no clade: Math.max(null, x) is x
    }
    roots.sort(byCladeThenTaxid);
    return { roots: roots, hidden: mainOnly ? numbered : 0, numbered: numbered, byLine: byLine };
  }

  function size(viewNode) {
    return viewNode.size;
  }

  // View-node field drawn as a remainder area, and the kind of its box, in drawing order.
  var REMAINDERS = [["direct", "direct"], ["hiddenDirect", "hidden-direct"],
                    ["unaccounted", "unaccounted"], ["hiddenUnaccounted", "hidden-unaccounted"]];

  function nodeBox(v, x, y, w, h, last) {
    return { line: v.line, kind: "taxon", value: v.clade, x: x, y: y, w: w, h: h,
             over: v.over + v.hiddenOver, more: last && v.children.length > 0 };
  }

  // A chain (docs/chain-design.md): v and the rows below it while each has exactly one row
  // beneath it of the same value and size and holds nothing of its own (no direct, unaccounted
  // or hidden count, no mismatch, no warning). Every member then has the same value, so the chain
  // is drawn as one box without losing a number. Equal sizes alone are not enough: a MetaPhlAn
  // row below its only child by rounding is drawn at the child's size. Placeholders are never
  // members: they have no value.
  function chainOf(v) {
    var out = [v];
    while (v.children.length === 1 && !v.node.placeholder && !v.children[0].node.placeholder &&
           v.children[0].clade === v.clade &&
           v.children[0].size === v.size && !(v.direct > 0) && !(v.hiddenDirect > 0) &&
           !(v.unaccounted > 0) && !(v.hiddenUnaccounted > 0) && !(v.over > 0) && !(v.hiddenOver > 0) &&
           !v.warnings.length && !v.hiddenWarnings.length && v.delta === 0) {
      v = v.children[0];
      out.push(v);
    }
    return out;
  }

  // The box of v's chain (drawn for its last member), and that member, whose children follow.
  function place(v, x, y, w, h, lastColumn) {
    var chain = chainOf(v), end = chain[chain.length - 1], box = nodeBox(end, x, y, w, h, lastColumn);
    if (chain.length > 1) box.chain = chain.map(function (c) { return c.line; });
    return { box: box, v: end };
  }

  // Opening number of columns: from the largest top-level row, follow the largest row beneath
  // each (chains count as one column) until a row whose largest child holds less than 90% of it,
  // then show two levels beyond; or until a row with nothing beneath it. Between 6 and 12.
  function openingColumns(view) {
    var v = null;
    view.roots.forEach(function (r) { if (!v || r.size > v.size) v = r; });
    var col = 0, want = 1;
    while (v) {
      var chain = chainOf(v);
      v = chain[chain.length - 1];
      if (!v.children.length) { want = col + 1; break; }
      var big = v.children.reduce(function (a, c) { return c.size > a.size ? c : a; });
      if (big.size < 0.9 * v.size) { want = col + 3; break; }
      v = big;
      col++;
    }
    return Math.max(6, Math.min(12, want));
  }

  // Column 0 holds the focused node, or the top-level rows stacked; each later column
  // holds the children of the column before. In both, rows thinner than minPx are merged
  // into one "small" box after the others (with the summed mismatches, whether a direct
  // count is part of the summed excess, and the lines of its members); its line is that of
  // the row they are under, or null at the top level. After a row's children come the
  // remainder areas in REMAINDERS order (each only when above 0).
  function layout(view, focusLine, opts) {
    var columns = opts.columns, minPx = opts.minPx === undefined ? 2 : opts.minPx;
    var colW = opts.width / columns;
    var boxes = [];
    var focus = focusLine === null || focusLine === undefined ? null : view.byLine[focusLine];
    var stack = [];
    // Draws rows downwards from y in column d; returns the y below them.
    function stackRows(rows, line, d, y, scale) {
      var x = d * colW;
      var small = { count: 0, value: 0, size: 0, over: 0, overDirect: false, unaccounted: 0, atHidden: 0, lines: [],
                    placeholders: 0 };
      for (var i = 0; i < rows.length; i++) {
        var c = rows[i], h = c.size * scale;
        if (h < minPx) {
          small.count++;
          if (c.clade === null) small.placeholders++; else small.value += c.clade;  // a placeholder has no value
          small.size += c.size;
          small.over += c.over + c.hiddenOver;
          if (c.overDirect || c.hiddenOverDirect) small.overDirect = true;
          small.unaccounted += c.unaccounted + c.hiddenUnaccounted;
          small.atHidden += c.hiddenOver + c.hiddenUnaccounted;
          small.lines.push(c.line);
          continue;
        }
        var pc = place(c, x, y, colW, h, d === columns - 1);
        boxes.push(pc.box);
        stack.push({ v: pc.v, y: y, h: h, depth: d });
        y += h;
      }
      if (small.count) {
        var sh = small.size * scale;
        // A block made only of placeholders has no value.
        boxes.push({ line: line, kind: "small", value: small.count === small.placeholders ? null : small.value,
                     count: small.count,
                     lines: small.lines, unaccounted: small.unaccounted, atHidden: small.atHidden,
                     placeholders: small.placeholders,
                     x: x, y: y, w: colW, h: sh, over: small.over, overDirect: small.overDirect, more: false });
        y += sh;
      }
      return y;
    }
    if (focus) {
      var pf = place(focus, 0, 0, colW, opts.height, columns === 1);
      boxes.push(pf.box);
      stack.push({ v: pf.v, y: 0, h: opts.height, depth: 0 });
    } else {
      var total = 0;
      view.roots.forEach(function (r) { total += r.size; });
      stackRows(view.roots, null, 0, 0, total > 0 ? opts.height / total : 0);
    }
    while (stack.length) {
      var item = stack.pop(), v = item.v, d = item.depth + 1;
      if (d >= columns) continue;
      var x = d * colW, scale = v.size > 0 ? item.h / v.size : 0;
      var y = stackRows(v.children, v.line, d, item.y, scale);
      // A row with nothing beneath it whose direct count is its whole clade count would get a box
      // identical to its own; it is drawn once. (A Bracken row whose direct count differs from its
      // clade count keeps the box: it shows why the row is drawn at its size.)
      var onlyDirect = v.children.length === 0 && !(v.hiddenDirect > 0) && !(v.unaccounted > 0) &&
                       !(v.hiddenUnaccounted > 0) && v.direct === v.clade;
      for (var k = 0; k < REMAINDERS.length; k++) {
        var value = v[REMAINDERS[k][0]];
        if (onlyDirect && REMAINDERS[k][0] === "direct") continue;
        if (value > 0) {
          boxes.push({ line: v.line, kind: REMAINDERS[k][1], value: value,
                       x: x, y: y, w: colW, h: value * scale, over: 0, more: false });
          y += value * scale;
        }
      }
    }
    return { boxes: boxes };
  }

  // An exact decimal string with `scale` decimal places for an integer number of units of
  // 10**-scale (the same text as the Python side's format_units).
  function format(units, scale) {
    var digits = String(Math.abs(units));
    while (digits.length < scale + 1) digits = "0" + digits;
    var text = scale === 0 ? digits : digits.slice(0, -scale) + "." + digits.slice(-scale);
    return (units < 0 ? "-" : "") + text;
  }

  // Percentage (0-100) of total, or null when the total is 0.
  function percent(count, total) {
    return total > 0 ? 100 * count / total : null;
  }

  // Lineage text of a row: the names of its ancestors, top first. A loop, not recursion.
  function lineageText(node) {
    var names = [];
    for (var a = node.parent; a; a = a.parent) names.push(a.name);
    return names.reverse().join(" > ");
  }

  // One record per taxid listed in any of the trees (one per sample, in sample order), in
  // order of first listing: sample order, then report line.
  //   per[i]: {clade, direct} of that taxid in sample i, or null when sample i does not list it.
  //   variants: each distinct (name, rank, lineage) of the taxid, in order of first listing,
  //     with the samples that list it so; lineage is the ancestors' names. flagged: more than one.
  //     The lineage text is filled in for flagged records only; for the others it is null.
  // Linear in the rows of all trees: lineages are compared by an interned id built from the
  // parent's id and name, and variants are found through a key, not by scanning.
  // MetaPhlAn (format "metaphlan"): records are keyed by the full clade name, so name, rank
  // and lineage cannot differ; a record is flagged when its taxid differs between samples.
  // per[i] of a group sample i implies but has no row for is {placeholder: true, clade: null}.
  function cross(trees, format) {
    var mpaFormat = format === "metaphlan";
    var byKey = new Map(), out = [], lineageIds = new Map(), variantOf = new Map();
    trees.forEach(function (tree, s) {
      var lid = {};  // report line -> lineage id
      var rows = !mpaFormat ? tree.order : tree.order.filter(function (n) { return !n.placeholder; })
        .sort(function (a, b) { return a.line - b.line; });
      rows.forEach(function (n) {
        var vk;
        if (mpaFormat) {
          vk = n.key + "\u0000" + (n.taxid === null ? "" : n.taxid);
        } else {
          var id = 0;
          if (n.parent) {
            var k = lid[n.parent.line] + "\u0000" + n.parent.name;
            id = lineageIds.get(k);
            if (id === undefined) { id = lineageIds.size + 1; lineageIds.set(k, id); }
          }
          lid[n.line] = id;
          vk = n.taxid + "\u0000" + id + "\u0000" + n.rank + "\u0000" + n.name;
        }
        var r = byKey.get(n.key);
        if (!r) {
          r = { key: n.key, taxid: n.taxid, variants: [], flagged: false, per: new Array(trees.length).fill(null) };
          byKey.set(n.key, r);
          out.push(r);
        }
        r.per[s] = { clade: n.clade, direct: n.direct, text: n.text, placeholder: false };
        var v = variantOf.get(vk);
        if (!v) {
          v = { name: n.name, rank: n.rank, taxid: n.taxid, lineage: null, samples: [], node: n };
          variantOf.set(vk, v);
          r.variants.push(v);
        }
        v.samples.push(s);
      });
    });
    if (mpaFormat) trees.forEach(function (tree, s) {
      tree.order.forEach(function (n) {
        var r = n.placeholder ? byKey.get(n.key) : null;
        if (r && !r.per[s]) r.per[s] = { clade: null, direct: null, text: null, placeholder: true };
      });
    });
    out.forEach(function (r) {
      if (r.variants.length < 2) return;
      r.flagged = true;
      r.variants.forEach(function (v) { v.lineage = lineageText(v.node); });
    });
    return out;
  }

  // The distinct values of one field of a record's variants, in order of first listing.
  function distinct(record, field) {
    var seen = new Set();
    record.variants.forEach(function (v) { seen.add(v[field]); });
    return Array.from(seen);  // a Set keeps insertion order
  }

  return { buildTree: buildTree, viewTree: viewTree, size: size, layout: layout, percent: percent,
           openingColumns: openingColumns,
           cross: cross, distinct: distinct, format: format };
})();
