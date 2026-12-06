/* Landing page interactions */
(function () {
    "use strict";

    var nav = document.querySelector(".nav");
    var toggle = document.getElementById("navToggle");
    var menu = document.getElementById("navMenu");

    /* Shadow navbar saat scroll */
    function onScroll() {
        if (nav) nav.classList.toggle("is-scrolled", window.scrollY > 8);
    }
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();

    /* Menu mobile */
    function setMenu(open) {
        if (!toggle || !menu) return;
        menu.classList.toggle("is-open", open);
        toggle.setAttribute("aria-expanded", String(open));
        toggle.setAttribute("aria-label", open ? "Tutup menu" : "Buka menu");
    }
    if (toggle) {
        toggle.addEventListener("click", function () {
            setMenu(toggle.getAttribute("aria-expanded") !== "true");
        });
    }
    if (menu) {
        menu.querySelectorAll("a").forEach(function (a) {
            a.addEventListener("click", function () { setMenu(false); });
        });
    }
    document.addEventListener("keydown", function (e) {
        if (e.key === "Escape") setMenu(false);
    });

    /* Reveal on scroll + animasi bar */
    var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    function fillBars(scope) {
        scope.querySelectorAll("[data-w]").forEach(function (el) {
            el.style.width = el.getAttribute("data-w") + "%";
        });
    }

    var revealEls = document.querySelectorAll(".reveal");

    if (!("IntersectionObserver" in window) || reduce) {
        revealEls.forEach(function (el) { el.classList.add("is-visible"); fillBars(el); });
        return;
    }

    var io = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
            if (!entry.isIntersecting) return;
            var el = entry.target;
            el.classList.add("is-visible");
            fillBars(el);
            io.unobserve(el);
            /* Setelah animasi selesai, lepas kelas reveal agar efek hover kartu normal kembali */
            setTimeout(function () {
                el.classList.remove("reveal", "is-visible");
                el.style.transitionDelay = "";
            }, 1000);
        });
    }, { threshold: 0.15 });

    revealEls.forEach(function (el, i) {
        el.style.transitionDelay = (i % 3) * 80 + "ms";
        io.observe(el);
    });
})();
