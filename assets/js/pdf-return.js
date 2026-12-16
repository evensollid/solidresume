(() => {
  const link = document.getElementById('pdf-customize');
  if (!link) return;

  function restorePosition(top) {
    // Let the native fragment jump focus the link and place it near its original position.
    const visibleTop = rect => Math.min(top, innerHeight - rect.height);
    link.style.scrollMarginTop = visibleTop(link.getBoundingClientRect()) + 'px';

    // Firefox can still jump to the bottom of the footer when it paints the loaded fonts.
    // Correct that jump once, unless the reader has already taken over navigation.
    const pending = new AbortController();
    const { signal } = pending;
    for (const type of ['pointerdown', 'keydown', 'wheel', 'pagehide', 'hashchange']) {
      window.addEventListener(type, () => pending.abort(), { signal, passive: true });
    }
    window.addEventListener('pageshow', async () => {
      await document.fonts.ready;
      await new Promise(resolve => requestAnimationFrame(resolve));
      requestAnimationFrame(() => {
        if (!signal.aborted && link.matches(':target')) {
          const rect = link.getBoundingClientRect();
          const delta = rect.top - visibleTop(rect);
          if (Math.abs(delta) > 1) window.scrollBy({ top: delta, behavior: 'instant' });
        }
        pending.abort();
      });
    }, { once: true, signal });
  }

  try {
    const key = 'solidresume.pdfReturn:' + location.pathname;
    const top = Number(sessionStorage.getItem(key));
    sessionStorage.removeItem(key);
    if (location.hash === '#pdf-customize' && top > 0) restorePosition(top);
  } catch { /* Without storage the fragment still reveals the link. */ }

  link.addEventListener('click', event => {
    if (event.defaultPrevented || event.button !== 0 ||
        event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    try {
      sessionStorage.setItem('solidresume.pdfOrigin:' + link.pathname, link.getBoundingClientRect().top);
    } catch { /* Storage is optional. */ }
  });
})();
