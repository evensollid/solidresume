(() => {
  const form = document.getElementById("palette-preview");
  const palette = form.elements.namedItem("palette");
  const mode = document.getElementById("preview-mode");
  const systemDark = window.matchMedia("(prefers-color-scheme: dark)");
  const themeColors = document.querySelectorAll('meta[name="theme-color"]');
  const storageKey = "solidresume.example.palette-preview";

  try {
    const saved = JSON.parse(sessionStorage.getItem(storageKey));
    if (saved && Array.from(palette).some(input => input.value === saved.palette)) {
      palette.value = saved.palette;
    }
    if (saved && Array.from(mode.options).some(option => option.value === saved.mode)) {
      mode.value = saved.mode;
    }
  } catch {
    // The controls also work when storage is unavailable.
  }

  function applyPreview() {
    const root = document.documentElement;
    root.dataset.previewPalette = palette.value;
    root.dataset.previewMode = mode.value === "auto" ? (systemDark.matches ? "dark" : "light") : mode.value;
    const headerColor = getComputedStyle(root).getPropertyValue("--hero-bg").trim();
    for (const meta of themeColors) meta.content = headerColor;
  }

  form.addEventListener("change", () => {
    applyPreview();
    try {
      sessionStorage.setItem(storageKey, JSON.stringify({ palette: palette.value, mode: mode.value }));
    } catch {
      // Keep the current preview for this page.
    }
  });
  systemDark.addEventListener("change", applyPreview);
  applyPreview();
  form.hidden = false;
})();
