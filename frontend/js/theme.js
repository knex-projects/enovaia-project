(() => {
  const STORAGE_KEY = "enova-theme";
  const THEMES = ["light", "dark"];

  function storedTheme() {
    try {
      const stored = window.localStorage.getItem(STORAGE_KEY);
      return THEMES.includes(stored) ? stored : "light";
    } catch {
      return "light";
    }
  }

  function remember(theme) {
    try {
      window.localStorage.setItem(STORAGE_KEY, theme);
    } catch {}
  }

  function apply(theme) {
    for (const name of THEMES) {
      document.documentElement.classList.toggle(`theme-${name}`, name === theme);
    }
    for (const button of document.querySelectorAll("[data-theme]")) {
      button.setAttribute("aria-pressed", String(button.dataset.theme === theme));
    }
  }

  apply(storedTheme());
  document.addEventListener("DOMContentLoaded", () => {
    apply(storedTheme());
    for (const button of document.querySelectorAll("[data-theme]")) {
      button.addEventListener("click", () => {
        remember(button.dataset.theme);
        apply(button.dataset.theme);
      });
    }
  });
})();
