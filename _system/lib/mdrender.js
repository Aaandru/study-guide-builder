/* Markdown + KaTeX + Obsidian-callout renderer, shared by the PDF export and the practice app.
   Needs marked (window.marked) and KaTeX (window.katex) loaded first. */
(function () {
  "use strict";

  function renderMath(tex, display) {
    try {
      return window.katex.renderToString(tex, { displayMode: display, throwOnError: false, strict: "ignore" });
    } catch (e) {
      return '<code class="math-error">' + escapeHtml(tex) + "</code>";
    }
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  /* Protect code first (so $ in R code such as df$col is not read as math), then math, then run marked. */
  function toHtml(src) {
    var code = [], math = [];
    src = String(src || "");
    src = src.replace(/```[\s\S]*?```/g, function (m) { code.push(m); return "\u0000C" + (code.length - 1) + "\u0000"; });
    src = src.replace(/`[^`\n]+`/g, function (m) { code.push(m); return "\u0000C" + (code.length - 1) + "\u0000"; });
    src = src.replace(/\$\$([\s\S]+?)\$\$/g, function (m, tex) {
      var cleaned = tex.replace(/\n[ \t]*>[ \t]?/g, "\n");
      math.push([cleaned, true]);
      return "@@MATH" + (math.length - 1) + "@@";
    });
    src = src.replace(/(^|[^\\$])\$([^$\n]+?)\$/g, function (m, pre, tex) { math.push([tex, false]); return pre + "@@MATH" + (math.length - 1) + "@@"; });
    // A bare "<" or ">" in prose (e.g. "NPV < 0") can make marked swallow the text up to a later ">" as HTML
    // and break **bold**. Escape comparison signs that are not tags and not blockquote markers.
    src = src.replace(/<(?![a-zA-Z\/!])/g, "&lt;");
    src = src.replace(/([^\s>])([ \t]*)>(?=[\s\d])/g, function (m, a, sp, offset, full) {
      var lineStart = full.lastIndexOf("\n", offset) + 1;
      var before = full.slice(lineStart, offset + a.length + sp.length);
      if (/<[a-zA-Z\/][^>\n]*$/.test(before)) return m;
      return a + sp + "&gt;";
    });
    src = src.replace(/\u0000C(\d+)\u0000/g, function (m, i) { return code[+i]; });
    // breaks: true matches Obsidian, where a single line break starts a new line
    var html = window.marked.parse(src, { gfm: true, breaks: true });
    html = html.replace(/@@MATH(\d+)@@/g, function (m, i) {
      var item = math[+i];
      return item[1] ? '<div class="math-display">' + renderMath(item[0], true) + "</div>" : renderMath(item[0], false);
    });
    html = html.replace(/<p>\s*(<div class="math-display">[\s\S]*?<\/div>)\s*<\/p>/g, "$1");
    return html;
  }

  /* Turn Obsidian callouts (> [!type]- Title) into <div class="callout"> blocks. */
  function convertCallouts(root) {
    var quotes = root.querySelectorAll("blockquote");
    for (var q = quotes.length - 1; q >= 0; q--) {
      var bq = quotes[q];
      var first = bq.firstElementChild;
      if (!first) continue;
      var m = first.innerHTML.match(/^\s*\[!(\w+)\]([-+]?)[ \t]*([^\n<]*)(?:\n|<br\s*\/?>)?/);
      if (!m) continue;
      var type = m[1].toLowerCase(), folded = m[2] === "-", title = m[3].trim();
      first.innerHTML = first.innerHTML.slice(m[0].length);
      if (!first.innerHTML.trim()) first.remove();
      var div = document.createElement("div");
      div.className = "callout callout-" + type + (folded ? " callout-folded" : "");
      div.setAttribute("data-type", type);
      var t = document.createElement("div");
      t.className = "callout-title";
      t.textContent = title || type.charAt(0).toUpperCase() + type.slice(1);
      var body = document.createElement("div");
      body.className = "callout-body";
      while (bq.firstChild) body.appendChild(bq.firstChild);
      div.appendChild(t);
      div.appendChild(body);
      bq.replaceWith(div);
    }
  }

  function render(src, target) {
    target.innerHTML = toHtml(src);
    convertCallouts(target);
    return target;
  }

  window.MD = { toHtml: toHtml, render: render, renderMath: renderMath, escapeHtml: escapeHtml, convertCallouts: convertCallouts };
})();
