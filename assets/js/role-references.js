(() => {
  const links = [...document.querySelectorAll("a.role-reference")];
  let step = history.state?.solidResumeRole?.step ?? 0;
  let highlighted = null;
  let jumpY = 0;

  function clearHighlight() {
    highlighted?.classList.remove("role-highlight");
    highlighted = null;
  }

  function clearOutside(event) {
    if (highlighted && !highlighted.contains(event.target)) clearHighlight();
  }

  function findRole(hash) {
    return document.getElementById(decodeURIComponent(hash.slice(1)));
  }

  function showRole(heading) {
    heading.focus({ preventScroll: true });
    heading.scrollIntoView({ block: "center", behavior: "instant" });
    jumpY = window.scrollY;
    highlighted = heading;
    heading.classList.add("role-highlight");
  }

  document.addEventListener("pointerdown", clearOutside, true);
  document.addEventListener("click", event => {
    clearOutside(event);
    const link = event.target.closest?.("a.role-reference");
    if (!link || event.defaultPrevented || event.button !== 0 ||
        event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;

    const heading = findRole(link.hash);
    if (!heading) return;
    event.preventDefault();
    // Different results and talks can point to the same role.
    const source = { step, index: links.indexOf(link), hash: link.hash };
    history.replaceState({ ...history.state, solidResumeRole: source }, "");
    history.pushState({ solidResumeRole: { step: ++step } }, "", link.hash);
    showRole(heading);
  });

  window.addEventListener("popstate", event => {
    clearHighlight();
    const previous = step;
    const entry = event.state?.solidResumeRole;
    step = entry?.step ?? 0;
    if (!entry) return;
    // The browser may still restore fragment focus and scroll after popstate.
    requestAnimationFrame(() => {
      if (step !== entry.step) return;
      if (step < previous) {
        const link = links[entry.index];
        if (link && link.hash === entry.hash) {
          link.focus({ preventScroll: true });
          link.scrollIntoView({ block: "nearest", behavior: "instant" });
        }
      } else if (step > previous) {
        const heading = findRole(location.hash);
        if (heading?.classList.contains("role-title")) showRole(heading);
      }
    });
  });

  // Firefox can adjust the landing position by one pixel after scrollIntoView().
  document.addEventListener("scroll", event => {
    if (highlighted && (event.target !== document || Math.abs(window.scrollY - jumpY) > 1)) clearHighlight();
  }, { capture: true, passive: true });
  document.addEventListener("wheel", clearHighlight, { passive: true });
  window.addEventListener("pagehide", clearHighlight);
})();
