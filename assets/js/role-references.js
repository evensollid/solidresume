(() => {
  let highlighted = null;
  let jumpY = 0;

  function clearHighlight() {
    highlighted?.classList.remove("role-highlight");
    highlighted = null;
  }

  function clearOutside(event) {
    if (highlighted && !highlighted.contains(event.target)) clearHighlight();
  }

  document.addEventListener("pointerdown", clearOutside, true);
  document.addEventListener("click", event => {
    clearOutside(event);
    const link = event.target.closest?.("a.role-reference");
    if (!link || event.defaultPrevented || event.button !== 0 ||
        event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;

    const heading = document.getElementById(decodeURIComponent(link.hash.slice(1)));
    if (!heading) return;
    event.preventDefault();
    if (location.hash !== link.hash) history.pushState(null, "", link.hash);
    heading.focus({ preventScroll: true });
    heading.scrollIntoView({ block: "center", behavior: "instant" });
    jumpY = window.scrollY;
    highlighted = heading;
    heading.classList.add("role-highlight");
  });

  // Firefox can adjust the landing position by one pixel after scrollIntoView().
  document.addEventListener("scroll", event => {
    if (highlighted && (event.target !== document || Math.abs(window.scrollY - jumpY) > 1)) clearHighlight();
  }, { capture: true, passive: true });
  document.addEventListener("wheel", clearHighlight, { passive: true });
  window.addEventListener("popstate", clearHighlight);
  window.addEventListener("pagehide", clearHighlight);
})();
