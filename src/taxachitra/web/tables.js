// Table of the current sample, the cross-sample table, their tabs, and search. Every report
// row is listed, whatever the chart shows. Only the rows in view are in the DOM: the body holds
// a spacer row above and below them, so a report of any length keeps a bounded number of <tr>
// elements.
var Tables = (function () {
  "use strict";

  var ROW_H = 24, EXTRA = 15;  // row height in px (fixed in page.css), items drawn beyond the view
  var KEYS = { line: 1, name: 1, rank: 1, taxid: 1, clade: 1, direct: 1 };
  var FIRST_DESC = { clade: 1, direct: 1 };  // a new sort on these starts largest first
  var wrap = document.getElementById("rows-wrap");
  var body = document.querySelector("#rows tbody");
  var lowerCache = new WeakMap(), sortCache = new WeakMap();
  // current: the line of the row last focused in the table, or null.
  var shown = { key: null, total: 0, selected: null, current: null };

  function byId(id) { return document.getElementById(id); }

  function spacer(h, cols) {
    var tr = document.createElement("tr"), c = document.createElement("td");
    tr.className = "spacer";
    c.colSpan = cols;
    tr.style.height = h + "px";
    tr.appendChild(c);
    return tr;
  }

  // A table body that holds only the items in view, plus EXTRA above and below, between two
  // spacer rows. opts: draw(item) -> a tr or a fragment of trs; cols() -> columns spanned by a
  // spacer; lines(item) -> number of ROW_H rows an item takes (absent: every item takes one);
  // attr: the attribute naming a focusable drawn row, whose focus survives a redraw (optional);
  // after(): called after each draw.
  function virtualBody(wrap, body, opts) {
    var w = { items: [], from: 0, tops: null };

    // Offset of item i from the top of the body; tops holds the prefix sums when heights vary.
    function top(i) { return w.tops ? w.tops[i] : i * ROW_H; }

    // Largest item index whose top is at or above y (0 for y above the first item).
    function index(y) {
      var lo = 0, hi = w.items.length - 1;
      while (lo < hi) {
        var mid = (lo + hi + 1) >> 1;
        if (w.tops[mid] <= y) lo = mid; else hi = mid - 1;
      }
      return lo;
    }

    w.set = function (items) {
      w.items = items;
      if (!opts.lines) return;
      var t = new Float64Array(items.length + 1);
      for (var i = 0; i < items.length; i++) t[i + 1] = t[i] + opts.lines(items[i]) * ROW_H;
      w.tops = t;
    };

    // Draws the items in view. Keeps DOM focus on the row that had it, when it is still drawn.
    w.draw = function () {
      var items = w.items, n = items.length, before = document.activeElement, keep = null;
      if (opts.attr && before && before.parentNode === body && before.hasAttribute(opts.attr)) keep = before.getAttribute(opts.attr);
      var head = body.parentNode.tHead.offsetHeight, from, to;
      if (!w.tops) {
        from = Math.max(0, Math.floor((wrap.scrollTop - head) / ROW_H) - EXTRA);
        to = Math.min(n, from + Math.ceil(wrap.clientHeight / ROW_H) + 2 * EXTRA);
      } else if (n) {
        var y = wrap.scrollTop - head;
        from = Math.max(0, index(y) - EXTRA);
        to = Math.min(n, index(y + wrap.clientHeight) + 1 + EXTRA);
      } else {
        from = to = 0;
      }
      var frag = document.createDocumentFragment(), cols = opts.cols();
      frag.appendChild(spacer(top(from), cols));
      for (var i = from; i < to; i++) frag.appendChild(opts.draw(items[i]));
      frag.appendChild(spacer(top(n) - top(to), cols));
      // The rows are replaced in one call. Removed one child at a time, the body is half empty
      // when the focused row goes; the browser lays it out then (focus fix-up) and clamps the
      // scroll position, to 0 near the end of the table. Replaced in one call, the focusout that
      // the removal fires runs while the old rows are all still in place, so the layout it forces
      // does not clamp the scroll position.
      body.replaceChildren(frag);
      w.from = from;
      if (keep !== null) {
        var tr = body.querySelector("tr[" + opts.attr + '="' + keep + '"]');
        if (tr) tr.focus({ preventScroll: true });
      }
      if (opts.after) opts.after();  // after focus is restored
    };

    // Scrolls so that item j is wholly in view, if it is not.
    w.reveal = function (j) {
      var head = body.parentNode.tHead.offsetHeight, t = head + top(j), b = head + top(j + 1);
      if (t < wrap.scrollTop + head) wrap.scrollTop = t - head;
      else if (b > wrap.scrollTop + wrap.clientHeight) wrap.scrollTop = b - wrap.clientHeight;
    };
    return w;
  }

  function td(text, field, value) {
    var e = document.createElement("td");
    e.textContent = text;
    e.setAttribute("data-field", field);
    if (value !== undefined) e.setAttribute("data-value", String(value));
    return e;
  }

  // The search rule, used for both the table rows and the chart marks: q (trimmed, lower case)
  // is exactly the taxid, or a substring of the lower-case name. An empty q matches every row;
  // callers treat it as no search.
  function test(q, taxid, lowerName) {
    return (taxid !== null && String(taxid) === q) || lowerName.indexOf(q) !== -1;
  }

  // MetaPhlAn rows are searched by their full clade name, which contains the name.
  function searchText(node) {
    return (App.data.format === "metaphlan" ? node.key : node.name).toLowerCase();
  }

  function matches(node, query) {
    return test(String(query).trim().toLowerCase(), node.taxid, searchText(node));
  }

  function lowerNames(tree) {
    var m = lowerCache.get(tree);
    if (!m) {
      m = {};
      tree.order.forEach(function (n) { m[n.line] = searchText(n); });
      lowerCache.set(tree, m);
    }
    return m;
  }

  // Rows of a tree sorted by key, ties by report line; cached per tree, key and direction.
  function sorted(tree, key, desc) {
    var c = sortCache.get(tree);
    if (!c) { c = {}; sortCache.set(tree, c); }
    var id = key + (desc ? "-" : "+");
    if (c[id]) return c[id];
    // A MetaPhlAn placeholder is not a report row; MetaPhlAn trees are ordered parents first,
    // so report order is restored by line.
    var rows = tree.order.filter(function (n) { return !n.placeholder; }), sign = desc ? -1 : 1;
    if (App.data.format === "metaphlan") rows.sort(function (a, b) { return a.line - b.line; });
    if (key !== "line" || desc) {
      var low = lowerNames(tree);
      var val = key === "name" ? function (n) { return low[n.line]; }
              : key === "rank" ? function (n) { return n.rank; }
              : function (n) { return n[key]; };
      rows.sort(function (a, b) {
        var x = val(a), y = val(b);
        return x < y ? -sign : x > y ? sign : a.line - b.line;
      });
    }
    c[id] = rows;
    return rows;
  }

  function filtered(tree, state) {
    var rows = sorted(tree, state.sortKey, state.sortDesc), q = state.search.trim().toLowerCase();
    if (!q) return rows;
    var low = lowerNames(tree), out = [];
    for (var i = 0; i < rows.length; i++) {
      var n = rows[i];
      if (test(q, n.taxid, low[n.line])) out.push(n);
    }
    return out;
  }

  function renderHead(state) {
    var u = View.units[App.data.format], mpa = App.data.format === "metaphlan";
    byId("head-clade").textContent = mpa ? "Relative abundance (%)" : "Clade count, " + u;
    byId("head-direct").textContent = "Direct count, " + u;
    // MetaPhlAn has no direct counts, and its values are already shares of the sample.
    byId("head-direct").parentNode.hidden = mpa;
    byId("rows").tHead.rows[0].lastElementChild.hidden = mpa;
    document.querySelectorAll("#rows thead button[data-sort]").forEach(function (b) {
      var th = b.parentNode, k = b.getAttribute("data-sort");
      if (k === state.sortKey) th.setAttribute("aria-sort", state.sortDesc ? "descending" : "ascending");
      else th.removeAttribute("aria-sort");
      b.setAttribute("data-mark", k === state.sortKey ? (state.sortDesc ? " ▼" : " ▲") : "");
    });
  }

  // The sentence beside the search: how many rows match, and how many of those are in a taxon
  // box in the chart now (rows drawn as one box each count), so that a match without a box is
  // not read as absent.
  function renderStatus(state, rows) {
    var box = byId("search-status"), n = rows.length;
    while (box.firstChild) box.removeChild(box.firstChild);
    if (!state.search.trim()) return;
    if (!n) {
      box.textContent = "No row of this report matches.";
      return;
    }
    var inTaxon = View.facts().inTaxon, boxed = 0;
    for (var i = 0; i < n; i++) if (inTaxon[rows[i].line]) boxed++;
    function count(id, v) {
      var s = document.createElement("span");
      s.id = id;
      s.setAttribute("data-value", String(v));
      s.textContent = View.num(v);
      box.appendChild(s);
    }
    count("match-count", n);
    box.appendChild(document.createTextNode((n === 1 ? " row matches; " : " rows match; ")));
    count("match-boxed", boxed);
    box.appendChild(document.createTextNode((boxed === 1 ? " has a box" : " have a box") +
      " in the chart" + (boxed ? ", marked by a bar at the left edge." : ".")));
    var rest = n - boxed;
    if (rest) box.appendChild(document.createTextNode(" " + View.num(rest) + (rest === 1 ? " is" : " are") +
      (App.data.format === "metaphlan"
        ? " in the table only: merged into a smaller-taxa box, beyond the last column, outside the zoomed part," +
          " or with a value of 0."
        : " in the table only: merged into a smaller-taxa box, beyond the last column, at a hidden level," +
          " outside the zoomed part, or with a count of 0.")));
  }

  function placeholderNote(s) {
    var k = App.data.format === "metaphlan" ? s.placeholders : 0;
    return k ? " " + View.num(k) + (k === 1 ? " group with no row in this file is" : " groups with no row in this file are") +
      " in the chart only." : "";
  }

  function rowEl(n, total, selected) {
    var tr = document.createElement("tr");
    tr.setAttribute("data-line", String(n.line));
    tr.setAttribute("tabindex", "-1");
    tr.setAttribute("aria-selected", n.line === selected ? "true" : "false");
    if (n.line === selected) tr.className = "selected";
    tr.appendChild(td(String(n.line), "line"));
    var name = td(n.name, "name");
    name.title = n.name;
    tr.appendChild(name);
    tr.appendChild(td(n.rank, "rank"));
    tr.appendChild(td(n.taxid === null ? "" : String(n.taxid), "taxid"));
    if (n.text !== null) {  // MetaPhlAn: the value as written; no direct count, no share of a total
      name.title = n.key;
      tr.appendChild(td(n.text, "clade", n.clade));
      return tr;
    }
    tr.appendChild(td(View.num(n.clade), "clade", n.clade));
    tr.appendChild(td(View.num(n.direct), "direct", n.direct));
    tr.appendChild(td(View.pct(n.clade, total), "pct"));
    return tr;
  }

  var sampleBody = virtualBody(wrap, body, {
    attr: "data-line",
    cols: function () { return 7; },
    draw: function (n) { return rowEl(n, shown.total, shown.selected); },
    after: setTabRow
  });

  // Roving tabindex: exactly one drawn row is reachable with Tab, so that one Tab leaves the
  // table; arrow keys move between rows. The tab stop is, in order: the row that has DOM focus;
  // the row last focused, or else the selected row, if wholly visible; the first row wholly
  // below the sticky head; the first drawn row. Entering the table with Tab then does not
  // scroll it. Bounded by the drawn rows.
  function setTabRow() {
    var trs = body.querySelectorAll("tr[data-line]"), pick = null, i, l;
    var head = body.parentNode.tHead.offsetHeight;
    var low = wrap.scrollTop + head, high = wrap.scrollTop + wrap.clientHeight;
    function visible(k) {
      var top = head + (sampleBody.from + k) * ROW_H;
      return top >= low && top + ROW_H <= high;
    }
    for (i = 0; i < trs.length && pick === null; i++) if (trs[i] === document.activeElement) pick = trs[i];
    [shown.current, shown.selected].forEach(function (want) {
      for (i = 0; i < trs.length && pick === null && want !== null; i++) {
        l = Number(trs[i].getAttribute("data-line"));
        if (l === want && visible(i)) pick = trs[i];
      }
    });
    for (i = 0; i < trs.length && pick === null; i++) if (visible(i)) pick = trs[i];
    if (pick === null && trs.length) pick = trs[0];
    for (i = 0; i < trs.length; i++) trs[i].setAttribute("tabindex", trs[i] === pick ? "0" : "-1");
  }

  // Called when a table row receives DOM focus.
  function focused(tr) {
    shown.current = Number(tr.getAttribute("data-line"));
    setTabRow();
  }

  // Draws the rows in view. Called after each render and on scroll.
  function drawWindow() { sampleBody.draw(); }

  function renderSample(state) {
    var tree = App.tree(state.sampleIndex), s = App.data.samples[state.sampleIndex];
    var key = [state.sampleIndex, state.sortKey, state.sortDesc, state.search.trim().toLowerCase()].join("|");
    if (key !== shown.key) {
      sampleBody.set(filtered(tree, state));
      shown.key = key;
      wrap.scrollTop = 0;
    }
    shown.total = s.total;
    shown.selected = state.selectedLine;
    var search = byId("search");
    if (search.value !== state.search) search.value = state.search;
    renderHead(state);
    var all = sorted(tree, "line", false).length, n = sampleBody.items.length;
    byId("rows-note").textContent = state.search.trim()
      ? View.num(n) + " of " + View.num(all) + " report rows match the search, whatever the chart shows."
      : "All " + View.num(all) + " rows of the report, whatever the chart shows" +
        (state.sortKey === "line" && !state.sortDesc ? ", in report order." : ".") +
        " Select a row to zoom the chart to it." + placeholderNote(s);
    renderStatus(state, sampleBody.items);
    drawWindow();
  }

  // The table row to move to from row tr by delta rows (scrolling it into view), or null.
  function step(tr, delta) {
    var line = Number(tr.getAttribute("data-line")), rows = sampleBody.items, i;
    for (i = 0; i < rows.length; i++) if (rows[i].line === line) break;
    var j = i + delta;
    if (i === rows.length || j < 0 || j >= rows.length) return null;
    sampleBody.reveal(j);
    shown.current = rows[j].line;
    drawWindow();
    return body.querySelector('tr[data-line="' + rows[j].line + '"]');
  }

  // Sort key and direction after a click on a column head.
  function nextSort(state, key) {
    if (key === state.sortKey) return { sortKey: key, sortDesc: !state.sortDesc };
    return { sortKey: key, sortDesc: !!FIRST_DESC[key] };
  }

  // ---- tabs ------------------------------------------------------------------

  // With one sample there is no cross-sample table, so no tabs.
  function renderTabs(state) {
    var multi = App.data.samples.length > 1;
    byId("tabs").hidden = !multi;
    byId("export-cross-tsv").hidden = !multi;
    ["sample", "cross"].forEach(function (t) {
      var b = byId("tab-" + t), on = state.tab === t;
      b.setAttribute("aria-selected", on ? "true" : "false");
      b.setAttribute("tabindex", on ? "0" : "-1");
    });
    byId("sample-table").hidden = state.tab !== "sample";
    byId("cross-table").hidden = state.tab !== "cross";
  }

  // ---- cross-sample table ---------------------------------------------------
  // One row per taxid listed in any sample. Rows are not selectable; the scroll area takes
  // focus. A flagged taxid takes one line more per variant, each variant on its own line,
  // so every item's height is known without measuring.

  var CROSS_FIXED = { order: 1, taxid: 1, name: 1, rank: 1 };
  var CROSS_FIRST_DESC = { clade: 1, direct: 1 };
  var REM = { taxid: 6.5, name: 16, rank: 4.5, clade: 11, direct: 11, pct: 7 };  // column widths
  var crossWrap = byId("cross-wrap"), crossTable = byId("cross"), crossTbody = crossTable.tBodies[0];
  var crossShown = { recs: null, lower: null, sortId: null, sorted: null, key: null, headKey: null, cols: 3 };
  var crossBody = virtualBody(crossWrap, crossTbody, {
    cols: function () { return crossShown.cols; },
    lines: function (r) { return r.flagged ? 1 + r.variants.length : 1; },
    draw: crossRow
  });

  // A sort key of the cross table: order, taxid, name, rank, or clade:i / direct:i for sample i.
  function crossKey(key) {
    key = String(key);
    if (Object.prototype.hasOwnProperty.call(CROSS_FIXED, key)) return true;
    var m = /^(clade|direct):(0|[1-9][0-9]*)$/.exec(key);
    return !!m && Number(m[2]) < App.data.samples.length;
  }

  function nextCrossSort(state, key) {
    if (key === state.crossSort) return { crossSort: key, crossDesc: !state.crossDesc };
    return { crossSort: key, crossDesc: !!CROSS_FIRST_DESC[key.split(":")[0]] };
  }

  function crossRecords() {
    var recs = App.cross();
    if (crossShown.recs !== recs) {
      crossShown.recs = recs;
      crossShown.lower = new Map();
      var mpa = App.data.format === "metaphlan";
      recs.forEach(function (r) {
        crossShown.lower.set(r, mpa ? [r.key.toLowerCase()] : r.variants.map(function (v) { return v.name.toLowerCase(); }));
      });
      crossShown.sortId = null;
    }
    return recs;
  }

  // Records sorted by key, ties by first listing. For a sample column, records that sample
  // does not list come last in both directions. Only the latest sort is kept.
  function crossSorted(key, desc) {
    var recs = crossRecords(), id = key + (desc ? "-" : "+");
    if (crossShown.sortId === id) return crossShown.sorted;
    var idx = [], missing = [], sign = desc ? -1 : 1, val, i;
    var m = /^(clade|direct):([0-9]+)$/.exec(key);
    if (m) {
      var field = m[1], s = Number(m[2]);
      // Not listed, or a MetaPhlAn group with no row: no value, so last in both directions.
      for (i = 0; i < recs.length; i++) (recs[i].per[s] && recs[i].per[s].clade !== null ? idx : missing).push(i);
      val = function (k) { return recs[k].per[s][field]; };
    } else {
      for (i = 0; i < recs.length; i++) idx.push(i);
      val = key === "taxid" ? function (k) { return recs[k].taxid === null ? -1 : recs[k].taxid; }
          : key === "name" ? function (k) { return crossShown.lower.get(recs[k])[0]; }
          : key === "rank" ? function (k) { return recs[k].variants[0].rank; }
          : null;
    }
    if (val) idx.sort(function (a, b) {
      var x = val(a), y = val(b);
      return x < y ? -sign : x > y ? sign : a - b;
    });
    crossShown.sortId = id;
    crossShown.sorted = idx.concat(missing).map(function (k) { return recs[k]; });
    return crossShown.sorted;
  }

  // The search rule of the sample table, over every variant name and every variant taxid (a
  // MetaPhlAn clade can have another taxid in another sample).
  function crossFiltered(state) {
    var rows = crossSorted(state.crossSort, state.crossDesc), q = state.search.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter(function (r) {
      var low = crossShown.lower.get(r), k;
      for (k = 0; k < low.length; k++) if (test(q, null, low[k])) return true;
      for (k = 0; k < r.variants.length; k++) if (test(q, r.variants[k].taxid, "")) return true;
      return false;
    });
  }

  function crossTd(text, field, sample, value) {
    var e = td(text, field, value);
    e.setAttribute("data-sample", String(sample));
    if (text === "not listed") e.setAttribute("data-listed", "no");
    if (text === "no row in this file") e.setAttribute("data-listed", "placeholder");
    return e;
  }

  function crossRow(r) {
    var samples = App.data.samples, direct = crossShown.direct;
    var tr = document.createElement("tr"), mpa = App.data.format === "metaphlan";
    tr.setAttribute("data-key", r.key);
    if (!mpa) tr.setAttribute("data-taxid", String(r.taxid));
    tr.setAttribute("data-flagged", r.flagged ? "yes" : "no");
    if (r.flagged) tr.className = "flagged";
    tr.appendChild(td(mpa ? Model.distinct(r, "taxid").filter(function (t) { return t !== null; }).join("; ")
                          : String(r.taxid), "taxid"));
    var names = mpa ? r.key : Model.distinct(r, "name").join("; ");
    var name = td(r.flagged ? "Flagged: " + names : names, "name");
    name.title = names;
    tr.appendChild(name);
    tr.appendChild(td(Model.distinct(r, "rank").join("; "), "rank"));
    for (var i = 0; i < samples.length; i++) {
      var p = r.per[i];
      if (mpa) {  // the value as written; no direct count, no share of a total
        if (!p) tr.appendChild(crossTd("not listed", "clade", i));
        else if (p.placeholder) tr.appendChild(crossTd("no row in this file", "clade", i));
        else tr.appendChild(crossTd(p.text, "clade", i, p.clade));
        continue;
      }
      if (!p) {
        tr.appendChild(crossTd("not listed", "clade", i));
        if (direct) tr.appendChild(crossTd("not listed", "direct", i));
        tr.appendChild(crossTd("not listed", "pct", i));
        continue;
      }
      tr.appendChild(crossTd(View.num(p.clade), "clade", i, p.clade));
      if (direct) tr.appendChild(crossTd(View.num(p.direct), "direct", i, p.direct));
      tr.appendChild(crossTd(View.pct(p.clade, samples[i].total), "pct", i));
    }
    if (!r.flagged) return tr;
    var frag = document.createDocumentFragment();
    frag.appendChild(tr);
    r.variants.forEach(function (v, k) {
      var vr = document.createElement("tr"), c = document.createElement("td");
      vr.className = "variant";
      vr.setAttribute("data-variant-of", mpa ? r.key : String(r.taxid));
      c.colSpan = crossShown.cols;
      function part(label, field, text) {
        c.appendChild(document.createTextNode(label));
        var s = document.createElement("span");
        s.setAttribute("data-field", field);
        s.textContent = text;
        c.appendChild(s);
      }
      c.appendChild(document.createTextNode("Variant " + (k + 1) + " of " + r.variants.length + ": "));
      if (mpa) {
        part("taxid ", "taxid", v.taxid === null ? "none in the file" : String(v.taxid));
      } else {
        part("name ", "name", v.name);
        part("; rank ", "rank", v.rank);
        part("; lineage ", "lineage", v.lineage);
        if (!v.lineage) c.appendChild(document.createTextNode("(none: a top-level row)"));
      }
      part("; in ", "samples", v.samples.map(function (s) { return samples[s].name; }).join(", "));
      vr.appendChild(c);
      frag.appendChild(vr);
    });
    return frag;
  }

  // Head and column widths; rebuilt only when the columns change, so that a head button
  // keeps focus after a sort.
  function buildCrossHead(direct) {
    var samples = App.data.samples, u = View.units[App.data.format];
    var cg = crossTable.querySelector("colgroup"), row = crossTable.tHead.rows[0];
    var cols = document.createDocumentFragment(), ths = document.createDocumentFragment(), width = 0;
    function th(kind, attrs, build) {
      var c = document.createElement("col");
      c.style.width = REM[kind] + "rem";
      width += REM[kind];
      cols.appendChild(c);
      var e = document.createElement("th");
      Object.keys(attrs).forEach(function (k) { e.setAttribute(k, attrs[k]); });
      build(e);
      ths.appendChild(e);
    }
    function button(e, sort, text) {
      var b = document.createElement("button");
      b.type = "button";
      b.setAttribute("data-sort", sort);
      b.textContent = text;
      e.appendChild(b);
    }
    var mpa = App.data.format === "metaphlan";
    REM.name = mpa ? 30 : 16;  // MetaPhlAn rows show the full clade name
    th("taxid", { "data-field": "taxid" }, function (e) { button(e, "taxid", "Taxid"); });
    th("name", { "data-field": "name" }, function (e) { button(e, "name", mpa ? "Clade name" : "Name"); });
    th("rank", { "data-field": "rank" }, function (e) { button(e, "rank", "Rank"); });
    samples.forEach(function (s, i) {
      var total = View.num(s.total) + " " + u;
      function sampleHead(e, what, sort, mark) {
        if (sort) button(e, sort, s.name); else e.appendChild(document.createTextNode(s.name));
        e.appendChild(document.createElement("br"));
        e.appendChild(document.createTextNode(mpa ? "sum of top-level rows " : "total "));
        if (mark) {
          var t = document.createElement("span");
          t.setAttribute("data-total", String(i));
          t.setAttribute("data-value", String(s.total));
          t.textContent = mpa ? Model.format(s.total, s.scale) + "%" : View.num(s.total);
          e.appendChild(t);
          if (!mpa) e.appendChild(document.createTextNode(" " + u));
        } else {
          e.appendChild(document.createTextNode(total));
        }
        e.appendChild(document.createElement("br"));
        e.appendChild(document.createTextNode(what));
      }
      th("clade", { "data-sample": String(i), "data-col": "clade" }, function (e) {
        sampleHead(e, mpa ? u : "clade count", "clade:" + i, true);
      });
      if (mpa) return;
      if (direct) th("direct", { "data-sample": String(i), "data-col": "direct" }, function (e) {
        sampleHead(e, "direct count", "direct:" + i, false);
      });
      th("pct", { "data-sample": String(i), "data-col": "pct" }, function (e) {
        sampleHead(e, "% of total", null, false);
      });
    });
    cg.replaceChildren(cols);
    row.replaceChildren(ths);
    crossTable.style.width = width + "rem";
    crossShown.cols = row.cells.length;
  }

  function crossNote(state, n, all, flagged) {
    var box = byId("cross-note");
    box.replaceChildren();
    function count(v, id) {
      var s = document.createElement("span");
      if (id) s.id = id;
      s.setAttribute("data-value", String(v));
      s.textContent = View.num(v);
      box.appendChild(s);
    }
    function text(t) { box.appendChild(document.createTextNode(t)); }
    if (state.search.trim()) {
      count(n, "cross-match");
      text(" of ");
      count(all);
      text(" taxa match the search (any name of the taxid, or the taxid). The cross-sample TSV lists all " +
           View.num(all) + ". ");
    } else {
      count(all);
      text(" taxa listed in any of " + View.num(App.data.samples.length) + " samples" +
           (state.crossSort === "order" ? ", in order of first listing (sample order, then report line). " : ". "));
    }
    if (flagged) {
      count(flagged, "cross-flagged");
      text(flagged === 1 ? " taxid is" : " taxids are");
      text(App.data.format === "metaphlan"
        ? " flagged: a different taxid in different samples, which can happen when the databases differ;" +
          " each variant is listed under its row. "
        : " flagged: a different name, rank or lineage (the names of its ancestors) in different samples," +
          " which can happen when the databases differ; each variant is listed under its row. ");
    }
    if (App.data.format === "metaphlan") {
      text("Rows are joined on the full clade name. A clade a file does not list shows “not listed”, never 0;" +
           " a group a file implies but has no row for shows “no row in this file”. Values are relative" +
           " abundances as written. No differences, ratios or normalisation between samples.");
      return;
    }
    text("A taxon a report does not list shows “not listed”, never 0. Percentages are of each sample's" +
         " own total. No differences, ratios or normalisation between samples.");
  }

  function renderCross(state) {
    byId("cross-direct").checked = state.crossDirect;
    byId("cross-direct-label").hidden = App.data.format === "metaphlan";
    if (state.tab !== "cross") return;
    var recs = crossRecords();
    if (crossShown.headKey !== String(state.crossDirect)) {
      crossShown.direct = state.crossDirect;
      buildCrossHead(state.crossDirect);
      crossShown.headKey = String(state.crossDirect);
    }
    crossTable.tHead.querySelectorAll("button[data-sort]").forEach(function (b) {
      var k = b.getAttribute("data-sort"), th = b.parentNode;
      if (k === state.crossSort) th.setAttribute("aria-sort", state.crossDesc ? "descending" : "ascending");
      else th.removeAttribute("aria-sort");
      b.setAttribute("data-mark", k === state.crossSort ? (state.crossDesc ? " ▼" : " ▲") : "");
    });
    var key = [state.crossSort, state.crossDesc, state.search.trim().toLowerCase()].join("|");
    if (key !== crossShown.key) {
      crossBody.set(crossFiltered(state));
      crossShown.key = key;
      crossWrap.scrollTop = 0;
    }
    var flagged = 0;
    for (var i = 0; i < recs.length; i++) if (recs[i].flagged) flagged++;
    crossNote(state, crossBody.items.length, recs.length, flagged);
    crossBody.draw();
  }

  // Redraws on vertical scrolls only; a sideways scroll keeps the drawn rows.
  var crossTop = 0;
  function crossScrolled() {
    if (crossWrap.scrollTop === crossTop) return;
    crossTop = crossWrap.scrollTop;
    crossBody.draw();
  }

  return { renderSample: renderSample, matches: matches, test: test, drawWindow: drawWindow, step: step,
           focused: focused, left: setTabRow, nextSort: nextSort, keys: KEYS,
           renderTabs: renderTabs, renderCross: renderCross, crossKey: crossKey, nextCrossSort: nextCrossSort,
           crossScrolled: crossScrolled };
})();
