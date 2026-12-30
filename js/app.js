/* Official Dredd XXX clone — hash-routed SPA, data from data/site.json */
(function () {
  "use strict";

  var PAGE_SIZE = 12;
  var SITE_PASSWORD = "cheeks6767";
  var PASS_KEY = "dredd-pass-ok";
  var state = { data: null, scenes: [], bySlug: {} };

  function normPass(v) {
    // iOS keyboards/autofill can capitalise or add spaces: compare on a clean lowercase value.
    return String(v == null ? "" : v).replace(/\s+/g, "").toLowerCase();
  }

  function passUnlocked() {
    try { return localStorage.getItem(PASS_KEY) === "1"; } catch (e) { return false; }
  }
  function unlockSite() {
    try { localStorage.setItem(PASS_KEY, "1"); } catch (e) {}
    var g = $("#passGate");
    if (g) g.classList.add("hidden");
  }
  function lockSite() {
    try { localStorage.removeItem(PASS_KEY); } catch (e) {}
    var g = $("#passGate");
    if (!g) return;
    g.classList.remove("hidden");
    var inp = $("#passInput");
    if (inp) { inp.value = ""; inp.focus(); }
  }

  function $(sel, root) { return (root || document).querySelector(sel); }
  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }
  function fmtDur(sec) {
    sec = Math.max(0, Math.floor(sec || 0));
    var h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60);
    if (h > 0) return h + "h " + (m < 10 ? "0" + m : m) + " min";
    return m + " min";
  }
  function fmtDate(iso) {
    if (!iso) return "";
    var p = String(iso).split("-");
    if (p.length !== 3) return iso;
    var d = new Date(Date.UTC(+p[0], +p[1] - 1, +p[2]));
    try {
      return d.toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric", timeZone: "UTC" });
    } catch (e) { return iso; }
  }
  function cardImg(s) {
    if (!s.thumb) return "";
    return '<img loading="lazy" referrerpolicy="no-referrer" src="' + esc(s.thumb) + '" alt="' + esc(s.title) + '" onerror="this.style.display=\'none\'">';
  }
  function excerptOf(s) {
    if (s.blurb) return s.blurb;
    var who = (s.pornstars || []).map(function (p) { return p.name; }).join(", ");
    return "Full-length Dredd scene" + (who ? " with " + who : "") + " — " + fmtDur(s.dur) + ", complete and uncut.";
  }
  function sceneCount(n) {
    return n + (n === 1 ? " scene" : " scenes");
  }

  /* ------------------------------------------------------------------ data */

  function load() {
    return fetch("data/site.json", { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (d) {
        state.data = d;
        state.scenes = d.scenes || [];
        state.scenes.forEach(function (s) { if (s.slug) state.bySlug[s.slug] = s; state.bySlug[s.id] = s; });
        render();
      });
  }

  /* ------------------------------------------------------------------ pieces */

  function cardHTML(s) {
    var dateLine = [];
    var d = fmtDate(s.date);
    if (d) dateLine.push(d);
    dateLine.push(fmtDur(s.dur));
    return '<a class="card" href="#/scene/' + encodeURIComponent(s.slug) + '">' +
      '<div class="thumb">' + cardImg(s) + '<span class="chip">FULL ' + esc(fmtDur(s.dur)) + '</span></div>' +
      '<div class="body">' +
      '<h3>' + esc(s.title) + '</h3>' +
      '<div class="date">' + esc(dateLine.join(" · ")) + '</div>' +
      '<div class="excerpt">' + esc(excerptOf(s)) + '</div>' +
      '<span class="trailer">Watch Full Scene »</span>' +
      '</div></a>';
  }

  function sectionBar(title, viewAllHref) {
    return '<div class="section-bar"><h2>' + esc(title) + '</h2>' +
      (viewAllHref ? '<a class="btn-orange" href="' + viewAllHref + '">VIEW ALL</a>' : '') + '</div>';
  }

  function ctaBand(headline, bg, btnText, href) {
    var style = bg ? ' style="background-image:url(' + esc(bg) + ')"' : "";
    return '<section class="cta-band"' + style + '>' +
      '<h3>' + esc(headline) + '</h3>' +
      '<a class="btn-orange" href="' + href + '">' + esc(btnText) + '</a></section>';
  }

  function ctaBgFor(i) {
    var d = state.data;
    if (d.ctaBg && d.ctaBg.length) return d.ctaBg[i % d.ctaBg.length];
    var s = state.scenes[(i * 5 + 2) % Math.max(1, state.scenes.length)];
    return s ? s.thumb : "";
  }

  function paginationHTML(total, page, base) {
    var pages = Math.ceil(total / PAGE_SIZE);
    if (pages <= 1) return "";
    var out = ['<div class="pagination">'];
    var nums = [];
    for (var i = 1; i <= pages; i++) {
      if (i <= 2 || i > pages - 2 || Math.abs(i - page) <= 3) {
        nums.push(i);
      } else if (nums.length && nums[nums.length - 1] !== "...") {
        nums.push("...");
      }
    }
    for (var k = 0; k < nums.length; k++) {
      var n = nums[k];
      if (n === "...") out.push('<span class="gap">…</span>');
      else if (n === page) out.push('<span class="current">Page' + n + '</span>');
      else out.push('<a href="' + base + n + '">Page' + n + '</a>');
    }
    out.push('</div>');
    return out.join("");
  }

  function slicePage(list, page) {
    var p = Math.max(1, Math.min(page || 1, Math.max(1, Math.ceil(list.length / PAGE_SIZE))));
    return { items: list.slice((p - 1) * PAGE_SIZE, p * PAGE_SIZE), page: p };
  }

  /* ------------------------------------------------------------------ views */

  function viewHome() {
    var d = state.data;
    var official = state.scenes.filter(function (s) { return s.official; });
    var latest = official[0] || state.scenes[0];
    var newReleases = official.slice(0, 8);
    if (newReleases.length < 8) newReleases = newReleases.concat(state.scenes.filter(function (s) { return !s.official && newReleases.indexOf(s) < 0; }).slice(0, 8 - newReleases.length));
    var legendary = official.slice(8, 14);
    if (legendary.length < 6) legendary = legendary.concat(state.scenes.filter(function (s) { return legendary.indexOf(s) < 0 && newReleases.indexOf(s) < 0; }).slice(0, 6 - legendary.length));

    var html = "";
    // hero
    var heroVids = d.hero || [];
    if (heroVids.length) {
      html += '<section class="hero" id="hero"><video id="heroVid" autoplay muted loop playsinline poster="' + esc(latest ? latest.thumb : "") + '">' +
        '<source src="' + esc(heroVids[0]) + '" type="video/mp4"></video>' +
        '<img class="hero-logo" src="assets/logo.png" alt="Dredd XXX"></section>';
    } else {
      html += '<section class="hero"><img class="hero-still" referrerpolicy="no-referrer" src="' + esc(latest ? latest.thumb : "") + '" alt="Dredd XXX">' +
        '<img class="hero-logo" src="assets/logo.png" alt="Dredd XXX"></section>';
    }
    // latest video
    if (latest) {
      html += '<section class="band-white"><h1>Latest Dredd Video</h1></section>' +
        '<section class="latest">' +
        (latest.thumb ? '<img class="still" referrerpolicy="no-referrer" src="' + esc(latest.thumb) + '" alt="' + esc(latest.title) + '">' : '') +
        '<h1>' + esc(latest.title) + '</h1>' +
        (latest.blurb ? '<p>' + esc(latest.blurb) + '</p>' : '<p>' + esc(excerptOf(latest)) + '</p>') +
        '<a class="trailer" href="#/scene/' + encodeURIComponent(latest.slug) + '">Watch Full Scene »</a>' +
        '</section>';
    }
    // welcome
    html += '<section class="band-white"><h2 class="h1">The Official Dredd XXX Website</h2>' +
      '<div class="welcome">Welcome to the only official site for Dredd and all of his exclusive, never before released scenes! New updates are added weekly featuring the hottest porn stars and content creators!</div></section>';

    // upcoming
    var up = (d.upcoming && d.upcoming.length) ? d.upcoming[0] : null;
    if (up) {
      html += '<section class="upcoming"><h2>Upcoming Scene</h2><div class="up-card">' +
        (up.thumb ? '<a href="' + esc(up.link) + '" target="_blank" rel="noopener"><img referrerpolicy="no-referrer" src="' + esc(up.thumb) + '" alt="' + esc(up.title) + '"></a>' : '') +
        '<div class="up-title">' + esc(up.title) + '</div>' +
        '<div class="up-date">Drops ' + esc(fmtDate(up.date)) + '</div></div></section>';
    }

    // new releases
    html += sectionBar("New Releases", "#/scenes/1") +
      '<div class="listing">' + newReleases.map(cardHTML).join("") + '</div>';

    // CTA 1
    html += ctaBand("JOIN NOW TO GET ACCESS TO NEVER BEFORE RELEASED SCENES!", ctaBgFor(0), "CLICK HERE TO JOIN", "#/join");

    // featured pornstars
    var stars = (d.pornstars || []).slice(0, 14);
    if (stars.length) {
      html += sectionBar("Featured Pornstars", "#/performers") +
        '<div class="porn-row">' + stars.map(function (p) {
          return '<a class="porn-tile" href="#/pornstar/' + encodeURIComponent(p.slug) + '">' +
            '<div class="pic">' + (p.thumb ? '<img loading="lazy" referrerpolicy="no-referrer" src="' + esc(p.thumb) + '" alt="' + esc(p.name) + '" onerror="this.style.display=\'none\'">' : '') + '</div>' +
            '<div class="nm">' + esc(p.name) + '</div><div class="ct">' + sceneCount(p.count) + '</div></a>';
        }).join("") + '</div>';
    }

    // legendary scenes
    html += sectionBar("Legendary Scenes", "#/scenes/1") +
      '<div class="listing">' + legendary.map(cardHTML).join("") + '</div>';

    // CTA 2
    html += ctaBand("JOIN NOW TO GET ACCESS TO ALL OF DREDD'S BEST SCENES!", ctaBgFor(1), "CLICK HERE TO JOIN", "#/join");

    $("#app").innerHTML = html;
    startHero(heroVids);
  }

  var heroTimer = null;
  function startHero(vids) {
    if (heroTimer) { clearInterval(heroTimer); heroTimer = null; }
    if (!vids || vids.length < 2) return;
    var i = 0;
    heroTimer = setInterval(function () {
      var v = $("#heroVid");
      if (!v) { clearInterval(heroTimer); heroTimer = null; return; }
      i = (i + 1) % vids.length;
      v.innerHTML = '<source src="' + vids[i].replace(/"/g, "") + '" type="video/mp4">';
      v.load();
      var p = v.play();
      if (p && p.catch) p.catch(function () {});
    }, 18000);
  }

  function viewScene(slug) {
    var s = state.bySlug[slug];
    if (!s) { $("#app").innerHTML = '<div class="page-head"><h1>Scene Not Found</h1></div>'; return; }
    var meta = [];
    if (s.date) meta.push('<span>' + esc(fmtDate(s.date)) + '</span>');
    (s.categories || []).forEach(function (c) {
      meta.push('<a href="#/category/' + encodeURIComponent(c.slug) + '/1">' + esc(c.name) + '</a>');
    });
    (s.pornstars || []).forEach(function (p) {
      meta.push('<a href="#/pornstar/' + encodeURIComponent(p.slug) + '/1">' + esc(p.name) + '</a>');
    });
    meta.push('<span>' + esc(fmtDur(s.dur)) + ' · complete scene</span>');

    var player = s.play && s.play.kind === "iframe"
      ? '<iframe src="' + esc(s.play.url) + '" allowfullscreen allow="autoplay; encrypted-media; fullscreen; picture-in-picture" referrerpolicy="no-referrer" scrolling="no"></iframe>'
      : '<video controls playsinline preload="metadata" poster="' + esc(s.thumb) + '" src="' + esc(s.play ? s.play.url : "") + '"></video>';

    var related = state.scenes.filter(function (o) {
      if (o.id === s.id) return false;
      var sameCat = (o.categories || []).some(function (c) { return (s.categories || []).some(function (x) { return x.slug === c.slug; }); });
      var sameStar = (o.pornstars || []).some(function (p) { return (s.pornstars || []).some(function (x) { return x.slug === p.slug; }); });
      return sameCat || sameStar;
    }).slice(0, 6);

    var html = '<section class="scene">' +
      '<h1>' + esc(s.title) + '</h1>' +
      '<div class="meta">' + meta.join(" · ") + '</div>' +
      (s.blurb ? '<div class="desc">' + esc(s.blurb) + '</div>' : '') +
      '<div class="player">' + player + '</div>' +
      '<div class="under">Watch the entire scene — free &amp; uncut</div>' +
      '<div class="durline">Runtime ' + esc(fmtDur(s.dur)) + ' · full-length, nothing clipped' +
      (s.officialUrl ? ' · <a href="' + esc(s.officialUrl) + '" target="_blank" rel="noopener">official page</a>' : '') + '</div>' +
      '</section>';
    html += ctaBand("JOIN NOW & GET ACCESS TO ALL OF DREDD'S BEST SCENES!", ctaBgFor(1), "CLICK HERE TO JOIN", "#/join");
    if (related.length) {
      html += sectionBar("More Dredd Scenes", "#/scenes/1") +
        '<div class="listing">' + related.map(cardHTML).join("") + '</div>';
    }
    $("#app").innerHTML = html;
    window.scrollTo(0, 0);
  }

  function archiveView(headTitle, sub, list, page, base) {
    var sp = slicePage(list, page);
    var html = '<div class="page-head"><h1>' + esc(headTitle) + '</h1>' +
      (sub ? '<div class="sub">' + esc(sub) + '</div>' : '') + '</div>' +
      '<div class="listing">' + sp.items.map(cardHTML).join("") + '</div>' +
      paginationHTML(list.length, sp.page, base);
    $("#app").innerHTML = html;
  }

  function viewCategories() {
    var d = state.data;
    var html = '<div class="page-head"><h1>DREDD XXX MOVIE CATEGORIES</h1></div>' +
      '<div class="cat-tiles">' + (d.categories || []).map(function (c) {
        return '<a class="cat-tile" href="#/category/' + encodeURIComponent(c.slug) + '/1">' +
          (c.thumb ? '<img loading="lazy" referrerpolicy="no-referrer" src="' + esc(c.thumb) + '" alt="' + esc(c.name) + '" onerror="this.style.display=\'none\'">' : '') +
          '<span class="badge">' + c.count + '</span>' +
          '<span class="label">' + esc(c.name) + '</span></a>';
      }).join("") + '</div>';
    $("#app").innerHTML = html;
  }

  function viewJoin() {
    var n = state.scenes.length;
    var html = '<div class="page-head"><h1>Join Now</h1>' +
      '<div class="sub">Choose your membership option below for instant access to all of Dredd\'s full-length scenes!</div></div>' +
      '<div class="join-wrap">' +
      '<p class="lead">Every one of Dredd\'s ' + n + ' full-length scenes on this site plays free, complete and uncut — no sign-up, no paywall.</p>' +
      '<a class="btn-orange" href="#/scenes/1">WATCH ALL ' + n + ' SCENES FREE</a>' +
      '<a class="btn-orange" href="#/categories">BROWSE CATEGORIES</a>' +
      '<a class="btn-orange" href="#/">LATEST RELEASES</a>' +
      '<div class="fine">All scenes are complete (20 min minimum), streamed from free mirrors. Official Dredd releases are linked to their official pages.</div>' +
      '</div>';
    $("#app").innerHTML = html;
  }

  function normQuery(s) {
    return String(s == null ? "" : s).toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  }

  function searchScenes(raw) {
    var q = normQuery(raw);
    if (q.length < 2) return [];
    var qs = q.replace(/ /g, "-");
    return state.scenes.filter(function (s) {
      if (normQuery(s.title).indexOf(q) >= 0) return true;
      return (s.pornstars || []).some(function (p) {
        return normQuery(p.name).indexOf(q) >= 0 || String(p.slug || "").indexOf(qs) >= 0;
      });
    });
  }

  function viewPerformers() {
    var all = (state.data.pornstars || []).slice().sort(function (a, b) {
      return String(a.name || "").localeCompare(String(b.name || ""), "en", { sensitivity: "base" });
    });
    var html = '<div class="page-head"><h1>Dredd XXX Pornstars</h1>' +
      '<div class="sub">' + all.length + ' performers — search or tap one for every full-length scene</div></div>' +
      '<div class="perf-search-wrap">' +
      '<input id="perfSearch" class="perf-search" type="search" placeholder="Search performer or scene…" aria-label="Search performers" autocomplete="off" autocapitalize="none" autocorrect="off" spellcheck="false" enterkeyhint="search">' +
      '</div><div id="perfCount" class="perf-count"></div>' +
      '<div id="perfGrid" class="perf-grid"></div>' +
      '<div id="perfSceneHead"></div><div id="perfScenes" class="perf-scenes"></div>';
    $("#app").innerHTML = html;
    var grid = $("#perfGrid"), count = $("#perfCount"), input = $("#perfSearch");
    var sceneHead = $("#perfSceneHead"), sceneBox = $("#perfScenes");
    var shown = all;

    function tile(p) {
      var pic = p.thumb
        ? '<img loading="lazy" referrerpolicy="no-referrer" src="' + esc(p.thumb) + '" alt="' + esc(p.name) + '" onerror="this.style.display=\'none\'">'
        : '<span class="initial">' + esc(String(p.name || "?").charAt(0).toUpperCase()) + '</span>';
      return '<a class="perf-card" href="#/pornstar/' + encodeURIComponent(p.slug) + '/1">' +
        '<div class="pic">' + pic + '</div>' +
        '<div class="nm">' + esc(p.name) + '</div><div class="ct">' + sceneCount(p.count) + '</div></a>';
    }

    function norm(s) {
      return String(s == null ? "" : s).toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
    }

    function draw(raw) {
      var q = norm(raw);
      shown = all.filter(function (p) {
        if (!q) return true;
        return norm(p.name).indexOf(q) >= 0 || norm(p.slug).replace(/ /g, "-").indexOf(q.replace(/ /g, "-")) >= 0;
      });
      count.textContent = !q ? all.length + " performers"
        : shown.length ? shown.length + " performer" + (shown.length === 1 ? "" : "s") + " matching “" + raw.trim() + "”"
        : "No performer found for “" + raw.trim() + "”";
      grid.innerHTML = shown.length
        ? shown.map(tile).join("")
        : '<div class="perf-empty" style="grid-column:1/-1">No performer matches that name — try fewer letters or the scene search below.</div>';

      // Scene results appear once the query is meaningful (2+ chars): title or performer match.
      var hits = [];
      if (q.length >= 2) {
        hits = searchScenes(raw);
        sceneHead.style.display = "";
        sceneBox.style.display = "";
        sceneHead.innerHTML = sectionBar(hits.length + " " + (hits.length === 1 ? "scene" : "scenes") + " matching “" + raw.trim() + "”",
          hits.length ? "#/search/" + encodeURIComponent(raw.trim()) + "/1" : "#/scenes/1");
        sceneBox.innerHTML = hits.length
          ? '<div class="listing">' + hits.slice(0, 12).map(cardHTML).join("") + '</div>' +
            (hits.length > 12 ? '<div class="perf-empty">+ ' + (hits.length - 12) + ' more — narrow the search or tap a performer above.</div>' : '')
          : '<div class="perf-empty">No scenes match “' + esc(raw.trim()) + '”.</div>';
      } else {
        sceneHead.innerHTML = "";
        sceneBox.innerHTML = "";
        sceneHead.style.display = "none";
        sceneBox.style.display = "none";
      }
    }

    draw("");
    if (input) {
      input.addEventListener("input", function () { draw(input.value); });
      input.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter" || ev.keyCode === 13) {
          ev.preventDefault();
          if (shown.length) location.hash = "#/pornstar/" + encodeURIComponent(shown[0].slug) + "/1";
        }
      });
    }
  }

  function viewLogin() {
    var open = passUnlocked();
    var html = '<div class="page-head"><h1>Login</h1>' +
      '<div class="sub">' + (open ? 'The site is unlocked on this device.' : 'Enter the site password to unlock every scene.') + '</div></div>' +
      '<div class="join-wrap">' +
      (open
        ? '<p class="lead">You\'re in — all ' + state.scenes.length + ' full-length scenes are unlocked.</p>' +
          '<a class="btn-orange" href="#/scenes/1">WATCH ALL ' + state.scenes.length + ' SCENES</a>' +
          '<button class="btn-orange" type="button" id="lockNow">LOCK THE SITE</button>'
        : '<form id="loginForm" class="pass-form" autocomplete="off" novalidate>' +
          '<input id="loginInput" class="pass-input" type="password" placeholder="Password" aria-label="Site password"' +
          ' autocapitalize="none" autocorrect="off" spellcheck="false" enterkeyhint="go" autocomplete="off">' +
          '<div id="loginError" class="pass-error" role="alert"></div>' +
          '<button class="btn-orange" type="submit">UNLOCK</button></form>') +
      '</div>';
    $("#app").innerHTML = html;
    if (open) {
      var b = $("#lockNow");
      if (b) b.addEventListener("click", function () { lockSite(); render(); });
    } else {
      var f = $("#loginForm");
      if (f) {
        var lin = $("#loginInput"), lerr = $("#loginError"), lbtn = f.querySelector("button[type=submit]");
        var tryLogin = function (ev) {
          if (ev) ev.preventDefault();
          if (passUnlocked()) return;
          if (lin && normPass(lin.value) === normPass(SITE_PASSWORD)) { unlockSite(); render(); }
          else if (lerr) {
            lerr.textContent = "Wrong password — try again.";
            if (lin) { lin.value = ""; lin.focus(); }
          }
        };
        f.addEventListener("submit", tryLogin);
        if (lbtn) lbtn.addEventListener("click", tryLogin);
        if (lin) lin.addEventListener("keydown", function (ev) {
          if (ev.key === "Enter" || ev.keyCode === 13) tryLogin(ev);
        });
      }
    }
  }

  function viewOfficialCatalogue() {
    var d = state.data;
    var list = d.unmatchedOfficial || [];
    var html = '<div class="page-head"><h1>Official Scenes</h1>' +
      '<div class="sub">' + list.length + ' official Dredd scenes without a free full-length mirror yet — open on OfficialDreddXXX.com</div></div>' +
      '<div class="off-list">' + list.map(function (o) {
        return '<a class="off-item" href="' + esc(o.link) + '" target="_blank" rel="noopener">' +
          '<div class="thumb">' + (o.thumb ? '<img loading="lazy" referrerpolicy="no-referrer" src="' + esc(o.thumb) + '" alt="' + esc(o.title) + '" onerror="this.style.display=\'none\'">' : '') + '</div>' +
          '<div class="t">' + esc(o.title) + '</div>' +
          '<div class="d">' + esc(fmtDate(o.date)) + ' · Official site</div></a>';
      }).join("") + '</div>';
    $("#app").innerHTML = html;
  }

  /* ------------------------------------------------------------------ router */

  function render() {
    if (!state.data) return;
    document.title = "Official Dredd XXX";
    var h = (location.hash || "#/").replace(/^#\/?/, "");
    var parts = h.split("/").filter(Boolean);
    var route = parts[0] || "";
    var arg = parts[1] ? decodeURIComponent(parts[1]) : "";
    var page = parts[2] ? parseInt(parts[2], 10) || 1 : 1;

    if (route === "scene") { viewScene(arg); document.title = (state.bySlug[arg] ? state.bySlug[arg].title : "") + " - The Official Dredd XXX"; return; }
    if (route === "categories") { viewCategories(); return; }
    if (route === "category") {
      var cl = state.scenes.filter(function (s) { return (s.categories || []).some(function (c) { return c.slug === arg; }); });
      var cname = (state.data.categories.find(function (c) { return c.slug === arg; }) || {}).name || arg.replace(/-/g, " ");
      archiveView("Scene Category: " + cname, cl.length + " full-length " + (cl.length === 1 ? "scene" : "scenes"), cl, page, "#/category/" + encodeURIComponent(arg) + "/");
      return;
    }
    if (route === "pornstar") {
      var plist = state.scenes.filter(function (s) { return (s.pornstars || []).some(function (p) { return p.slug === arg; }); });
      var pname = (state.data.pornstars.find(function (p) { return p.slug === arg; }) || {}).name || arg.replace(/-/g, " ");
      archiveView("Pornstar: " + pname, plist.length + " full-length " + (plist.length === 1 ? "scene" : "scenes"), plist, page, "#/pornstar/" + encodeURIComponent(arg) + "/");
      return;
    }
    if (route === "scenes") {
      var spage = parseInt(parts[1], 10) || 1;
      archiveView("All Dredd Scenes", state.scenes.length + " full-length scenes, complete and uncut", state.scenes, spage, "#/scenes/");
      return;
    }
    if (route === "join") { viewJoin(); return; }
    if (route === "performers") { viewPerformers(); return; }
    if (route === "search") {
      var hits = searchScenes(arg);
      archiveView("Search: " + arg,
        hits.length + " full-length " + (hits.length === 1 ? "scene" : "scenes") + " matching “" + arg + "”",
        hits, page, "#/search/" + encodeURIComponent(arg) + "/");
      return;
    }
    if (route === "login") { viewLogin(); return; }
    if (route === "official") { viewOfficialCatalogue(); return; }
    viewHome();
  }

  function route() { render(); if (!/#\/scene\//.test(location.hash)) window.scrollTo(0, 0); }

  /* ------------------------------------------------------------------ boot */

  function initAgeGate() {
    var gate = $("#ageGate");
    if (!gate) return;
    if (localStorage.getItem("dredd-age-ok") === "1") { gate.classList.add("hidden"); return; }
    var day = $("#ageDay"), year = $("#ageYear");
    for (var i = 1; i <= 31; i++) day.insertAdjacentHTML("beforeend", "<option>" + i + "</option>");
    for (var y = 2012; y >= 1930; y--) year.insertAdjacentHTML("beforeend", "<option>" + y + "</option>");
    var btn = $("#ageSubmit");
    if (btn) btn.addEventListener("click", function () {
      var remember = $("#ageRemember") && $("#ageRemember").checked;
      if (remember) localStorage.setItem("dredd-age-ok", "1");
      gate.classList.add("hidden");
    });
  }

  function initPassGate() {
    var gate = $("#passGate");
    if (!gate) return;
    var form = $("#passForm"), input = $("#passInput"), err = $("#passError"), btn = $("#passSubmit");
    // Always wire the gate: LOCK THE SITE re-shows it on a page that booted unlocked, and the
    // handlers must already be there or ENTER does a native submit and the gate stays dead.
    if (form && input) {
      var tryUnlock = function (ev) {
        if (ev) ev.preventDefault();
        if (gate.classList.contains("hidden")) return;
        if (normPass(input.value) === normPass(SITE_PASSWORD)) {
          if (err) err.textContent = "";
          unlockSite();
          if (/^#\/login/.test(location.hash)) render();
        } else {
          if (err) err.textContent = "Wrong password — try again.";
          input.value = "";
          input.focus();
        }
      };
      // Cover every way iOS can submit: button tap, keyboard Go/Enter, form submit.
      form.addEventListener("submit", tryUnlock);
      if (btn) btn.addEventListener("click", tryUnlock);
      input.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter" || ev.keyCode === 13) tryUnlock(ev);
      });
      var bringIntoView = function () {
        if (btn) setTimeout(function () { try { btn.scrollIntoView({ block: "nearest" }); } catch (e) {} }, 320);
      };
      input.addEventListener("focus", bringIntoView);
      input.addEventListener("input", bringIntoView);
    }
    if (passUnlocked()) gate.classList.add("hidden");
  }

  function boot() {
    initPassGate();
    initAgeGate();
    window.addEventListener("hashchange", route);
    load().catch(function (e) {
      $("#app").innerHTML = '<div class="loading">Could not load the catalogue: ' + esc(e.message) + '</div>';
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
