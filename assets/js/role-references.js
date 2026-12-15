(() => {
  const links = [...document.querySelectorAll("a.role-reference")];
  let step = history.state?.solidResumeRole?.step ?? 0;
  let highlighted = null;
  let jumpY = 0;

  // The accessible name already includes the destination. Share one visual hint.
  const hint = document.createElement("span");
  hint.className = "role-hint no-print";
  hint.setAttribute("aria-hidden", "true");

  function positionHint() {
    if (!hint.isConnected) return;
    const rect = hint.parentElement.getBoundingClientRect();
    const left = Math.min(rect.left, document.documentElement.clientWidth - hint.offsetWidth - 8);
    const above = rect.top - hint.offsetHeight - 6;
    hint.style.left = Math.max(8, left) + "px";
    hint.style.top = (above >= 0 ? above : rect.bottom + 6) + "px";
  }

  for (const link of links) {
    function showHint() {
      hint.textContent = link.dataset.roleHint;
      link.append(hint);
      positionHint();
    }
    link.addEventListener("pointerenter", event => {
      if (event.pointerType === "mouse") showHint();
    });
    link.addEventListener("focus", () => {
      if (link.matches(":focus-visible")) showHint();
    });
    link.addEventListener("pointerleave", () => {
      if (link.contains(hint) && !link.matches(":focus-visible")) hint.remove();
    });
    link.addEventListener("blur", () => {
      if (link.contains(hint)) hint.remove();
    });
  }
  document.addEventListener("keydown", event => {
    if (event.key === "Escape") hint.remove();
  });
  window.addEventListener("resize", positionHint);
  window.addEventListener("scroll", positionHint, { passive: true });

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
    hint.remove();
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
