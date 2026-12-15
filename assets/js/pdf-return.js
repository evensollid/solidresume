(() => {
  const link = document.getElementById('pdf-customize');
  if (!link) return;

  // Let native fragment navigation restore focus. Preserve the link's position
  // within the viewport, even if only part of the footer was in view.
  try {
    const key = 'solidresume.pdfReturn:' + location.pathname;
    const top = Number(sessionStorage.getItem(key));
    sessionStorage.removeItem(key);
    if (location.hash === '#pdf-customize' && top > 0) {
      link.style.scrollMarginTop = Math.min(top, innerHeight - link.offsetHeight) + 'px';
    }
  } catch { /* Without storage the fragment still reveals the link. */ }

  link.addEventListener('click', event => {
    if (event.defaultPrevented || event.button !== 0 ||
        event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    try {
      sessionStorage.setItem('solidresume.pdfOrigin:' + link.pathname, link.getBoundingClientRect().top);
    } catch { /* Storage is optional. */ }
  });
})();
