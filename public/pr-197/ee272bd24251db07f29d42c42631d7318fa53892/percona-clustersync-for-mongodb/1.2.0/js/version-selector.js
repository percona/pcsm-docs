// Material adds the version menu after loading versions.json.
(() => {
  function init() {
    const header = document.querySelector(".md-header");
    if (!header) return;

    function markCurrentVersion() {
      for (const menu of header.querySelectorAll(".md-version")) {
        const current = menu.querySelector(".md-version__current")?.textContent.trim();
        for (const link of menu.querySelectorAll(".md-version__link")) {
          if (current && link.textContent.trim() === current) {
            link.setAttribute("aria-current", "true");
          } else {
            link.removeAttribute("aria-current");
          }
        }
      }
    }

    markCurrentVersion();
    new MutationObserver(markCurrentVersion).observe(header, {
      childList: true, subtree: true, characterData: true
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init, { once: true });
  } else {
    init();
  }
})();
