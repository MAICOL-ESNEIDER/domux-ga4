/*
 * Comodidades de las páginas públicas de DOMUX (presentación, inicio de sesión y descarga): cambiar de
 * rol y de situación, que las tarjetas aparezcan al bajar, la sombra de la barra y el ojito de la
 * contraseña. Todo se ve y funciona también sin este archivo. Va aparte porque la política de seguridad
 * no admite scripts dentro de la página.
 */
(function () {
  "use strict";

  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // --- La barra de arriba gana una línea al bajar ---------------------------------------------------
  var header = document.querySelector("[data-header]");
  if (header) {
    var onScroll = function () { header.classList.toggle("is-scrolled", window.scrollY > 8); };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  }

  // --- Pestañas: una lista de botones que muestran un panel a la vez (con flechas del teclado) -------
  function setupTabs(tabs, onSelect) {
    function select(tab, moveFocus) {
      tabs.forEach(function (other) {
        var on = other === tab;
        other.classList.toggle("is-active", on);
        other.setAttribute("aria-selected", on ? "true" : "false");
        other.tabIndex = on ? 0 : -1;
      });
      if (moveFocus) { tab.focus(); }
      onSelect(tab);
    }
    tabs.forEach(function (tab, index) {
      tab.addEventListener("click", function () { select(tab, false); });
      tab.addEventListener("keydown", function (event) {
        var next = null;
        if (event.key === "ArrowRight" || event.key === "ArrowDown") { next = tabs[(index + 1) % tabs.length]; }
        else if (event.key === "ArrowLeft" || event.key === "ArrowUp") { next = tabs[(index - 1 + tabs.length) % tabs.length]; }
        else if (event.key === "Home") { next = tabs[0]; }
        else if (event.key === "End") { next = tabs[tabs.length - 1]; }
        if (next) { event.preventDefault(); select(next, true); }
      });
    });
    return select;
  }

  // --- Roles: cambia el celular y el texto; si nadie toca nada, pasan solos cada pocos segundos --------
  var roleBox = document.querySelector("[data-roles]");
  if (roleBox) {
    var visual = document.querySelector("[data-visual]");
    var roleTabs = Array.prototype.slice.call(roleBox.querySelectorAll(".role-tab"));
    var panels = roleBox.querySelectorAll(".role-panel");
    var screens = document.querySelectorAll(".phone-main .screen");
    var stopped = false;
    var paused = false;

    var showRole = setupTabs(roleTabs, function (tab) {
      var role = tab.getAttribute("data-rol");
      Array.prototype.forEach.call(panels, function (panel) {
        panel.classList.toggle("is-active", panel.getAttribute("data-rol") === role);
      });
      Array.prototype.forEach.call(screens, function (screen) {
        var on = screen.getAttribute("data-rol") === role;
        screen.classList.toggle("is-active", on);
        if (on) { screen.removeAttribute("aria-hidden"); } else { screen.setAttribute("aria-hidden", "true"); }
      });
    });

    // Quien elige un rol por su cuenta ya no necesita que cambie solo.
    roleTabs.forEach(function (tab) {
      tab.addEventListener("click", function () { stopped = true; });
      tab.addEventListener("keydown", function () { stopped = true; });
    });
    [roleBox, visual].forEach(function (zone) {
      if (!zone) { return; }
      zone.addEventListener("mouseenter", function () { paused = true; });
      zone.addEventListener("mouseleave", function () { paused = false; });
      zone.addEventListener("focusin", function () { paused = true; });
      zone.addEventListener("focusout", function () { paused = false; });
    });
    if (!reduceMotion) {
      window.setInterval(function () {
        if (stopped || paused || document.hidden) { return; }
        var current = roleTabs.findIndex(function (tab) { return tab.classList.contains("is-active"); });
        showRole(roleTabs[(current + 1) % roleTabs.length], false);
      }, 6000);
    }
  }

  // --- «Cómo funciona»: una situación a la vez ----------------------------------------------------------
  var flows = document.querySelector("[data-flows]");
  if (flows) {
    var flowTabs = Array.prototype.slice.call(flows.querySelectorAll(".flow-tab"));
    var steps = flows.querySelectorAll(".flow-panel");
    setupTabs(flowTabs, function (tab) {
      var flow = tab.getAttribute("data-flujo");
      Array.prototype.forEach.call(steps, function (list) {
        list.classList.toggle("is-active", list.getAttribute("data-flujo") === flow);
      });
    });
  }

  // --- Las tarjetas aparecen al bajar ----------------------------------------------------------------------
  var reveals = document.querySelectorAll(".reveal");
  if (reveals.length) {
    if ("IntersectionObserver" in window && !reduceMotion) {
      var observer = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            observer.unobserve(entry.target);
          }
        });
      }, { threshold: 0.12, rootMargin: "0px 0px -40px 0px" });
      Array.prototype.forEach.call(reveals, function (item) { observer.observe(item); });
    } else {
      Array.prototype.forEach.call(reveals, function (item) { item.classList.add("is-visible"); });
    }
  }

  // --- Un brillo que sigue al puntero sobre las tarjetas de funciones ---------------------------------------
  if (!reduceMotion) {
    Array.prototype.forEach.call(document.querySelectorAll("[data-spot]"), function (card) {
      card.addEventListener("pointermove", function (event) {
        var box = card.getBoundingClientRect();
        card.style.setProperty("--mx", (event.clientX - box.left) + "px");
        card.style.setProperty("--my", (event.clientY - box.top) + "px");
      });
    });
  }

  // --- Descarga: empieza sola a los 2 segundos (sin JavaScript lo hace la etiqueta de respaldo) -----------------
  var auto = document.querySelector("[data-descarga-automatica]");
  if (auto) {
    window.setTimeout(function () { window.location.href = auto.getAttribute("data-descarga-automatica"); }, 2000);
  }

  // --- Ojito de la contraseña ------------------------------------------------------------------------------------
  Array.prototype.forEach.call(document.querySelectorAll("[data-toggle-password]"), function (button) {
    var input = button.parentNode.querySelector("input");
    if (!input) { return; }
    button.addEventListener("click", function () {
      var show = input.type === "password";
      input.type = show ? "text" : "password";
      button.classList.toggle("is-showing", show);
      button.setAttribute("aria-pressed", show ? "true" : "false");
      button.setAttribute("aria-label", show ? "Ocultar la contraseña" : "Mostrar la contraseña");
    });
  });
})();
