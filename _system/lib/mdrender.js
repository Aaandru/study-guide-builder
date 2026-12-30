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

  /* A callout that starts right under another quoted line needs a break first, or its "[!type]" shows as text.
     So does a line right under a table, or it becomes a table row. */
  function splitCallouts(src) {
    var depth = function (l) { var m = /^[ \t]*((?:>[ \t]?)+)/.exec(l || ""); return m ? m[1].replace(/[^>]/g, "").length : 0; }, out = [];
    src.split("\n").forEach(function (line) {
      var prev = out[out.length - 1], d = depth(line);
      if (d && depth(prev) >= d && /^[ \t]*(?:>[ \t]?)+\[!\w+\]/.test(line)) out.push(/^[ \t]*/.exec(line)[0] + new Array(d).join("> "));
      else if (/^[ \t>]*\|.*\|[ \t]*$/.test(prev || "") && depth(prev) === d && /^[ \t>]*[^ \t>|]/.test(line) && line.indexOf("|") < 0) out.push(new Array(d + 1).join("> "));
      out.push(line);
    });
    return out.join("\n");
  }

  /* A course's text, or an AI's answer, may hold HTML. Only what a guide needs stays: anything that could run code, load
     something from the internet or pass for a part of the app is taken out. The formulas are put in afterwards. */
  var KEEP = " A ABBR B BLOCKQUOTE BR CAPTION CENTER CITE CODE COL COLGROUP DD DEL DETAILS DFN DIV DL DT EM FIGCAPTION FIGURE H1 H2 H3 H4 H5 H6 HR I IMG INPUT INS KBD LI MARK OL P PRE Q S SAMP SECTION SMALL SPAN STRONG SUB SUMMARY SUP TABLE TBODY TD TFOOT TH THEAD TR U UL VAR WBR ";
  var REMOVE = " APPLET AUDIO BASE CANVAS EMBED FRAME FRAMESET IFRAME LINK META NOEMBED NOFRAMES NOSCRIPT OBJECT PLAINTEXT SCRIPT SELECT STYLE TEMPLATE TEXTAREA TITLE VIDEO XMP ";
  var ATTRS = " align alt checked class colspan href open rowspan span src start title type ";
  function safeUrl(url, picture) {
    var u = String(url).replace(/[\u0000-\u0020\u007f-\u00a0\u200b-\u200f\u2028-\u202e\ufeff]/g, "");
    if (/^[a-z][a-z0-9+.\-]*:/i.test(u)) return picture ? /^data:image\/(png|jpe?g|gif|webp);base64,/i.test(u) : /^(https?|mailto):/i.test(u);
    return u.indexOf(":") < 0 || /^[^:]*[\/?#]/.test(u) ? !/^[\/\\]{2}/.test(u) : false;     // "//host" and "\\\\host" are other computers
  }
  function safeHtml(html) {
    var body = new DOMParser().parseFromString("<body>" + html, "text/html").body;      // in a page of its own, where nothing runs or loads
    (function clean(parent) {
      Array.prototype.slice.call(parent.childNodes).forEach(function (el) {
        if (el.nodeType === 3) return;
        var tag = " " + el.nodeName + " ";
        if (el.nodeType !== 1 || el.namespaceURI !== "http://www.w3.org/1999/xhtml" || REMOVE.indexOf(tag) >= 0) return el.remove();
        clean(el);
        if (KEEP.indexOf(tag) < 0) return el.replaceWith.apply(el, Array.prototype.slice.call(el.childNodes));
        Array.prototype.slice.call(el.attributes).forEach(function (a) {
          var ok = ATTRS.indexOf(" " + a.name + " ") >= 0 && a.value.indexOf("@@MATH") < 0;
          if (a.name === "class") ok = ok && /^language-[\w+#.\-]+$/.test(a.value);
          if (a.name === "href") ok = ok && el.nodeName === "A" && safeUrl(a.value, false);
          if (a.name === "src") ok = ok && el.nodeName === "IMG" && (safeUrl(a.value, true) || /^https?:/i.test(a.value));
          if (!ok) el.removeAttribute(a.name);
        });
        if (el.nodeName === "INPUT") { if (el.getAttribute("type") !== "checkbox") return el.remove(); el.setAttribute("disabled", ""); }
        if (el.nodeName === "A") el.setAttribute("rel", "noopener noreferrer");
        if (el.nodeName === "IMG" && /^https?:/i.test(el.getAttribute("src") || "")) {     // a picture from the internet becomes a link to it
          var a = el.ownerDocument.createElement("a");
          a.href = el.getAttribute("src"); a.rel = "noopener noreferrer"; a.textContent = el.getAttribute("alt") || a.href;
          el.replaceWith(a);
        }
      });
    })(body);
    return body.innerHTML;
  }

  /* Protect code first (so $ in R code such as df$col is not read as math), then math, then run marked. */
  function toHtml(src) {
    var code = [], math = [];
    src = splitCallouts(String(src || "").replace(/\r\n/g, "\n"));
    // Inside a formula, `code` and **bold** are not LaTeX: keep only their text.
    function plain(tex) {
      return tex.replace(/\u0000C(\d+)\u0000/g, function (m, i) { return code[+i].replace(/^`+|`+$/g, "").replace(/([%#&_])/g, "\\$1"); }).replace(/\*\*([^*\n]+?)\*\*/g, "$1");
    }
    src = src.replace(/```[\s\S]*?```/g, function (m) { code.push(m); return "\u0000C" + (code.length - 1) + "\u0000"; });
    src = src.replace(/`[^`\n]+`/g, function (m) { code.push(m); return "\u0000C" + (code.length - 1) + "\u0000"; });
    src = src.replace(/\$\$([\s\S]+?)\$\$/g, function (m, tex) {
      var cleaned = tex.replace(/\n[ \t]*>[ \t]?/g, "\n");
      math.push([plain(cleaned), true]);
      return "@@MATH" + (math.length - 1) + "@@";
    });
    src = src.replace(/(^|[^\\$])\$((?:\\.|[^$\\\n])+?)\$/g, function (m, pre, tex) { math.push([plain(tex), false]); return pre + "@@MATH" + (math.length - 1) + "@@"; });
    // A bare "<" or ">" in prose (e.g. "NPV < 0") can make marked swallow the text up to a later ">" as HTML
    // and break **bold**. Escape comparison signs that are not tags and not blockquote markers.
    src = src.replace(/<(?![a-zA-Z\/!])/g, "&lt;");
    src = src.replace(/([^\s>])([ \t]*)>(?=[\s\d])/g, function (m, a, sp, offset, full) {
      var lineStart = full.lastIndexOf("\n", offset) + 1;
      var before = full.slice(lineStart, offset + a.length + sp.length);
      if (/<[a-zA-Z\/][^>\n]*$/.test(before)) return m;
      return a + sp + "&gt;";
    });
    // "sigma*h and sigma*k" is a product, not italics
    src = src.replace(/([A-Za-z0-9)\]}])\*(?=[A-Za-z0-9(\[])/g, "$1\\*");
    src = src.replace(/\u0000C(\d+)\u0000/g, function (m, i) { return code[+i]; });
    // breaks: true matches Obsidian, where a single line break starts a new line
    var html = safeHtml(window.marked.parse(src, { gfm: true, breaks: true }));
    html = html.replace(/@@MATH(\d+)@@/g, function (m, i) {
      var item = math[+i];
      if (!item) return m;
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
      var m = /^\s*\[!(\w+)\]([-+]?)[ \t]*/.exec(first.textContent);
      if (!m || !first.firstChild || first.firstChild.nodeType !== 3 || first.firstChild.data.length < m[0].length) continue;
      var type = m[1].toLowerCase(), folded = m[2] === "-";
      // The title is the whole first line, formulas and bold text included.
      var t = document.createElement("div");
      t.className = "callout-title";
      first.firstChild.data = first.firstChild.data.slice(m[0].length);
      while (first.firstChild && first.firstChild.nodeName !== "BR") t.appendChild(first.firstChild);
      if (first.firstChild) first.firstChild.remove();
      if (!t.textContent.trim()) t.textContent = type.charAt(0).toUpperCase() + type.slice(1);
      if (!first.innerHTML.trim()) first.remove();
      var div = document.createElement("div");
      div.className = "callout callout-" + type + (folded ? " callout-folded" : "");
      div.setAttribute("data-type", type);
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
