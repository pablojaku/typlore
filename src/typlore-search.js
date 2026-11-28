// typlore. Copyright 2026 Pablo Jakubowicz. SPDX-License-Identifier: Apache-2.0
// typlore search: finds pages and panels by the words typed into the header's search box.
// The index is search-index.js, written by scripts/build.sh; it loads on first use, as a
// script, so search also works when the site is opened from disk. No dependencies.
(function () {
  "use strict";
  var INDEX = "search-index.js";
  var MAX = 8;
  var state = { loading: null, entries: null, active: -1 };

  function load() {
    if (state.loading) return state.loading;
    state.loading = new Promise(function (resolve) {
      var s = document.createElement("script");
      s.src = INDEX;
      s.onload = function () { resolve(flatten(window.typloreSearchIndex)); };
      s.onerror = function () { resolve(null); };
      document.head.appendChild(s);
    });
    return state.loading;
  }

  // One entry per page section: where it is, and its text in lower case for matching.
  function flatten(index) {
    if (!index || !index.pages) return null;
    var out = [];
    index.pages.forEach(function (p) {
      p.sections.forEach(function (sec) {
        out.push({
          href: p.slug + ".html" + (sec.id ? "#" + sec.id : ""),
          title: p.title, layer: p.layer, heading: sec.heading, text: sec.text,
          lowTitle: p.title.toLowerCase(), lowHeading: sec.heading.toLowerCase(),
          lowText: sec.text.toLowerCase(), first: !sec.id,
        });
      });
    });
    return out;
  }

  function words(query) {
    return query.toLowerCase().split(/\s+/).filter(function (w) { return w.length > 1; });
  }

  // Every word must appear in the section. A hit in the page title counts most, then the
  // panel's question, then the text; a hit at the start of a word counts double.
  function score(entry, terms) {
    var total = 0;
    for (var i = 0; i < terms.length; i++) {
      var t = terms[i], best = 0;
      [[entry.lowTitle, entry.first ? 8 : 3], [entry.lowHeading, 6], [entry.lowText, 1]].forEach(function (f) {
        var at = f[0].indexOf(t);
        if (at < 0) return;
        var wordStart = at === 0 || /[^a-z0-9]/.test(f[0].charAt(at - 1));
        best = Math.max(best, f[1] * (wordStart ? 2 : 1));
      });
      if (!best) return 0;
      total += best;
    }
    return total;
  }

  function search(entries, query) {
    var terms = words(query);
    if (!terms.length) return [];
    return entries.map(function (e) { return { e: e, s: score(e, terms) }; })
      .filter(function (r) { return r.s > 0; })
      .sort(function (a, b) { return b.s - a.s; })
      .slice(0, MAX)
      .map(function (r) { return r.e; });
  }

  // The text around the first matching word, as nodes, with every match in <mark>.
  function snippet(entry, terms) {
    var low = entry.lowText, at = -1;
    terms.forEach(function (t) { var i = low.indexOf(t); if (i >= 0 && (at < 0 || i < at)) at = i; });
    var start = Math.max(0, (at < 0 ? 0 : at) - 50);
    var text = (start > 0 ? "…" : "") + entry.text.slice(start, start + 150) + (start + 150 < entry.text.length ? "…" : "");
    var span = document.createElement("span");
    span.className = "tl-search-snippet";
    var lower = text.toLowerCase(), pos = 0;
    while (pos < text.length) {
      var next = -1, len = 0;
      terms.forEach(function (t) {
        var i = lower.indexOf(t, pos);
        if (i >= 0 && (next < 0 || i < next)) { next = i; len = t.length; }
      });
      if (next < 0) { span.appendChild(document.createTextNode(text.slice(pos))); break; }
      span.appendChild(document.createTextNode(text.slice(pos, next)));
      var mark = document.createElement("mark");
      mark.textContent = text.slice(next, next + len);
      span.appendChild(mark);
      pos = next + len;
    }
    return span;
  }

  function note(box, text) {
    var p = document.createElement("p");
    p.className = "tl-search-note";
    p.textContent = text;
    box.appendChild(p);
  }

  function render(form, entries, query) {
    var box = form.querySelector(".tl-search-results");
    box.textContent = "";
    state.active = -1;
    var terms = words(query);
    if (!terms.length) { form.classList.remove("tl-search-open"); return; }
    form.classList.add("tl-search-open");
    if (!entries) { note(box, "Search needs the site built with scripts/build.sh (no search-index.js here)."); return; }
    var found = search(entries, query);
    if (!found.length) { note(box, "No page mentions that."); return; }
    found.forEach(function (e) {
      var a = document.createElement("a");
      a.href = e.href;
      var title = document.createElement("span");
      title.className = "tl-search-title";
      title.textContent = e.title;
      if (e.heading) {
        var where = document.createElement("span");
        where.className = "tl-search-where";
        where.textContent = " · " + e.heading;
        title.appendChild(where);
      }
      a.appendChild(title);
      a.appendChild(snippet(e, terms));
      box.appendChild(a);
    });
  }

  function move(form, by) {
    var links = form.querySelectorAll(".tl-search-results a");
    if (!links.length) return;
    state.active = (state.active + by + links.length) % links.length;
    links.forEach(function (a, i) { a.classList.toggle("tl-search-active", i === state.active); });
    links[state.active].scrollIntoView({ block: "nearest" });
  }

  function close(form) {
    form.classList.remove("tl-search-open");
  }

  document.addEventListener("input", function (ev) {
    var input = ev.target.closest && ev.target.closest(".tl-search-input");
    if (!input) return;
    var form = input.form;
    load().then(function (entries) { render(form, entries, input.value); });
  });
  document.addEventListener("focusin", function (ev) {
    var input = ev.target.closest && ev.target.closest(".tl-search-input");
    if (input) load().then(function (entries) { render(input.form, entries, input.value); });
  });
  document.addEventListener("submit", function (ev) {
    var form = ev.target.closest && ev.target.closest(".tl-search");
    if (!form) return;
    ev.preventDefault();
    var links = form.querySelectorAll(".tl-search-results a");
    var go = links[state.active < 0 ? 0 : state.active];
    if (go) location.href = go.href;
  });
  document.addEventListener("keydown", function (ev) {
    var input = document.querySelector(".tl-search-input");
    if (!input) return;
    var typing = /^(INPUT|TEXTAREA|SELECT)$/.test(ev.target.tagName) || ev.target.isContentEditable;
    if (ev.key === "/" && !typing && !ev.metaKey && !ev.ctrlKey && !ev.altKey) {
      ev.preventDefault();
      input.focus();
      input.select();
      return;
    }
    if (ev.target !== input) return;
    if (ev.key === "ArrowDown") { ev.preventDefault(); move(input.form, 1); }
    else if (ev.key === "ArrowUp") { ev.preventDefault(); move(input.form, -1); }
    else if (ev.key === "Escape") { close(input.form); input.blur(); }
  });
  document.addEventListener("click", function (ev) {
    var form = document.querySelector(".tl-search");
    if (form && !form.contains(ev.target)) close(form);
  });
})();
