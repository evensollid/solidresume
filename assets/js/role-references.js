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
    const link = hint.parentElement;
    const rect = link.getBoundingClientRect();
    const entry = link.closest(".section-entry");
    // A result can continue on the same line. Leave that text and the date column clear.
    const summary = entry.querySelector(".section-entry-summary");
    const room = rect.left - 6 - 8;
    const canWrap = summary && room >= 12 * parseFloat(getComputedStyle(document.documentElement).fontSize);
    hint.style.setProperty("--hint-room", canWrap ? room + "px" : "");
    const { width, height } = hint.getBoundingClientRect();
    const edge = document.documentElement.clientWidth - width - 8;
    let left;
    let top = rect.top + (rect.height - height) / 2;
    if (!summary && rect.right + 6 <= edge) {
      left = rect.right + 6;
    } else if (!entry.querySelector(".entry-date") && room >= width) {
      left = rect.left - width - 6;
    } else {
      left = Math.max(8, Math.min(rect.left, edge));
      top = rect.top >= height + 6 ? rect.top - height - 6 : rect.bottom + 6;
    }
    if (rect.bottom > 0 && rect.top < innerHeight) top = Math.max(0, Math.min(top, innerHeight - height));
    hint.style.left = left + "px";
    hint.style.top = top + "px";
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
    try {
      const target = document.getElementById(decodeURIComponent(hash.slice(1)));
      return target?.matches(".role-title, .employer-title") ? target : null;
    } catch {
      return null; // A shared URL may contain an invalid percent escape.
    }
  }

  function showRole(heading) {
    heading.focus({ preventScroll: true });
    heading.scrollIntoView({ block: "center", behavior: "instant" });
    jumpY = window.scrollY;
    highlighted = heading;
    heading.classList.add("role-highlight");
  }

  // Let the browser finish its initial fragment jump. Leave restored scroll positions alone.
  const initial = findRole(location.hash);
  if (initial && performance.getEntriesByType("navigation")[0]?.type === "navigate") {
    const pending = new AbortController();
    const { signal } = pending;
    for (const type of ["pointerdown", "keydown", "wheel", "pagehide", "hashchange"]) {
      window.addEventListener(type, () => pending.abort(), { signal, passive: true });
    }
    window.addEventListener("pageshow", async () => {
      await document.fonts.ready;
      // WebKit can repeat its fragment jump when it paints the loaded fonts.
      await new Promise(resolve => requestAnimationFrame(resolve));
      requestAnimationFrame(() => {
        if (!signal.aborted && initial.matches(":target")) showRole(initial);
        pending.abort();
      });
    }, { once: true, signal });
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
        if (heading) showRole(heading);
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
