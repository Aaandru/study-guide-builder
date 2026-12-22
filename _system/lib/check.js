/* Renders every formula and text of a course and lists what the PDF or the app would show broken.
   Used by `guide.py validate`: window.CHECK holds [where, "tex" | "md", text]; the result goes into #out as JSON. */
(function () {
  "use strict";
  var bad = [], failed = [], draw = window.katex.renderToString;
  // The page shows an unknown command in red instead of failing, so every formula is first drawn in strict mode.
  window.katex.renderToString = function (tex, options) {
    try { draw(tex, { displayMode: options.displayMode, strict: "ignore" }); }
    catch (e) { failed.push(e.message); }
    var words = tex.replace(/\\(?:text|mathrm|mathbf|textbf|textit|operatorname)\s*\{[^}]*\}/g, " ").replace(/\\ /g, "").replace(/\\[a-zA-Z]+/g, " # ");
    if (/[A-Za-z]{3,}[,.]?\s+[A-Za-z]{2,}/.test(words)) failed.push("a sentence stands between two $ signs (write \\$ for a dollar sign): " + tex.slice(0, 60));
    return draw(tex, options);
  };
  function problem(message) { return /^a sentence/.test(message) ? message : "formula cannot be drawn: " + message.replace(/^(ParseError: )?KaTeX parse error: /, "").slice(0, 160); }
  window.CHECK.forEach(function (c) {
    var where = c[0], text = c[2];
    if (c[1] === "tex") {
      try { draw(text, { strict: "ignore" }); }
      catch (e) { bad.push([where, problem(e.message)]); }
      return;
    }
    var box = document.createElement("template");
    failed = [];
    box.innerHTML = window.MD.toHtml(text);
    failed.forEach(function (m) { bad.push([where, problem(m)]); });
    var root = box.content;
    root.querySelectorAll("code, .katex, .katex-error").forEach(function (el) { el.remove(); });
    // Text after a displayed formula stands outside its paragraph, so all the text is read, line by line.
    root.textContent.split("\n").forEach(function (t) {
      var m = /.{0,30}(\\(?:d?frac|text|sum|sqrt|times|cdot|approx|to)(?![a-z])|\*\*[^*\s][^*]*\*\*|\$[^$]*[\\_^][^$]*\$?).{0,40}/.exec(t);
      if (m) bad.push([where, "raw markup would be printed: " + m[0].trim()]);
    });
    root.querySelectorAll("p, li, td, th, h1, h2, h3, h4, h5, h6").forEach(function (el) {
      if (el.querySelector("p, li, td")) return;
      var t = el.textContent, first = el.tagName === "P" && el.parentNode.tagName === "BLOCKQUOTE" && el === el.parentNode.firstElementChild;
      if (/\[!\w+\]/.test(first ? t.replace(/^\s*\[!\w+\]/, "") : t)) bad.push([where, "a [!callout] marker would be printed: " + t.trim().slice(0, 80)]);
    });
  });
  document.getElementById("out").textContent = JSON.stringify(bad);
})();
