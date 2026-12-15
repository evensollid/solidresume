(() => {
  const form = document.getElementById("palette-preview");
  const toggle = document.getElementById("preview-toggle");
  const current = document.getElementById("preview-current");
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
    current.textContent = selected.labels[0].textContent.trim();
    document.documentElement.dataset.palette = selected.value;
    lightColor.content = selected.dataset.light;
    if (darkColor) darkColor.content = selected.dataset.dark;
  }

  toggle.addEventListener("click", () => {
    toggle.setAttribute("aria-expanded", toggle.getAttribute("aria-expanded") !== "true");
  });
  document.addEventListener("keydown", event => {
    if (event.key !== "Escape" || toggle.getAttribute("aria-expanded") !== "true" || !toggle.offsetWidth) return;
    // WebKit can leave focus on the body after a pointer selects a radio.
    if (event.target !== document.body && !form.contains(event.target)) return;
    toggle.setAttribute("aria-expanded", "false");
    toggle.focus();
  });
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
