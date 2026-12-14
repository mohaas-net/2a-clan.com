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
})();
