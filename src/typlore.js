// typlore. Copyright 2026 Pablo Jakubowicz. SPDX-License-Identifier: Apache-2.0
// typlore in the browser: the citation on/off toggle, hover previews of cited lines,
// diagram nodes that show their code on a click, and diagram walkthroughs (each step
// lights its part of the diagram; Play steps through on its own).
// Clicking a citation is a plain link, and a walkthrough without this script shows its
// overview, so pages still work without it.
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
  root.classList.add("tl-js");  // CSS shows script-only controls (Play, the node hint)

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

  // ---- preview of cited lines: on hover for a citation, pinned by a click on a node ----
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
  // ---- diagram nodes: a click shows the code behind the node ----
  // A node with code has a hidden link (.tl-node-src) listing the colours only that node
  // is painted with; the clicked shape's fill or stroke finds it.
  function nodeSource(target) {
    var svg = target && target.closest ? target.closest(".tl-diagram svg") : null;
    if (!svg) return null;
    var links = svg.closest(".tl-diagram").querySelectorAll(".tl-node-src");
    for (var el = target; links.length && el && el !== svg; el = el.parentNode) {
      var paints = [el.getAttribute("fill"), el.getAttribute("stroke")];
      for (var i = 0; i < links.length; i++) {
        var keys = (links[i].getAttribute("data-tl-keys") || "").split(" ");
        if (paints.some(function (c) { return c && keys.indexOf(c) !== -1; })) {
          // Sit next to the node's box (painted with its first key), not a single letter.
          return { link: links[i], at: svg.querySelector('[fill="' + keys[0] + '"]') || el };
        }
      }
    }
    return null;
  }
  document.addEventListener("click", function (e) {
    if (pop && pop.contains(e.target)) return;
    var hit = root.classList.contains(OFF) ? null : nodeSource(e.target);
    if (hit) show(hit.link, hit.at, true);
    else if (pinned) hide(true);
  });

  // ---- diagram walkthroughs ----
  // Hover or focus previews a step; a click pins it (click again to unpin). Leaving the
  // list returns to the pinned step, or to the overview.
  function showStep(walk, n) {
    walk.setAttribute("data-step", String(n));  // the walkthrough's own CSS lights step n
    stepItems(walk).forEach(function (li) {
      li.classList.toggle("tl-step-on", li.getAttribute("data-step") === String(n));
    });
  }
  function stepItems(walk) {
    return Array.prototype.slice.call(walk.querySelectorAll(".tl-walk-steps li[data-step]"));
  }
  function stepOf(target) {
    var li = target && target.closest ? target.closest(".tl-walk-steps li[data-step]") : null;
    return li ? { li: li, walk: li.closest(".tl-walk") } : null;
  }

  // Play: show each step in turn, for about as long as it takes to read, then return to
  // the overview. The button pauses and resumes; pointing at or clicking a step pauses.
  var plays = new WeakMap();  // walkthrough -> { n: the step showing, timer }
  function playState(walk, playing, n) {
    var button = walk.querySelector(".tl-walk-play");
    if (!button) return;
    button.setAttribute("aria-pressed", String(playing));
    var label = button.querySelector(".tl-play-label");
    if (label) label.textContent = playing ? "Pause" : n ? "Resume" : "Play";
    var progress = walk.querySelector(".tl-walk-progress");
    if (progress) progress.textContent = !n ? "" : (playing ? "Step " : "Paused at step ") + n + " of " + stepItems(walk).length;
  }
  function pause(walk) {
    var st = plays.get(walk);
    if (!st || !st.timer) return;
    clearTimeout(st.timer);
    st.timer = 0;
    playState(walk, false, st.n);
  }
  function advance(walk) {
    var st = plays.get(walk), items = stepItems(walk);
    if (!st || !document.contains(walk)) return;
    if (st.n >= items.length) {
      plays.delete(walk);
      playState(walk, false, 0);
      showStep(walk, walk.getAttribute("data-pinned") || 0);
      return;
    }
    st.n += 1;
    var li = items[st.n - 1];
    showStep(walk, st.n);
    playState(walk, true, st.n);
    if (li.scrollIntoView) li.scrollIntoView({ block: "nearest" });
    var hidden = li.querySelector(".tl-sr");    // the screen-reader line isn't on screen to read
    var chars = li.textContent.length - (hidden ? hidden.textContent.length : 0);
    var read = Math.max(2200, Math.min(6500, 1200 + 38 * chars));
    st.timer = setTimeout(function () { advance(walk); }, read);
  }
  document.addEventListener("click", function (e) {
    var button = e.target.closest && e.target.closest(".tl-walk-play");
    var walk = button && button.closest(".tl-walk");
    if (!walk) return;
    var st = plays.get(walk);
    if (st && st.timer) { pause(walk); return; }
    if (!st) plays.set(walk, { n: 0, timer: 0 });
    advance(walk);
  });

  document.addEventListener("mouseover", function (e) {
    var s = stepOf(e.target);
    if (s) { pause(s.walk); showStep(s.walk, s.li.getAttribute("data-step")); }
  });
  document.addEventListener("focusin", function (e) {
    var s = stepOf(e.target);
    if (s) showStep(s.walk, s.li.getAttribute("data-step"));
  });
  document.addEventListener("mouseout", function (e) {
    var s = stepOf(e.target);
    if (!s || (e.relatedTarget && s.walk.querySelector(".tl-walk-steps").contains(e.relatedTarget))) return;
    showStep(s.walk, s.walk.getAttribute("data-pinned") || 0);
  });
  document.addEventListener("click", function (e) {
    var s = stepOf(e.target);
    if (!s || (e.target.closest && e.target.closest("a"))) return;
    var n = s.li.getAttribute("data-step");
    var wasPinned = s.walk.getAttribute("data-pinned") === n;
    pause(s.walk);
    s.walk.querySelectorAll(".tl-step-pinned").forEach(function (li) { li.classList.remove("tl-step-pinned"); });
    if (wasPinned) { s.walk.removeAttribute("data-pinned"); showStep(s.walk, 0); return; }
    s.walk.setAttribute("data-pinned", n);
    s.li.classList.add("tl-step-pinned");
    showStep(s.walk, n);
  });
  document.addEventListener("keydown", function (e) {
    var s = stepOf(e.target);
    if (!s || (e.key !== "ArrowDown" && e.key !== "ArrowUp")) return;
    var items = stepItems(s.walk);
    var next = items[items.indexOf(s.li) + (e.key === "ArrowDown" ? 1 : -1)];  // skips phase headings
    if (next) { e.preventDefault(); next.focus(); }
  });

  window.addEventListener("scroll", function (e) {
    if (pop && pop.contains(e.target)) return;  // scrolling inside the preview keeps it open
    hide(true);
  }, true);
})();
