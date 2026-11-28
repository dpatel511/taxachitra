// Header, icicle and details of the chart page. Report text (names, warning messages)
// reaches the page only through textContent and text nodes, never as markup.
// Every number shown is a report count or a percentage computed from report counts.
var View = (function () {
  "use strict";

  var UNITS = { kraken2: "fragments", bracken: "count (Bracken estimate)" };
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
  var facts = { zeroRows: 0, uneven: false, boxed: {}, height: "", lead: "" };
  var UNEVEN = "Where the report does not add up, a box is drawn tall enough to hold its direct count " +
    "and its children; its labels keep the report's numbers.";
  var HEIGHT = "Box height: clade count.";
  var ALL_ZERO = "Every count in this report is 0; the boxes have no height.";
  var FOCUS_ZERO = "The focused row and every row below it have a count of 0.";
  var TOTAL_ZERO = "The report total (the sum of the top-level rows) is 0, so no percentage of the total is computed.";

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

  // Colour key of every row in one pass in file order: the taxid of the phylum-level
  // (rank P) row on its lineage, else of its highest ancestor that is not a root-level
  // (R, R1, ...) or unclassified row. The hue depends only on that taxid.
  function colourKeys(tree) {
    var keys = colourCache.get(tree);
    if (keys) return keys;
    var phylum = {}, top = {};
    keys = {};
    tree.order.forEach(function (n) {
      var p = n.parent;
      phylum[n.line] = n.rank === "P" ? n.taxid : (p ? phylum[p.line] : null);
      var rootish = n.rank === "U" || n.rank.charAt(0) === "R";
      top[n.line] = p && top[p.line] !== null ? top[p.line] : (rootish ? null : n.taxid);
      keys[n.line] = phylum[n.line] !== null ? phylum[n.line] : top[n.line];
    });
    colourCache.set(tree, keys);
    return keys;
  }

  function hue(tree, line) {
    var key = colourKeys(tree)[line];
    if (key === null || key === undefined) return tree.byLine[line].rank === "U" ? UNCLASSIFIED : NEUTRAL;
    return PALETTE[(Math.imul(key, 0x9E3779B1) >>> 0) % PALETTE.length];
  }

  // ---- header -------------------------------------------------------------

  function renderHeader(state) {
    var data = App.data, s = data.samples[state.sampleIndex];
    var select = byId("sample-select");
    if (select.options.length !== data.samples.length) {
      clear(select);
      data.samples.forEach(function (x, i) { select.appendChild(html("option", x.name, { value: String(i) })); });
    }
    select.value = String(state.sampleIndex);
    var total = byId("total");
    total.textContent = num(s.total);
    total.setAttribute("data-value", String(s.total));
    byId("unit").textContent = unit();
    var unc = byId("unclassified");
    if (s.unclassified === null) {
      unc.textContent = "no unclassified row in this report";
      unc.removeAttribute("data-value");
    } else {
      unc.textContent = num(s.unclassified) + " " + unit() + ", " + pct(s.unclassified, s.total) + " of total";
      unc.setAttribute("data-value", String(s.unclassified));
    }
    var check = byId("check"), n = s.warnings.length;
    check.querySelector("summary").textContent = s.lines.used + " of " + s.lines.total + " lines used" +
      (s.lines.blank ? " (" + s.lines.blank + " blank)" : "") + ", " + n + (n === 1 ? " warning" : " warnings");
    var list = check.querySelector("ul");
    clear(list);
    s.warnings.forEach(function (w) { list.appendChild(html("li", "line " + w.line + ": " + w.message)); });
    if (!n) list.appendChild(html("li", "No warnings."));
    byId("sha256").textContent = s.sha256;
    byId("version").textContent = data.tool_version;
    byId("columns").value = String(state.columns);
    // The switch and the number of rows it hides in this sample (0 while it is off).
    byId("main-ranks").checked = state.mainOnly;
    var hidden = App.view(state.sampleIndex, true).hidden, count = byId("hidden-count");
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

  function mismatchLines(v) {
    var out = exceedLines(v);
    if (v.unaccounted) out.push("unaccounted: " + num(v.unaccounted));
    if (v.hiddenUnaccounted) out.push("unaccounted at hidden levels: " + num(v.hiddenUnaccounted));
    return out;
  }

  function isWarn(b, v) {
    if (b.kind === "taxon") return b.over > 0 || v.unaccounted > 0 || v.hiddenUnaccounted > 0;
    if (b.kind === "small") return b.over > 0 || b.unaccounted > 0;
    return b.kind === "unaccounted" || b.kind === "hidden-unaccounted";
  }

  // [short label, full title] of a box.
  function texts(b, v, total) {
    var u = unit(), mark = isWarn(b, v) ? "! " : "";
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
      var head = b.count + (b.count === 1 ? " smaller taxon: " : " smaller taxa: ") + num(b.value);
      var s = [head + " " + u + " under " + v.name + ", merged because each is under 2 px high"];
      var shown = b.lines.slice(0, 20).join(", ");
      s.push("report lines: " + shown + (b.lines.length > 20 ? " and " + (b.lines.length - 20) + " more" : ""));
      if (b.over || b.unaccounted) {
        var m = [];
        if (b.over) m.push(exceed(b.overDirect, "their clade", b.over));
        if (b.unaccounted) m.push("unaccounted: " + num(b.unaccounted));
        s.push("in these merged rows themselves" +
          (b.atHidden ? ", and in rows at hidden levels folded into them (not other rows further below): "
                      : " (not rows further below): ") + m.join("; "));
      }
      return [mark + head, s.join("\n"), null];
    }
    var label = {
      "direct": "direct: ", "hidden-direct": "at hidden levels: ",
      "unaccounted": "unaccounted: ", "hidden-unaccounted": "unaccounted at hidden levels: "
    }[b.kind] + num(b.value);
    var why = {
      "direct": "assigned to " + v.name + " itself, not to a row below it",
      "hidden-direct": "direct counts of rows at hidden levels under " + v.name,
      "unaccounted": "the clade count of " + v.name + " is above its direct count plus its children; the report does not add up here",
      "hidden-unaccounted": "rows at hidden levels under " + v.name + " have clade counts above their direct count plus children; the report does not add up here"
    }[b.kind];
    return [mark + label, label + " " + u + "\n" + why, null];
  }

  // Lines for a box whose direct count and children exceed it, here or at a hidden level.
  function exceedLines(v) {
    var out = [];
    if (v.over) out.push(exceed(v.overDirect, "this clade", v.over));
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

  function drawBox(b, v, tree, total, selected, zeroUnder, query) {
    var kind = b.kind, warn = isWarn(b, v);
    var match = query !== "" && kind === "taxon" && Tables.matches(v, query);
    var cls = "box " + kind + (REMAINDER[kind] ? " remainder" : "") + (warn ? " warn" : "") +
      (kind === "taxon" && b.line === selected ? " selected" : "") + (match ? " match" : "");
    var g = svgEl("g", { "data-line": String(b.line), "data-kind": kind, "data-value": String(b.value),
                         tabindex: "0", "class": cls });
    if (kind === "taxon" && b.over > 0) g.setAttribute("data-over", String(b.over));
    if (b.more) g.setAttribute("data-more", "true");
    if (match) g.setAttribute("data-match", "true");
    g.style.setProperty("--hue", kind === "small" ? SMALL : hue(tree, b.line));
    var t = texts(b, v, total);
    var zeros = kind === "taxon" ? zeroUnder[b.line] || 0 : 0;
    if (zeros) t[1] += "\n" + zeros + (zeros === 1 ? " row below it has" : " rows below it have") + " a count of 0 and no box";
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
    var frag = document.createDocumentFragment(), boxed = {};
    boxes.forEach(function (b) {
      if (!(b.h > 0)) return;
      drawn.push(b);
      if (b.kind === "taxon") boxed[b.line] = true;
      else if (b.kind === "small") b.lines.forEach(function (l) { boxed[l] = true; });
      frag.appendChild(drawBox(b, view.byLine[b.line], tree, s.total, state.selectedLine, zeroUnder, query));
    });
    svg.appendChild(frag);
    var uneven = s.warnings.some(function (w) { return w.code === "clade_mismatch"; });
    var zeroText = notDrawn ? " " + notDrawn + (notDrawn === 1 ? " listed row has" : " listed rows have") +
      " a count of 0 and no box." : "";
    // Drawn sizes, not the total, tell whether boxes have height: in a Bracken report a total of 0
    // can still have rows whose direct count is above 0. A focused box is drawn at full height.
    var shownSize = 0;
    if (focus) shownSize = focus.size;
    else view.roots.forEach(function (r) { shownSize += r.size; });
    var height = HEIGHT, lead = "", plain = shownSize > 0;
    if (!plain) height = focus ? FOCUS_ZERO : ALL_ZERO;
    else if (s.total === 0) lead = TOTAL_ZERO;
    var note = plain
      ? (lead ? lead + " " : "") + height + " Unit: " + unit() + "." + (uneven ? " " + UNEVEN : "") +
        zeroText + " Click a box, or press Enter on it, to zoom; arrow keys move between boxes."
      : height + zeroText;
    byId("icicle-note").textContent = note;
    facts = { zeroRows: notDrawn, uneven: plain && uneven, boxed: boxed, height: height, lead: lead };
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

  function renderDetails(state, tree, view) {
    var box = byId("details"), s = App.data.samples[state.sampleIndex], u = unit();
    clear(box);
    var n = state.selectedLine === null ? null : tree.byLine[state.selectedLine];
    if (!n) {
      box.appendChild(html("p", "Select a box to see its details."));
      return;
    }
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
      warns.forEach(function (w) { ul.appendChild(html("li", "line " + w.line + ": " + w.message)); });
      wd.appendChild(ul);
    }
    box.appendChild(dl);
  }

  // ---- entry points -------------------------------------------------------

  function render(state) {
    var tree = App.tree(state.sampleIndex), view = App.view(state.sampleIndex, state.mainOnly);
    var focus = state.focusLine === null ? null : view.byLine[state.focusLine] || null;
    renderHeader(state);
    renderBreadcrumb(view, focus);
    renderIcicle(state, tree, view, focus);
    renderDetails(state, tree, view);
  }

  return { render: render, neighbour: neighbour, units: UNITS, num: num, pct: pct, uneven: UNEVEN,
           facts: function () { return { zeroRows: facts.zeroRows, uneven: facts.uneven, boxed: facts.boxed,
                                         height: facts.height, lead: facts.lead }; } };
})();
