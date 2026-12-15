(() => {
  const paper = document.querySelector('.pdf-paper');
  const options = document.getElementById('pdf-options');
  const sectionOptions = document.getElementById('pdf-sections');
  const detailOptions = document.getElementById('pdf-details');
  const reset = document.getElementById('pdf-reset');
  const pageCount = document.getElementById('pdf-page-count');
  const desktop = matchMedia('(min-width: 65rem) and (min-height: 33rem)');
  const numbers = new Intl.NumberFormat(document.documentElement.lang);
  const listFormat = new Intl.ListFormat(document.documentElement.lang, { type: 'unit' });
  const storageKey = 'solidresume.pdf:' + location.pathname;

  // Build choices from the localized CV, including repeated or custom sections.
  const sections = [];
  for (const section of paper.querySelectorAll('section.section')) {
    const heading = section.querySelector(':scope > h2');
    if (!heading) continue;
    const input = document.createElement('input');
    input.type = 'checkbox';
    input.defaultChecked = true;
    const label = document.createElement('label');
    label.append(input, ' ', heading.textContent.trim());
    sectionOptions.append(label);
    sections.push({ section, input });
  }
  const details = [];
  for (const input of detailOptions.querySelectorAll('input')) {
    const elements = [...paper.querySelectorAll(input.dataset.include)];
    if (elements.length) details.push({ input, elements });
    else input.closest('label').remove();
  }
  sectionOptions.hidden = !sections.length;
  detailOptions.hidden = !details.length;
  const inputs = [...options.querySelectorAll('input')];
  // Persist only omitted options in the current tab, never the CV content.
  try {
    const omitted = JSON.parse(sessionStorage.getItem(storageKey));
    if (Array.isArray(omitted)) {
      inputs.forEach((input, index) => {
        input.checked = !omitted.includes(input.dataset.include || index);
      });
    }
  } catch { /* The browser may disallow storage. */ }

  function showSelection(group) {
    const available = [...group.querySelectorAll('input:enabled')];
    const omitted = available.filter(input => !input.checked);
    group.querySelector('.pdf-selected').textContent =
      numbers.format(available.length - omitted.length) + ' / ' + numbers.format(available.length);

    // Never hide missing contact information behind the remaining count.
    const note = group.querySelector('.pdf-omitted');
    const shown = omitted.slice(0, 2);
    const priority = omitted.find(input => input.hasAttribute('data-summary-priority'));
    if (priority && !shown.includes(priority)) shown[1] = priority;
    const remaining = omitted.length - shown.length;
    note.querySelector('span').textContent = listFormat.format(shown.map(input => input.labels[0].textContent.trim())) +
      (remaining ? ' +' + numbers.format(remaining) : '');
    note.hidden = !omitted.length;
  }

  function updatePreview() {
    for (const { section, input } of sections) section.hidden = !input.checked;
    for (const { input, elements } of details) {
      input.disabled = elements.every(element => element.closest('section[hidden]'));
      for (const element of elements) element.hidden = !input.checked;
    }
    showSelection(sectionOptions);
    showSelection(detailOptions);
    reset.disabled = inputs.every(input => input.checked);
    measureSelection();
  }

  // A long omission summary can shrink on opening, or the list can scroll
  // back on closing. Never apply a second click to a different control.
  let clickedSummary;
  options.addEventListener('click', event => {
    if (event.detail === 1) clickedSummary = event.target.closest('summary');
    if (event.detail > 1 && clickedSummary && !clickedSummary.contains(event.target)) {
      event.preventDefault();
      clickedSummary.focus({ preventScroll: true });
    }
  });

  options.addEventListener('change', () => {
    updatePreview();
    const omitted = inputs.flatMap((input, index) => input.checked ? [] : [input.dataset.include || index]);
    try {
      sessionStorage.setItem(storageKey, JSON.stringify(omitted));
    } catch { /* The current selection still applies to the print job. */ }
  });
  reset.addEventListener('click', () => {
    for (const input of inputs) input.checked = true;
    try { sessionStorage.removeItem(storageKey); } catch { /* Storage is optional. */ }
    updatePreview();
    options.querySelector('details:not([hidden]) summary')?.focus();
  });

  const preview = document.querySelector('.pdf-preview');
  const viewport = preview.querySelector('.pdf-viewport');
  const stack = preview.querySelector('.pdf-stack');
  const sheets = preview.querySelector('.pdf-sheets');
  const pagination = preview.querySelector('.pdf-pagination');
  const title = document.getElementById('pdf-preview-title');
  const toggle = document.getElementById('pdf-toggle');
  const contentTitle = title.textContent;
  const showPages = toggle.textContent;
  const wrap = CSS.supports('column-wrap: wrap') && CSS.supports('column-height: 1px');
  const paperLinks = wrap ? [] : paper.querySelectorAll('a[href]:not([tabindex])');
  let syncMeasurement;
  let pages = 0;

  function fitSheets() {
    if (!preview.classList.contains('pdf-paged')) return;
    // Scale the finished sheet, never the type used to compute page breaks.
    const scale = Math.min(1, viewport.clientWidth / stack.offsetWidth);
    stack.style.setProperty('--scale', scale);
    viewport.style.setProperty('--stack-height', Math.ceil(stack.offsetHeight * scale) + 'px');
  }

  // In the single-sheet view, Tab must not navigate to another column.
  // A link can wrap across lines or even straddle a page break.
  function syncPageLinks() {
    if (wrap) return;
    const sheet = pagination.hidden ? null : stack.getBoundingClientRect();
    for (const link of paperLinks) {
      const visible = !sheet || [...link.getClientRects()].some(rect =>
        rect.right > sheet.left && rect.left < sheet.right);
      if (visible) link.removeAttribute('tabindex');
      else link.tabIndex = -1;
    }
  }

  function showPage(index) {
    for (const button of pagination.children) button.removeAttribute('aria-current');
    pagination.children[index]?.setAttribute('aria-current', 'page');
    stack.style.setProperty('--page-offset', -index);
    syncPageLinks();
  }

  function renderSheets() {
    pagination.hidden = wrap || pages < 2 || !preview.classList.contains('pdf-paged');
    if (sheets.childElementCount !== pages) {
      sheets.replaceChildren();
      pagination.replaceChildren();
      for (let index = 0; index < pages; index++) {
        const label = sheets.dataset.page + ' ' + numbers.format(index + 1);
        const sheet = document.createElement('div');
        sheet.dataset.label = label;
        sheets.append(sheet);
        if (!wrap && pages > 1) {
          const button = document.createElement('button');
          button.type = 'button';
          button.textContent = label;
          button.addEventListener('click', () => showPage(index));
          pagination.append(button);
        }
      }
      showPage(0);
    } else syncPageLinks();
    fitSheets();
  }

  function setMode(paged) {
    preview.classList.toggle('pdf-paged', paged);
    title.textContent = paged ? title.dataset.pages : contentTitle;
    toggle.textContent = paged ? toggle.dataset.content : showPages;
    renderSheets();
  }

  function setPageCount(count) {
    if (!count) return;
    // An edit can move a link to another sheet without changing the page count.
    if (count === pages) return syncPageLinks();
    const first = !pages;
    pages = count;
    pageCount.classList.remove('error');
    pageCount.value = numbers.format(pages);
    toggle.hidden = false;
    if (first) setMode(desktop.matches);
    else renderSheets();
  }

  function measureSelection() {
    if (syncMeasurement) syncMeasurement();
    else if (!options.querySelector('.pdf-measure-frame')) startPageCounter();
  }

  async function startPageCounter() {
    // Keep narrow-screen styles and duplicate CV IDs out of the measurement.
    const frame = document.createElement('iframe');
    frame.className = 'pdf-measure-frame';
    frame.inert = true;
    frame.tabIndex = -1;
    frame.setAttribute('aria-hidden', 'true');
    frame.srcdoc = '<!doctype html><title></title>';
    const ready = new Promise(resolve => frame.addEventListener('load', resolve, { once: true }));
    options.append(frame);
    await ready;
    if (!frame.isConnected) return;
    const doc = frame.contentDocument;
    for (const { name, value } of document.documentElement.attributes) {
      doc.documentElement.setAttribute(name, value);
    }
    doc.body.className = 'pdf-measure';
    const styles = Array.from(document.querySelectorAll('head link[rel="stylesheet"]'), source => {
      const link = doc.importNode(source, true);
      const loaded = new Promise(resolve => {
        link.onload = () => resolve(true);
        link.onerror = () => resolve(false);
      });
      doc.head.append(link);
      return loaded;
    });
    const loaded = await Promise.all(styles);
    if (!frame.isConnected) return;
    if (loaded.includes(false)) {
      // Leave the next selection free to retry a failed stylesheet load.
      frame.remove();
      pages = 0;
      setMode(false);
      toggle.hidden = true;
      pageCount.classList.add('error');
      pageCount.value = pageCount.dataset.error;
      return;
    }
    // Match the same sections and details in document order once per frame.
    const copy = doc.importNode(paper, true);
    const selector = ['section.section', ...details.map(({ input }) => input.dataset.include)].join(',');
    const originals = paper.querySelectorAll(selector);
    const targets = copy.querySelectorAll(selector);
    doc.body.append(copy);
    function readPageCount() {
      if (!frame.isConnected || doc.fonts.status !== 'loaded') return;
      // One fragment per printable column, including for the reflowed mobile view.
      setPageCount(copy.getClientRects().length);
    }
    syncMeasurement = () => {
      targets.forEach((target, index) => {
        const hidden = originals[index].hidden;
        if (target.hidden !== hidden) target.hidden = hidden;
      });
      readPageCount();
    };
    doc.fonts.addEventListener('loadingdone', readPageCount);
    doc.body.addEventListener('load', readPageCount, true);
    readPageCount();
    doc.fonts.ready.then(readPageCount);
  }

  toggle.addEventListener('click', () => setMode(!preview.classList.contains('pdf-paged')));
  const printButton = document.getElementById('pdf-print');
  const printHint = document.getElementById('pdf-print-hint');
  const countHint = document.getElementById('pdf-count-hint');
  function updateLayout() {
    sectionOptions.open = desktop.matches;
    // Keep the same accessible description without growing the mobile action bar.
    (desktop.matches ? printButton : countHint).after(printHint);
    if (pages) setMode(desktop.matches);
  }
  updateLayout();
  desktop.addEventListener('change', updateLayout);
  new ResizeObserver(() => requestAnimationFrame(fitSheets)).observe(viewport);

  // Consume the click once so a later direct visit starts at the top of the CV.
  // Use the localized referrer as a fallback when storage is unavailable.
  const back = document.querySelector('.pdf-back');
  const source = document.referrer && new URL(document.referrer);
  if (source && source.origin === back.origin && source.pathname === back.pathname) back.hash = 'pdf-customize';
  try {
    const key = 'solidresume.pdfOrigin:' + location.pathname;
    const offset = sessionStorage.getItem(key);
    if (offset !== null) {
      sessionStorage.removeItem(key);
      back.hash = 'pdf-customize';
      sessionStorage.setItem('solidresume.pdfReturn:' + back.pathname, offset);
    }
  } catch { /* Storage is optional. */ }
  document.addEventListener('keydown', event => {
    if (event.key !== 'Escape' || event.defaultPrevented || event.isComposing ||
        event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    back.click();
  });
  // Keep restored form controls and the document in sync after back navigation.
  window.addEventListener('pageshow', updatePreview);
  printButton.addEventListener('click', () => {
    // Keep the hidden measuring document out of Safari's script-initiated print job.
    syncMeasurement = null;
    options.querySelector('.pdf-measure-frame')?.remove();
    window.addEventListener('afterprint', measureSelection, { once: true });
    window.print();
  });
  document.getElementById('pdf-fallback').hidden = true;
  document.querySelector('.pdf-return').hidden = false;
  document.querySelector('.pdf-actions').hidden = false;
  options.hidden = false;
  updatePreview();
})();
