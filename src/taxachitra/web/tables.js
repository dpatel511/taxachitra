// Table of the current sample, and search. Every report row is listed, whatever the chart
// shows. Only the rows in view are in the DOM: the body holds a spacer row above and below
// them, so a report of any length keeps a bounded number of <tr> elements.
var Tables = (function () {
  "use strict";

  var ROW_H = 24, EXTRA = 15;  // row height in px (fixed in page.css), rows drawn beyond the view
  var KEYS = { line: 1, name: 1, rank: 1, taxid: 1, clade: 1, direct: 1 };
  var FIRST_DESC = { clade: 1, direct: 1 };  // a new sort on these starts largest first
  var wrap = document.getElementById("rows-wrap");
  var body = document.querySelector("#rows tbody");
  var lowerCache = new WeakMap(), sortCache = new WeakMap();
  // current: the line of the row last focused in the table, or null.
  // from: index in rows of the first drawn row.
  var shown = { key: null, rows: [], total: 0, selected: null, current: null, from: 0 };

  function byId(id) { return document.getElementById(id); }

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
    return String(taxid) === q || lowerName.indexOf(q) !== -1;
  }

  function matches(node, query) {
    return test(String(query).trim().toLowerCase(), node.taxid, node.name.toLowerCase());
  }

  function lowerNames(tree) {
    var m = lowerCache.get(tree);
    if (!m) {
      m = {};
      tree.order.forEach(function (n) { m[n.line] = n.name.toLowerCase(); });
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
    var rows = tree.order.slice(), sign = desc ? -1 : 1;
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
    var u = View.units[App.data.format];
    byId("head-clade").textContent = "Clade count, " + u;
    byId("head-direct").textContent = "Direct count, " + u;
    document.querySelectorAll("#rows thead button[data-sort]").forEach(function (b) {
      var th = b.parentNode, k = b.getAttribute("data-sort");
      if (k === state.sortKey) th.setAttribute("aria-sort", state.sortDesc ? "descending" : "ascending");
      else th.removeAttribute("aria-sort");
      b.setAttribute("data-mark", k === state.sortKey ? (state.sortDesc ? " ▼" : " ▲") : "");
    });
  }

  // The sentence beside the search: how many rows match, and how many of those have a box
  // of their own in the chart now, so that a match without a box is not read as absent.
  function renderStatus(state, n) {
    var box = byId("search-status");
    while (box.firstChild) box.removeChild(box.firstChild);
    if (!state.search.trim()) return;
    if (!n) {
      box.textContent = "No row of this report matches.";
      return;
    }
    // Drawn taxon boxes only (one per row at most), so this is bounded by the chart, not the report.
    var boxed = document.querySelectorAll('#icicle g[data-kind="taxon"][data-match]').length;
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
    box.appendChild(document.createTextNode((boxed === 1 ? " has a box of its own" : " have a box of their own") +
      " in the chart" + (boxed ? ", marked by a bar at the left edge." : ".")));
    var rest = n - boxed;
    if (rest) box.appendChild(document.createTextNode(" " + View.num(rest) + (rest === 1 ? " is" : " are") +
      " in the table only: merged into a smaller-taxa box, beyond the last column, at a hidden level," +
      " outside the zoomed part, or with a count of 0."));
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
    tr.appendChild(td(String(n.taxid), "taxid"));
    tr.appendChild(td(View.num(n.clade), "clade", n.clade));
    tr.appendChild(td(View.num(n.direct), "direct", n.direct));
    tr.appendChild(td(View.pct(n.clade, total), "pct"));
    return tr;
  }

  function spacer(h) {
    var tr = document.createElement("tr"), c = document.createElement("td");
    tr.className = "spacer";
    c.colSpan = 7;
    tr.style.height = h + "px";
    tr.appendChild(c);
    return tr;
  }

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
      var top = head + (shown.from + k) * ROW_H;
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

  var drawing = false;

  // Called when focus leaves the rows: the tab stop moves to a row in view.
  function left() {
    if (!drawing) setTabRow();
  }

  // Called when a table row receives DOM focus.
  function focused(tr) {
    shown.current = Number(tr.getAttribute("data-line"));
    setTabRow();
  }

  // Draws the rows in view. Called after each render and on scroll; keeps DOM focus on the
  // row that had it, when that row is still drawn.
  function drawWindow() {
    var rows = shown.rows, before = document.activeElement, keep = null;
    if (before && before.parentNode === body && before.hasAttribute("data-line")) keep = before.getAttribute("data-line");
    var head = body.parentNode.tHead.offsetHeight;
    var from = Math.max(0, Math.floor((wrap.scrollTop - head) / ROW_H) - EXTRA);
    var to = Math.min(rows.length, from + Math.ceil(wrap.clientHeight / ROW_H) + 2 * EXTRA);
    var frag = document.createDocumentFragment();
    frag.appendChild(spacer(from * ROW_H));
    for (var i = from; i < to; i++) frag.appendChild(rowEl(rows[i], shown.total, shown.selected));
    frag.appendChild(spacer((rows.length - to) * ROW_H));
    // Removing a focused row fires focusout; its handler must not read layout while the body
    // is half empty, which would clamp the scroll position.
    drawing = true;
    while (body.firstChild) body.removeChild(body.firstChild);
    body.appendChild(frag);
    drawing = false;
    shown.from = from;
    if (keep !== null) {
      var tr = body.querySelector('tr[data-line="' + keep + '"]');
      if (tr) tr.focus({ preventScroll: true });
    }
    setTabRow();  // after focus is restored, which it keeps as the tab stop
  }

  function renderSample(state) {
    var tree = App.tree(state.sampleIndex), s = App.data.samples[state.sampleIndex];
    var key = [state.sampleIndex, state.sortKey, state.sortDesc, state.search.trim().toLowerCase()].join("|");
    if (key !== shown.key) {
      shown.rows = filtered(tree, state);
      shown.key = key;
      wrap.scrollTop = 0;
    }
    shown.total = s.total;
    shown.selected = state.selectedLine;
    var search = byId("search");
    if (search.value !== state.search) search.value = state.search;
    renderHead(state);
    var all = tree.order.length, n = shown.rows.length;
    byId("rows-note").textContent = state.search.trim()
      ? View.num(n) + " of " + View.num(all) + " report rows match the search, whatever the chart shows."
      : "All " + View.num(all) + " rows of the report, whatever the chart shows" +
        (state.sortKey === "line" && !state.sortDesc ? ", in report order." : ".") +
        " Select a row to zoom the chart to it.";
    renderStatus(state, n);
    drawWindow();
  }

  // The table row to move to from row tr by delta rows (scrolling it into view), or null.
  function step(tr, delta) {
    var line = Number(tr.getAttribute("data-line")), rows = shown.rows, i;
    for (i = 0; i < rows.length; i++) if (rows[i].line === line) break;
    var j = i + delta;
    if (i === rows.length || j < 0 || j >= rows.length) return null;
    var head = body.parentNode.tHead.offsetHeight, top = head + j * ROW_H;
    if (top < wrap.scrollTop + head) wrap.scrollTop = top - head;
    else if (top + ROW_H > wrap.scrollTop + wrap.clientHeight) wrap.scrollTop = top + ROW_H - wrap.clientHeight;
    shown.current = rows[j].line;
    drawWindow();
    return body.querySelector('tr[data-line="' + rows[j].line + '"]');
  }

  // Sort key and direction after a click on a column head.
  function nextSort(state, key) {
    if (key === state.sortKey) return { sortKey: key, sortDesc: !state.sortDesc };
    return { sortKey: key, sortDesc: !!FIRST_DESC[key] };
  }

  return { renderSample: renderSample, matches: matches, test: test, drawWindow: drawWindow, step: step,
           focused: focused, left: left, nextSort: nextSort, keys: KEYS };
})();
