// Header, icicle and details of the chart page. Report text (names, warning messages)
// reaches the page only through textContent and text nodes, never as markup.
// Every number shown is a report count or a percentage computed from report counts.
var View = (function () {
  "use strict";

  var UNITS = { kraken2: "fragments", bracken: "count (Bracken estimate)", centrifuge: "reads (a mate pair counts once)",
                metaphlan: "relative abundance (%)" };
  // Okabe-Ito colours (Okabe and Ito 2008, "Color Universal Design"), without black and
  // without vermillion, which is kept for the warning style.
  var PALETTE = ["#E69F00", "#56B4E9", "#009E73", "#F0E442", "#0072B2", "#CC79A7"];
  var UNCLASSIFIED = "#999999", NEUTRAL = "#B8B8B8", SMALL = "#8C8C8C";
  var REMAINDER = { "direct": 1, "hidden-direct": 1, "unaccounted": 1, "hidden-unaccounted": 1 };
  var LINE = 14;  // label line height, in px

  var svg = document.getElementById("icicle");
  var NS = svg.namespaceURI;  // the inline <svg> already carries the SVG namespace
  var colourCache = new WeakMap();
  var boxOf = new WeakMap();  // drawn <g> -> layout box
  var drawn = [];             // layout boxes in drawing order
  // What the last drawn icicle states in its note: rows of count 0 without a box, whether the
  // does-not-add-up sentence is shown, what the box heights stand for (height) and a sentence
  // shown before it (lead). The figure export repeats them in its caption.
  // boxed: the shown rows that have a drawn box of their own or are in a drawn merged box.
  var facts = { zeroRows: 0, uneven: false, boxed: {}, inTaxon: {}, height: "", lead: "", thin: "", chains: 0, chainNames: {} };
  var CHAINS = "Rows with the same value, each the only row beneath the one before, are drawn as one box " +
    "(names joined by \u203a), so a column holds the next split, not the next rank.";
  var UNEVEN = "Where the report does not add up, a box is drawn tall enough to hold its direct count " +
    "and its children; its labels keep the report's numbers.";
  var HEIGHT = "Box height: clade count.";
  var ALL_ZERO = "Every count in this report is 0; the boxes have no height.";
  var FOCUS_ZERO = "The focused row and every row below it have a count of 0.";
  var TOTAL_ZERO = "The report total (the sum of the top-level rows) is 0, so no percentage of the total is computed.";
  // MetaPhlAn: values are relative abundances as written in the file, never counts.
  var MPA_UNEVEN = "Where the file does not add up, a box is drawn tall enough to hold the rows beneath it; " +
    "its labels keep the file's values.";
  var MPA_HEIGHT = "Box height: relative abundance (%).";
  var MPA_ALL_ZERO = "Every value in this file is 0; the boxes have no height.";
  var MPA_FOCUS_ZERO = "The focused row and every row below it have a value of 0.";
  var MPA_PLACEHOLDERS = "Dashed boxes marked \"no row in this file\" are groups the file implies but does " +
    "not list; they show no value and are drawn as tall as the rows beneath them.";
  var MPA_NOTE = "Values are the relative abundances written in the file, shown as written. MetaPhlAn computes " +
    "them as shares of the sample, so no percentage of a total is recomputed; shares of a parent are computed. " +
    "A profile holds no evidence that a hit is correct.";
  var cur = null;  // the sample being drawn

  function byId(id) { return document.getElementById(id); }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function html(tag, text, attrs) {
    var e = document.createElement(tag);
    if (text !== undefined && text !== null) e.textContent = text;
    if (attrs) Object.keys(attrs).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    return e;
  }

  function svgEl(tag, attrs) {
    var e = document.createElementNS(NS, tag);
    Object.keys(attrs).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    return e;
  }

  function num(n) { return n.toLocaleString("en-US"); }

  function pct(count, total) {
    var p = Model.percent(count, total);
    if (p === null) return "-";
    if (p > 0 && p < 0.01) return "<0.01%";
    return p.toFixed(2) + "%";
  }

  function unit() { return UNITS[App.data.format]; }

  function mpa() { return App.data.format === "metaphlan"; }

  // A computed amount: a sum or difference of report values.
  function amount(n) { return mpa() ? Model.format(n, cur.scale) : num(n); }

  function whereText(w) { return (w.line === null ? "whole file: " : "line " + w.line + ": ") + w.message; }

  // Colour key of every row in one pass in file order: the taxid of the phylum-level
  // (rank P) row on its lineage; where there is none, of the class (C), then the order (O);
  // else of its highest ancestor that is not a root-level (R, R1, ...) or unclassified row.
  // The hue depends only on that taxid. (A virus-only report often has no phylum rows.)
  function colourKeys(tree) {
    var keys = colourCache.get(tree);
    if (keys) return keys;
    var phylum = {}, cls = {}, ord = {}, top = {};
    keys = {};
    // MetaPhlAn: ranks are lower case and rows are identified by their clade name.
    var ranks = mpa() ? ["p", "c", "o"] : ["P", "C", "O"];
    function inherit(seen, rank, n, id) { return n.rank === rank ? id : (n.parent ? seen[n.parent.line] : null); }
    tree.order.forEach(function (n) {
      var p = n.parent, id = mpa() ? n.key : n.taxid;
      phylum[n.line] = inherit(phylum, ranks[0], n, id);
      cls[n.line] = inherit(cls, ranks[1], n, id);
      ord[n.line] = inherit(ord, ranks[2], n, id);
      // Root and the unranked rows above the first main rank: R and R1 in Kraken2, "-" in Centrifuge.
      var rootish = n.rank === "U" || (!mpa() && (n.rank.charAt(0) === "R" || n.rank === "-"));
      top[n.line] = p && top[p.line] !== null ? top[p.line] : (rootish ? null : id);
      keys[n.line] = phylum[n.line] !== null ? phylum[n.line] : cls[n.line] !== null ? cls[n.line]
                   : ord[n.line] !== null ? ord[n.line] : top[n.line];
    });
    colourCache.set(tree, keys);
    return keys;
  }

  function hue(tree, line) {
    var key = colourKeys(tree)[line];
    if (key === null || key === undefined) return tree.byLine[line].rank === "U" ? UNCLASSIFIED : NEUTRAL;
    if (typeof key === "string") {  // FNV-1a of a MetaPhlAn clade name
      var h = 2166136261;
      for (var i = 0; i < key.length; i++) { h ^= key.charCodeAt(i); h = Math.imul(h, 16777619); }
      key = h >>> 0;
    }
    return PALETTE[(Math.imul(key, 0x9E3779B1) >>> 0) % PALETTE.length];
  }

  // ---- header -------------------------------------------------------------

  var listed = null;  // the sample whose warnings are in the list; there can be thousands

  function renderHeader(state) {
    var data = App.data, s = data.samples[state.sampleIndex];
    var select = byId("sample-select");
    if (select.options.length !== data.samples.length) {
      clear(select);
      data.samples.forEach(function (x, i) { select.appendChild(html("option", x.name, { value: String(i) })); });
    }
    select.value = String(state.sampleIndex);
    var total = byId("total"), m = mpa();
    byId("total-label").textContent = m ? "sum of top-level rows:" : "Total:";
    total.textContent = m ? Model.format(s.total, s.scale) + "%" : num(s.total);
    total.setAttribute("data-value", String(s.total));
    byId("unit").textContent = m ? "" : unit();
    var unc = byId("unclassified");
    if (s.unclassified === null) {
      unc.textContent = "no unclassified row in this " + (m ? "file" : "report");
      unc.removeAttribute("data-value");
    } else if (m) {
      var u0 = App.tree(state.sampleIndex).roots.filter(function (r) { return r.rank === "U"; })[0];
      unc.textContent = u0.text + "%";
      unc.setAttribute("data-value", String(s.unclassified));
    } else {
      // The unit is stated once, after the total.
      unc.textContent = num(s.unclassified) + ", " + pct(s.unclassified, s.total) + " of total";
      unc.setAttribute("data-value", String(s.unclassified));
    }
    var check = byId("check"), n = s.warnings.length, counted = [];
    if (s.lines.header) counted.push(s.lines.header + " header lines");
    if (s.lines.blank) counted.push(s.lines.blank + " blank");
    var summary = s.lines.used + " of " + s.lines.total + " lines used" +
      (counted.length ? " (" + counted.join(", ") + ")" : "") + ", " + n + (n === 1 ? " warning" : " warnings");
    if (m && s.placeholders) summary += "; " + s.placeholders +
      (s.placeholders === 1 ? " group with no row in this file" : " groups with no row in this file");
    if (m && s.rounding.rows) summary += "; " + s.rounding.rows + (s.rounding.rows === 1 ? " row differs" : " rows differ") +
      " from the rows beneath them by rounding only (largest " + s.rounding.max + ")";
    check.querySelector("summary").textContent = summary;
    if (listed !== s) {
      var list = check.querySelector("ul");
      clear(list);
      s.warnings.forEach(function (w) { list.appendChild(html("li", whereText(w))); });
      if (!n) list.appendChild(html("li", "No warnings."));
      listed = s;
    }
    var source = byId("source"), said = [];
    if (m) {
      if (s.database) said.push("database line in the file: " + s.database);
      if (s.reads_processed !== null) said.push(s.reads_processed + " reads processed (as stated in the file)");
      if (s.sample_line) said.push("sample line in the file: " + s.sample_line.join(" "));
    }
    source.textContent = said.join("; ");
    source.hidden = !said.length;
    var dbs = [], missingDatabase = [], dbMessages = [];
    if (m) data.samples.forEach(function (x) {
      if (!x.database) missingDatabase.push(x.name);
      else if (dbs.indexOf(x.database) === -1) dbs.push(x.database);
    });
    if (dbs.length > 1) {
      dbMessages.push("These samples were profiled against different databases (" + dbs.join("; ") +
        "); clade names may not correspond between them.");
    }
    if (dbs.length && missingDatabase.length) {
      dbMessages.push("No database line was found for " + missingDatabase.join(", ") + ".");
    }
    var dbWarning = byId("db-warning");
    dbWarning.textContent = dbMessages.join(" ");
    dbWarning.hidden = !dbMessages.length;
    if (m) byId("pct-note").textContent = MPA_NOTE;
    byId("main-ranks-label").hidden = m;
    byId("hidden-count").hidden = m;
    byId("sha256").textContent = s.sha256;
    byId("version").textContent = data.tool_version;
    byId("columns").value = String(state.columns);
    // The switch and the number of rows it hides in this sample (0 while it is off).
    byId("main-ranks").checked = state.mainOnly;
    var hidden = App.view(state.sampleIndex, state.mainOnly).numbered, count = byId("hidden-count");
    var rows = num(hidden) + (hidden === 1 ? " row" : " rows");
    count.textContent = state.mainOnly ? rows + " hidden" : "all ranks shown; main ranks only would hide " + rows;
    count.setAttribute("data-value", String(state.mainOnly ? hidden : 0));
  }

  function renderBreadcrumb(view, focus) {
    var nav = byId("breadcrumb"), path = [];
    for (var v = focus; v; v = v.parent) path.push(v);
    clear(nav);
    nav.appendChild(html("button", "All", { type: "button", "data-line": "" }));
    for (var i = path.length - 1; i >= 0; i--) {
      nav.appendChild(html("span", " > ", { "aria-hidden": "true" }));
      nav.appendChild(html("button", path[i].name, { type: "button", "data-line": String(path[i].line) }));
    }
  }

  // ---- icicle -------------------------------------------------------------

  // The excess n of direct + children over a clade count. It is called "children exceed" only
  // when no row summed into n has a direct count.
  function exceed(withDirect, what, n) {
    return (withDirect ? "direct + children exceed " : "children exceed ") + what + " by " + num(n);
  }

  // MetaPhlAn has no direct counts: the rows beneath a row exceed it, or part of it is in none of them.
  function mismatchLines(v) {
    var out = exceedLines(v);
    if (v.unaccounted) out.push("unaccounted: " + amount(v.unaccounted) + (mpa() ? " (above the rows beneath it)" : ""));
    if (v.hiddenUnaccounted) out.push("unaccounted at hidden levels: " + num(v.hiddenUnaccounted));
    return out;
  }

  // A MetaPhlAn taxon box: [short label, full title, value line].
  function mpaTexts(b, v) {
    var u = unit(), mark = isWarn(b, v) ? "! " : "", n = v.node;
    if (n.placeholder) {
      return [mark + v.name, v.name + " (rank " + v.rank + "): no row in this file\n" +
        "a group the file implies but does not list; drawn as tall as the rows beneath it, with no value",
        "no row in this file"];
    }
    var t = [v.name + " (rank " + v.rank + ", " + (n.taxid === null ? "no taxid" : "taxid " + n.taxid) +
             ", line " + n.fileLine + ")", n.text + " " + u];
    t = t.concat(mismatchLines(v));
    if (n.status === "rounding") t.push("differs from the rows beneath it by rounding only (" + amount(n.checkDelta) + ")");
    v.warnings.forEach(function (w) { t.push("warning, " + whereText(w)); });
    if (b.more) t.push("more levels beyond the last column: zoom in, or add columns, to see them");
    return [mark + v.name, t.join("\n"), n.text + "%"];
  }

  function isWarn(b, v) {
    if (b.kind === "taxon") return b.over > 0 || v.unaccounted > 0 || v.hiddenUnaccounted > 0 ||
                                   v.node.status === "no_rows_beneath";
    if (b.kind === "small") return b.over > 0 || b.unaccounted > 0;
    return b.kind === "unaccounted" || b.kind === "hidden-unaccounted";
  }

  // [short label, full title] of a box.
  function texts(b, v, total) {
    var u = unit(), mark = isWarn(b, v) ? "! " : "";
    if (b.kind === "taxon" && mpa()) return mpaTexts(b, v);
    if (b.kind === "taxon") {
      var t = [v.name + " (rank " + v.rank + ", taxid " + v.taxid + ", line " + v.line + ")",
               "clade: " + num(v.clade) + " " + u + ", " + pct(v.clade, total) + " of total",
               "direct: " + num(v.direct) + " " + u];
      if (v.hiddenDirect) t.push("at hidden levels: " + num(v.hiddenDirect) + " " + u);
      t = t.concat(mismatchLines(v));
      v.warnings.concat(v.hiddenWarnings).forEach(function (w) { t.push("warning, line " + w.line + ": " + w.message); });
      if (b.more) t.push("more levels beyond the last column: zoom in, or add columns, to see them");
      return [mark + v.name, t.join("\n"), num(v.clade) + " (" + pct(v.clade, total) + ")"];
    }
    if (b.kind === "small") {
      var head = b.value === null
        ? b.count + (b.count === 1 ? " group" : " groups") + " with no row in this file"
        : b.count + (b.count === 1 ? " smaller taxon: " : " smaller taxa: ") + amount(b.value);
      var s = [head + (b.value === null ? "" : " " + u + (b.placeholders ? " (sum of the listed rows)" : "")) +
               (v ? " under " + v.name : " at the top level") + ", merged because each is under 2 px high"];
      // Placeholder ids follow the file's last line; they are not report lines.
      var fileLines = b.lines.filter(function (l) { return l <= cur.lines.total; });
      var shown = fileLines.slice(0, 20).join(", ");
      s.push("report lines: " + shown + (fileLines.length > 20 ? " and " + (fileLines.length - 20) + " more" : ""));
      if (b.placeholders) s.push("and " + b.placeholders + (b.placeholders === 1 ? " group" : " groups") +
        " with no row in this file (no value)");
      if (b.over || b.unaccounted) {
        var m = [];
        if (b.over) m.push(mpa() ? "rows beneath exceed them by " + amount(b.over) : exceed(b.overDirect, "their clade", b.over));
        if (b.unaccounted) m.push("unaccounted: " + amount(b.unaccounted));
        s.push("in these merged rows themselves" +
          (b.atHidden ? ", and in rows at hidden levels folded into them (not other rows further below): "
                      : " (not rows further below): ") + m.join("; "));
      }
      return [mark + head, s.join("\n"), null];
    }
    var label = {
      "direct": "direct: ", "hidden-direct": "at hidden levels: ",
      "unaccounted": "unaccounted: ", "hidden-unaccounted": "unaccounted at hidden levels: "
    }[b.kind] + amount(b.value);
    var why = {
      "direct": "assigned to " + v.name + " itself, not to a row below it",
      "hidden-direct": "direct counts of rows at hidden levels under " + v.name,
      "unaccounted": mpa() ? "the value of " + v.name + " is above the sum of the rows beneath it; the file does not add up here"
                           : "the clade count of " + v.name + " is above its direct count plus its children; the report does not add up here",
      "hidden-unaccounted": "rows at hidden levels under " + v.name + " have clade counts above their direct count plus children; the report does not add up here"
    }[b.kind];
    return [mark + label, label + " " + u + "\n" + why, null];
  }

  // Lines for a box whose direct count and children exceed it, here or at a hidden level.
  function exceedLines(v) {
    var out = [];
    if (v.over && mpa()) out.push("rows beneath exceed it by " + amount(v.over));
    else if (v.over) out.push(exceed(v.overDirect, "this clade", v.over));
    if (v.hiddenOver) out.push(exceed(v.hiddenOverDirect, "a hidden level", v.hiddenOver));
    return out;
  }

  // Measured width of a line in the label font, normal or bold (the warning style); the fonts
  // are set from the chart's font family on each render.
  var measure = document.createElement("canvas").getContext("2d");
  var measureBold = document.createElement("canvas").getContext("2d");
  function textWidth(text, bold) { return (bold ? measureBold : measure).measureText(text).width; }

  // A label line in a box of width room, with 4 px on each side: whole if it fits. Otherwise a
  // name (shorten) is cut and ends with "…" inside the box, and any other line, which carries a
  // number, is left out (""). The cut is found by a binary search on the length.
  function fit(text, room, bold, shorten) {
    var max = room - 8;
    if (textWidth(text, bold) <= max) return text;
    if (!shorten) return "";
    var chars = Array.from(text), lo = 0, hi = chars.length - 1;
    while (lo < hi) {
      var mid = (lo + hi + 1) >> 1;
      if (textWidth(chars.slice(0, mid).join("") + "…", bold) <= max) lo = mid; else hi = mid - 1;
    }
    return lo ? chars.slice(0, lo).join("") + "…" : "";
  }

  // The view nodes of a drawn chain, first to last (just v when the box is not a chain).
  function members(b, v) {
    var out = [v];
    for (var k = 1; b.chain && k < b.chain.length; k++) out.unshift(out[0].parent);
    return out;
  }

  // The value of a chain member: as written in a MetaPhlAn file, else its clade count and unit.
  function memberValue(m) { return mpa() ? m.node.text + "%" : num(m.clade) + " " + unit(); }

  // A chain's name line: every name joined by " › ", or its ends and the number of levels.
  function chainName(names, room, warn) {
    var full = names.join(" \u203a ");
    if (fit(full, room, warn, false)) return full;
    return names[0] + " \u203a \u2026 \u203a " + names[names.length - 1] + " (" + names.length + " levels)";
  }

  function drawBox(b, v, tree, total, selected, zeroUnder, query) {
    var kind = b.kind, warn = isWarn(b, v), chain = kind === "taxon" ? members(b, v) : [v];
    // A placeholder is not a report row, so it is never marked as a match.
    var match = query !== "" && kind === "taxon" && !v.node.placeholder &&
                chain.some(function (m) { return Tables.matches(m, query); });
    var cls = "box " + kind + (REMAINDER[kind] ? " remainder" : "") + (warn ? " warn" : "") +
      (kind === "taxon" && v.node.placeholder ? " placeholder" : "") +
      (kind === "taxon" && (b.chain || [b.line]).indexOf(selected) !== -1 ? " selected" : "") + (match ? " match" : "");
    var g = svgEl("g", { "data-line": b.line === null ? "" : String(b.line), "data-kind": kind, tabindex: "0", "class": cls });
    if (b.chain) g.setAttribute("data-chain", b.chain.join(" "));
    if (b.value !== null) g.setAttribute("data-value", String(b.value));  // a placeholder has no value
    if (kind === "taxon" && b.over > 0) g.setAttribute("data-over", String(b.over));
    if (b.more) g.setAttribute("data-more", "true");
    if (match) g.setAttribute("data-match", "true");
    g.style.setProperty("--hue", kind === "small" ? SMALL : hue(tree, b.line));
    var t = texts(b, v, total);
    if (b.chain) {
      t[1] = "drawn as one box: rows with the same value, each the only row beneath the one before\n" +
        chain.map(function (m) {
          return "  " + m.name + " (rank " + m.rank + ", " + (mpa() ? (m.node.taxid === null ? "no taxid" : "taxid " +
            m.node.taxid) + ", line " + m.node.fileLine : "taxid " + m.taxid + ", line " + m.line) + "): " + memberValue(m);
        }).join("\n") + "\n" + t[1];
    }
    var zeros = kind === "taxon" ? zeroUnder[b.line] || 0 : 0;
    if (zeros) t[1] += "\n" + zeros + (zeros === 1 ? " row below it has" : " rows below it have") +
      (mpa() ? " a value of 0 and no box" : " a count of 0 and no box");
    if (match) t[1] += "\nmatches the search";
    var title = svgEl("title", {});
    title.textContent = t[1];
    g.appendChild(title);
    // Search mark: a bar at the left edge, painted under the rect so that the outline (warning,
    // selection, focus) stays on top. A path, not a rect, so the box's rect rules do not apply.
    if (match) g.appendChild(svgEl("path", { "class": "match-mark",
                                             d: "M" + b.x + " " + b.y + "h4v" + b.h + "h-4z" }));
    g.appendChild(svgEl("rect", { x: String(b.x), y: String(b.y), width: String(b.w), height: String(b.h) }));
    if (b.h >= LINE + 2 && b.w >= 24) {
      var clip = svgEl("svg", { x: String(b.x), y: String(b.y), width: String(b.w), height: String(b.h) });
      var lines = [t[0]], room = b.w - (b.more ? 10 : 0);
      if (t[2] && b.h >= 2 * LINE + 4) lines.push(t[2]);
      // Only a taxon's name may be shortened; the other lines carry a number.
      if (b.chain) lines[0] = (warn ? "! " : "") + chainName(chain.map(function (m) { return m.name; }), room, warn);
      lines.forEach(function (text, i) {
        var shown = fit(text, room, warn, i === 0 && kind === "taxon");
        if (!shown) return;
        var e = svgEl("text", { x: "4", y: String(12 + i * LINE) });
        e.textContent = shown;
        clip.appendChild(e);
      });
      // Mismatch lines (bold: their boxes carry the warning style) are shown whole or not at all.
      if (lines.length === 2) {
        exceedLines(v).forEach(function (text) {
          var i = lines.length;
          if (b.h < (i + 1) * LINE + 4 || !fit(text, room, true, false)) return;
          lines.push(text);
          var e = svgEl("text", { x: "4", y: String(12 + i * LINE) });
          e.textContent = text;
          clip.appendChild(e);
        });
      }
      g.appendChild(clip);
    }
    if (b.more && b.h >= 10) {
      var cx = b.x + b.w - 8, cy = b.y + b.h / 2;
      g.appendChild(svgEl("path", { "class": "more-mark",
                                    d: "M" + cx + " " + (cy - 4) + "l5 4l-5 4z" }));
    }
    boxOf.set(g, b);
    return g;
  }

  // For every shown row, the number of rows of size 0 below it in the view (itself
  // excluded), and of rows of count 0 at hidden levels below it. One pass per view, cached;
  // children are reached with a stack, not recursion.
  var zeroCache = new WeakMap();
  function zeroCounts(view) {
    var counts = zeroCache.get(view);
    if (counts) return counts;
    counts = {};
    var order = [], stack = view.roots.slice();
    while (stack.length) {
      var v = stack.pop();
      order.push(v);
      for (var i = 0; i < v.children.length; i++) stack.push(v.children[i]);
    }
    for (var k = order.length - 1; k >= 0; k--) {
      var n = order[k], c = n.hiddenZero;
      for (var j = 0; j < n.children.length; j++) {
        var ch = n.children[j];
        c += counts[ch.line] + (ch.size === 0 ? 1 : 0);
      }
      counts[n.line] = c;
    }
    zeroCache.set(view, counts);
    return counts;
  }

  // A top-level row drawn thinner than one label line (root beside a large unclassified row) is
  // named above the chart with a button that zooms to it. The chart itself stays to scale.
  // Only the THIN_NAMED largest are named, and the rest counted: a report can have thousands.
  var THIN = 14, THIN_NAMED = 10;
  // Returns the sentence without its buttons, for the exported figure's caption, or "".
  function renderThin(rows, total) {
    var p = byId("thin"), said = [];
    clear(p);
    p.hidden = !rows.length;
    if (!rows.length) return "";
    p.appendChild(document.createTextNode("Too thin to see at this scale: "));
    rows.slice(0, THIN_NAMED).forEach(function (r, i) {
      if (i) p.appendChild(document.createTextNode("; "));
      var text = r.name + ", " + (mpa() ? (r.node.placeholder ? "no row in this file" : r.node.text + "%")
                                        : num(r.clade) + " " + unit() + " (" + pct(r.clade, total) + " of total)");
      said.push(text);
      p.appendChild(document.createTextNode(text + " "));
      p.appendChild(html("button", "Show", { type: "button", "data-line": String(r.line) }));
    });
    var rest = rows.length - THIN_NAMED;
    if (rest > 0) {
      said.push("and " + num(rest) + (rest === 1 ? " more top-level row" : " more top-level rows"));
      p.appendChild(document.createTextNode("; " + said[THIN_NAMED]));
    }
    return "Too thin to see at this scale: " + said.join("; ");
  }

  function renderIcicle(state, tree, view, focus) {
    var s = App.data.samples[state.sampleIndex];
    var before = document.activeElement, keep = null;
    if (before && boxOf.has(before)) keep = [before.getAttribute("data-line"), before.getAttribute("data-kind")];
    var r = svg.getBoundingClientRect();
    var W = Math.max(1, Math.floor(r.width)), H = Math.max(1, Math.floor(r.height));
    svg.setAttribute("viewBox", "0 0 " + W + " " + H);
    clear(svg);
    var defs = svgEl("defs", {});
    var pat = svgEl("pattern", { id: "hatch", patternUnits: "userSpaceOnUse", width: "6", height: "6",
                                 patternTransform: "rotate(45)" });
    pat.appendChild(svgEl("rect", { "class": "hatch-bg", width: "6", height: "6" }));
    pat.appendChild(svgEl("rect", { "class": "hatch-line", width: "1.5", height: "6" }));
    defs.appendChild(pat);
    svg.appendChild(defs);
    var boxes = Model.layout(view, focus ? focus.line : null, { columns: state.columns, width: W, height: H }).boxes;
    // Rows of size 0 (count 0) get no box and are not enlarged. The page states how many
    // there are in the shown part of the tree, whatever the columns and merging.
    var zeroUnder = zeroCounts(view), notDrawn = 0;
    if (focus) notDrawn = zeroUnder[focus.line];
    else view.roots.forEach(function (r) { notDrawn += zeroUnder[r.line] + (r.size === 0 ? 1 : 0); });
    drawn = [];
    var family = getComputedStyle(svg).fontFamily;
    measure.font = "12px " + family;
    measureBold.font = "600 12px " + family;
    var query = state.search.trim();
    // inTaxon: the rows in a drawn taxon box, every chain member included (boxed also holds the
    // rows merged into a smaller-taxa box).
    var frag = document.createDocumentFragment(), boxed = {}, inTaxon = {}, chains = 0, chainNames = {};
    boxes.forEach(function (b) {
      if (!(b.h > 0)) return;
      drawn.push(b);
      if (b.kind === "taxon") (b.chain || [b.line]).forEach(function (l) { boxed[l] = true; inTaxon[l] = true; });
      if (b.chain) {
        chains++;
        var names = members(b, view.byLine[b.line]).map(function (m) {
          return m.name + " (" + memberValue(m) + ")";
        }).join(" \u203a ");
        b.chain.forEach(function (l) { chainNames[l] = names; });
      }
      else if (b.kind === "small") b.lines.forEach(function (l) { boxed[l] = true; });
      frag.appendChild(drawBox(b, view.byLine[b.line], tree, s.total, state.selectedLine, zeroUnder, query));
    });
    svg.appendChild(frag);
    var uneven = s.warnings.some(function (w) { return w.code === "clade_mismatch"; });
    var m = mpa();
    var zeroText = notDrawn ? " " + notDrawn + (notDrawn === 1 ? " listed row has" : " listed rows have") +
      (m ? " a value of 0 and no box." : " a count of 0 and no box.") : "";
    // Drawn sizes, not the total, tell whether boxes have height: in a Bracken report a total of 0
    // can still have rows whose direct count is above 0. A focused box is drawn at full height.
    var shownSize = 0;
    if (focus) shownSize = focus.size;
    else view.roots.forEach(function (r) { shownSize += r.size; });
    var height = m ? MPA_HEIGHT : HEIGHT, lead = "", plain = shownSize > 0;
    if (!plain) height = m ? (focus ? MPA_FOCUS_ZERO : MPA_ALL_ZERO) : (focus ? FOCUS_ZERO : ALL_ZERO);
    else if (s.total === 0) lead = TOTAL_ZERO;
    var note = plain
      ? (lead ? lead + " " : "") + height + (m ? "" : " Unit: " + unit() + ".") +
        (uneven ? " " + (m ? MPA_UNEVEN : UNEVEN) : "") + (m && s.placeholders ? " " + MPA_PLACEHOLDERS : "") +
        zeroText + (chains ? " " + CHAINS : "") +
        " Click a box, or press Enter on it, to zoom; arrow keys move between boxes."
      : height + zeroText;
    byId("icicle-note").textContent = note;
    // A chain's box carries its last member's line; a top-level row is the first member of its box.
    var heights = {};
    boxes.forEach(function (b) { if (b.kind === "taxon") heights[b.chain ? b.chain[0] : b.line] = b.h; });
    var thin = renderThin(focus ? [] : view.roots.filter(function (r) {
      return r.size > 0 && !(heights[r.line] >= THIN);
    }), s.total);
    facts = { zeroRows: notDrawn, uneven: plain && uneven, boxed: boxed, inTaxon: inTaxon, height: height, lead: lead,
              thin: thin, chains: chains, chainNames: chainNames };
    if (keep) {
      var g = svg.querySelector('g[data-line="' + keep[0] + '"][data-kind="' + keep[1] + '"]') ||
              svg.querySelector('g[data-line="' + keep[0] + '"][data-kind="taxon"]');
      if (g) g.focus({ preventScroll: true });
    }
  }

  // The box an arrow key moves to from box element g, or null.
  function neighbour(g, key) {
    var b = boxOf.get(g);
    if (!b) return null;
    var eps = 1e-6, best = null, bestD = Infinity;
    var target = key === "ArrowLeft" ? b.x - b.w : key === "ArrowRight" ? b.x + b.w : b.x;
    var cy = b.y + b.h / 2;
    drawn.forEach(function (o) {
      if (o === b || Math.abs(o.x - target) > eps) return;
      var d;
      if (key === "ArrowUp") d = o.y < b.y ? b.y - o.y : Infinity;
      else if (key === "ArrowDown") d = o.y > b.y ? o.y - b.y : Infinity;
      else if (key === "ArrowRight") d = o.y >= b.y - eps && o.y < b.y + b.h ? o.y - b.y : Infinity;
      else d = o.y <= cy + eps && cy <= o.y + o.h + eps ? 0 : Math.abs(o.y + o.h / 2 - cy) + 1e9;
      if (d < bestD) { bestD = d; best = o; }
    });
    if (!best) return null;
    for (var el = svg.firstChild; el; el = el.nextSibling) if (boxOf.get(el) === best) return el;
    return null;
  }

  // ---- details ------------------------------------------------------------

  // MetaPhlAn details: values as written, no direct count, share of the nearest listed ancestor.
  function renderMpaDetails(n, view) {
    var box = byId("details"), u = unit();
    var names = [];
    for (var a = n; a; a = a.parent) names.push(a.name);
    box.appendChild(html("h2", n.name));
    var dl = html("dl");
    function row(label, field, text, value) {
      dl.appendChild(html("dt", label));
      var dd = html("dd", text, { "data-field": field });
      if (value !== undefined) dd.setAttribute("data-value", String(value));
      dl.appendChild(dd);
      return dd;
    }
    row("Lineage", "lineage", names.reverse().join(" > "));
    row("Clade name", "clade-name", n.key);
    row("Rank code", "rank", n.rank);
    var tax = row("Taxid", "taxid", n.taxid === null ? "none in the file" : String(n.taxid));
    if (n.taxid !== null) {
      var dt = tax.previousSibling;
      dt.appendChild(document.createTextNode(" "));
      dt.appendChild(html("button", "Copy taxid", { type: "button", "class": "copy", "data-taxid": String(n.taxid) }));
    }
    if (!n.placeholder) row("Taxid path", "taxid-path", n.taxidPath);
    row("Report line", "line", n.placeholder ? "no row in this file" : String(n.fileLine));
    if (n.placeholder) row("Relative abundance", "value", "no row in this file");
    else row("Relative abundance", "value", n.text + " " + u, n.clade);
    var share = "- (top-level row)";
    if (n.parent && n.placeholder) share = "-";
    else if (n.parent) {
      var up = n.parent;
      while (up && up.placeholder) up = up.parent;
      var p = up && up.clade > 0 ? (100 * n.clade / up.clade).toFixed(cur.scale) + "%" : "-";
      share = !up ? "-" : p + " of " + up.name + (up === n.parent ? " (line " + up.fileLine + ")"
                                                                   : " (nearest listed ancestor, line " + up.fileLine + ")");
    }
    row("Share of parent", "pct-parent", share);
    if (n.additionalSpecies) row("Additional species", "additional-species", n.additionalSpecies);
    var v = view.byLine[n.line], notes = v ? mismatchLines(v) : [];
    if (n.status === "rounding") notes.push("differs from the rows beneath it by rounding only (" + amount(n.checkDelta) + ")");
    if (n.placeholder) notes.push("a group the file implies but does not list; drawn as tall as the rows beneath it");
    if (notes.length) row("In the chart", "mismatch", notes.join("; "));
    var wd = row("Warnings", "warnings", n.warnings.length ? null : "none");
    if (n.warnings.length) {
      var ul = html("ul");
      n.warnings.forEach(function (w) { ul.appendChild(html("li", whereText(w))); });
      wd.appendChild(ul);
    }
    box.appendChild(dl);
  }

  function renderDetails(state, tree, view) {
    var box = byId("details"), s = App.data.samples[state.sampleIndex], u = unit();
    clear(box);
    var n = state.selectedLine === null ? null : tree.byLine[state.selectedLine];
    if (!n) {
      box.appendChild(html("p", "Select a box to see its details."));
      return;
    }
    if (mpa()) return renderMpaDetails(n, view);
    var names = [];
    for (var a = n; a; a = a.parent) names.push(a.name);
    box.appendChild(html("h2", n.name));
    var dl = html("dl");
    function row(label, field, text, value) {
      dl.appendChild(html("dt", label));
      var dd = html("dd", text, { "data-field": field });
      if (value !== undefined) dd.setAttribute("data-value", String(value));
      dl.appendChild(dd);
      return dd;
    }
    row("Lineage", "lineage", names.reverse().join(" > "));
    row("Rank code", "rank", n.rank);
    var tax = row("Taxid", "taxid", String(n.taxid));
    var dt = tax.previousSibling;
    dt.appendChild(document.createTextNode(" "));
    dt.appendChild(html("button", "Copy taxid", { type: "button", "class": "copy", "data-taxid": String(n.taxid) }));
    row("Report line", "line", String(n.line));
    row("Clade count", "clade", num(n.clade) + " " + u, n.clade);
    row("Direct count", "direct", num(n.direct) + " " + u, n.direct);
    row("Percentage of total", "pct-total", pct(n.clade, s.total));
    // Over the report's own parent row, also when the main-ranks view hides that row.
    row("Percentage of parent", "pct-parent", n.parent
      ? pct(n.clade, n.parent.clade) + " of " + n.parent.name + " (line " + n.parent.line +
        (view.byLine[n.parent.line] ? ")" : ", at a hidden level)")
      : "- (top-level row)");
    var v = view.byLine[n.line];
    var notes = v ? mismatchLines(v) : mismatchLines({ over: Math.max(-n.delta, 0), overDirect: n.delta < 0 && n.direct > 0,
                                                       unaccounted: Math.max(n.delta, 0) });
    if (v && v.hiddenDirect) notes.unshift("at hidden levels: " + num(v.hiddenDirect) + " " + u);
    if (!v) {
      var up = n.parent;
      while (up && !view.byLine[up.line]) up = up.parent;
      notes.push("this row is at a hidden level; its counts are shown in " + (up ? up.name + " (line " + up.line + ")" : "its ancestor"));
    }
    if (notes.length) row("In the chart", "mismatch", notes.join("; "));
    var warns = n.warnings.concat(v ? v.hiddenWarnings : []);
    var wd = row("Warnings", "warnings", warns.length ? null : "none");
    if (warns.length) {
      var ul = html("ul");
      warns.forEach(function (w) { ul.appendChild(html("li", whereText(w))); });
      wd.appendChild(ul);
    }
    box.appendChild(dl);
  }

  // ---- entry points -------------------------------------------------------

  function render(state) {
    var tree = App.tree(state.sampleIndex), view = App.view(state.sampleIndex, state.mainOnly);
    cur = App.data.samples[state.sampleIndex];
    var focus = state.focusLine === null ? null : view.byLine[state.focusLine] || null;
    renderHeader(state);
    renderBreadcrumb(view, focus);
    renderIcicle(state, tree, view, focus);
    renderDetails(state, tree, view);
    // A selected row drawn in one box with others says so.
    var sel = state.selectedLine === null ? null : facts.chainNames[state.selectedLine];
    if (sel) byId("details").appendChild(html("p", "Drawn in one box with the rows of the same value: " + sel,
                                               { "data-field": "chain" }));
  }

  return { render: render, neighbour: neighbour, units: UNITS, num: num, pct: pct, uneven: UNEVEN, amount: amount,
           mpaUneven: MPA_UNEVEN, mpaPlaceholders: MPA_PLACEHOLDERS,
           facts: function () { return { zeroRows: facts.zeroRows, uneven: facts.uneven, boxed: facts.boxed,
                                         inTaxon: facts.inTaxon, height: facts.height, lead: facts.lead, thin: facts.thin,
                                         chains: facts.chains }; } };
})();
