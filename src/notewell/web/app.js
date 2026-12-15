/* Notewell PWA: hash-routed reader over the prebuilt JSON in data/. */
(function () {
  "use strict";
  var main = document.getElementById("main");
  var side = document.getElementById("side");
  var box = document.getElementById("q");
  var cache = {};

  function getJSON(url) {
    if (!cache[url]) {
      cache[url] = fetch(url).then(function (r) {
        if (!r.ok) throw new Error(url + " " + r.status);
        return r.json();
      });
    }
    return cache[url];
  }
  function h(tag, attrs, kids) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === "text") e.textContent = attrs[k]; else e.setAttribute(k, attrs[k]);
    });
    (kids || []).forEach(function (c) { e.appendChild(c); });
    return e;
  }
  function link(slug, title) { return h("a", { href: "#/note/" + slug, text: title }); }
  function tagChip(t) { return h("a", { class: "tag", href: "#/tag/" + t, text: "#" + t }); }
  function show(nodes, title) {
    main.textContent = "";
    nodes.forEach(function (n) { main.appendChild(n); });
    if (title) document.title = title + " \u00b7 " + (cache.title || "Notewell");
    window.scrollTo(0, 0);
    side.classList.remove("open");
  }
  function list(items, render) {
    var ul = h("ul", { class: "results" });
    items.forEach(function (i) { ul.appendChild(h("li", {}, render(i))); });
    return ul;
  }

  function home() {
    return getJSON("data/notes.json").then(function (d) {
      var recent = d.notes.slice(0, 15);
      show([
        h("h1", { text: d.title }),
        h("p", { class: "meta", text: d.notes.length + " notes. Most recent:" }),
        list(recent, function (n) {
          return [link(n.slug, n.title), h("small", { text: n.date })];
        })
      ], null);
    });
  }
  function note(slug) {
    return getJSON("data/notes/" + encodeURIComponent(slug) + ".json").then(function (n) {
      var article = h("article");
      article.innerHTML = n.html; // generated and escaped by the Python renderer at build time
      var kids = [h("h1", { text: n.title }),
        h("p", { class: "meta" }, [document.createTextNode(n.date + " ")].concat(n.tags.map(tagChip)))];
      kids.push(article);
      var back = h("section", { class: "panel" }, [h("h2", { text: "Backlinks (" + n.backlinks.length + ")" })]);
      if (n.backlinks.length) {
        var ul = h("ul");
        n.backlinks.forEach(function (b) { ul.appendChild(h("li", {}, [link(b.slug, b.title)])); });
        back.appendChild(ul);
      } else back.appendChild(h("p", { class: "meta", text: "No notes link here yet." }));
      kids.push(back);
      show(kids, n.title);
    }).catch(function () { show([h("h1", { text: "Not found" }), h("p", { text: "No note called " + slug + "." })]); });
  }
  function tag(t) {
    return getJSON("data/notes.json").then(function (d) {
      var hits = d.notes.filter(function (n) { return n.tags.indexOf(t) >= 0; });
      show([h("h1", { text: "#" + t }), list(hits, function (n) { return [link(n.slug, n.title)]; })], "#" + t);
    });
  }
  function tags() {
    return getJSON("data/notes.json").then(function (d) {
      var counts = {};
      d.notes.forEach(function (n) { n.tags.forEach(function (t) { counts[t] = (counts[t] || 0) + 1; }); });
      var wrap = h("p");
      Object.keys(counts).sort().forEach(function (t) {
        var chip = tagChip(t); chip.textContent += " " + counts[t]; wrap.appendChild(chip);
      });
      show([h("h1", { text: "Tags" }), wrap], "Tags");
    });
  }
  function results(q) {
    return getJSON("data/search-index.json").then(function (idx) {
      var hits = window.NotewellSearch.search(idx, q, 30);
      var body = hits.length ? list(hits, function (r) {
        return [link(r.id, r.title), h("small", { text: r.snippet })];
      }) : h("p", { class: "meta", text: "No matches." });
      show([h("h1", { text: "Search" }), h("p", { class: "meta", text: hits.length + " result(s) for \u201c" + q + "\u201d" }), body], "Search");
    });
  }

  function graph() {
    return getJSON("data/graph.json").then(function (g) {
      var canvas = h("canvas", { id: "graph" });
      show([h("h1", { text: "Graph" }), h("p", { class: "meta", text: "Tap a note to open it." }), canvas], "Graph");
      var ctx = canvas.getContext("2d");
      var dpr = window.devicePixelRatio || 1;
      var w = canvas.clientWidth, hgt = canvas.clientHeight;
      canvas.width = w * dpr; canvas.height = hgt * dpr; ctx.scale(dpr, dpr);
      var byId = {};
      var nodes = g.nodes.map(function (n, i) {
        var a = (i / g.nodes.length) * Math.PI * 2;
        var o = { id: n.id, title: n.title, deg: n.degree, x: w / 2 + Math.cos(a) * w / 3,
          y: hgt / 2 + Math.sin(a) * hgt / 3, vx: 0, vy: 0 };
        byId[n.id] = o; return o;
      });
      var edges = g.links.map(function (l) { return [byId[l.source], byId[l.target]]; });
      var css = getComputedStyle(document.documentElement);
      var fg = css.getPropertyValue("--fg"), accent = css.getPropertyValue("--accent"), line = css.getPropertyValue("--muted");
      var ticks = 0;
      function step() {
        var i, j, a, b, dx, dy, d2, d, f;
        for (i = 0; i < nodes.length; i++) for (j = i + 1; j < nodes.length; j++) {
          a = nodes[i]; b = nodes[j]; dx = a.x - b.x; dy = a.y - b.y; d2 = dx * dx + dy * dy + 0.01; d = Math.sqrt(d2);
          f = 2500 / d2; a.vx += dx / d * f; a.vy += dy / d * f; b.vx -= dx / d * f; b.vy -= dy / d * f;
        }
        edges.forEach(function (e) {
          dx = e[1].x - e[0].x; dy = e[1].y - e[0].y; d = Math.sqrt(dx * dx + dy * dy) + 0.01; f = (d - 90) * 0.02;
          e[0].vx += dx / d * f; e[0].vy += dy / d * f; e[1].vx -= dx / d * f; e[1].vy -= dy / d * f;
        });
        nodes.forEach(function (n) {
          n.vx += (w / 2 - n.x) * 0.004; n.vy += (hgt / 2 - n.y) * 0.004;
          n.x = Math.max(20, Math.min(w - 20, n.x + n.vx)); n.y = Math.max(20, Math.min(hgt - 20, n.y + n.vy));
          n.vx *= 0.85; n.vy *= 0.85;
        });
      }
      function draw() {
        ctx.clearRect(0, 0, w, hgt);
        ctx.strokeStyle = line; ctx.globalAlpha = 0.5; ctx.beginPath();
        edges.forEach(function (e) { ctx.moveTo(e[0].x, e[0].y); ctx.lineTo(e[1].x, e[1].y); });
        ctx.stroke(); ctx.globalAlpha = 1; ctx.font = "12px system-ui, sans-serif"; ctx.textAlign = "center";
        nodes.forEach(function (n) {
          ctx.fillStyle = accent; ctx.beginPath(); ctx.arc(n.x, n.y, 4 + Math.min(n.deg, 8), 0, 7); ctx.fill();
          ctx.fillStyle = fg; ctx.fillText(n.title.slice(0, 22), n.x, n.y - 10 - Math.min(n.deg, 8));
        });
      }
      (function loop() {
        if (!document.body.contains(canvas)) return;
        step(); draw();
        if (++ticks < 300) requestAnimationFrame(loop);
      })();
      canvas.addEventListener("pointerup", function (ev) {
        var r = canvas.getBoundingClientRect(), x = ev.clientX - r.left, y = ev.clientY - r.top, best = null, bd = 28 * 28;
        nodes.forEach(function (n) { var d = (n.x - x) * (n.x - x) + (n.y - y) * (n.y - y); if (d < bd) { bd = d; best = n; } });
        if (best) location.hash = "#/note/" + best.id;
      });
    });
  }

  function route() {
    var m = location.hash.replace(/^#\/?/, "").split("/");
    var kind = m[0] || "", arg = decodeURIComponent(m.slice(1).join("/"));
    box.value = "";
    if (kind === "note" && arg) return note(arg);
    if (kind === "tag" && arg) return tag(arg);
    if (kind === "tags") return tags();
    if (kind === "graph") return graph();
    return home();
  }

  var timer;
  box.addEventListener("input", function () {
    clearTimeout(timer);
    timer = setTimeout(function () {
      var q = box.value.trim();
      if (q) results(q); else route();
    }, 120);
  });
  document.getElementById("menu").addEventListener("click", function () {
    var open = side.classList.toggle("open");
    this.setAttribute("aria-expanded", open ? "true" : "false");
  });
  window.addEventListener("hashchange", route);

  function offline() { document.getElementById("offline").hidden = navigator.onLine; }
  window.addEventListener("online", offline);
  window.addEventListener("offline", offline);
  offline();

  getJSON("data/notes.json").then(function (d) {
    cache.title = d.title;
    var ul = document.getElementById("note-list");
    d.notes.slice().sort(function (a, b) { return a.title.localeCompare(b.title); }).forEach(function (n) {
      ul.appendChild(h("li", {}, [link(n.slug, n.title)]));
    });
  }).then(route).catch(function (e) {
    main.textContent = "Could not load notes: " + e.message;
  });

  if ("serviceWorker" in navigator && (location.protocol === "https:" || location.hostname === "localhost" || location.hostname === "127.0.0.1")) {
    navigator.serviceWorker.register("sw.js").catch(function () {});
  }
})();
