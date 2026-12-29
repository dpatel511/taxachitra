// Page state and event wiring. All rendering goes through App.set(patch) -> View.render
// and Tables.renderSample; scrolling the table only redraws its rows in view.
var App = (function () {
  "use strict";
  var data = JSON.parse(document.getElementById("data").textContent);
  var trees = [], taxidLines = [], views = {}, crossRecords = null;

  function defaults() {
    return { focusLine: null, selectedLine: null, mainOnly: false, columns: openingColumns(), search: "",
             sortKey: "line", sortDesc: false, tab: "sample", crossSort: "order", crossDesc: false,
             crossDirect: false };
  }

  // A report line number, or null. Strings (from data-line attributes) become numbers;
  // null, "" and anything that is not a whole number become null.
  function lineValue(v) {
    if (v === null || v === undefined || v === "") return null;
    var n = Number(v);
    return Number.isInteger(n) ? n : null;
  }

  // Chosen once from the first sample when the page opens (docs/chain-design.md); Reset returns to it.
  var opening = null;
  function openingColumns() {
    if (opening === null) opening = Model.openingColumns(view(0, false));
    return opening;
  }

  function render() {
    View.render(state);
    Tables.renderTabs(state);  // before the tables draw: a hidden table has no height
    Tables.renderSample(state);
    Tables.renderCross(state);
  }
  var state = defaults();
  state.sampleIndex = 0;

  function tree(i) {
    if (!trees[i]) {
      trees[i] = Model.buildTree(data.samples[i], data.format);
      var m = {};
      // By key: the taxid for Kraken2 and Bracken, the full clade name for MetaPhlAn.
      trees[i].order.forEach(function (n) { m[n.key] = n.line; });
      taxidLines[i] = m;
    }
    return trees[i];
  }

  // The cross-sample records of all samples, built when first needed.
  function cross() {
    if (!crossRecords) crossRecords = Model.cross(data.samples.map(function (s, i) { return tree(i); }), data.format);
    return crossRecords;
  }

  // One view per sample and rank setting, built when first needed.
  function view(i, mainOnly) {
    var key = i + (mainOnly ? "m" : "a");
    if (!views[key]) views[key] = Model.viewTree(tree(i), mainOnly);
    return views[key];
  }

  function copy(s) {
    var out = {};
    Object.keys(s).forEach(function (k) { out[k] = s[k]; });
    return out;
  }

  // The line of the same taxid in sample `to`, or null.
  function sameTaxid(line, from, to) {
    if (line === null) return null;
    var n = tree(from).byLine[line];
    tree(to);
    var l = n ? taxidLines[to][n.key] : undefined;
    return l === undefined ? null : l;
  }

  function set(patch) {
    var next = copy(state);
    Object.keys(patch).forEach(function (k) { next[k] = patch[k]; });
    var i = Math.round(Number(next.sampleIndex));
    next.sampleIndex = i >= 0 && i < data.samples.length ? i : state.sampleIndex;
    if (next.sampleIndex !== state.sampleIndex) {
      if (!("focusLine" in patch)) next.focusLine = sameTaxid(state.focusLine, state.sampleIndex, next.sampleIndex);
      if (!("selectedLine" in patch)) next.selectedLine = sameTaxid(state.selectedLine, state.sampleIndex, next.sampleIndex);
    }
    var c = Math.round(Number(next.columns));
    next.columns = c >= 1 ? Math.min(c, 20) : state.columns;
    next.mainOnly = !!next.mainOnly;
    next.search = String(next.search);
    next.sortKey = Object.prototype.hasOwnProperty.call(Tables.keys, next.sortKey) ? next.sortKey : state.sortKey;
    next.sortDesc = !!next.sortDesc;
    next.tab = next.tab === "sample" || (next.tab === "cross" && data.samples.length > 1) ? next.tab : state.tab;
    next.crossSort = Tables.crossKey(next.crossSort) ? String(next.crossSort) : state.crossSort;
    next.crossDesc = !!next.crossDesc;
    next.crossDirect = !!next.crossDirect;
    // A sort on a direct-count column that is no longer shown falls back to that sample's clade column.
    if (!next.crossDirect && next.crossSort.indexOf("direct:") === 0) next.crossSort = "clade:" + next.crossSort.slice(7);
    next.focusLine = lineValue(next.focusLine);
    next.selectedLine = lineValue(next.selectedLine);
    // A focus on a row at a hidden level moves to its nearest shown ancestor; a line the
    // report does not have is no focus. A loop up the parents, not recursion.
    if (next.focusLine !== null) {
      var shown = view(next.sampleIndex, next.mainOnly).byLine, n = tree(next.sampleIndex).byLine[next.focusLine];
      while (n && !shown[n.line]) n = n.parent;
      next.focusLine = n ? n.line : null;
    }
    if (next.selectedLine !== null && !tree(next.sampleIndex).byLine[next.selectedLine]) next.selectedLine = null;
    state = next;
    render();
  }

  function reset() {
    var d = defaults();
    d.sampleIndex = state.sampleIndex;
    state = d;
    render();
  }

  // A table row zooms the chart to its row and selects it. For a row at a hidden level,
  // set() moves the zoom to its nearest shown ancestor; the row itself stays selected.
  function chooseRow(tr) {
    var line = lineOf(tr);
    set({ focusLine: line, selectedLine: line });
  }

  function lineOf(el) {
    var v = el.getAttribute("data-line");
    return v === "" || v === null ? null : Number(v);
  }

  // Taxon and merged boxes zoom to their row (a merged box to its parent; at the top level
  // it has none, and nothing changes); remainder areas select their row.
  function activate(g) {
    var line = lineOf(g), kind = g.getAttribute("data-kind");
    if (line === null) return;
    if (kind === "taxon" || kind === "small") set({ focusLine: line, selectedLine: line });
    else set({ selectedLine: line });
  }

  function wire() {
    var svg = document.getElementById("icicle");
    document.getElementById("sample-select").addEventListener("change", function (e) {
      set({ sampleIndex: Number(e.target.value) });
    });
    document.getElementById("main-ranks").addEventListener("change", function (e) {
      set({ mainOnly: e.target.checked });
    });
    document.getElementById("columns").addEventListener("change", function (e) {
      set({ columns: e.target.value });
    });
    document.getElementById("reset").addEventListener("click", reset);
    ["svg", "png", "tsv", "cross-tsv"].forEach(function (kind) {
      document.getElementById("export-" + kind).addEventListener("click", function () { Export.download(kind); });
    });
    ["breadcrumb", "thin"].forEach(function (id) {
      document.getElementById(id).addEventListener("click", function (e) {
        var b = e.target.closest("button");
        if (b) set({ focusLine: lineOf(b) });
      });
    });
    svg.addEventListener("click", function (e) {
      var g = e.target.closest("g[data-kind]");
      if (g) activate(g);
    });
    svg.addEventListener("keydown", function (e) {
      var g = e.target.closest ? e.target.closest("g[data-kind]") : null;
      if (!g) return;
      if (e.key === "Enter") {
        e.preventDefault();
        activate(g);
      } else if (/^Arrow(Up|Down|Left|Right)$/.test(e.key)) {
        e.preventDefault();
        var to = View.neighbour(g, e.key);
        if (to) to.focus();
      }
    });
    document.getElementById("details").addEventListener("click", function (e) {
      var b = e.target.closest("button.copy");
      if (!b) return;
      var taxid = b.getAttribute("data-taxid"), done = function (text) { b.textContent = text; };
      try {
        navigator.clipboard.writeText(taxid).then(function () { done("Copied " + taxid); },
          function () { done("Copy refused: select the taxid"); });
      } catch (err) {
        done("Copy refused: select the taxid");
      }
    });
    document.getElementById("search").addEventListener("input", function (e) {
      set({ search: e.target.value });
    });
    var table = document.getElementById("rows");
    table.tHead.addEventListener("click", function (e) {
      var b = e.target.closest("button[data-sort]");
      if (b) set(Tables.nextSort(state, b.getAttribute("data-sort")));
    });
    table.tBodies[0].addEventListener("click", function (e) {
      var tr = e.target.closest("tr[data-line]");
      if (tr) chooseRow(tr);
    });
    table.tBodies[0].addEventListener("keydown", function (e) {
      var tr = e.target.closest ? e.target.closest("tr[data-line]") : null;
      if (!tr) return;
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        chooseRow(tr);
      } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        var to = Tables.step(tr, e.key === "ArrowDown" ? 1 : -1);
        if (to) to.focus();
      }
    });
    table.tBodies[0].addEventListener("focusin", function (e) {
      var tr = e.target.closest ? e.target.closest("tr[data-line]") : null;
      if (tr) Tables.focused(tr);
    });
    table.tBodies[0].addEventListener("focusout", function (e) {
      if (!e.relatedTarget || !table.tBodies[0].contains(e.relatedTarget)) Tables.left();
    });
    document.getElementById("rows-wrap").addEventListener("scroll", Tables.drawWindow);
    var tabs = document.getElementById("tabs");
    tabs.addEventListener("click", function (e) {
      var b = e.target.closest("button[role=tab]");
      if (b) set({ tab: b.id.slice(4) });
    });
    // Arrow keys, Home and End move between the tabs and show the tab moved to.
    tabs.addEventListener("keydown", function (e) {
      var order = ["sample", "cross"], i = order.indexOf(state.tab), to = null;
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") to = order[1 - i];  // two tabs: the other one
      else if (e.key === "Home") to = "sample";
      else if (e.key === "End") to = "cross";
      if (to === null) return;
      e.preventDefault();
      set({ tab: to });
      document.getElementById("tab-" + state.tab).focus();
    });
    document.getElementById("cross-direct").addEventListener("change", function (e) {
      set({ crossDirect: e.target.checked });
    });
    document.getElementById("cross").tHead.addEventListener("click", function (e) {
      var b = e.target.closest("button[data-sort]");
      if (b) set(Tables.nextCrossSort(state, b.getAttribute("data-sort")));
    });
    document.getElementById("cross-wrap").addEventListener("scroll", Tables.crossScrolled);
    window.addEventListener("resize", render);
  }

  wire();
  var api = {
    data: data, tree: tree, view: view, cross: cross, set: set, reset: reset,
    state: function () { return copy(state); }
  };
  return api;
})();
// View.render reads App.data, App.tree and App.view, so the first render follows App.
App.set({});
