// typlore in the browser: the citation on/off toggle and hover previews of cited lines.
// Clicking a citation is a plain link, so pages still work without this script.
//
// Loaded in <head> so the saved toggle state applies before the page draws. Every
// handler is delegated to `document`, because shiroa swaps page content in and out.
(function () {
  "use strict";
  var KEY = "typlore-citations";
  var OFF = "tl-cites-off";
  var MAX_LINES = 18;
  var root = document.documentElement;

  function saved() {
    try { return localStorage.getItem(KEY); } catch (e) { return null; }
  }
  function save(value) {
    try { localStorage.setItem(KEY, value); } catch (e) { /* private mode: not remembered */ }
  }
  root.classList.toggle(OFF, saved() === "off");

  // ---- toggle (a switch: CSS draws it from the class on <html>) ----
  function syncSwitches() {
    var on = String(!root.classList.contains(OFF));
    document.querySelectorAll(".tl-cite-toggle").forEach(function (b) { b.setAttribute("aria-checked", on); });
  }
  document.addEventListener("DOMContentLoaded", syncSwitches);
  document.addEventListener("focusin", function (e) {  // shiroa may swap in fresh markup
    if (e.target.closest && e.target.closest(".tl-cite-toggle")) syncSwitches();
  });
  document.addEventListener("click", function (e) {
    var button = e.target.closest && e.target.closest(".tl-cite-toggle");
    if (!button) return;
    var off = !root.classList.contains(OFF);
    root.classList.toggle(OFF, off);
    save(off ? "off" : "on");
    syncSwitches();
    hide(true);
  });

  // ---- preview of cited lines, on hover for a citation ----
  var pop = null, current = null, anchor = null, pinned = false, showTimer = 0, hideTimer = 0, cache = {};

  function popover() {
    if (pop) return pop;
    pop = document.createElement("div");
    pop.className = "tl-cite-pop";
    pop.setAttribute("role", "tooltip");
    pop.addEventListener("mouseenter", function () { clearTimeout(hideTimer); });
    pop.addEventListener("mouseleave", function () { hide(); });
    document.body.appendChild(pop);
    return pop;
  }

  // A cited file's lines come as a script (source/<sha>/<path>.js) that calls
  // typloreSource(data): a page opened from disk may load scripts but may not fetch().
  var waiting = {};  // script URL -> resolve
  window.typloreSource = function (data) {
    var me = document.currentScript, done = me && waiting[me.src];
    if (done) { delete waiting[me.src]; done(data); }
  };
  function load(url) {
    if (!cache[url]) {
      cache[url] = new Promise(function (resolve, reject) {
        var s = document.createElement("script");
        s.src = url;
        var key = s.src;  // the absolute URL, as document.currentScript reports it
        waiting[key] = resolve;
        s.onerror = function () { delete waiting[key]; reject(new Error("no preview at " + url)); };
        s.onload = function () {  // ran, but didn't call typloreSource
          if (waiting[key]) { delete waiting[key]; reject(new Error("bad preview at " + url)); }
          s.remove();
        };
        document.head.appendChild(s);
      });
      cache[url].catch(function () { delete cache[url]; });
    }
    return cache[url];
  }

  function add(parent, tag, cls, text) {
    var el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text != null) el.textContent = text;
    parent.appendChild(el);
    return el;
  }

  function fill(link, data) {
    var p = popover();
    p.textContent = "";
    add(p, "div", "tl-pop-head", link.getAttribute("data-tl-label") || "");
    if (data && data.lines) {
      var range = (link.getAttribute("data-tl-lines") || "").split("-").map(Number);
      var first = range[0] || 1;
      var last = range[1] || Math.min(data.lines.length, MAX_LINES);
      var stop = Math.min(last, first + MAX_LINES - 1);
      var shown = data.lines.slice(first - 1, Math.min(stop, data.lines.length));
      // Drop the indentation the shown lines share, so deeply nested code isn't pushed right.
      var indent = Math.min.apply(null, shown.filter(function (t) { return /\S/.test(t); })
        .map(function (t) { return t.match(/^[ \t]*/)[0].length; }).concat([Infinity]));
      if (!isFinite(indent)) indent = 0;
      var pre = add(p, "pre", "tl-pop-code");
      shown.forEach(function (text, i) {
        var row = add(pre, "span", "tl-pop-line");
        add(row, "span", "tl-pop-num", String(first + i));
        add(row, "span", "tl-pop-text", text.slice(indent) || " ");
      });
      if (last > stop) add(p, "div", "tl-pop-more", "… " + (last - stop) + " more lines");
    } else if (data === "loading") {
      add(p, "div", "tl-pop-more", "Loading…");
    } else if (data === "error") {
      add(p, "div", "tl-pop-more", "Preview unavailable; click to open the source.");
    }
    if (pinned && link.getAttribute("href")) {
      var open = add(add(p, "div", "tl-pop-hint"), "a", null, "Open the source in a new tab");
      open.href = link.getAttribute("href");
      open.target = "_blank";
      open.rel = "noopener";
    } else if (link.getAttribute("target") === "_blank") {
      add(p, "div", "tl-pop-hint", "Click to open the source in a new tab");
    }
    place(anchor || link);
  }

  function place(at) {
    var p = popover(), r = at.getBoundingClientRect(), gap = 8;
    p.style.left = "0px";
    p.style.top = "0px";
    p.classList.add("tl-pop-open");
    var w = p.offsetWidth, h = p.offsetHeight;
    var left = Math.max(gap, Math.min(r.left - 24, window.innerWidth - w - gap));
    var below = r.bottom + gap;
    var top = below + h <= window.innerHeight - gap ? below : Math.max(gap, r.top - h - gap);
    p.style.left = left + "px";
    p.style.top = top + "px";
  }

  // at: the element the preview sits next to (default: the link). pin: keep it open
  // until a click elsewhere, Escape or a scroll.
  function show(link, at, pin) {
    clearTimeout(hideTimer);
    if (root.classList.contains(OFF)) return;
    current = link;
    anchor = at || link;
    pinned = !!pin;
    var url = link.getAttribute("data-tl-preview");
    if (!url) { fill(link, null); return; }
    fill(link, "loading");
    load(url).then(function (data) {
      if (current === link) fill(link, data);
    }, function () {
      if (current === link) fill(link, "error");
    });
  }

  function hide(now) {
    if (pinned && !now) return;
    clearTimeout(showTimer);
    clearTimeout(hideTimer);
    var go = function () {
      current = null;
      anchor = null;
      pinned = false;
      if (pop) pop.classList.remove("tl-pop-open");
    };
    if (now) go(); else hideTimer = setTimeout(go, 180);
  }

  function citeLink(target) {
    return target && target.closest ? target.closest(".tl-cite a") : null;
  }

  document.addEventListener("mouseover", function (e) {
    var link = citeLink(e.target);
    if (!link || link === current) return;
    clearTimeout(showTimer);
    showTimer = setTimeout(function () { show(link); }, 120);
  });
  document.addEventListener("mouseout", function (e) {
    var link = citeLink(e.target);
    if (!link) return;
    if (pop && e.relatedTarget && pop.contains(e.relatedTarget)) return;
    hide();
  });
  document.addEventListener("focusin", function (e) {
    var link = citeLink(e.target);
    if (link) show(link);
  });
  document.addEventListener("focusout", function (e) {
    if (citeLink(e.target)) hide();
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") hide(true);
  });

  window.addEventListener("scroll", function (e) {
    if (pop && pop.contains(e.target)) return;  // scrolling inside the preview keeps it open
    hide(true);
  }, true);
})();
