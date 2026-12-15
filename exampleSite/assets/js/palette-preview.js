(() => {
  const form = document.getElementById("palette-preview");
  const palette = form.elements.namedItem("palette");
  const lightColor = document.querySelector('meta[name="theme-color"]:not([media])');
  const darkColor = document.querySelector('meta[name="theme-color"][media]');
  const storageKey = "solidresume.example.palette-preview";

  try {
    const saved = JSON.parse(sessionStorage.getItem(storageKey));
    if (saved && Array.from(palette).some(input => input.value === saved.palette)) {
      palette.value = saved.palette;
    }
  } catch {
    // The controls also work when storage is unavailable.
  }

  function applyPreview() {
    const selected = form.querySelector('input:checked');
    if (!selected) return;
    document.documentElement.dataset.palette = selected.value;
    lightColor.content = selected.dataset.light;
    if (darkColor) darkColor.content = selected.dataset.dark;
  }

  form.addEventListener("change", () => {
    applyPreview();
    try {
      sessionStorage.setItem(storageKey, JSON.stringify({ palette: palette.value }));
    } catch {
      // Keep the current preview for this page.
    }
  });
  applyPreview();
  form.hidden = false;
})();
