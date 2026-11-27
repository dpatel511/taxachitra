"use strict";
// Names and other report text are inserted only with textContent, never as markup.
(function () {
  var UNITS = { kraken2: "fragments", bracken: "count (Bracken estimate)" };
  var data = JSON.parse(document.getElementById("data").textContent);
  var app = document.getElementById("app");
  data.samples.forEach(function (s) {
    var p = document.createElement("p");
    p.textContent = s.name + ": total " + s.total + " " + UNITS[data.format];
    app.appendChild(p);
  });
})();
