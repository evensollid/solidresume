(() => {
  const paper = document.querySelector('.pdf-paper');
  const options = document.getElementById('pdf-options');
  const sectionOptions = document.getElementById('pdf-sections');
  const appearance = Array.from(options.querySelectorAll('input[data-hide]'), input => {
    const elements = paper.querySelectorAll(input.dataset.hide);
    input.closest('label').hidden = elements.length === 0;
    return { input, elements };
  });
  const pageCount = document.getElementById('pdf-page-count');
  let measurement;

  function readPageCount() {
    if (!measurement) return;
    // Each fragment of the paper occupies one printable A4 column.
    const pages = measurement.body.firstElementChild.getClientRects().length;
    if (pages && measurement.fonts.status === 'loaded') {
      const value = pages.toLocaleString(document.documentElement.lang);
      if (pageCount.value !== value) pageCount.value = value;
    }
  }

  function measureSelection() {
    if (!measurement) {
      if (!options.querySelector('.pdf-measure-frame')) startPageCounter();
      return;
    }
    measurement.body.replaceChildren(measurement.importNode(paper, true));
    readPageCount();
  }

  async function startPageCounter() {
    // A separate viewport keeps mobile layout rules and duplicate CV IDs out of the measurement.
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
    if (!(await Promise.all(styles)).every(Boolean) || !frame.isConnected) return;
    measurement = doc;
    doc.fonts.addEventListener('loadingdone', readPageCount);
    doc.body.addEventListener('load', readPageCount, true);
    measureSelection();
    doc.fonts.ready.then(readPageCount);
  }

  // Build the choices from the localized, rendered CV, including custom sections.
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

  function updatePreview() {
    for (const { section, input } of sections) {
      section.hidden = !input.checked;
    }
    for (const { input, elements } of appearance) {
      for (const element of elements) element.hidden = input.checked;
    }
    measureSelection();
  }

  sectionOptions.hidden = sections.length === 0;
  options.addEventListener('change', updatePreview);
  document.addEventListener('keydown', event => {
    if (event.key !== 'Escape' || event.defaultPrevented || event.isComposing ||
        event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    document.querySelector('.pdf-back').click();
  });
  // Keep restored form controls and the document in sync after back navigation.
  window.addEventListener('pageshow', updatePreview);
  document.getElementById('pdf-print').addEventListener('click', () => {
    // Keep the hidden measuring document out of Safari's script-initiated print job.
    measurement = null;
    options.querySelector('.pdf-measure-frame')?.remove();
    window.addEventListener('afterprint', measureSelection, { once: true });
    window.print();
  });
  options.hidden = false;
  updatePreview();
})();
