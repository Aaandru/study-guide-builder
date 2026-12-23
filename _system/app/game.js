/* Levels, streak, quests and the pet of the practice app.
   app.js owns the questions, the scoring and what is saved; it tells this file what the student did (onEvent, onTest, onRead)
   and draws the pieces it returns (homeCard, header, settingsCard, views). The drawings are in pets.js, the styles in game.css.

   What is saved, and where:
   - with each course's progress: days  {"2026-12-23": {xp, n, right, cards, talks, tests, levels, perfect, best}}
                                  path  {"C01:L1": {best, attempts, last}}          the best first-try score of each level
                                  awards {"<id>": {t, seeds}}                       things that are given only once
   - with the settings, shared by all courses: pet:* (kind, names, clothes, food …), quests, goal, game. Everything bought is a
                                  setting of its own: pet:own:<item>, pet:food:<window>, pet:fz:<window>, pet:froze:<day>
   XP, level and streak are always worked out from `days` of all courses, so nothing can get out of step.
   Points reward effort, never a grade the student gives themselves: a card is worth the same whether it was "Again" or "Easy". */
(function () {
  "use strict";
  var P = window.StudyPets, I = P.icons;
  var STREAK_XP = 20;            // a day counts for the streak from here on (two right answers, or ten cards)
  var GOALS = [30, 60, 120, 200], PASS = 80, DAY = 86400000;
  var KINDS = [["hamster", "Hamster", 1, "Pip"], ["owl", "Owl", 5, "Hoot"], ["cat", "Cat", 10, "Mochi"], ["axolotl", "Axolotl", 15, "Axel"], ["dragon", "Dragon", 25, "Ember"]];
  var FOOD = [["seed", "Sunflower seed", 5, 20], ["carrot", "Carrot", 10, 45], ["cookie", "Cookie", 20, 100]];
  var SHOP = [   // id, name, seeds, slot
    ["beanie", "Beanie", 40, "head"], ["party", "Party hat", 60, "head"], ["tam", "Knitted tam", 80, "head"], ["chef", "Chef hat", 90, "head"], ["grad", "Graduation cap", 150, "head"], ["crown", "Crown", 400, "head"],
    ["glasses", "Reading glasses", 50, "face"], ["shades", "Sunglasses", 90, "face"], ["scarf", "Scarf", 40, "neck"], ["bow", "Bow tie", 60, "neck"], ["medal", "Medal", 200, "neck"],
    ["plant", "Plant", 40, "thing"], ["lamp", "Lamp", 60, "thing"], ["wheel", "Hamster wheel", 120, "thing"],
    ["meadow", "Meadow", 100, "room"], ["night", "Night sky", 120, "room"], ["beach", "Beach", 160, "room"]];
  var FREEZE = 60, MAX_FREEZE = 2;
  var WINDOW = Date.now().toString(36) + Math.random().toString(36).slice(2, 5);   // names this window's purchases
  var HUES = ["#2230e0", "#0b8276", "#7a3fd0", "#c2410c", "#b0246a"];

  // A saved number, whatever a damaged or hand-edited file holds.
  function num(x) { x = typeof x === "number" ? x : 0; return x > 0 ? Math.min(x, 1e6) : 0; }

  // ---------- points ----------
  // `before` is how often the same thing was already done that day, so repeating one question is not a way to collect points.
  function worth(kind, ok, before) {
    if (kind === "mcq" || kind === "drill") return ok ? (before ? 3 : 10) : (before ? 0 : 2);
    if (kind === "relearn") return before > 1 ? 0 : ok ? 3 : 1;
    if (kind === "recall") return before > 1 ? 0 : 2 - before;
    if (kind === "feynman") return before ? 0 : 20;
    if (kind === "formula") return before ? 0 : 3;
    if (kind === "symbol") return before > 3 ? 0 : 2;
    return 0;
  }
  function addTo(day, kind, ok, xp) {
    function plus(k, n) { if (n) day[k] = num(day[k]) + n; }
    plus("xp", xp);
    if (kind === "mcq" || kind === "drill") { plus("n", 1); if (ok) plus("right", 1); }
    if (kind === "recall") plus("cards", 1);
    if (kind === "feynman") plus("talks", 1);
  }
  function keyOf(ms) {
    var d = new Date(ms);
    return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
  }
  function dayBefore(key, n) { var p = key.split("-").map(Number); return keyOf(new Date(p[0], p[1] - 1, p[2] - (n || 1), 12).getTime()); }
  // Progress from before this feature existed: its answer log already says what was done on which day.
  function daysFromLog(log) {
    var days = {}, seen = {};
    (log || []).forEach(function (e) {
      if (!e || !(Math.abs(e.t) < 8e15)) return;
      var d = keyOf(e.t), k = d + "|" + e.kind + "|" + e.id, before = seen[k] || 0;
      seen[k] = before + 1;
      addTo(days[d] = days[d] || {}, e.kind, !!e.ok, worth(e.kind, !!e.ok, before));
    });
    return days;
  }
  function xpFor(level) { return 10 * (level - 1) * (level + 4); }   // all XP needed to be on this level: 60, 140, 240, 360 …
  function levelOf(xp) { var l = 1; while (xpFor(l + 1) <= xp) l++; return l; }

  function start(A) {
    var esc = A.esc, combo = 0, gained = 0, timer = null, lesson = null, celebrate = null, openNode = null, memo = {};
    function on() { return A.settings().game !== false; }

    // ---------- all courses together ----------
    function daysOf(s, name) {
      if (A.isObj(s.days)) return s.days;
      var n = (s.log || []).length, m = memo["log:" + name];
      if (!m || m.n !== n) m = memo["log:" + name] = { n: n, days: daysFromLog(s.log) };
      return m.days;
    }
    function states() {
      var out = [[A.course().course, A.state()]], mine = A.course().course;
      if (A.desktop) {
        Object.keys(A.desktop.states || {}).forEach(function (c) { if (c !== mine && A.isObj(A.desktop.states[c])) out.push([c, A.desktop.states[c]]); });
        return out;
      }
      try {
        for (var i = 0; i < localStorage.length; i++) {
          var k = localStorage.key(i), c = k.replace(/^studyapp:v1:/, "");
          if (c === k || c === mine || /^(settings|theme|hubcourse)$|:(damaged|before)$/.test(c)) continue;
          var raw = localStorage.getItem(k), m = memo[k];
          if (!m || m.raw !== raw) m = memo[k] = { raw: raw, state: A.parseJson(raw) };
          if (A.isObj(m.state)) out.push([c, m.state]);
        }
      } catch (e) {}
      return out;
    }
    function totals() {
      var t = { xp: 0, days: {}, awards: {}, given: 0, levels: 0, bosses: 0, read: 0, right: 0, cards: 0, talks: 0, tests: 0, perfect: 0, best: 0 };
      states().forEach(function (x) {
        var s = x[1], days = daysOf(s, x[0]);
        Object.keys(days).forEach(function (d) {
          var from = days[d], to = t.days[d] = t.days[d] || {};
          if (!A.isObj(from)) return;
          Object.keys(from).forEach(function (k) { to[k] = k === "best" ? Math.max(to[k] || 0, num(from[k])) : (to[k] || 0) + num(from[k]); });
        });
        Object.keys(s.awards || {}).forEach(function (id) { t.awards[id] = 1; t.given += num((s.awards[id] || {}).seeds); });
        Object.keys(s.path || {}).forEach(function (id) { if (/:boss$/.test(id)) { if ((s.path[id] || {}).best >= PASS) t.bosses++; } else t.levels++; });
        Object.keys(s.completedUnits || {}).forEach(function (u) { if (s.completedUnits[u]) t.read++; });
      });
      Object.keys(t.days).forEach(function (d) {
        var x = t.days[d];
        ["xp", "right", "cards", "talks", "tests", "perfect"].forEach(function (k) { t[k] += x[k] || 0; });
        t.best = Math.max(t.best, x.best || 0);
      });
      t.level = levelOf(t.xp);
      t.today = t.days[A.today()] || {};
      t.earned = Math.floor(t.xp / 5) + (t.level - 1) * 20 + t.given;
      return t;
    }
    function goal() { return +A.settings().goal || 60; }

    // ---------- the pet, saved with the settings ----------
    function pet() {
      var p = { kind: "hamster", names: {}, owned: {}, wear: {}, room: "study", things: [], fed: 70, fedAt: Date.now(), spent: 0, freezes: 0, frozen: {}, level: 0, met: false }, set = A.settings();
      Object.keys(p).forEach(function (k) {   // a damaged part starts from its default
        var v = set["pet:" + k], d = p[k];
        if (typeof d === "number" ? typeof v === "number" && v >= 0 : Array.isArray(d) ? Array.isArray(v) : typeof d === "object" ? A.isObj(v) : typeof v === typeof d) p[k] = v;
      });
      function sold(id, slot) { return SHOP.some(function (x) { return x[0] === id && x[3] === slot; }); }
      if (P.kinds.indexOf(p.kind) < 0) p.kind = "hamster";
      if (!sold(p.room, "room")) p.room = "study";
      p.things = p.things.filter(function (id) { return sold(id, "thing"); });
      // What was bought: the older totals plus one setting per item, and per window for food and streak freezes.
      var bought = 0;
      p.freezes = typeof set["pet:freezes"] === "number" ? set["pet:freezes"] : 0;
      p.owned = Object.assign({}, p.owned); p.frozen = Object.assign({}, p.frozen);
      SHOP.forEach(function (x) { if (set["pet:own:" + x[0]]) { p.owned[x[0]] = 1; bought += x[2]; } });
      Object.keys(set).forEach(function (k) {
        if (k.indexOf("pet:food:") === 0) bought += num(set[k]);
        else if (k.indexOf("pet:fz:") === 0) { bought += FREEZE * num(set[k]); p.freezes += num(set[k]); }
        else if (k.indexOf("pet:froze:") === 0 && set[k]) { p.frozen[k.slice(10)] = 1; p.freezes--; }
      });
      p.spent = Math.max(0, p.spent + bought - num(set["pet:off"]));
      p.freezes = Math.max(0, Math.min(MAX_FREEZE, p.freezes));
      p.wear = Object.keys(p.wear).reduce(function (w, slot) { if (sold(p.wear[slot], slot)) w[slot] = p.wear[slot]; return w; }, {});
      return p;
    }
    // Each part is a setting of its own ("pet:wear", "pet:spent" …), so a second open window cannot undo what this one saved.
    function setPet(changes) {
      var set = A.settings();
      Object.keys(changes).forEach(function (k) { set["pet:" + k] = changes[k]; });
      A.saveSettings();
    }
    function setSpent(n) {   // makes the seeds spent come to n without touching the single purchases
      var set = A.settings(), now = pet().spent;
      if (now > n) setPet({ off: num(set["pet:off"]) + now - n });
      else if (now < n) setPet({ spent: num(set["pet:spent"]) + n - now });
    }
    function takePet(p) {   // from an imported file: the pet that was used longer stays
      if (!A.isObj(p) || num(p.spent) <= pet().spent) return;
      var mine = pet(), ch = {}, set = A.settings();
      ["kind", "names", "wear", "room", "things", "fed", "fedAt", "level", "met"].forEach(function (k) { if (typeof p[k] === typeof mine[k] && Array.isArray(p[k]) === Array.isArray(mine[k])) ch[k] = p[k]; });
      if (A.isObj(p.owned)) ch.owned = Object.assign({}, A.isObj(set["pet:owned"]) ? set["pet:owned"] : {}, p.owned);
      if (A.isObj(p.frozen)) ch.frozen = Object.assign({}, A.isObj(set["pet:frozen"]) ? set["pet:frozen"] : {}, p.frozen);
      ch.freezes = (typeof set["pet:freezes"] === "number" ? set["pet:freezes"] : 0) + num(p.freezes) - mine.freezes;
      setPet(ch); setSpent(num(p.spent));
    }
    function petName(p) { return typeof p.names[p.kind] === "string" && p.names[p.kind] || KINDS.filter(function (k) { return k[0] === p.kind; })[0][3]; }
    function seeds(t) {
      var p = pet();
      if (p.spent > t.earned) { setSpent(t.earned); return 0; }   // progress was reset: start again from zero, not from a debt
      return t.earned - p.spent;
    }
    function fullness(p) { return Math.max(0, Math.min(100, p.fed - Math.max(0, Date.now() - p.fedAt) / 3600000 * 1.4)); }   // full to empty in three days
    function mood(t, p) {
      var h = new Date().getHours();
      if (fullness(p) < 25) return "hungry";
      if ((h >= 23 || h < 6) && !(t.today.xp > 0)) return "sleepy";
      return (t.today.xp || 0) >= goal() ? "happy" : "ok";
    }

    // ---------- streak ----------
    function active(t, d) { return ((t.days[d] || {}).xp || 0) >= STREAK_XP; }
    function streak(t) {
      settle(t);
      var fz = pet().frozen, d = A.today(), n = 0;
      if (!active(t, d)) d = dayBefore(d);
      for (;; d = dayBefore(d)) { if (active(t, d)) n++; else if (!fz[d]) return n; }
    }
    function settle(t) {   // days that were missed use up streak freezes, but only when that saves the streak
      var p = pet(), missed = [], d = dayBefore(A.today());
      if (!p.freezes) return;
      while (!active(t, d) && !p.frozen[d] && missed.length <= p.freezes) { missed.push(d); d = dayBefore(d); }
      if (!missed.length || missed.length > p.freezes || !(active(t, d) || p.frozen[d])) return;
      var ch = {};
      missed.forEach(function (x) { ch["froze:" + x] = 1; });
      setPet(ch);
      A.toast("A streak freeze saved your streak" + (missed.length > 1 ? " (" + missed.length + " days)" : "") + ".");
    }
    function longest(t) {
      var fz = pet().frozen, best = 0;
      Object.keys(t.days).forEach(function (d) {
        if (!active(t, d) || active(t, dayBefore(d)) || fz[dayBefore(d)]) return;   // count from the first day of each run
        var n = 0, x = d;
        while (active(t, x) || fz[x]) { if (active(t, x)) n++; x = dayBefore(x, -1); }
        best = Math.max(best, n);
      });
      return Math.max(best, streak(t));
    }

    // ---------- three quests a day ----------
    function questList() {
      var s = A.settings().quests, day = A.today();
      if (s && s.day === day && Array.isArray(s.list) && s.list.length === 3 && s.list.every(function (q) { return Array.isArray(q) && questText(q) && q[1] > 0 && q[2] > 0; })) return [["xp", goal(), 10]].concat(s.list.slice(1));   // the first one follows the daily goal
      var due = 0, seed = day.split("-").reduce(function (a, x) { return a * 31 + +x; }, 7);
      A.eachCourse(function () { due += A.dueCards().length; });
      var second = [["right", 8, 12], ["levels", 2, 15]], third = [["best", 5, 15], ["perfect", 1, 20], ["tests", 1, 20], ["talks", 1, 20]];
      if (due >= 10) second.push(["cards", 10, 12], ["cards", 15, 15]);
      var list = [["xp", goal(), 10], second[seed % second.length], third[(seed >> 2) % third.length]];
      A.setSaved("quests", { day: day, list: list });
      return list;
    }
    function questText(q) {
      return { xp: "Earn " + q[1] + " XP", right: "Get " + q[1] + " answers right", levels: "Finish " + q[1] + " levels", cards: "Review " + q[1] + " cards", best: "Get " + q[1] + " right in a row",
        perfect: "Finish a level without a mistake", tests: "Finish a timed test", talks: "Explain a concept (Feynman)" }[q[0]];
    }
    function questsHtml(t) {
      var list = questList(), day = A.today();
      return '<div class="g-quests">' + list.map(function (q, i) {
        var have = Math.min(q[1], t.today[q[0]] || 0), done = have >= q[1], got = t.awards["quest:" + day + ":" + i];
        return '<div class="g-quest' + (got ? " is-got" : done ? " is-done" : "") + '"><div class="g-quest-main"><span>' + questText(q) + '</span><div class="g-bar" role="progressbar" aria-label="' + questText(q) + '" aria-valuemin="0" aria-valuemax="' + q[1] + '" aria-valuenow="' + have + '"><i style="width:' + 100 * have / q[1] + '%"></i></div></div>' +
          (got ? '<span class="g-got">' + I.check + "</span>" : done ? '<button type="button" class="g-claim" data-quest="' + i + '">Collect ' + q[2] + " " + I.seed + "</button>" : '<span class="g-price">' + have + "/" + q[1] + "</span>") + "</div>";
      }).join("") + "</div>";
    }
    function wireQuests(redraw) {
      A.on("[data-quest]", "click", function (e) {
        var i = +e.currentTarget.getAttribute("data-quest"), q = questList()[i];
        if ((totals().today[q[0]] || 0) < q[1]) return redraw();   // the page was left open past midnight: these are new quests
        if (give("quest:" + A.today() + ":" + i, q[2], true)) { A.save(); A.playSound("paid"); A.toast("+" + q[2] + " seeds"); }
        redraw();
      });
    }
    // Something that is given once. everywhere: once over all courses, not once in each.
    function give(id, seedCount, everywhere) {
      var s = A.state();
      if (everywhere ? totals().awards[id] : s.awards[id]) return false;
      s.awards[id] = { t: Date.now(), seeds: seedCount };
      return true;
    }

    // ---------- badges ----------
    var BADGES = [
      ["first", "First step", "Finish your first level", function (t) { return [t.levels, 1]; }, "star"],
      ["streak3", "Warming up", "Study 3 days in a row", function (t) { return [longest(t), 3]; }, "flame"],
      ["streak7", "Full week", "Study 7 days in a row", function (t) { return [longest(t), 7]; }, "flame"],
      ["streak30", "Unstoppable", "Study 30 days in a row", function (t) { return [longest(t), 30]; }, "flame"],
      ["combo10", "On fire", "10 right answers in a row", function (t) { return [t.best, 10]; }, "star"],
      ["right100", "Hundred", "100 right answers", function (t) { return [t.right, 100]; }, "check"],
      ["right500", "Five hundred", "500 right answers", function (t) { return [t.right, 500]; }, "check"],
      ["cards200", "Card shark", "Review 200 cards", function (t) { return [t.cards, 200]; }, "cards"],
      ["talks10", "Professor", "Explain 10 concepts", function (t) { return [t.talks, 10]; }, "talk"],
      ["read5", "Bookworm", "Read 5 chapters", function (t) { return [t.read, 5]; }, "book"],
      ["boss1", "Crowned", "Win a chapter crown", function (t) { return [t.bosses, 1]; }, "crown"],
      ["boss10", "Royalty", "Win 10 chapter crowns", function (t) { return [t.bosses, 10]; }, "crown"]
    ];
    function newBadges(t) {
      return BADGES.filter(function (b) { if (t.awards["badge:" + b[0]]) return false; var x = b[3](t); return x[0] >= x[1] && give("badge:" + b[0], 25, true); });
    }

    // ---------- what the student did ----------
    function todayRow() { var s = A.state(), d = A.today(); return s.days[d] = s.days[d] || {}; }
    function onEvent(ev) {   // called by app.js right after the event went into the log, before it saves
      var log = A.state().log, before = 0;
      for (var i = log.length - 2; i >= 0 && keyOf(log[i].t) === keyOf(ev.t); i--) if (log[i].kind === ev.kind && log[i].id === ev.id) before++;
      var xp = worth(ev.kind, !!ev.ok, before), row = todayRow();
      addTo(row, ev.kind, !!ev.ok, xp);
      if (ev.kind === "mcq" || ev.kind === "drill") { combo = ev.ok ? combo + 1 : 0; if (combo > num(row.best)) row.best = combo; }
      earned(xp);
    }
    function bonus(xp, counter) { var row = todayRow(); row.xp = num(row.xp) + xp; if (counter) row[counter] = num(row[counter]) + 1; earned(xp); }
    function onTest(answered, total, ok) {   // a finished timed test, also before app.js saves
      if (answered * 2 < total) return;
      bonus(num(todayRow().tests) >= 3 ? 5 : ok === total ? 25 : 15, "tests");   // from the fourth test of a day only a little, so tiny tests are no shortcut
    }
    function onRead(unitId) { if (give("read:" + unitId, 5)) bonus(15); }
    function earned(xp) {
      gained += xp;
      clearTimeout(timer);
      timer = setTimeout(after, 40);
    }
    function after() {
      var t = totals(), p = pet(), xp = gained, badges = newBadges(t);
      gained = 0;
      if (badges.length) { A.save(); t = totals(); }
      if (!p.level) { setPet({ level: levelOf(Math.max(0, t.xp - xp)) }); p = pet(); }   // first points ever: only what is new from here on is a level-up
      if (!on()) { if (t.level > p.level) setPet({ level: t.level }); return; }
      if (xp) pop(xp);
      badges.forEach(function (b) { A.toast("New badge: " + b[1] + ". +25 seeds"); });
      if ((t.today.xp || 0) >= goal() && (t.today.xp || 0) - xp < goal()) A.toast("Daily goal reached. " + petName(p) + " is proud of you!");
      if (t.level > p.level) {
        setPet({ level: t.level });
        celebrate = { level: t.level, from: celebrate ? celebrate.from : p.level };
        if (lesson && lesson.over || /^(#home|#path|#pet)?$/.test(location.hash)) party();
        else A.toast("Level " + t.level + "! You earned " + 20 * (t.level - p.level) + " seeds.");
      }
      header();
    }
    function pop(xp) {
      var chip = document.getElementById("g-chip");
      if (!chip) return;
      var n = document.createElement("span");
      n.className = "g-pop"; n.textContent = "+" + xp + " XP";
      chip.appendChild(n);
      setTimeout(function () { n.remove(); }, 1500);
    }
    function confetti(box) {
      var c = document.createElement("div"), out = "";
      c.className = "g-confetti"; c.setAttribute("aria-hidden", "true");
      for (var i = 0; i < 46; i++) out += '<i style="left:' + (i * 61.8) % 100 + "%;background:" + ["#ffd84a", "#4b58f0", "#e0457b", "#22b573", "#ff8a2b"][i % 5] + ";animation-delay:" + (i % 9) * 60 + "ms;--turn:" + (i % 2 ? 1 : -1) * (240 + (i * 53) % 400) + "deg;--drift:" + ((i * 37) % 120 - 60) + 'px"></i>';
      c.innerHTML = out; box.appendChild(c);
      setTimeout(function () { c.remove(); }, 3200);
    }
    function party() {
      var c = celebrate, p = pet();
      celebrate = null;
      if (!c || document.querySelector("dialog[open]")) return;
      var fresh = KINDS.filter(function (k) { return k[2] > c.from && k[2] <= c.level; });
      var d = document.createElement("dialog");
      d.className = "g-dialog"; d.setAttribute("aria-label", "Level up");
      d.innerHTML = P.pet(p.kind, "cheer", p.wear) + '<h2>Level ' + c.level + "</h2><p>" + (fresh.length ? "New pet unlocked: <strong>" + fresh.map(function (k) { return k[1]; }).join(", ") + "</strong>. " : "") + "You got " + 20 * (c.level - c.from) + ' seeds.</p><div class="row"><button type="button" class="btn-primary" data-x="1">Continue</button>' + (fresh.length ? '<button type="button" data-x="pet">Meet your new pet</button>' : "") + "</div>";
      document.body.appendChild(d);
      d.addEventListener("click", function (e) { var x = e.target.getAttribute && e.target.getAttribute("data-x"); if (!x) return; d.close(); if (x === "pet") location.hash = "#pet"; });
      d.addEventListener("close", function () { d.remove(); });
      d.showModal(); confetti(d); A.playSound("paid");
    }

    // ---------- header ----------
    function header() {
      var chip = document.getElementById("g-chip"), next = document.getElementById("search-btn"), link = document.querySelector('#nav [data-view="path"]');
      if (link) (link.closest("li") || link).hidden = !on();
      if (!on()) { if (chip) chip.remove(); return; }
      if (!chip && next) {
        chip = document.createElement("a");
        chip.id = "g-chip"; chip.href = "#pet"; chip.className = "g-chip";
        next.parentNode.insertBefore(chip, next);
      }
      if (!chip) return;
      var t = totals(), p = pet(), n = streak(t), lit = active(t, A.today());
      Array.prototype.slice.call(chip.childNodes).forEach(function (c) { if (c.className !== "g-pop") c.remove(); });
      chip.insertAdjacentHTML("afterbegin", '<span class="g-flame">' + (lit ? I.flame : I.flameOff) + "<b>" + n + '</b></span><span class="g-me">' + P.face(p.kind, "ok", p.wear) + "<b>Lv " + t.level + "</b></span>");
      chip.title = n + "-day streak" + (lit ? "" : ", not yet kept today") + " · level " + t.level + " · " + t.xp + " XP";
      chip.setAttribute("aria-label", "Your pet. " + chip.title);
    }

    // ---------- shared pieces ----------
    function levelHtml(t) {
      var a = xpFor(t.level), b = xpFor(t.level + 1);
      return '<div class="g-level"><span class="g-level-n">' + t.level + '</span><div class="g-level-main"><div class="g-split"><strong>Level ' + t.level + "</strong><span>" + (b - t.xp) + ' XP to go</span></div><div class="g-bar is-gold" role="progressbar" aria-label="Level progress" aria-valuemin="0" aria-valuemax="' + (b - a) + '" aria-valuenow="' + (t.xp - a) + '"><i style="width:' + 100 * (t.xp - a) / (b - a) + '%"></i></div></div></div>';
    }
    function weekHtml(t) {
      var fz = pet().frozen, n = streak(t), out = "", tod = A.today(), xp = Math.round(t.today.xp || 0);
      for (var i = 6; i >= 0; i--) {
        var d = i ? dayBefore(tod, i) : tod, p = d.split("-").map(Number), name = "SMTWTFS"[new Date(p[0], p[1] - 1, p[2]).getDay()];
        out += '<span class="g-day' + (i ? "" : " is-today") + '" title="' + d + ": " + ((t.days[d] || {}).xp || 0) + ' XP"><small>' + name + "</small>" + (active(t, d) ? I.flame : fz[d] ? I.snow : '<i class="g-dot"></i>') + "</span>";
      }
      return '<div class="g-week"><div class="g-split"><strong>' + (n ? n + "-day streak" : "Start a streak") + "</strong><span>" + (xp >= goal() ? "Goal reached: " + xp + " XP" : xp + " of " + goal() + " XP today") + '</span></div><div class="g-days">' + out + "</div></div>";
    }
    function sayings(t, p) {
      var out = [], left = A.all() ? null : A.daysTo(A.examDate()), n = streak(t), due = 0;
      if (fullness(p) < 25) return ["I'm hungry! Is there a seed for me?"];
      if (left === 0) return ["Exam today. You know more than you think."];
      if (left > 0 && left <= 7) out.push("Exam in " + left + (left === 1 ? " day" : " days") + ". Short sessions, then sleep.");
      if (n && !active(t, A.today())) out.push("One short level keeps our " + n + "-day streak.");
      if ((t.today.xp || 0) >= goal()) out.push("Goal done! Anything more today is extra.");
      A.eachCourse(function () { due += A.dueCards().length; });
      if (due) out.push(due + (due === 1 ? " card is" : " cards are") + " due. Shall we?");
      out.push("Five questions. That's all I ask.");
      return out;
    }
    function roomHtml(t, p, say) {
      return '<div class="g-room">' + P.room(p.room, p.things, p.kind, mood(t, p), p.wear, esc(petName(p)) + ", your " + p.kind) + (say ? '<p class="g-say">' + esc(say) + "</p>" : "") + "</div>";
    }
    function jumpPet() {   // a little hop when the pet is touched
      A.on(".g-room", "click", function (e) {
        var r = e.currentTarget; r.classList.remove("is-hop"); void r.offsetWidth; r.classList.add("is-hop");
        var hrt = document.createElement("span"); hrt.className = "g-heart"; hrt.innerHTML = I.heart; r.appendChild(hrt);
        setTimeout(function () { hrt.remove(); }, 1100);
      });
    }

    // ---------- the levels of one chapter ----------
    function sortedItems(u) {
      return A.practice(u.id).map(function (q, i) { return [q.difficulty || 2, i, q]; }).sort(function (a, b) { return a[0] - b[0] || a[1] - b[1]; }).map(function (x) { return x[2]; });
    }
    function nodesOf(u) {
      var s = A.state(), qs = sortedItems(u), n = qs.length ? Math.max(1, Math.round(qs.length / 5)) : 0, out = [];
      var cards = A.allCards().filter(function (c) { return c.unit === u.id; }), talks = A.items("feynman").filter(function (q) { return q.unit === u.id; });
      out.push({ key: "read", icon: "book", name: "Read the chapter", text: "Read the notes, then press Mark Chapter Complete.", xp: 15, done: !!(s.completedUnits || {})[u.id], go: function () { location.hash = "#track/" + encodeURIComponent(u.id); } });
      for (var k = 0; k < n; k++) (function (k) {
        var part = qs.slice(Math.round(k * qs.length / n), Math.round((k + 1) * qs.length / n)), id = u.id + ":L" + (k + 1), got = s.path[id];
        var known = part.every(A.isMastered), best = known ? 100 : got ? num(got.best) : 0;
        out.push({ key: "L" + (k + 1), icon: "star", name: "Level " + (k + 1), text: part.length + (part.length === 1 ? " question" : " questions") + (part.every(function (q) { return q.kind !== "mcq"; }) ? " with numbers" : "") + ". What you miss comes back at the end.",
          xp: part.length * 10 + 10, done: !!got || known, stars: got || known ? (best >= 100 ? 3 : best >= 70 ? 2 : 1) : 0, items: part, go: function () { play(u, "L" + (k + 1)); } });
        var seen = cards.every(function (c) { return s.cards[c.id]; }), wait = k === 0 && !seen && !A.dueCards(u.id).length;
        if (k === 0 && cards.length) out.push({ key: "cards", icon: "cards", name: "Flashcards", text: cards.length + (cards.length === 1 ? " card" : " cards") + (seen || !wait ? ". Done when you have seen each one once." : ". You have had today's new cards, the rest come tomorrow."), xp: cards.length * 2, done: seen, wait: wait, go: function () { location.hash = "#recall/" + encodeURIComponent(u.id); } });
      })(k);
      if (talks.length) out.push({ key: "talk", icon: "talk", name: "Explain it", text: "Teach one idea to a confused student.", xp: 20, done: talks.some(function (q) { return s.feynman[q.id]; }),
        go: function () { A.explain(talks.slice().sort(function (a, b) { return ((s.feynman[a.id] || {}).best || 0) - ((s.feynman[b.id] || {}).best || 0); })[0]); } });
      if (qs.length >= 4) {
        var boss = s.path[u.id + ":boss"];
        out.push({ key: "boss", icon: "crown", name: "Chapter crown", text: Math.min(8, qs.length) + " of the hardest questions, one try each. " + PASS + "% wins the crown." + (boss ? " Your best: " + num(boss.best) + "%." : ""), xp: 25 + 10 * Math.min(8, qs.length), done: !!boss && boss.best >= PASS, items: qs, go: function () { play(u, "boss"); } });
      }
      return out;
    }
    function play(u, key) { lesson = null; var hash = "#lesson/" + encodeURIComponent(u.id) + "/" + key; if (location.hash === hash) A.route(); else location.hash = hash; }
    function nextStep() {   // the first thing in the course that is not done and can be done today
      var units = A.course().units;
      for (var i = 0; i < units.length; i++) { var n = nodesOf(units[i]).filter(function (x) { return !x.done && !x.wait; })[0]; if (n) return { unit: units[i], node: n }; }
      return null;
    }

    // ---------- page: levels (#path) ----------
    function pathView(unitArg) {
      if (!on()) { location.hash = "#home"; return; }
      var t = totals(), p = pet(), D = A.course(), here = nextStep(), step = 0, crowns = 0;
      var body = D.units.map(function (u, ui) {
        var nodes = nodesOf(u), done = nodes.filter(function (n) { return n.done; }).length;
        if (nodes.some(function (n) { return n.key === "boss" && n.done; })) crowns++;
        return '<section class="g-unit" style="--hue:' + HUES[ui % HUES.length] + '" data-unit="' + esc(u.id) + '"><header class="g-unit-head"><div><span>' + esc(u.id) + " · " + done + " of " + nodes.length + "</span><h2>" + esc(u.title) + '</h2></div><a href="#track/' + encodeURIComponent(u.id) + '" class="g-notes">' + I.book + "Notes</a></header><ol class=\"g-steps\">" +
          nodes.map(function (n) {
            var now = here && here.unit.id === u.id && here.node.key === n.key, id = u.id + "/" + n.key, x = Math.round(Math.sin(step++ * Math.PI / 4) * 84);
            return '<li class="g-step" style="--x:' + x + 'px">' + (now ? '<div class="g-here" aria-hidden="true">' + P.pet(p.kind, "ok", p.wear) + "</div>" : "") +
              '<button type="button" class="g-node is-' + (n.key === "boss" ? "boss" : n.icon) + (n.done ? " is-done" : now ? " is-now" : "") + '" data-node="' + esc(id) + '" aria-expanded="false" aria-label="' + esc(u.id + ", " + n.name + (n.done ? ", done" : now ? ", next" : "")) + '">' + (now ? '<span class="g-start">Start</span>' : "") + (n.done && n.icon !== "crown" && n.icon !== "star" ? I.check : I[n.icon]) + "</button>" +
              (n.stars ? '<span class="g-stars" aria-label="' + n.stars + ' of 3 stars">' + [1, 2, 3].map(function (k) { return '<i class="' + (k <= n.stars ? "on" : "") + '">' + I.star + "</i>"; }).join("") + "</span>" : "") +
              '<div class="g-card" hidden><strong>' + esc(n.name) + "</strong><p>" + esc(n.text) + '</p><button type="button" class="g-go" data-go="' + esc(id) + '">' + (n.done ? "Do it again" : now ? "Start" : "Jump here") + (n.done ? "" : " · up to " + n.xp + " XP") + "</button></div></li>";
          }).join("") + "</ol></section>";
      }).join("");
      A.h('<div class="g-path-page"><div class="g-map"><h1 class="g-title">Levels</h1><p class="g-sub">' + (here ? "Next: " + esc(here.unit.id + ", " + here.node.name.toLowerCase()) + ". You can also jump ahead to any level." : D.units.some(function (u) { return nodesOf(u).some(function (n) { return n.wait; }); }) ? "All done for today. The flashcards that are left come tomorrow." : "Every level in this course is done. Go for three stars everywhere.") + "</p>" + body + "</div>" +
        '<aside class="g-side"><div class="card">' + levelHtml(t) + weekHtml(t) + '</div><div class="card"><h3>Today\'s quests</h3>' + questsHtml(t) + '</div><div class="card g-crowns"><span class="g-crown-big">' + I.crown + "</span><div><strong>" + crowns + " of " + D.units.length + "</strong><p>chapter crowns in this course</p></div></div></aside></div>");
      function find(id) {
        var i = id.lastIndexOf("/"), u = D.units.filter(function (x) { return x.id === id.slice(0, i); })[0];
        return nodesOf(u).filter(function (n) { return n.key === id.slice(i + 1); })[0];
      }
      A.on(".g-node", "click", function (e) {
        var b = e.currentTarget, card = b.parentNode.querySelector(".g-card"), open = card.hidden;
        document.querySelectorAll(".g-card").forEach(function (c) { c.hidden = true; c.parentNode.querySelector(".g-node").setAttribute("aria-expanded", "false"); });
        card.hidden = !open; b.setAttribute("aria-expanded", String(open));
        openNode = open ? b.getAttribute("data-node") : null;
        if (open) card.scrollIntoView({ block: "nearest", behavior: "smooth" });
      });
      A.on("[data-go]", "click", function (e) { find(e.currentTarget.getAttribute("data-go")).go(); });
      wireQuests(function () { var y = window.scrollY; pathView(); window.scrollTo(0, y); });
      var target = unitArg ? document.querySelector('.g-unit[data-unit="' + (window.CSS ? CSS.escape(unitArg) : unitArg) + '"]') : document.querySelector(".g-node.is-now");
      if (target && target.getBoundingClientRect().top > window.innerHeight * 0.7) window.scrollTo(0, target.getBoundingClientRect().top + window.scrollY - window.innerHeight * (unitArg ? 0.15 : 0.45));
      if (celebrate) party();
    }

    // ---------- page: one level (#lesson/<unit>/<key>) ----------
    function lessonView(arg) {
      var i = arg.lastIndexOf("/"), D = A.course(), u = D.units.filter(function (x) { return x.id === arg.slice(0, i); })[0], key = arg.slice(i + 1);
      var node = u && nodesOf(u).filter(function (n) { return n.key === key && n.items; })[0];
      if (!node) { location.hash = "#path"; return; }
      var id = D.course + "|" + arg;
      if (!lesson || lesson.id !== id || lesson.over) {
        var qs = node.items;
        if (key === "boss") qs = A.shuffle(A.shuffle(qs).sort(function (a, b) { return (b.difficulty || 2) - (a.difficulty || 2); }).slice(0, 8));
        lesson = { id: id, unit: u, key: key, name: node.name, boss: key === "boss", queue: qs.map(entry), total: qs.length, at: 0, ok: 0, run: 0, xp: totals().xp, checked: null };
      } else if (lesson.checked !== null) return next();   // left after the answer was checked: carry on with the next question
      draw();
    }
    function entry(q) { return { q: q, order: q.kind === "mcq" ? A.shuffle(q.options.map(function (_, i) { return i; })) : null, fresh: q.kind === "mcq" ? null : A.varyDrill(q) }; }
    function draw() {
      var L = lesson, e = L.queue[L.at], q = e.q, p = pet(), mcq = q.kind === "mcq";
      A.h('<div class="g-lesson"><div class="g-lesson-top"><a href="#path" class="g-x" aria-label="Leave this level" title="Leave this level">✕</a><div class="g-bar" role="progressbar" aria-label="Progress in this level" aria-valuemin="0" aria-valuemax="' + L.queue.length + '" aria-valuenow="' + L.at + '"><i style="width:' + 100 * L.at / L.queue.length + '%"></i></div><span class="g-run" ' + (L.run > 1 ? "" : "hidden") + ">" + I.flame + "<b>" + L.run + "</b></span></div>" +
        '<article class="g-q"><p class="g-kicker">' + esc(L.unit.id + " · " + L.name) + (e.retry ? ' <span class="g-tag">Second try</span>' : L.boss ? ' <span class="g-tag">One try</span>' : "") + "</p>" +
        (mcq ? '<div class="g-ask">' + A.md(q.question) + '</div><div class="mcq-options">' + e.order.map(function (oi, k) { return '<label class="mcq-option-label" data-oi="' + oi + '"><input type="radio" name="g-opt" value="' + oi + '"><div><strong>' + "ABCDEF"[k] + ".</strong> " + A.mdi(q.options[oi]) + "</div></label>"; }).join("") + "</div>" +
            (e.retry ? "" : '<label class="sure"><input type="checkbox" class="ls-sure" id="g-sure"> I\'m sure</label>')
          : '<div class="g-ask">' + A.md(A.drillText(q, e.fresh)) + A.drillInputs(e.fresh) + '</div><div class="row"><input type="text" inputmode="decimal" id="g-num" placeholder="Your answer" autocomplete="off"></div>') +
        '<div id="g-fb" aria-live="polite"></div></article><div class="g-foot" id="g-foot"><div class="g-foot-in"><div class="g-foot-pet">' + P.pet(p.kind, "ok", p.wear) + '</div><p id="g-msg">' + (e.retry ? "Let's fix this one." : L.at ? "" : "You've got this.") + '</p><button type="button" class="btn-primary" id="g-check">Check</button></div></div></div>');
      L.checked = null;
      A.on("#g-check", "click", function (ev) { if (ev.detail > 1) return; if (L.checked === null) check(); else next(); });
      A.on("#g-num", "keydown", function (ev) { if (ev.key === "Enter") { ev.preventDefault(); ev.stopPropagation(); if (ev.repeat) return; if (L.checked === null) check(); else next(); } });
      A.keys(function (ev) {
        var k = "1234".indexOf(ev.key);
        if (ev.key === "Enter" && ev.repeat) return ev.preventDefault();   // a key held down does not skip the explanation
        if (ev.key === "Enter") { if (document.activeElement && document.activeElement.id === "g-check") return; ev.preventDefault(); if (L.checked === null) check(); else next(); }
        else if (mcq && L.checked === null && ev.key.length === 1 && k >= 0 && e.order[k] !== undefined) { ev.preventDefault(); document.querySelector('.g-lesson input[value="' + e.order[k] + '"]').click(); }
      });
      var num = document.getElementById("g-num"); if (num && matchMedia("(hover: hover)").matches) num.focus({ preventScroll: true });
    }
    function check() {
      var L = lesson, e = L.queue[L.at], q = e.q, right, fb, s = A.state(), last = s.mastered[q.id];
      var again = e.retry || (last && !last.ok && last.last && keyOf(last.last) === A.today());   // the solution was already shown today
      if (q.kind === "mcq") {
        var pick = document.querySelector('.g-lesson input[name="g-opt"]:checked'), sure = document.getElementById("g-sure");
        if (!pick) return A.toast("Pick an answer first");
        right = +pick.value === q.correct;
        fb = A.mcqFeedback(q, +pick.value, right, !!(sure && sure.checked));
        if (again) { A.logEvent("relearn", q.id, right); A.save(); } else A.countMcq(q, +pick.value, right, !!(sure && sure.checked));
        document.querySelectorAll(".g-lesson .mcq-option-label").forEach(function (l) {
          var oi = +l.getAttribute("data-oi"), inp = l.querySelector("input");
          inp.disabled = true; l.classList.add("is-shut");
          if (oi === q.correct) l.classList.add("is-right"); else if (inp === pick) l.classList.add("is-miss");
        });
        if (sure) sure.closest("label").hidden = true;
      } else {
        var box = document.getElementById("g-num"), val = A.parseAnswer(box.value), want = e.fresh ? e.fresh.answer : q.numeric.answer;
        if (val === null) return A.toast("Enter a number first");
        if (!val.length) return A.toast("Enter a valid number, for example 1250.5 or 1,250.5");
        right = A.isRight(val, want, q.numeric.tolerance);
        fb = A.drillFeedback(q, right, want, e.fresh);
        if (again) { A.logEvent("relearn", q.id, right); A.save(); } else A.countDrill(q, right);
        box.readOnly = true;
      }
      L.checked = right;
      if (right) { L.run++; if (!e.retry) L.ok++; } else {
        L.run = 0;
        if (!L.boss) { var r = entry(q); r.retry = true; L.queue.push(r); }
      }
      A.playSound(right ? "landed" : "bump");
      document.getElementById("g-fb").innerHTML = fb;
      var p = pet(), foot = document.getElementById("g-foot"), msg = right ? (L.run >= 3 ? L.run + " in a row!" : ["Yes!", "Nice one.", "Exactly.", "Well done."][L.at % 4]) : L.boss ? "Not this time. Read why above." : "Read why above. It comes back at the end.";
      foot.classList.add(right ? "is-right" : "is-miss");
      foot.querySelector(".g-foot-pet").innerHTML = P.pet(p.kind, right ? "cheer" : "oops", p.wear);
      document.getElementById("g-msg").textContent = msg;
      document.getElementById("g-check").textContent = "Continue";
      document.getElementById("g-check").focus({ preventScroll: true });
      var bar = document.querySelector(".g-lesson-top .g-bar i"); bar.style.width = 100 * (L.at + 1) / L.queue.length + "%";
      if (L.run > 1) { var run = document.querySelector(".g-run"); run.hidden = false; run.querySelector("b").textContent = L.run; }
    }
    function next() { var L = lesson; L.at++; if (L.at < L.queue.length) draw(); else finish(); }
    function finish() {
      var L = lesson, s = A.state(), id = L.unit.id + ":" + L.key, score = Math.round(100 * L.ok / L.total), old = s.path[id], won = !L.boss || score >= PASS, got = 0;
      s.path[id] = { best: Math.max(score, old ? num(old.best) : 0), attempts: (old ? num(old.attempts) : 0) + 1, last: Date.now() };
      if (won && give("level:" + id, L.boss ? 30 : 5)) { got = L.boss ? 30 : 5; bonus(L.boss ? 25 : 10, "levels"); }
      else bonus(won ? 5 : 0, won ? "levels" : "");
      if (score === 100 && !L.boss) { var row = todayRow(); row.perfect = num(row.perfect) + 1; }
      A.save();
      L.over = true;
      if (!on()) { location.hash = "#home"; return; }
      var t = totals(), p = pet(), n = nextStep(), stars = score === 100 ? 3 : score >= 70 ? 2 : 1;
      A.keys(null);
      A.h('<div class="g-end"><div class="g-end-pet">' + P.pet(p.kind, won ? "cheer" : "oops", p.wear) + "</div><h1>" + (L.boss ? (won ? "The crown is yours!" : "So close") : score === 100 ? "Perfect level!" : "Level done!") + "</h1>" +
        (L.boss ? '<p class="g-end-crown ' + (won ? "is-won" : "") + '">' + I.crown + "</p>" + (won ? "" : "<p>You need " + PASS + "% for the crown. Practise the levels you find hard, then try again.</p>")
          : '<p class="g-end-stars" aria-label="' + stars + ' of 3 stars">' + [1, 2, 3].map(function (k) { return '<i class="' + (k <= stars ? "on" : "") + '">' + I.star + "</i>"; }).join("") + "</p>") +
        '<div class="g-stats"><div><strong>+' + Math.max(0, t.xp - L.xp) + "</strong><span>XP</span></div><div><strong>" + score + "%</strong><span>right first time</span></div><div><strong>" + streak(t) + "</strong><span>day streak</span></div>" + (got ? "<div><strong>+" + got + "</strong><span>seeds</span></div>" : "") + "</div>" + weekHtml(t) +
        '<div class="row g-end-row">' + (L.boss && !won ? '<button type="button" class="btn-primary" id="g-next">Try again</button>' : n ? '<button type="button" class="btn-primary" id="g-next">Next: ' + esc(n.unit.id + ", " + n.node.name.toLowerCase()) + "</button>" : "") + '<button type="button" id="g-map">Back to the levels</button></div></div>');
      if (won) { confetti(document.querySelector(".g-end")); A.playSound("paid"); }
      A.on("#g-next", "click", function () { if (L.boss && !won) play(L.unit, "boss"); else n.node.go(); });
      A.on("#g-map", "click", function () { location.hash = "#path"; });
    }

    // ---------- page: the pet (#pet) ----------
    function petView() {
      if (!on()) { location.hash = "#home"; return; }
      var t = totals(), p = pet(), have = seeds(t), full = Math.round(fullness(p));
      function price(n) { return '<span class="g-price">' + n + " " + I.seed + "</span>"; }
      function tile(attr, art, name, foot, cls, label) { return '<button type="button" class="g-tile ' + (cls || "") + '" ' + attr + ' aria-label="' + esc(label || name) + '">' + '<span class="g-tile-art">' + art + "</span><strong>" + esc(name) + "</strong>" + foot + "</button>"; }
      function shop(slots) {
        return SHOP.filter(function (x) { return slots.indexOf(x[3]) >= 0; }).map(function (x) {
          var own = p.owned[x[0]], used = x[3] === "thing" ? p.things.indexOf(x[0]) >= 0 : x[3] === "room" ? p.room === x[0] : p.wear[x[3]] === x[0];
          var art = x[3] === "thing" ? P.thingIcon(x[0]) : x[3] === "room" ? P.roomIcon(x[0]) : P.wearIcon(x[0]);
          return tile('data-item="' + x[0] + '" aria-pressed="' + !!used + '"', art, x[1], own ? '<span class="g-price">' + (used ? "In use" : "Yours") + "</span>" : price(x[2]), (used ? "is-used " : "") + (!own && have < x[2] ? "is-far" : "") + (x[3] === "room" ? " is-room" : ""), x[1] + (own ? used ? ", in use" : ", yours" : ", " + x[2] + " seeds"));
        }).join("");
      }
      A.h('<div class="g-pet-page"><div class="g-pet-main"><div class="card g-pet-card">' + roomHtml(t, p, sayings(t, p)[0]) +
        '<div class="g-pet-name"><input type="text" id="g-name" maxlength="20" aria-label="Pet\'s name" value="' + esc(petName(p)) + '"><span class="g-purse" title="Seeds you can spend">' + I.seed + "<b>" + have + "</b> seeds</span></div>" +
        '<div class="g-belly"><div class="g-split"><strong>' + (full >= 100 ? "Full" : full >= 60 ? "Well fed" : full >= 25 ? "Could eat" : "Hungry") + "</strong><span>" + full + '%</span></div><div class="g-bar is-pink" role="progressbar" aria-label="How full your pet is" aria-valuemin="0" aria-valuemax="100" aria-valuenow="' + full + '"><i style="width:' + full + '%"></i></div>' +
        '<div class="g-foods">' + FOOD.map(function (f) { return '<button type="button" data-food="' + f[0] + '"' + (have < f[2] || full >= 98 ? " disabled" : "") + ">" + I[f[0]] + "<span>" + f[1] + "</span>" + price(f[2]) + "</button>"; }).join("") + "</div></div></div>" +
        '<div class="card"><h2>Clothes</h2><div class="g-tiles">' + shop(["head", "face", "neck"]) + '</div></div><div class="card"><h2>Room</h2><div class="g-tiles">' + tile('data-item="study" aria-pressed="' + (p.room === "study") + '"', P.roomIcon("study"), "Study", '<span class="g-price">' + (p.room === "study" ? "In use" : "Yours") + "</span>", "is-room" + (p.room === "study" ? " is-used" : "")) + shop(["room", "thing"]) + "</div></div></div>" +
        '<aside class="g-side"><div class="card">' + levelHtml(t) + weekHtml(t) + '<div class="g-freeze">' + I.snow + "<p><strong>Streak freeze: " + p.freezes + " of " + MAX_FREEZE + '</strong>Saves your streak on a day you miss.</p><button type="button" id="g-freeze"' + (p.freezes >= MAX_FREEZE || have < FREEZE ? " disabled" : "") + ">" + price(FREEZE) + "</button></div></div>" +
        '<div class="card"><h2>Today\'s quests</h2>' + questsHtml(t) + '</div><div class="card"><h2>Pets</h2><div class="g-tiles">' + KINDS.map(function (k) {
          var can = t.level >= k[2] || p.kind === k[0];
          return tile('data-kind="' + k[0] + '" aria-pressed="' + (p.kind === k[0]) + '"' + (can ? "" : " disabled"), P.pet(k[0], "ok"), k[1], '<span class="g-price">' + (p.kind === k[0] ? "With you" : can ? "Choose" : "Level " + k[2]) + "</span>", (p.kind === k[0] ? "is-used" : can ? "" : "is-locked"), k[1] + (can ? "" : ", unlocks at level " + k[2]));
        }).join("") + '</div></div><div class="card"><h2>Badges</h2><div class="g-badges">' + BADGES.map(function (b) {
          var got = t.awards["badge:" + b[0]], x = b[3](t);
          return '<div class="g-badge' + (got ? " is-got" : "") + '"><span>' + I[b[4]] + "</span><strong>" + b[1] + "</strong><small>" + b[2] + (got ? "" : "<br>" + Math.min(x[0], x[1]) + " / " + x[1]) + "</small></div>";
        }).join("") + "</div></div></aside></div>");
      jumpPet(); wireQuests(again);
      function again() { var y = window.scrollY; petView(); header(); window.scrollTo(0, y); }
      function pay(n) { var now = totals(); if (seeds(now) < n) { A.toast("You need " + (n - seeds(now)) + " more seeds. Every 5 XP is one seed."); return false; } return true; }
      A.on("#g-name", "change", function (e) { var v = e.target.value.trim().slice(0, 20), names = Object.assign({}, pet().names); if (v) names[pet().kind] = v; else delete names[pet().kind]; setPet({ names: names }); again(); });
      A.on("[data-food]", "click", function (e) {
        var f = FOOD.filter(function (x) { return x[0] === e.currentTarget.getAttribute("data-food"); })[0], q = pet();
        if (!pay(f[2])) return;
        var meal = { fed: Math.min(100, fullness(q) + f[3]), fedAt: Date.now() };
        meal["food:" + WINDOW] = num(A.settings()["pet:food:" + WINDOW]) + f[2];
        setPet(meal);
        A.playSound("landed"); again();
        var r = document.querySelector(".g-room"), bite = document.createElement("span");
        bite.className = "g-bite"; bite.innerHTML = I[f[0]]; r.appendChild(bite); r.classList.add("is-eating");
        setTimeout(function () { bite.remove(); r.classList.remove("is-eating"); }, 1700);
      });
      A.on("[data-item]", "click", function (e) {
        if (e.detail > 1) return;   // a double click would put it on and take it off again
        var id = e.currentTarget.getAttribute("data-item"), x = SHOP.filter(function (s) { return s[0] === id; })[0], q = pet(), ch = {};
        if (!x) { setPet({ room: "study" }); return again(); }
        if (!q.owned[id]) { if (!pay(x[2])) return; ch["own:" + id] = 1; A.playSound("paid"); }
        if (x[3] === "room") ch.room = q.room === id ? "study" : id;
        else if (x[3] === "thing") ch.things = q.things.indexOf(id) >= 0 ? q.things.filter(function (y) { return y !== id; }) : q.things.concat(id);
        else { ch.wear = Object.assign({}, q.wear); if (ch.wear[x[3]] === id) delete ch.wear[x[3]]; else ch.wear[x[3]] = id; }
        setPet(ch); again();
        var btn = document.querySelector('[data-item="' + id + '"]'); if (btn) btn.focus({ preventScroll: true });
      });
      A.on("[data-kind]", "click", function (e) { setPet({ kind: e.currentTarget.getAttribute("data-kind") }); again(); });
      A.on("#g-freeze", "click", function (e) { if (e.detail > 1) return; var q = pet(); if (q.freezes < MAX_FREEZE && pay(FREEZE)) { var ch = {}; ch["fz:" + WINDOW] = num(A.settings()["pet:fz:" + WINDOW]) + 1; setPet(ch); again(); } });
      if (celebrate) party();
    }

    // ---------- dashboard card ----------
    function homeCard() {
      if (!on()) return "";
      var t = totals(), p = pet(), say = sayings(t, p);
      if (!p.met) {
        return '<section class="card g-home" id="g-home">' + roomHtml(t, p, "Hi! Can I study with you?") + '<div class="g-home-main"><h2>Meet your study hamster</h2><p>Study to earn XP and seeds. Seeds buy food, clothes and rooms, and new pets join as you level up.' + (t.xp ? " What you studied before counts too: you start on <strong>level " + t.level + "</strong> with <strong>" + seeds(t) + " seeds</strong>." : "") +
          '</p><div class="row"><input type="text" id="g-first-name" maxlength="20" aria-label="Your hamster\'s name" value="' + esc(petName(p)) + '"><button type="button" class="btn-primary" id="g-hello">Let\'s go</button></div></div></section>';
      }
      var to = A.all() ? A.lastCourse() : null, here = null, label;
      if (to === null) here = nextStep(); else A.eachCourse(function (i) { if (i === to) here = nextStep(); });
      label = here ? (A.all() ? A.courses[to].course + ": " : "Continue: ") + here.unit.id + ", " + here.node.name.toLowerCase() : "Open the levels";
      return '<section class="card g-home" id="g-home">' + roomHtml(t, p, say[new Date().getHours() % say.length]) + '<div class="g-home-main"><div class="g-home-cols"><div>' + levelHtml(t) + weekHtml(t) + '<div class="row"><button type="button" class="btn-primary" id="g-continue">' + esc(label) + '</button><a class="g-link" href="#pet">Visit ' + esc(petName(p)) + "</a></div></div><div><h3>Today's quests</h3>" + questsHtml(t) + "</div></div></div></section>";
    }
    function wireHome(redraw) {
      if (!on()) return;
      jumpPet(); wireQuests(redraw);
      A.on("#g-hello", "click", function () {
        var v = document.getElementById("g-first-name").value.trim().slice(0, 20), names = Object.assign({}, pet().names);
        if (v) names[pet().kind] = v;
        setPet({ met: true, names: names, level: totals().level, fed: 70, fedAt: Date.now() });
        header(); redraw();
      });
      A.on("#g-continue", "click", function () {
        if (A.all()) A.selectCourse(A.lastCourse());
        var n = nextStep();
        if (n) n.node.go(); else location.hash = "#path";
      });
      if (celebrate) party();
    }

    // ---------- settings ----------
    function settingsCard() {
      return '<div class="card"><h3>Levels, Streak and Pet</h3><label class="check"><input type="checkbox" id="set-game"' + (on() ? " checked" : "") + '> Show levels, streak, quests and the pet</label><fieldset><legend>Daily goal</legend><div class="pill-group">' +
        GOALS.map(function (g) { return '<label class="choice-pill"><input type="radio" name="g-goal" value="' + g + '"' + (goal() === g ? " checked" : "") + "><span>" + g + " XP</span></label>"; }).join("") + '</div></fieldset><p class="field-hint">A right answer is 10 XP, a card 2, an explanation 20. The streak needs ' + STREAK_XP + " XP a day.</p></div>";
    }
    function wireSettings() {
      A.on("#set-game", "change", function (e) { A.setSaved("game", !!e.target.checked); header(); });
      A.on('[name="g-goal"]', "change", function (e) { A.setSaved("goal", +e.target.value); });
    }

    function forget() { lesson = null; celebrate = null; combo = 0; }   // the progress was replaced: a half-finished level belongs to the old one

    return { forget: forget, pet: pet, takePet: takePet, onEvent: onEvent, onTest: onTest, onRead: onRead, header: header, homeCard: homeCard, wireHome: wireHome, settingsCard: settingsCard, wireSettings: wireSettings, views: { path: pathView, lesson: lessonView, pet: petView } };
  }

  window.StudyGame = { start: start, daysFromLog: daysFromLog };
})();
