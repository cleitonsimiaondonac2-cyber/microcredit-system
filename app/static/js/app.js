/* ===================================================================
   MicroCredito - Shared Utilities & Helpers
   =================================================================== */

(function () {
  "use strict";

  /* ---------------------------------------------------------------
     Toast Notification System
  --------------------------------------------------------------- */
  function showToast(message, type) {
    type = type || "info";
    const container = document.getElementById("toast-container");
    if (!container) return;

    const toast = document.createElement("div");
    toast.className = `toast toast--${type}`;

    const icons = {
      success: "&#10004;",
      error: "&#10006;",
      warning: "&#9888;",
      info: "&#9432;",
    };

    toast.innerHTML = `<span>${icons[type] || icons.info}</span><span>${message}</span>`;
    container.appendChild(toast);

    setTimeout(() => {
      toast.style.opacity = "0";
      toast.style.transform = "translateX(40px)";
      toast.style.transition = "all 0.3s ease";
      setTimeout(() => toast.remove(), 300);
    }, 3500);
  }

  if (typeof window.showToast === "undefined") {
    window.showToast = showToast;
  }

  /* ---------------------------------------------------------------
     Sidebar Toggle (Mobile)
  --------------------------------------------------------------- */
  document.addEventListener("click", function (e) {
    if (e.target.id === "sidebar-toggle" || e.target.closest("#sidebar-toggle")) {
      const sidebar = document.getElementById("sidebar");
      if (sidebar) sidebar.classList.toggle("open");
    }
  });

  // Close sidebar when clicking outside on mobile
  document.addEventListener("click", function (e) {
    const sidebar = document.getElementById("sidebar");
    const toggle = document.getElementById("sidebar-toggle");
    if (
      sidebar &&
      sidebar.classList.contains("open") &&
      !sidebar.contains(e.target) &&
      toggle &&
      !toggle.contains(e.target)
    ) {
      sidebar.classList.remove("open");
    }
  });

  /* ---------------------------------------------------------------
     Modal backdrop close (click outside modal to dismiss)
  --------------------------------------------------------------- */
  document.addEventListener("click", function (e) {
    if (e.target.classList.contains("modal-overlay")) {
      e.target.classList.remove("active");
    }
  });

  // Close modal on Escape
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") {
      document.querySelectorAll(".modal-overlay.active").forEach(function (overlay) {
        overlay.classList.remove("active");
      });
    }
  });

  /* ---------------------------------------------------------------
     Global helpers
  --------------------------------------------------------------- */
  if (typeof window.currencyFmt === "undefined") {
    window.currencyFmt = function (value) {
      return value != null
        ? parseFloat(value).toLocaleString("pt-BR", {
            style: "currency",
            currency: "BRL",
          })
        : "--";
    };
  }

  if (typeof window.badgeColor === "undefined") {
    window.badgeColor = function (estado) {
      var map = {
        ativo: "green",
        pago: "green",
        aprovado: "blue",
        pendente: "yellow",
        atrasado: "red",
        rejeitado: "gray",
      };
      return map[estado] || "gray";
    };
  }

  /* ---------------------------------------------------------------
     Fetch API wrapper (with error handling)
  --------------------------------------------------------------- */
  if (typeof window.apiFetch === "undefined") {
    window.apiFetch = function (url, options) {
      options = options || {};
      options.headers = options.headers || {};
      if (!options.method || options.method === "POST" || options.method === "PUT") {
        if (options.body && typeof options.body === "object") {
          options.headers["Content-Type"] = "application/json";
          options.body = JSON.stringify(options.body);
        }
      }
      return fetch(url, options).then(function (response) {
        return response.json().then(function (data) {
          if (response.ok) return data;
          return Promise.reject(data);
        });
      });
    };
  }

  /* ---------------------------------------------------------------
     Safe initialization
  --------------------------------------------------------------- */
  document.addEventListener("DOMContentLoaded", function () {
    // Page is ready; individual pages handle their own logic
  });
})();
