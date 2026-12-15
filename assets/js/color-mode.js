(() => {
  const root = document.documentElement;
  const storageKey = 'solidresume.color-mode:' + document.currentScript.dataset.site;
  const system = matchMedia('(prefers-color-scheme: dark)');
  const darkColor = document.querySelector('meta[name="theme-color"][media]');

  function setMode(mode) {
    if (mode === 'light' || mode === 'dark') {
      root.dataset.colorMode = mode;
      if (darkColor) darkColor.media = mode === 'dark' ? 'all' : 'not all';
    } else {
      delete root.dataset.colorMode;
      if (darkColor) darkColor.media = system.media;
    }
  }

  function restoreMode() {
    try {
      setMode(localStorage.getItem(storageKey));
    } catch { /* The system preference still works without storage. */ }
  }

  restoreMode();
  document.addEventListener('DOMContentLoaded', () => {
    const button = document.getElementById('color-mode-toggle');
    if (!button) return;

    function systemMode() {
      return system.matches ? 'dark' : 'light';
    }

    function nextMode() {
      return (root.dataset.colorMode || systemMode()) === 'dark' ? 'light' : 'dark';
    }

    function updateButton() {
      const next = nextMode();
      button.title = button.dataset[next];
      button.setAttribute('aria-label', button.title);
      for (const icon of button.children) icon.hidden = icon.dataset.mode !== next;
    }

    button.addEventListener('click', () => {
      const next = nextMode();
      // Switching back to the system's current mode restores automatic changes.
      const override = next === systemMode() ? null : next;
      setMode(override);
      updateButton();
      try {
        if (override) localStorage.setItem(storageKey, override);
        else localStorage.removeItem(storageKey);
      } catch { /* Keep the choice for this page. */ }
    });
    system.addEventListener('change', updateButton);
    window.addEventListener('pageshow', event => {
      if (!event.persisted) return;
      // Another translation may have changed the choice while this page was cached.
      restoreMode();
      updateButton();
    });
    updateButton();
    button.hidden = false;
  });
})();
