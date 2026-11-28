// Counting and layout model for the chart page. No DOM access.
// Counts are never changed: sizes are drawing values only, and every box value is
// a number from the report or a stated sum of such numbers.
// No walk recurses on report depth: rows arrive in file order, parents before children.
var Model = (function () {
  "use strict";

  function hasDigit(rank) {
    return /[0-9]/.test(rank);
  }

  function byCladeThenTaxid(a, b) {
    return b.clade - a.clade || a.taxid - b.taxid;
  }

  // sample.nodes rows: [taxid, name, rank, parentLine, clade, direct, line]
  function buildTree(sample) {
    var byLine = {};
    var roots = [];
    var order = [];
    sample.nodes.forEach(function (r) {
      var node = {
        taxid: r[0], name: r[1], rank: r[2], line: r[6], clade: r[4], direct: r[5],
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
    sample.warnings.forEach(function (w) {
      if (byLine[w.line]) byLine[w.line].warnings.push(w);
    });
    return { roots: roots, byLine: byLine, order: order };
  }

  // A view node copies its row and adds the counts of hidden rows absorbed into it;
  // hiddenZero is the number of those rows whose clade and direct counts are both 0.
  // unaccounted = max(delta, 0); over = max(-delta, 0). The tree is not modified.
  function viewTree(tree, mainOnly) {
    var shownOf = {};
    var byLine = {};
    var roots = [];
    var order = [];
    var hidden = 0;
    tree.order.forEach(function (n) {
      var up = n.parent ? shownOf[n.parent.line] : null;
      if (mainOnly && up && hasDigit(n.rank)) {
        hidden++;
        shownOf[n.line] = up;
        up.hiddenDirect += n.direct;
        up.hiddenUnaccounted += Math.max(n.delta, 0);
        up.hiddenOver += Math.max(-n.delta, 0);
        if (n.clade === 0 && n.direct === 0) up.hiddenZero++;
        for (var i = 0; i < n.warnings.length; i++) up.hiddenWarnings.push(n.warnings[i]);
        return;
      }
      var v = {
        node: n, taxid: n.taxid, name: n.name, rank: n.rank, line: n.line,
        clade: n.clade, direct: n.direct, delta: n.delta, warnings: n.warnings,
        unaccounted: Math.max(n.delta, 0), over: Math.max(-n.delta, 0),
        hiddenDirect: 0, hiddenUnaccounted: 0, hiddenOver: 0, hiddenWarnings: [], hiddenZero: 0,
        parent: up, children: [], size: 0
      };
      shownOf[n.line] = v;
      byLine[n.line] = v;
      order.push(v);
      if (up) up.children.push(v); else roots.push(v);
    });
    roots.sort(byCladeThenTaxid);
    for (var k = order.length - 1; k >= 0; k--) {
      var v = order[k];
      v.children.sort(byCladeThenTaxid);
      var inner = v.direct + v.hiddenDirect + v.unaccounted + v.hiddenUnaccounted;
      for (var j = 0; j < v.children.length; j++) inner += v.children[j].size;
      v.size = Math.max(v.clade, inner);
    }
    return { roots: roots, hidden: hidden, byLine: byLine };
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

  // Column 0 holds the focused node, or the top-level rows stacked; each later column
  // holds the children of the column before, then a "small" box for children thinner
  // than minPx (with the summed mismatches and the lines of its members), then the
  // remainder areas in REMAINDERS order (each only when above 0).
  function layout(view, focusLine, opts) {
    var columns = opts.columns, minPx = opts.minPx === undefined ? 2 : opts.minPx;
    var colW = opts.width / columns;
    var boxes = [];
    var focus = focusLine === null || focusLine === undefined ? null : view.byLine[focusLine];
    var stack = [];
    if (focus) {
      boxes.push(nodeBox(focus, 0, 0, colW, opts.height, columns === 1));
      stack.push({ v: focus, y: 0, h: opts.height, depth: 0 });
    } else {
      var total = 0;
      view.roots.forEach(function (r) { total += r.size; });
      var y0 = 0;
      view.roots.forEach(function (r) {
        var h = total > 0 ? opts.height * r.size / total : 0;
        boxes.push(nodeBox(r, 0, y0, colW, h, columns === 1));
        stack.push({ v: r, y: y0, h: h, depth: 0 });
        y0 += h;
      });
    }
    while (stack.length) {
      var item = stack.pop(), v = item.v, d = item.depth + 1;
      if (d >= columns) continue;
      var x = d * colW, scale = v.size > 0 ? item.h / v.size : 0, y = item.y;
      var small = { count: 0, value: 0, size: 0, over: 0, unaccounted: 0, atHidden: 0, lines: [] };
      for (var i = 0; i < v.children.length; i++) {
        var c = v.children[i], h = c.size * scale;
        if (h < minPx) {
          small.count++;
          small.value += c.clade;
          small.size += c.size;
          small.over += c.over + c.hiddenOver;
          small.unaccounted += c.unaccounted + c.hiddenUnaccounted;
          small.atHidden += c.hiddenOver + c.hiddenUnaccounted;
          small.lines.push(c.line);
          continue;
        }
        boxes.push(nodeBox(c, x, y, colW, h, d === columns - 1));
        stack.push({ v: c, y: y, h: h, depth: d });
        y += h;
      }
      if (small.count) {
        var sh = small.size * scale;
        boxes.push({ line: v.line, kind: "small", value: small.value, count: small.count,
                     lines: small.lines, unaccounted: small.unaccounted, atHidden: small.atHidden,
                     x: x, y: y, w: colW, h: sh, over: small.over, more: false });
        y += sh;
      }
      for (var k = 0; k < REMAINDERS.length; k++) {
        var value = v[REMAINDERS[k][0]];
        if (value > 0) {
          boxes.push({ line: v.line, kind: REMAINDERS[k][1], value: value,
                       x: x, y: y, w: colW, h: value * scale, over: 0, more: false });
          y += value * scale;
        }
      }
    }
    return { boxes: boxes };
  }

  // Percentage (0-100) of total, or null when the total is 0.
  function percent(count, total) {
    return total > 0 ? 100 * count / total : null;
  }

  return { buildTree: buildTree, viewTree: viewTree, size: size, layout: layout, percent: percent };
})();
