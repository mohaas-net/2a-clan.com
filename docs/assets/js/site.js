/* 2a-clan static site — small progressive enhancements. */
(function () {
  "use strict";

  /* Mobile navigation ----------------------------------------------------- */
  var toggle = document.querySelector(".nav-toggle");
  var nav = document.getElementById("primary-nav");

  function closeNav() {
    if (!nav) return;
    nav.classList.remove("is-open");
    if (toggle) toggle.setAttribute("aria-expanded", "false");
  }

  if (toggle && nav) {
    toggle.addEventListener("click", function () {
      var open = nav.classList.toggle("is-open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
    });

    document.addEventListener("click", function (event) {
      if (!nav.classList.contains("is-open")) return;
      if (nav.contains(event.target) || toggle.contains(event.target)) return;
      closeNav();
    });

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape") closeNav();
    });
  }

  /* Generic search: members ----------------------------------------------- */
  var memberSearch = document.getElementById("member-search");
  var memberGrids = document.querySelectorAll(".member-grid");
  var memberCount = document.getElementById("member-count");
  var memberEmpty = document.getElementById("member-empty");

  function filterMembers() {
    if (!memberSearch || !memberGrids.length) return;
    var query = memberSearch.value.trim().toLowerCase();
    var visible = 0;
    memberGrids.forEach(function (grid) {
      grid.querySelectorAll(".member-card").forEach(function (card) {
        var match = !query || (card.getAttribute("data-name") || "").indexOf(query) !== -1;
        card.hidden = !match;
        if (match) visible += 1;
      });
    });
    var historyTable = document.getElementById("member-history-table");
    if (historyTable) {
      historyTable.querySelectorAll("tbody tr").forEach(function (row) {
        var match = !query || (row.getAttribute("data-name") || "").indexOf(query) !== -1;
        row.hidden = !match;
      });
    }
    if (memberCount) memberCount.textContent = visible + (visible === 1 ? " member" : " members");
    if (memberEmpty) memberEmpty.hidden = visible !== 0;
  }

  if (memberSearch) {
    memberSearch.addEventListener("input", filterMembers);
    filterMembers();
  }

  /* Tryout search + status filter ----------------------------------------- */
  var tryoutSearch = document.getElementById("tryout-search");
  var tryoutTable = document.getElementById("tryout-table");
  var tryoutCount = document.getElementById("tryout-count");
  var tryoutEmpty = document.getElementById("tryout-empty");
  var filterButtons = Array.prototype.slice.call(document.querySelectorAll(".filter-btn"));
  var activeFilter = "all";

  function filterTryouts() {
    if (!tryoutTable) return;
    var query = tryoutSearch ? tryoutSearch.value.trim().toLowerCase() : "";
    var rows = tryoutTable.querySelectorAll("tbody tr");
    var visible = 0;
    rows.forEach(function (row) {
      var status = row.getAttribute("data-status") || "";
      var text = (row.textContent || "").toLowerCase();
      var statusMatch = activeFilter === "all" || status === activeFilter;
      var textMatch = !query || text.indexOf(query) !== -1;
      var match = statusMatch && textMatch;
      row.hidden = !match;
      if (match) visible += 1;
    });
    if (tryoutCount) tryoutCount.textContent = visible + (visible === 1 ? " tryout" : " tryouts");
    if (tryoutEmpty) tryoutEmpty.hidden = visible !== 0;
  }

  if (tryoutSearch) tryoutSearch.addEventListener("input", filterTryouts);

  filterButtons.forEach(function (button) {
    button.addEventListener("click", function () {
      filterButtons.forEach(function (other) { other.classList.remove("is-active"); });
      button.classList.add("is-active");
      activeFilter = button.getAttribute("data-filter") || "all";
      filterTryouts();
    });
  });

  if (tryoutTable) filterTryouts();

  /* On touch screens, make the desktop dropdowns keyboard/tap friendly. --- */
  document.querySelectorAll(".primary-nav li.has-sub > a.nav-link").forEach(function (link) {
    link.addEventListener("click", function (event) {
      if (window.matchMedia("(max-width: 900px)").matches) return;
      var item = link.parentElement;
      if (!item.classList.contains("is-open")) {
        // Let the link navigate on a second click; the first tap reveals the submenu.
        if (window.matchMedia("(hover: none)").matches) {
          event.preventDefault();
          document.querySelectorAll(".primary-nav li.has-sub.is-open").forEach(function (other) {
            if (other !== item) other.classList.remove("is-open");
          });
          item.classList.add("is-open");
        }
      }
    });
  });

  document.addEventListener("click", function (event) {
    if (!event.target.closest(".primary-nav li.has-sub")) {
      document.querySelectorAll(".primary-nav li.has-sub.is-open").forEach(function (item) {
        item.classList.remove("is-open");
      });
    }
  });

  /* Screenshot slider ------------------------------------------------------ */
  var slider = document.getElementById("shot-slider");

  if (slider) {
    var slides = Array.prototype.slice.call(slider.querySelectorAll(".shot-slide"));
    var counter = document.getElementById("shot-counter");
    var jump = document.getElementById("shot-jump");
    var prevBtn = document.getElementById("shot-prev");
    var nextBtn = document.getElementById("shot-next");
    var current = 0;

    function setSrc(index) {
      var img = slides[index] && slides[index].querySelector("img");
      if (img && img.getAttribute("data-src")) {
        img.src = img.getAttribute("data-src");
        img.removeAttribute("data-src");
      }
    }

    function show(index) {
      current = Math.max(0, Math.min(slides.length - 1, index));
      // Keep the neighbours decoded so browsing feels instant.
      for (var d = -2; d <= 2; d += 1) {
        var j = current + d;
        if (j >= 0 && j < slides.length) setSrc(j);
      }
      slides.forEach(function (slide, i) {
        slide.classList.toggle("is-current", i === current);
      });
      var month = slides[current].getAttribute("data-month") || "";
      var label = month ? month.replace("-", "/") : "";
      if (counter) counter.textContent = (current + 1) + " / " + slides.length + (label ? " \u00b7 " + label : "");
      if (jump && jump.value !== month) jump.value = month;
    }

    function moveBy(step) {
      show(current + step);
    }

    if (prevBtn) prevBtn.addEventListener("click", function () { moveBy(-1); });
    if (nextBtn) nextBtn.addEventListener("click", function () { moveBy(1); });

    document.addEventListener("keydown", function (event) {
      if (!slider || slider.offsetParent === null) return;
      var target = event.target;
      if (target && /^(input|textarea|select)$/i.test(target.tagName)) return;
      if (event.key === "ArrowLeft") { moveBy(-1); }
      else if (event.key === "ArrowRight") { moveBy(1); }
    });

    if (jump) {
      var months = [];
      slides.forEach(function (slide) {
        var m = slide.getAttribute("data-month");
        if (m && months.indexOf(m) === -1) months.push(m);
      });
      months.forEach(function (m) {
        var option = document.createElement("option");
        option.value = m;
        option.textContent = m.replace("-", "/");
        jump.appendChild(option);
      });
      jump.addEventListener("change", function () {
        for (var i = 0; i < slides.length; i += 1) {
          if (slides[i].getAttribute("data-month") === jump.value) {
            show(i);
            return;
          }
        }
      });
    }

    // Simple touch swipe.
    var touchX = null;
    slider.addEventListener("touchstart", function (event) {
      touchX = event.touches[0].clientX;
    }, { passive: true });
    slider.addEventListener("touchend", function (event) {
      if (touchX === null) return;
      var dx = event.changedTouches[0].clientX - touchX;
      if (Math.abs(dx) > 40) moveBy(dx < 0 ? 1 : -1);
      touchX = null;
    }, { passive: true });

    show(0);
  }

  /* Live server status via 333networks ------------------------------------ */
  /* The server bar ships with static fallback text; this refines it with
     live data from the 333networks master server (gamename "mohaas").
     One request per visitor per TTL: the API updates every 7.5 minutes and
     bans flooding, so results are cached in sessionStorage. */
  var SERVER_QUERY_URL = "https://master.333networks.com/json/mohaas/49.12.235.211:12203";
  var SERVER_PAGE_URL = "https://master.333networks.com/mohaas/49.12.235.211:12203";
  var SERVER_CACHE_KEY = "2a-server-status";
  var SERVER_CACHE_TTL = 5 * 60 * 1000;

  var serverBar = document.querySelector(".server-bar");
  var serverOnline = document.querySelector(".server-online");
  var serverOnlineText = document.querySelector(".server-online-text");
  var serverName = document.querySelector(".server-name");
  var serverMeta = document.querySelector(".server-meta");
  var serverLiveBtn = document.querySelector(".server-live");
  var serverPanel = document.getElementById("server-panel");
  var serverPanelBody = document.getElementById("server-panel-body");

  function isStale(data) {
    if (!data || data.error) return true;
    var now = Date.now() / 1000;
    return !data.dt_updated || now - data.dt_updated > 30 * 60;
  }

  function readServerCache() {
    try {
      var cached = JSON.parse(sessionStorage.getItem(SERVER_CACHE_KEY) || "null");
      if (cached && cached.t && cached.data && Date.now() - cached.t < SERVER_CACHE_TTL) {
        return cached.data;
      }
    } catch (err) { /* ignore */ }
    return null;
  }

  function storeServerCache(data) {
    try {
      sessionStorage.setItem(SERVER_CACHE_KEY, JSON.stringify({ t: Date.now(), data: data }));
    } catch (err) { /* storage full or blocked: fine */ }
  }

  function fetchServerStatus(callback) {
    var cached = readServerCache();
    if (cached && !isStale(cached)) {
      callback(cached);
      return;
    }
    fetch(SERVER_QUERY_URL, { cache: "no-store" })
      .then(function (res) {
        return res.ok ? res.json() : Promise.reject(new Error("http " + res.status));
      })
      .then(function (data) {
        if (data && !data.error) storeServerCache(data);
        callback(data);
      })
      .catch(function () {
        /* keep the static fallback text */
        callback(readServerCache());
      });
  }

  if (serverBar && serverOnline && serverOnlineText) {
    var applyServerStatus = function (data) {
      if (isStale(data)) {
        serverBar.classList.add("is-offline");
        serverOnlineText.textContent = "Offline";
        return;
      }

      if (typeof data.numplayers === "number" && data.maxplayers) {
        serverOnlineText.textContent = data.numplayers + "/" + data.maxplayers + " online";
        serverOnline.setAttribute(
          "aria-label",
          data.numplayers + " of " + data.maxplayers + " players online"
        );
      }

      // The server name is changed by the admins regularly; show the live one.
      if (serverName && data.hostname) {
        var full = String(data.hostname);
        serverName.textContent = full.split("|")[0].trim();
        serverName.title = full;
      }

      if (serverMeta && data.mapname) {
        serverMeta.textContent += " \u00b7 " + data.mapname;
      }

      // Required attribution: data obtained from 333networks.
      var live = serverBar.querySelector(".server-live");
      if (live && !serverBar.querySelector(".server-source")) {
        var source = document.createElement("span");
        source.className = "server-source";
        source.textContent = "via ";
        var link = document.createElement("a");
        link.href = SERVER_PAGE_URL;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = "333networks";
        source.appendChild(link);
        live.parentNode.insertBefore(source, live);
      }
    };

    fetchServerStatus(applyServerStatus);
  }

  /* The Live status button: expands an in-page panel with the full picture
     from the same 333networks data — player names, scores, pings and the
     map preview. No extra request: it reuses the cached status. */
  if (serverLiveBtn && serverPanel && serverPanelBody) {
    function el(tag, className, text) {
      var node = document.createElement(tag);
      if (className) node.className = className;
      if (text !== undefined && text !== null) node.textContent = String(text);
      return node;
    }

    function mapImage(data) {
      var figure = el("figure", "server-map");
      var img = document.createElement("img");
      img.alt = "Map preview: " + (data.mapname || "");
      img.width = 220;
      img.height = 165;
      img.loading = "lazy";
      var candidates = [];
      if (data.mapname) candidates.push("https://master.333networks.com/map/mohaa/" + data.mapname + ".jpg");
      if (data.debug_map_path) candidates.push("https://master.333networks.com" + data.debug_map_path);
      var attempt = 0;
      img.addEventListener("error", function () {
        attempt += 1;
        if (attempt < candidates.length) {
          img.src = candidates[attempt];
        } else {
          img.remove();
        }
      });
      if (candidates.length) {
        img.src = candidates[0];
      } else {
        img.remove();
      }
      figure.appendChild(img);
      figure.appendChild(el("figcaption", null,
        (data.mapname || "unknown map") + (data.gametype ? " \u00b7 " + data.gametype : "")));
      return figure;
    }

    function playerTable(data) {
      var players = [];
      Object.keys(data).forEach(function (key) {
        if (key.indexOf("player_") === 0 && data[key] && data[key].name !== undefined) {
          players.push(data[key]);
        }
      });
      players.sort(function (a, b) { return (b.frags || 0) - (a.frags || 0); });

      var table = el("table", "server-players");
      var head = el("thead");
      var headRow = el("tr");
      ["Player", "Frags", "Ping"].forEach(function (title) {
        headRow.appendChild(el("th", null, title));
      });
      head.appendChild(headRow);
      table.appendChild(head);

      var body = el("tbody");
      players.forEach(function (p) {
        var row = el("tr");
        var nameCell = el("td", "server-player-name", p.name || "?");
        nameCell.title = p.name || "";
        row.appendChild(nameCell);
        row.appendChild(el("td", "server-player-num", p.frags === undefined ? "\u2014" : p.frags));
        row.appendChild(el("td", "server-player-num", p.ping === undefined ? "\u2014" : p.ping));
        body.appendChild(row);
      });
      table.appendChild(body);
      return { table: table, count: players.length };
    }

    function renderServerPanel(data) {
      serverPanelBody.textContent = "";

      if (isStale(data)) {
        serverPanelBody.appendChild(el("p", "server-panel-empty",
          "The 333networks master server does not have a current entry for the " +
          "server right now \u2014 it may be offline between rounds."));
        var retryLink = el("a", null, "Open the server page on 333networks");
        retryLink.href = SERVER_PAGE_URL;
        retryLink.target = "_blank";
        retryLink.rel = "noopener noreferrer";
        serverPanelBody.appendChild(retryLink);
        return;
      }

      var players = playerTable(data);

      serverPanelBody.appendChild(mapImage(data));

      var info = el("div", "server-panel-info");
      if (data.hostname) {
        info.appendChild(el("h3", "server-panel-title", String(data.hostname).split("|")[0].trim()));
      }
      var facts = el("div", "server-facts");
      if (typeof data.numplayers === "number") {
        var p = el("span", null);
        p.appendChild(el("strong", null, data.numplayers + "/" + data.maxplayers));
        p.appendChild(document.createTextNode(" players"));
        facts.appendChild(p);
      }
      if (data.gamever) facts.appendChild(el("span", null, "Spearhead v" + data.gamever));
      if (data.mapname) {
        var m = el("span", null);
        m.appendChild(el("strong", null, data.mapname));
        m.appendChild(document.createTextNode(" map"));
        facts.appendChild(m);
      }
      if (data.country) facts.appendChild(el("span", null, "Hosted in " + data.country));
      info.appendChild(facts);

      if (players.count) {
        info.appendChild(players.table);
      } else {
        info.appendChild(el("p", "server-panel-empty",
          "No players online right now \u2014 come join! The server address is above."));
      }
      serverPanelBody.appendChild(info);

      var updated = data.dt_updated ? new Date(data.dt_updated * 1000) : null;
      var foot = el("p", "server-panel-foot");
      if (updated && !isNaN(updated.getTime())) {
        foot.appendChild(document.createTextNode(
          "Live from 333networks, updated " +
          updated.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" }) +
          " (" + Math.max(0, Math.round((Date.now() / 1000 - data.dt_updated) / 60)) + " min ago). "));
      } else {
        foot.appendChild(document.createTextNode("Live from 333networks. "));
      }
      var footLink = el("a", null, "Server page on 333networks");
      footLink.href = SERVER_PAGE_URL;
      footLink.target = "_blank";
      footLink.rel = "noopener noreferrer";
      foot.appendChild(footLink);
      serverPanelBody.appendChild(foot);
    }

    serverLiveBtn.addEventListener("click", function () {
      var willOpen = serverPanel.hidden;
      serverLiveBtn.setAttribute("aria-expanded", willOpen ? "true" : "false");
      if (willOpen) fetchServerStatus(renderServerPanel);
      serverPanel.hidden = !willOpen;
    });
  }
})();
