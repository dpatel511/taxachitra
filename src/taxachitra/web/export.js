// Figure (SVG, PNG) and table (TSV) exports of the current sample, and the cross-sample TSV.
// The figure is a copy of the drawn icicle with every style resolved into the file, and a
// caption that carries what the page states around the chart. Report text enters the copy
// only as text nodes; XML serialisation escapes it.
var Export = (function () {
  "use strict";

  // Every TSV ends with a unit column, the same value on every row, so that its numbers are
  // never read without their unit and column names stay the same in every format.
  var HEADER = "taxid\tname\trank\tclade\tdirect\tpercent_of_total\tline\tunit";
  // Computed properties written into the figure, with the initial values left out.
  var PAINT = ["fill", "fill-opacity", "stroke", "stroke-width", "stroke-dasharray", "stroke-opacity", "opacity"];
  var FONT = ["font-size", "font-family", "font-weight", "paint-order"];
  var INITIAL = { "fill-opacity": "1", "stroke-opacity": "1", "opacity": "1", "paint-order": "normal" };
  var STYLED = { rect: PAINT, path: PAINT, text: PAINT.concat(FONT) };
  var MARKS = { "match-mark": "match", "more-mark": "more" };
  // Characters outside the XML 1.0 Char production (control characters, lone surrogates,
  // U+FFFE, U+FFFF). With the u flag a surrogate pair is one character and is kept.
  var NOT_XML = /[^\t\n\r\u0020-\uD7FF\uE000-\uFFFD\u{10000}-\u{10FFFF}]/gu;
  var CAPTION_PX = 12, CAPTION_LINE = 16, PAD = 8;

  function byId(id) { return document.getElementById(id); }

  // A computed url(...) reference may come back absolute; the figure keeps only its fragment.
  function localUrl(value) {
    return value.replace(/url\((["']?)[^)"']*#([^)"']+)\1\)/g, "url(#$2)");
  }

  function inline(from, to) {
    var props = STYLED[from.localName];
    if (!props) return;
    var cs = getComputedStyle(from), parts = [];
    props.forEach(function (p) {
      var v = cs.getPropertyValue(p);
      if (v && v !== INITIAL[p]) parts.push(p + ": " + localUrl(v));
    });
    to.setAttribute("style", parts.join("; "));
    if (from.localName === "text") fixLength(to, from.getComputedTextLength());
  }

  // A viewer may draw the text in another font. Fixing each line's length to its width here
  // keeps a wider font from running past a box edge, where the clip would cut off digits.
  function fixLength(text, width) {
    if (!(width > 0)) return;
    text.setAttribute("textLength", width.toFixed(2));
    text.setAttribute("lengthAdjust", "spacingAndGlyphs");
  }

  function clean(el) {
    var cls = el.getAttribute("class");
    if (cls && MARKS[cls]) el.setAttribute("data-mark", MARKS[cls]);
    if (el.localName !== "rect" && el.localName !== "path" && el.localName !== "text") el.removeAttribute("style");
    el.removeAttribute("class");
    el.removeAttribute("tabindex");
  }

  function sanitise(root) {
    var walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), t;
    while ((t = walk.nextNode())) t.data = t.data.replace(NOT_XML, "\uFFFD");
    root.querySelectorAll("*").forEach(function (el) {
      for (var i = 0; i < el.attributes.length; i++) {
        var a = el.attributes[i], v = a.value.replace(NOT_XML, "\uFFFD");
        if (v !== a.value) a.value = v;
      }
    });
  }

  // ---- caption --------------------------------------------------------------

  function plural(n, one, many) { return View.num(n) + " " + (n === 1 ? one : many); }

  // Warnings of the whole report by kind. Only clade mismatches have a mark in the chart, and
  // only where the row, or the shown row that holds a hidden row's counts, has a drawn box
  // (its own or a merged one): those boxes carry the warning outline.
  function warningSentence(st, s, tree) {
    var view = App.view(st.sampleIndex, st.mainOnly), boxed = View.facts().boxed;
    var uneven = 0, marked = 0, pctCol = 0, other = 0, groups = 0, beneath = 0;
    var mpa = App.data.format === "metaphlan";
    s.warnings.forEach(function (w) {
      if (w.code === "pct_mismatch") { pctCol++; return; }
      if (mpa && w.code === "missing_row") { groups++; return; }
      if (mpa && w.code === "no_rows_beneath") { beneath++; return; }
      if (w.code !== "clade_mismatch") { other++; return; }
      uneven++;
      var n = w.line === null ? null : tree.byLine[w.line];
      while (n && !view.byLine[n.line]) n = n.parent;
      if (n && boxed[n.line]) marked++;
    });
    var MARK = "marked by a dashed outline (and \"!\" where the label fits)", NOT = "on rows this figure does not draw";
    var parts = [];
    if (uneven) {
      var head = View.num(uneven) + " where the report does not add up";
      if (marked === uneven) parts.push(head + ", " + (uneven === 1 ? "" : "all ") + MARK);
      else if (!marked) parts.push(head + ", " + NOT);
      else parts.push(head + ": " + View.num(marked) + " " + MARK + ", " + View.num(uneven - marked) + " " + NOT);
    }
    if (pctCol) parts.push(plural(pctCol, "percentage-column mismatch", "percentage-column mismatches") +
                           " (not marked in the chart)");
    if (groups) parts.push(plural(groups, "group with no row in this file", "groups with no row in this file") +
                           " (dashed boxes labelled so, where drawn)");
    if (beneath) parts.push(plural(beneath, "row with nothing beneath it", "rows with nothing beneath them") +
                            " above the file's deepest rank (warning outline, where drawn)");
    if (other) parts.push(plural(other, "other warning", "other warnings") + " (not marked in the chart)");
    return "Warnings in the whole report: " + View.num(s.warnings.length) +
      " (listed in the HTML chart this figure was exported from). " + parts.join("; ") + ".";
  }

  function captionParagraphs(svg) {
    var st = App.state(), s = App.data.samples[st.sampleIndex], tree = App.tree(st.sampleIndex);
    var unit = View.units[App.data.format], facts = View.facts(), out = [];
    out.push("Sample: " + s.name);
    var mpa = App.data.format === "metaphlan";
    if (mpa) out.push("Values: " + unit + " as written in the file; sum of top-level rows " +
                      Model.format(s.total, s.scale) + "%. " + facts.height);
    else out.push("Total: " + View.num(s.total) + " " + unit + ". " + facts.height + (facts.lead ? " " + facts.lead : "") +
                  " Percentages are of the report total (clade count over the sum of the top-level rows).");
    var f = st.focusLine === null ? null : tree.byLine[st.focusLine];
    out.push("Focus: " + (f ? f.name + " (rank " + f.rank + ", taxid " + (f.taxid === null ? "none" : f.taxid) + ", " +
                              (f.placeholder ? "no row in this file" : "line " + f.fileLine) + ")"
                            : "all rows (top level)"));
    out.push(st.mainOnly ? "Main ranks only: " + plural(App.view(st.sampleIndex, true).hidden, "row", "rows") +
                           (App.data.format === "centrifuge" ? " with rank \"-\" hidden" : " at numbered ranks hidden")
                         : "All ranks shown");
    if (facts.thin) out.push(facts.thin);
    if (facts.chains) out.push(plural(facts.chains, "run of rows with the same value is", "runs of rows with the same value are") +
                               " drawn as one box (names joined by \u203a)");
    // The outlined box may be a chain's, which carries its last member's line; name the selected row.
    if (st.selectedLine !== null && svg.querySelector("g.selected[data-kind='taxon']")) {
      var n = tree.byLine[st.selectedLine];
      out.push("Selected (outlined): " + n.name + (n.placeholder ? " (no row in this file)" : " (line " + n.fileLine + ")"));
    }
    var marked = svg.querySelectorAll("g[data-match]").length;
    if (marked) out.push("Search \u201c" + st.search.trim() + "\u201d: " +
                         plural(marked, "box marked by a bar at its left edge", "boxes marked by a bar at their left edge"));
    if (s.warnings.length) out.push(warningSentence(st, s, tree));
    if (facts.zeroRows) out.push(plural(facts.zeroRows, "listed row has", "listed rows have") +
                                 (mpa ? " a value of 0 and no box." : " a count of 0 and no box."));
    if (facts.uneven) out.push(mpa ? View.mpaUneven : View.uneven);
    if (mpa && s.placeholders) out.push(View.mpaPlaceholders);
    return out;
  }

  // Greedy wrapping by measured width; a word longer than a line is broken between characters.
  // Widths are sums of per-character widths, so the work is linear in the text.
  function wrap(paragraphs, maxW, font) {
    var ctx = document.createElement("canvas").getContext("2d"), cache = {};
    ctx.font = font;
    function w(ch) {
      if (!(ch in cache)) cache[ch] = ctx.measureText(ch).width * 1.05;
      return cache[ch];
    }
    var lines = [];
    paragraphs.forEach(function (p) {
      var line = "", lw = 0;
      p.split(/(?= )/).forEach(function (word) {  // each piece keeps its leading space
        var chars = Array.from(word), ww = 0;
        chars.forEach(function (c) { ww += w(c); });
        if (line && lw + ww > maxW) { lines.push(line); line = ""; lw = 0; }
        if (lw + ww <= maxW) { line += word; lw += ww; return; }
        chars.forEach(function (c) {
          if (line && lw + w(c) > maxW) { lines.push(line); line = ""; lw = 0; }
          line += c; lw += w(c);
        });
      });
      lines.push(line);
    });
    return lines;
  }

  // ---- SVG ------------------------------------------------------------------

  function build() {
    var svg = byId("icicle");
    var active = document.activeElement, restore = active && svg.contains(active) ? active : null;
    if (restore) restore.blur();  // the figure has no keyboard focus ring
    var copy;
    try {
      copy = svg.cloneNode(true);
      var from = svg.querySelectorAll("*"), to = copy.querySelectorAll("*");
      for (var i = 0; i < from.length; i++) inline(from[i], to[i]);
    } finally {
      if (restore) restore.focus({ preventScroll: true });
    }
    copy.querySelectorAll("*").forEach(clean);
    clean(copy);
    var box = svg.viewBox.baseVal, W = box.width, H = box.height;
    var body = getComputedStyle(document.body), family = getComputedStyle(svg).fontFamily;
    var lines = wrap(captionParagraphs(svg), W - 2 * PAD, CAPTION_PX + "px " + family);
    var ctx = document.createElement("canvas").getContext("2d");
    ctx.font = CAPTION_PX + "px " + family;
    var total = H + 2 * PAD + lines.length * CAPTION_LINE;
    var ns = svg.namespaceURI;
    function el(tag, attrs) {
      var e = document.createElementNS(ns, tag);
      Object.keys(attrs).forEach(function (k) { e.setAttribute(k, attrs[k]); });
      return e;
    }
    copy.setAttribute("width", String(W));
    copy.setAttribute("height", String(total));
    copy.setAttribute("viewBox", "0 0 " + W + " " + total);
    copy.removeAttribute("id");
    copy.insertBefore(el("rect", { x: "0", y: "0", width: String(W), height: String(total),
                                   style: "fill: " + body.backgroundColor }), copy.firstChild);
    var cap = el("g", { id: "caption" });
    lines.forEach(function (text, k) {
      var t = el("text", { x: String(PAD), y: String(H + PAD + 12 + k * CAPTION_LINE),
                           style: "fill: " + body.color + "; font-size: " + CAPTION_PX + "px; font-family: " + family });
      t.textContent = text;
      fixLength(t, ctx.measureText(text).width);
      cap.appendChild(t);
    });
    copy.appendChild(cap);
    sanitise(copy);
    var text = new XMLSerializer().serializeToString(copy);
    if (!text) throw new Error("the browser wrote no SVG text");
    return { text: '<?xml version="1.0" encoding="UTF-8"?>\n' + text + "\n", width: W, height: total };
  }

  function svgText() { return build().text; }

  // Drawn from the SVG at twice its pixel size.
  function png() {
    return new Promise(function (resolve, reject) {
      var fig = build();
      var url = URL.createObjectURL(new Blob([fig.text], { type: "image/svg+xml" }));
      var img = new Image();
      img.onload = function () {
        URL.revokeObjectURL(url);
        try {
          var c = document.createElement("canvas");
          c.width = 2 * fig.width;
          c.height = 2 * fig.height;
          var ctx = c.getContext("2d");
          ctx.scale(2, 2);
          ctx.drawImage(img, 0, 0, fig.width, fig.height);
          c.toBlob(function (b) {
            if (b && b.size) resolve(b); else reject(new Error("the browser returned no PNG data"));
          }, "image/png");
        } catch (err) {
          reject(err);
        }
      };
      img.onerror = function () {
        URL.revokeObjectURL(url);
        reject(new Error("the browser could not draw the SVG"));
      };
      img.src = url;
    });
  }

  // ---- TSV ------------------------------------------------------------------

  // A tab, carriage return or newline would end a field or a row; each becomes a space.
  function cell(text) { return String(text).replace(/[\t\r\n]/g, " "); }

  // A name or sample name, as cell() writes it. A spreadsheet reads a cell that starts with =, +,
  // - or @ as a formula (OWASP, "CSV Injection"), so such a cell gets a ' before it. Rank codes
  // come from a fixed list, Centrifuge's "-" among them, and are written as they are.
  function nameCell(text) {
    var t = cell(text);
    return /^[=+\-@]/.test(t) ? "'" + t : t;
  }

  // Every report row of the current sample, in report order, whatever the page shows.
  function sampleTsv() {
    var i = App.state().sampleIndex, s = App.data.samples[i], out = [HEADER], unit = View.units[App.data.format];
    if (App.data.format === "metaphlan") return mpaSampleTsv(i);
    App.tree(i).order.forEach(function (n) {
      var p = Model.percent(n.clade, s.total);
      out.push([n.taxid, nameCell(n.name), cell(n.rank), n.clade, n.direct, p === null ? "NA" : p.toFixed(6), n.line,
                unit].join("\t"));
    });
    return out.join("\n") + "\n";
  }

  // Every taxid of every sample, in order of first listing, whatever the page shows. A flagged
  // taxid's name and rank hold its distinct values joined with "; ", in sample order. A taxid
  // a sample does not list is NA there, never 0; its percentage is NA too when the total is 0.
  // MetaPhlAn: every file row in report order, values as written; placeholders are not rows.
  function mpaSampleTsv(i) {
    var out = ["clade_name\trank\ttaxid\trelative_abundance\tline\tunit"], unit = View.units.metaphlan;
    App.tree(i).order.filter(function (n) { return !n.placeholder; })
      .sort(function (a, b) { return a.fileLine - b.fileLine; })
      .forEach(function (n) {
        out.push([nameCell(n.key), cell(n.rank), n.taxid === null ? "" : n.taxid, n.text, n.fileLine, unit].join("\t"));
      });
    return out.join("\n") + "\n";
  }

  // MetaPhlAn: one row per clade name; NA where a file does not list it or has no row for it.
  function mpaCrossTsv() {
    var head = ["clade_name", "rank", "flagged"], out = [];
    App.data.samples.forEach(function (s) { head.push(nameCell(s.name) + "_relative_abundance"); });
    head.push("unit");
    out.push(head.join("\t"));
    App.cross().forEach(function (r) {
      var row = [nameCell(r.key), cell(Model.distinct(r, "rank").join("; ")), r.flagged ? "yes" : "no"];
      r.per.forEach(function (p) { row.push(!p || p.placeholder ? "NA" : p.text); });
      row.push(View.units.metaphlan);
      out.push(row.join("\t"));
    });
    return out.join("\n") + "\n";
  }

  function crossTsv() {
    if (App.data.format === "metaphlan") return mpaCrossTsv();
    var samples = App.data.samples, head = ["taxid", "name", "rank", "flagged"], out = [];
    samples.forEach(function (s) {
      var n = nameCell(s.name);
      head.push(n + "_clade", n + "_direct", n + "_percent_of_total");
    });
    head.push("unit");
    out.push(head.join("\t"));
    App.cross().forEach(function (r) {
      var row = [r.taxid, nameCell(Model.distinct(r, "name").join("; ")), cell(Model.distinct(r, "rank").join("; ")),
                 r.flagged ? "yes" : "no"];
      r.per.forEach(function (p, i) {
        if (!p) { row.push("NA", "NA", "NA"); return; }
        var pct = Model.percent(p.clade, samples[i].total);
        row.push(p.clade, p.direct, pct === null ? "NA" : pct.toFixed(6));
      });
      row.push(View.units[App.data.format]);
      out.push(row.join("\t"));
    });
    return out.join("\n") + "\n";
  }

  // ---- saving -----------------------------------------------------------------

  // Only ASCII letters, digits, ".", "_" and "-"; never empty; no leading or trailing dot or dash.
  function safeName(text, fallback) {
    var s = String(text).replace(/[^A-Za-z0-9._-]+/g, "_").replace(/^[._-]+/, "").slice(0, 80).replace(/[._-]+$/, "");
    return s || fallback;
  }

  // The safe names of every sample, made distinct: a name shared by two samples gets each one's
  // number appended, again while any is still shared (a third sample may be named "a_b_1").
  // Each sample only ever appends its own number, so this ends.
  function sampleBases() {
    var bases = App.data.samples.map(function (s, i) { return safeName(s.name, "sample" + (i + 1)); }), shared = true;
    while (shared) {
      var seen = new Map();
      bases.forEach(function (b) { seen.set(b, (seen.get(b) || 0) + 1); });
      shared = false;
      bases = bases.map(function (b, i) {
        if (seen.get(b) < 2) return b;
        shared = true;
        return b + "_" + (i + 1);
      });
    }
    return bases;
  }

  function sampleBase() { return sampleBases()[App.state().sampleIndex]; }

  function status(text) { byId("export-status").textContent = text; }

  function save(blob, name) {
    if (!blob || !blob.size) throw new Error("nothing to save");
    var a = document.createElement("a"), url = URL.createObjectURL(blob);
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 60000);
    status("Saved " + name + " (where it goes is the browser's choice).");
  }

  // run(label, file name, make): make returns a Blob or a Promise of one. Failures are stated
  // beside the export buttons; nothing is saved.
  function run(label, name, make) {
    function fail(err) { status(label + " export failed: " + (err && err.message ? err.message : String(err)) + "."); }
    status("Preparing " + label + "\u2026");
    try {
      Promise.resolve(make()).then(function (blob) {
        try { save(blob, name); } catch (err) { fail(err); }
      }, fail);
    } catch (err) {
      fail(err);
    }
  }

  var KINDS = {
    svg: function () {
      run("SVG", sampleBase() + "_chart.svg", function () {
        return new Blob([svgText()], { type: "image/svg+xml" });
      });
    },
    png: function () { run("PNG", sampleBase() + "_chart.png", png); },
    tsv: function () {
      run("TSV", sampleBase() + "_table.tsv", function () {
        return new Blob([sampleTsv()], { type: "text/tab-separated-values" });
      });
    },
    "cross-tsv": function () {
      run("Cross-sample TSV", "cross_sample_table.tsv", function () {
        return new Blob([crossTsv()], { type: "text/tab-separated-values" });
      });
    }
  };

  function download(kind) { KINDS[kind](); }

  return { svg: svgText, png: png, sampleTsv: sampleTsv, crossTsv: crossTsv, cell: cell, safeName: safeName,
           run: run, save: save, download: download };
})();
