/* The pets, their clothes, their room and the small icons of the levels page, all drawn here as SVG.
   Nothing is loaded from outside and nothing is stored: game.js decides what is shown and when.

   Every pet stands in a 200 x 200 box: feet on y = 184, head around (100, 88), so hats, glasses and scarves fit all of them.
   Add a pet: draw it in PETS with the same parts and give it a level in game.js (KINDS). */
(function () {
  "use strict";
  function el(cx, cy, rx, ry, fill, extra) { return '<ellipse cx="' + cx + '" cy="' + cy + '" rx="' + rx + '" ry="' + ry + '" fill="' + fill + '"' + (extra || "") + "/>"; }
  function path(d, fill, extra) { return '<path d="' + d + '" fill="' + (fill || "none") + '"' + (extra || "") + "/>"; }
  function line(d, stroke, w) { return path(d, "none", ' stroke="' + stroke + '" stroke-width="' + w + '" stroke-linecap="round" stroke-linejoin="round"'); }
  function both(fn) { return fn(-1) + fn(1); }          // the same thing on the left and on the right
  function flip(inner) { return '<g transform="translate(200 0) scale(-1 1)">' + inner + "</g>"; }
  var INK = "#1d1722";

  // ---------- faces ----------
  // mood: "happy" | "ok" | "hungry" | "sleepy" | "cheer" | "oops"
  function eyes(mood, y, dx, r, lid) {
    return both(function (s) {
      var x = 100 + s * dx;
      if (mood === "cheer") return line("M" + (x - r) + " " + (y + 3) + "Q" + x + " " + (y - r - 3) + " " + (x + r) + " " + (y + 3), INK, 4.5);
      if (mood === "sleepy") return line("M" + (x - r) + " " + y + "Q" + x + " " + (y + r * 0.8) + " " + (x + r) + " " + y, INK, 4);
      return '<g class="p-eye">' + el(x, y, r, r * 1.12, INK) + el(x + r * 0.3, y - r * 0.42, r * 0.34, r * 0.34, "#fff") + el(x - r * 0.32, y + r * 0.4, r * 0.17, r * 0.17, "#fff", ' opacity=".75"') + "</g>" +
        (mood === "hungry" || mood === "oops" ? path("M" + (x - r - 3) + " " + (y - r * 1.5) + "h" + (2 * r + 6) + "v" + r * 0.75 + "q" + -(r + 3) + " " + (s * 1 + 3) + " " + -(2 * r + 6) + " 0z", lid) +
          line("M" + (x - s * (r + 1)) + " " + (y - r * 1.75) + "L" + (x + s * (r - 1)) + " " + (y - r * 1.25), INK, 3) : "");
    });
  }
  function mouth(mood, y, w) {
    if (mood === "cheer") return path("M" + (100 - w) + " " + y + "Q100 " + (y + w * 2.1) + " " + (100 + w) + " " + y + "Z", "#5b1526") + path("M" + (100 - w * 0.5) + " " + (y + w * 0.75) + "Q100 " + (y + w * 0.35) + " " + (100 + w * 0.5) + " " + (y + w * 0.75) + "Q100 " + (y + w * 1.25) + " " + (100 - w * 0.5) + " " + (y + w * 0.75) + "Z", "#f2788d");
    if (mood === "hungry" || mood === "oops") return line("M" + (100 - w * 0.6) + " " + (y + 5) + "Q100 " + (y - 1) + " " + (100 + w * 0.6) + " " + (y + 5), INK, 3.2);
    if (mood === "sleepy") return el(100, y + 3, 3.4, 4, "#5b1526");
    return line("M" + (100 - w) + " " + y + "Q" + (100 - w / 2) + " " + (y + 7) + " 100 " + y + "Q" + (100 + w / 2) + " " + (y + 7) + " " + (100 + w) + " " + y, INK, 3.2);
  }

  // ---------- pets: { back, body, head, front }, with `hat` and `face` saying where clothes sit ----------
  var PETS = {
    hamster: {
      hat: [0, 0, 1], face: 0,
      draw: function (m) {
        var F = "#c8823f", D = "#a9672b", C = "#ffecd0", P = "#f59aa3";
        return {
          back: "",
          body: el(100, 140, 55, 46, F) + el(100, 147, 38, 36, C) +
            both(function (s) { return el(100 + s * 27, 181, 17, 8, P) + line("M" + (100 + s * 22) + " 182v4M" + (100 + s * 31) + " 182v4", "#d87683", 2); }),
          head: both(function (s) { return '<g class="p-ear">' + el(100 + s * 41, 48, 17, 18, F) + el(100 + s * 41, 50, 10, 11, P) + "</g>"; }) +
            path("M100 40C140 40 156 66 157 94C158 122 134 134 100 134C66 134 42 122 43 94C44 66 60 40 100 40Z", F) +
            path("M91 41Q100 38 109 41Q108 62 100 72Q92 62 91 41Z", D) +
            '<g class="p-cheek">' + both(function (s) { return el(100 + s * 32, 109, 24, 20, C); }) + el(100, 108, 20, 16, C) + "</g>" +
            both(function (s) { return el(100 + s * 45, 106, 7, 4.5, "#f8b4ad", ' opacity=".9"') + line("M" + (100 + s * 34) + " 113l" + s * 17 + " 3M" + (100 + s * 34) + " 118l" + s * 15 + " 6", "#e3c096", 1.8); }) +
            eyes(m, 86, 25, 9.5, F) + path("M94 99Q100 95.500 106 99Q104 105 100 106Q96 105 94 99Z", "#e8717f") + mouth(m, 108, 9) +
            (m === "ok" || m === "happy" ? '<rect x="96" y="111.500" width="4" height="7" rx="1.200" fill="#fff"/><rect x="100.500" y="111.500" width="4" height="7" rx="1.200" fill="#fff"/>' : ""),
          front: both(function (s) { return '<g class="p-paw">' + el(100 + s * 17, 147, 10, 9, F) + el(100 + s * 14, 149, 7, 6, P) + "</g>"; }) + (m === "sleepy" ? "" : '<g class="p-snack">' + SEED(100, 146, 1) + "</g>")
        };
      }
    },
    owl: {
      hat: [0, 0, 1.05], face: 2,
      draw: function (m) {
        var F = "#7a66a6", D = "#5b4a83", C = "#efe3cf";
        return {
          back: "",
          body: both(function (s) { return el(100 + s * 17, 182, 12, 6, "#f0a22c"); }) + el(100, 138, 54, 47, F) + el(100, 148, 34, 34, C) +
            [[88, 142], [112, 142], [100, 152], [84, 160], [116, 160]].map(function (p) { return line("M" + (p[0] - 5) + " " + p[1] + "q5 6 10 0", "#c7b08c", 2.6); }).join(""),
          head: both(function (s) { return '<g class="p-ear">' + path("M" + (100 + s * 20) + " 50L" + (100 + s * 52) + " 24Q" + (100 + s * 60) + " 52 " + (100 + s * 48) + " 72Z", D) + "</g>"; }) +
            path("M100 40C142 40 156 64 156 90C156 118 134 132 100 132C66 132 44 118 44 90C44 64 58 40 100 40Z", F) +
            both(function (s) { return el(100 + s * 24, 89, 27, 27, C); }) + path("M84 46Q100 70 116 46Q100 38 84 46Z", D) +
            eyes(m, 88, 24, 12, C) +
            '<g class="p-beak">' + (m === "cheer" ? path("M90 101H110L100 124Z", "#c9741a") : "") + path("M89 99Q100 92 111 99L100 115Z", "#f6ae33") + "</g>",
          front: both(function (s) { return '<g class="p-paw">' + path("M" + (100 + s * 46) + " 118Q" + (100 + s * 66) + " 140 " + (100 + s * 50) + " 172Q" + (100 + s * 36) + " 150 " + (100 + s * 46) + " 118Z", D) + "</g>"; })
        };
      }
    },
    cat: {
      hat: [0, 1, 1], face: 0,
      draw: function (m) {
        var F = "#66738c", D = "#4c5870", C = "#f4f1ec", P = "#f2a0a8";
        return {
          back: '<g class="p-tail">' + line("M138 168C176 172 180 138 164 122", F, 14) + line("M168 134Q170 127 164 122", C, 14) + "</g>",
          body: el(100, 142, 44, 43, F) + el(100, 148, 26, 33, C) + both(function (s) { return el(100 + s * 20, 181, 15, 8, C); }),
          head: both(function (s) { return '<g class="p-ear">' + path("M" + (100 + s * 14) + " 48L" + (100 + s * 46) + " 18Q" + (100 + s * 58) + " 44 " + (100 + s * 52) + " 70Z", F) + path("M" + (100 + s * 26) + " 48L" + (100 + s * 43) + " 30Q" + (100 + s * 50) + " 46 " + (100 + s * 46) + " 60Z", P) + "</g>"; }) +
            path("M100 42C138 42 155 64 155 90C155 118 132 130 100 130C68 130 45 118 45 90C45 64 62 42 100 42Z", F) +
            line("M100 44v15M88 46v10M112 46v10", D, 5) + both(function (s) { return el(100 + s * 12, 111, 17, 13, C); }) +
            eyes(m, 87, 25, 10, F) + path("M93 100Q100 97 107 100Q104 107 100 107Q96 107 93 100Z", "#e8717f") + mouth(m, 109, 9) +
            both(function (s) { return line("M" + (100 + s * 33) + " 107l" + s * 25 + " -4M" + (100 + s * 33) + " 113l" + s * 24 + " 4", "#dfe3ea", 2); }),
          front: both(function (s) { return '<g class="p-paw">' + el(100 + s * 17, 160, 9, 14, F) + el(100 + s * 17, 169, 9, 7, C) + "</g>"; })
        };
      }
    },
    axolotl: {
      hat: [0, 2, 1], face: 3,
      draw: function (m) {
        var F = "#f8abc0", D = "#e0567f", C = "#ffdfe7";
        return {
          back: '<g class="p-tail">' + path("M130 160Q172 178 186 140Q190 116 170 116Q168 146 134 140Z", F) + path("M170 116Q190 114 186 140Q180 160 164 166Q180 142 170 116Z", D) + "</g>",
          body: el(100, 146, 41, 38, F) + el(100, 152, 26, 28, C) + both(function (s) { return path("M" + (100 + s * 26) + " 172q" + s * 20 + " 0 " + s * 22 + " 10q" + s * -18 + " 6 " + s * -30 + " 0z", F); }),
          head: both(function (s) {
              return '<g class="p-ear">' + [[-26, 34, 62], [-4, 42, 78], [16, 34, 94]].map(function (g) {
                return line("M" + (100 + s * 46) + " " + g[2] + "q" + s * 16 + " " + g[0] * 0.3 + " " + s * g[1] + " " + g[0], D, 9) + el(100 + s * (46 + g[1]), g[2] + g[0], 7, 7, "#f58aa8");
              }).join("") + "</g>";
            }) +
            path("M100 46C146 46 160 68 160 92C160 118 136 130 100 130C64 130 40 118 40 92C40 68 54 46 100 46Z", F) +
            [[78, 60], [92, 55], [122, 60]].map(function (p) { return el(p[0], p[1], 3, 2.4, D, ' opacity=".55"'); }).join("") +
            both(function (s) { return el(100 + s * 45, 104, 9, 5.5, "#f4809f", ' opacity=".7"'); }) +
            eyes(m, 90, 33, 8.5, F) + (m === "ok" || m === "happy" ? line("M82 106Q100 120 118 106", INK, 3.4) : mouth(m, 106, 11)),
          front: both(function (s) { return '<g class="p-paw">' + line("M" + (100 + s * 34) + " 138q" + s * 8 + " 10 " + s * -6 + " 18", F, 11) + "</g>"; })
        };
      }
    },
    dragon: {
      hat: [0, 1, 1], face: 0,
      draw: function (m) {
        var F = "#35a372", D = "#1f7d55", C = "#ffe39a", W = "#ff9a56";
        return {
          back: both(function (s) { return '<g class="p-paw">' + path("M" + (100 + s * 34) + " 132Q" + (100 + s * 60) + " 86 " + (100 + s * 92) + " 98Q" + (100 + s * 84) + " 112 " + (100 + s * 88) + " 126Q" + (100 + s * 74) + " 126 " + (100 + s * 70) + " 142Q" + (100 + s * 56) + " 138 " + (100 + s * 40) + " 156Z", W) + "</g>"; }) +
            '<g class="p-tail">' + line("M136 166Q166 180 176 158", F, 13) + path("M166 160L182 138L190 164Z", W) + "</g>",
          body: el(100, 144, 45, 41, F) + el(100, 150, 28, 33, C) + line("M80 142h40M78 154h44M82 166h36", "#eebf5e", 3) + both(function (s) { return el(100 + s * 24, 181, 16, 8, F) + el(100 + s * 24, 183, 10, 4, C); }),
          head: both(function (s) { return path("M" + (100 + s * 24) + " 50Q" + (100 + s * 30) + " 26 " + (100 + s * 46) + " 20Q" + (100 + s * 46) + " 42 " + (100 + s * 42) + " 60Z", C) + '<g class="p-ear">' + path("M" + (100 + s * 46) + " 78L" + (100 + s * 72) + " 66Q" + (100 + s * 70) + " 90 " + (100 + s * 50) + " 98Z", W) + "</g>"; }) +
            path("M100 42C138 42 153 62 153 86C153 118 132 132 100 132C68 132 47 118 47 86C47 62 62 42 100 42Z", F) +
            path("M92 43L100 27L108 43ZM90 56L100 42L110 56Z", W) + el(100, 111, 31, 19, C) + both(function (s) { return el(100 + s * 11, 102, 3, 3.4, D); }) +
            eyes(m, 82, 25, 10, F) + mouth(m, 112, 11) + (m === "ok" || m === "happy" ? path("M86 115l4 7l4 -6z", "#fff") + path("M114 115l-4 7l-4 -6z", "#fff") : ""),
          front: both(function (s) { return '<g class="p-paw">' + line("M" + (100 + s * 36) + " 138q" + s * 4 + " 10 " + s * -10 + " 14", D, 11) + "</g>"; })
        };
      }
    }
  };

  function SEED(x, y, k) {
    return '<g transform="translate(' + x + " " + y + ") scale(" + k + ')">' + path("M0 -13C9 -4 10 5 6 10Q0 15 -6 10C-10 5 -9 -4 0 -13Z", "#3b3a44") + line("M-3.500 -1Q-5 5 -2.500 9M3 -2Q5 4 3 9", "#f3ead9", 2) + "</g>";
  }

  // ---------- clothes: drawn on the hamster's head; `hat`/`face` above move them for the others ----------
  var WEAR = {
    beanie: { slot: "head", art: path("M60 56Q60 14 100 14Q140 14 140 56Z", "#2230e0") + line("M80 20Q76 36 77 50M100 15V50M120 20Q124 36 123 50", "#4b58f0", 4) + '<rect x="54" y="47" width="92" height="15" rx="7.500" fill="#ffd84a"/>' + el(100, 12, 9, 9, "#ffd84a") },
    tam: { slot: "head", art: el(100, 30, 48, 22, "#1f9d55") + el(100, 13, 6, 5, "#ffc928") + path("M56 36Q100 48 144 36L141 46Q100 57 59 46Z", "#d93a35") + path("M59 45Q100 57 141 45L139 53Q100 64 61 53Z", "#ffc928") + path("M61 52Q100 64 139 52L138 60Q100 70 62 60Z", "#1d1a20") },
    party: { slot: "head", art: path("M100 -10L126 50Q100 60 74 50Z", "#e0457b") + line("M90 18l22 8M83 34l36 12", "#ffd84a", 5) + el(100, -10, 8, 8, "#ffd84a") },
    chef: { slot: "head", art: path("M70 52V34Q48 32 54 14Q60 0 78 6Q90 -10 108 0Q126 -10 138 6Q152 18 138 30Q134 34 130 34V52Q100 60 70 52Z", "#ffffff", ' stroke="#d9d7e2" stroke-width="2"') + line("M86 36v10M100 37v11M114 36v10", "#d9d7e2", 2.5) },
    grad: { slot: "head", art: path("M66 34H134V54Q100 66 66 54Z", "#14197a") + path("M100 4L160 27L100 50L40 27Z", "#232b9c") + line("M100 27Q136 30 148 34V54", "#ffd84a", 3) + path("M143 53h10l2 14h-14z", "#ffd84a") },
    crown: { slot: "head", art: path("M62 54L56 14L80 32L100 6L120 32L144 14L138 54Q100 64 62 54Z", "#ffd84a", ' stroke="#e0a820" stroke-width="2.500" stroke-linejoin="round"') + el(100, 44, 6, 6, "#e0457b") + el(78, 44, 4, 4, "#2230e0") + el(122, 44, 4, 4, "#2230e0") },
    glasses: { slot: "face", art: '<g fill="#fff" fill-opacity=".22" stroke="#14197a" stroke-width="4.500"><circle cx="75" cy="87" r="17"/><circle cx="125" cy="87" r="17"/></g>' + line("M92 85Q100 80 108 85M58 84L47 80M142 84L153 80", "#14197a", 4.5) },
    shades: { slot: "face", art: path("M52 76H148V84Q146 106 126 106Q108 106 104 88Q100 84 96 88Q92 106 74 106Q54 106 52 84Z", "#17181a") + line("M64 84l9 12M116 84l9 12", "#5a5d66", 4) },
    scarf: { slot: "neck", art: path("M54 122Q100 146 146 122L148 136Q100 160 52 136Z", "#e0457b") + path("M118 140L138 136L144 172L124 175Z", "#c93369") + line("M126 172v7M133 171v7M140 170v7", "#c93369", 3) },
    bow: { slot: "neck", art: path("M100 136L72 123V151ZM100 136L128 123V151Z", "#2230e0") + el(100, 136, 7, 7.5, "#14197a") },
    medal: { slot: "neck", art: line("M66 126L100 156L134 126", "#2230e0", 7) + el(100, 162, 14, 14, "#ffd84a", ' stroke="#e0a820" stroke-width="2.500"') + path("M100 153l2.700 5.600l6.200 .9l-4.500 4.300l1.100 6.100l-5.500 -2.900l-5.500 2.900l1.100 -6.100l-4.500 -4.300l6.200 -.9z", "#fff") }
  };

  function petParts(kind, mood, wear) {
    var p = PETS[kind] || PETS.hamster, a = p.draw(mood || "ok"), hat = "", face = "", neck = "";
    Object.keys(wear || {}).forEach(function (slot) {
      var w = WEAR[wear[slot]];
      if (!w || w.slot !== slot) return;
      if (slot === "head") hat = '<g transform="translate(' + (100 + p.hat[0]) + " " + (50 + p.hat[1]) + ") scale(" + p.hat[2] + ') translate(-100 -50)">' + w.art + "</g>";
      if (slot === "face") face = '<g transform="translate(0 ' + p.face + ')">' + w.art + "</g>";
      if (slot === "neck") neck = w.art;
    });
    return el(100, 187, 52, 6, "#000", ' opacity=".12"') + '<g class="p-all">' + a.back + '<g class="p-body">' + a.body + "</g>" + neck +
      '<g class="p-head">' + a.head + face + hat + "</g>" + a.front + "</g>" +
      (mood === "sleepy" ? '<g class="p-zzz" font-family="inherit" font-weight="800" fill="#8f9bff"><text x="150" y="52" font-size="20">z</text><text x="164" y="34" font-size="15">z</text></g>' : "");
  }
  // label: what a screen reader says; leave it out where the text beside the picture says it already
  function pet(kind, mood, wear, label) {
    return '<svg class="pet pet-' + (mood || "ok") + '" viewBox="0 -22 200 218" ' + (label ? 'role="img" aria-label="' + label + '"' : 'aria-hidden="true"') + ">" + petParts(kind, mood, wear) + "</svg>";
  }
  function petFace(kind, mood, wear) { return '<svg class="pet-face" viewBox="26 6 148 148" aria-hidden="true">' + petParts(kind, mood, { head: (wear || {}).head, face: (wear || {}).face }) + "</svg>"; }
  function wearIcon(id) {
    var box = { beanie: "44 -4 112 76", tam: "44 0 112 76", party: "56 -24 88 90", chef: "42 -12 118 76", grad: "34 -4 132 80", crown: "48 -4 104 72", glasses: "42 58 116 58", shades: "46 60 108 60", scarf: "46 112 108 72", bow: "66 112 68 48", medal: "58 116 84 64" }[id];
    return '<svg viewBox="' + box + '" aria-hidden="true">' + WEAR[id].art + "</svg>";
  }

  // ---------- rooms ----------
  function stars(n, w, h) { var out = ""; for (var i = 0; i < n; i++) out += el((i * 137.5) % w, (i * 61.8) % h, 1 + (i % 3) * 0.6, 1 + (i % 3) * 0.6, "#fff", ' opacity="' + (0.45 + (i % 4) * 0.15) + '"'); return out; }
  var ROOMS = {
    study: '<rect width="480" height="300" fill="#dfe3ff"/><rect y="222" width="480" height="78" fill="#c98f5a"/><rect y="218" width="480" height="9" fill="#f7f8ff"/>' +
      '<rect x="40" y="36" width="104" height="112" rx="10" fill="#fff"/><rect x="48" y="44" width="88" height="96" rx="5" fill="#8fc7ff"/>' + el(110, 66, 13, 13, "#ffe07a") + path("M48 118Q70 98 92 116T136 108V140H48Z", "#7ccf94") + '<path d="M92 44V140M48 92H136" stroke="#fff" stroke-width="6"/>' +
      '<rect x="330" y="92" width="118" height="9" rx="4" fill="#a96f3f"/>' + [["#2230e0", 44], ["#ffd84a", 36], ["#e0457b", 48], ["#22a06b", 40], ["#7a5bd0", 46]].map(function (b, i) { return '<rect x="' + (340 + i * 16) + '" y="' + (92 - b[1]) + '" width="13" height="' + b[1] + '" rx="2" fill="' + b[0] + '"/>'; }).join(""),
    night: '<rect width="480" height="300" fill="#141a4f"/>' + stars(46, 480, 200) + el(392, 62, 30, 30, "#ffeeb0") + el(379, 54, 27, 27, "#141a4f") + path("M0 226Q110 176 240 214T480 200V300H0Z", "#242c78") + path("M0 246Q150 216 300 240T480 232V300H0Z", "#313a93"),
    meadow: '<rect width="480" height="300" fill="#bfe6ff"/>' + el(72, 60, 28, 28, "#ffe07a") + el(330, 60, 42, 14, "#fff") + el(358, 50, 28, 16, "#fff") + el(196, 88, 30, 10, "#fff") + path("M0 212Q120 156 250 204T480 184V300H0Z", "#8ed6a0") + path("M0 234Q160 204 320 230T480 222V300H0Z", "#5fbf7c") +
      [[50, 262, "#fff"], [104, 280, "#ffd84a"], [392, 268, "#f59aa3"], [440, 282, "#fff"], [350, 286, "#ffd84a"]].map(function (f) { return line("M" + f[0] + " " + f[1] + "v14", "#2f8a52", 3) + el(f[0], f[1], 6, 6, f[2]) + el(f[0], f[1], 2.4, 2.4, "#e0a820"); }).join(""),
    beach: '<rect width="480" height="300" fill="#ffd9b0"/>' + el(240, 128, 46, 46, "#ff9d5c") + '<rect y="130" width="480" height="96" fill="#3a9fd0"/>' + line("M30 156h60M150 170h80M300 152h70M400 176h50M60 196h90M260 200h60", "#8fd3ee", 4) + path("M0 220Q120 206 240 218T480 210V300H0Z", "#f6deab") +
      line("M424 226Q414 160 438 112", "#a96f3f", 11) + ["M438 112Q398 92 380 124", "M438 112Q420 74 386 80", "M438 112Q448 74 478 82", "M438 112Q470 104 478 136"].map(function (d) { return line(d, "#2f9e63", 12); }).join("")
  };
  var THINGS = {
    lamp: '<g transform="translate(0 4)">' + '<path d="M74 262V150" stroke="#14197a" stroke-width="7"/><path d="M48 156L60 112H88L100 156Z" fill="#ffd84a"/><rect x="50" y="258" width="48" height="8" rx="4" fill="#14197a"/></g>',
    plant: '<g>' + [[-24, -30], [-8, -48], [12, -46], [26, -26]].map(function (l) { return '<path d="M400 226Q' + (400 + l[0] * 0.2) + " " + (226 + l[1]) + " " + (400 + l[0] * 1.3) + " " + (226 + l[1] * 1.5) + "Q" + (400 + l[0] * 1.4) + " " + (226 + l[1] * 0.4) + ' 400 226Z" fill="#2f9e63"/>'; }).join("") + '<path d="M376 224H424L417 266H383Z" fill="#e2734a"/><rect x="372" y="218" width="56" height="11" rx="4" fill="#f0875d"/></g>',
    wheel: '<g><path d="M338 270L366 208L394 270" fill="none" stroke="#14197a" stroke-width="7" stroke-linecap="round"/><g class="p-wheel"><circle cx="366" cy="204" r="46" fill="none" stroke="#8f9bff" stroke-width="9"/><path d="M366 158V250M320 204H412M333 171L399 237M399 171L333 237" stroke="#b9c1ff" stroke-width="3.500"/></g><circle cx="366" cy="204" r="7" fill="#14197a"/></g>'
  };
  function room(id, things, kind, mood, wear, label) {
    return '<svg class="room" viewBox="0 0 480 300" preserveAspectRatio="xMidYMax slice" role="img" aria-label="' + label + '">' + (ROOMS[id] || ROOMS.study) +
      el(240, 270, 104, 17, "#000", ' opacity=".09"') + (things || []).map(function (t) { return THINGS[t] || ""; }).join("") +
      '<svg x="140" y="66" width="200" height="218" viewBox="0 -22 200 218" class="pet pet-' + mood + '" overflow="visible">' + petParts(kind, mood, wear) + "</svg></svg>";
  }
  function roomIcon(id) { return '<svg viewBox="0 0 480 300" preserveAspectRatio="xMidYMid slice" aria-hidden="true">' + ROOMS[id] + "</svg>"; }
  function thingIcon(id) { return '<svg viewBox="' + { lamp: "30 104 88 172", plant: "350 134 100 140", wheel: "310 150 112 128" }[id] + '" aria-hidden="true">' + THINGS[id] + "</svg>"; }

  // ---------- icons ----------
  function icon(inner, box) { return '<svg class="gi" viewBox="0 0 ' + (box || "24 24") + '" aria-hidden="true">' + inner + "</svg>"; }
  var STROKE = ' stroke="currentColor" stroke-width="2.400" stroke-linecap="round" stroke-linejoin="round"';
  var ICONS = {
    flame: icon(path("M12.500 1.500C13.500 6 19.500 8.500 19.500 15A7.500 7.500 0 0 1 4.500 15C4.500 11.500 6.500 9.500 7.800 7.500C8.500 9 9 9.800 10 10.300C10.300 7 10.800 4 12.500 1.500Z", "#ff8a2b") + path("M12.300 11.500C13 13.500 15.500 14.500 15.500 17.300A3.500 3.500 0 0 1 8.500 17.300C8.500 15 11.300 14 12.300 11.500Z", "#ffd84a")),
    flameOff: icon(path("M12.500 1.500C13.500 6 19.500 8.500 19.500 15A7.500 7.500 0 0 1 4.500 15C4.500 11.500 6.500 9.500 7.800 7.500C8.500 9 9 9.800 10 10.300C10.300 7 10.800 4 12.500 1.500Z", "currentColor", ' opacity=".28"')),
    seed: icon('<g transform="translate(12 11.500) scale(.8)">' + path("M0 -13C9 -4 10 5 6 10Q0 15 -6 10C-10 5 -9 -4 0 -13Z", "#5d5a6b") + line("M-3.500 -1Q-5 5 -2.500 9M3 -2Q5 4 3 9", "#f3ead9", 2) + "</g>"),
    star: icon(path("M12 2.500l2.900 6l6.600 .9l-4.800 4.600l1.200 6.500l-5.900 -3.200l-5.900 3.200l1.200 -6.500l-4.800 -4.600l6.600 -.9z", "currentColor")),
    book: icon(path("M12 6.500C10 4.800 7 4.500 3.500 4.500V18C7 18 10 18.300 12 20C14 18.300 17 18 20.500 18V4.500C17 4.500 14 4.800 12 6.500ZM12 6.500V20", "none", STROKE)),
    cards: icon(path("M8.500 8.500h11v12h-11zM4.500 15.500v-12h11", "none", STROKE)),
    talk: icon(path("M4 4.500h16v11.500h-9l-4.500 4v-4H4zM8.500 10.200h7", "none", STROKE)),
    crown: icon(path("M3.500 18.500L2.500 7L8 11L12 4.500L16 11L21.500 7L20.500 18.500Z", "currentColor")),
    check: icon(path("M4.500 12.500l5 5l10 -11", "none", ' stroke="currentColor" stroke-width="3.600" stroke-linecap="round" stroke-linejoin="round"')),
    chest: icon(path("M3 11V9a5 5 0 0 1 5 -5h8a5 5 0 0 1 5 5v2z", "#e2a03a") + '<rect x="3" y="11" width="18" height="9" rx="1.500" fill="#c17f24"/><rect x="10" y="9" width="4" height="6" rx="1" fill="#ffd84a"/>'),
    snow: icon(path("M12 2.500V21.500M3.800 7.200L20.200 16.800M3.800 16.800L20.200 7.200", "none", ' stroke="#5aa9f0" stroke-width="2.600" stroke-linecap="round"')),
    heart: icon(path("M12 20.500C5 15.500 2.500 12 2.500 8.500A4.800 4.800 0 0 1 12 7A4.800 4.800 0 0 1 21.500 8.500C21.500 12 19 15.500 12 20.500Z", "#f0567a")),
    carrot: icon(path("M4 21C5 14 9 9 13 8L16.500 11.500C15.500 15.500 10.500 19.500 4 21Z", "#f58a33") + path("M14 9C13 5 15 3 16 2.500C17 4 17 6 16.500 7C18 6 20.500 6.500 21.500 8C20 9.500 17.500 10.500 15.500 10.500Z", "#3aa564")),
    cookie: icon('<circle cx="12" cy="12" r="9.500" fill="#d59a56"/>' + [[8.5, 9], [14, 7.8], [15.5, 13.5], [9.5, 15], [12, 11.6]].map(function (c) { return '<circle cx="' + c[0] + '" cy="' + c[1] + '" r="1.500" fill="#6e4322"/>'; }).join(""))
  };

  window.StudyPets = { kinds: Object.keys(PETS), pet: pet, face: petFace, room: room, wear: WEAR, wearIcon: wearIcon, roomIcon: roomIcon, thingIcon: thingIcon, icons: ICONS };
})();
