(() => {
  const paper = document.querySelector('.pdf-paper');
  const options = document.getElementById('pdf-options');
  const sectionOptions = document.getElementById('pdf-sections');
  const hideTags = document.getElementById('pdf-hide-tags');
  const hideFooter = document.getElementById('pdf-hide-footer');
  const tags = paper.querySelectorAll('.experience-tags');
  const footer = paper.querySelector('.site-footer');
  const details = paper.querySelector('#cv-details');
  const pageCount = document.getElementById('pdf-page-count');
  let measurement;

  function readPageCount() {
    // Each fragment of the paper occupies one printable A4 column.
    const pages = measurement.body.firstElementChild.getClientRects().length;
    if (pages && measurement.fonts.status === 'loaded') {
      const value = pages.toLocaleString(document.documentElement.lang);
      if (pageCount.value !== value) pageCount.value = value;
    }
  }

  function measureSelection() {
    if (!measurement) return;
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
    if (!(await Promise.all(styles)).every(Boolean)) return;
    measurement = doc;
    measureSelection();
    doc.fonts.addEventListener('loadingdone', readPageCount);
    doc.body.addEventListener('load', readPageCount, true);
  }

  // Build the choices from the localized, rendered CV, including custom sections.
  const sections = [];
  for (const section of paper.querySelectorAll('section.section')) {
    const heading = section.querySelector(':scope > :is(h2, h3)');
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
    if (details) {
      details.hidden = !details.querySelector('section.section:not([hidden])');
      details.querySelector('h2').hidden = paper.querySelector('#employment-history').hidden;
    }
    for (const list of tags) list.hidden = hideTags.checked;
    if (footer) footer.hidden = hideFooter.checked;
    measureSelection();
  }

  sectionOptions.hidden = sections.length === 0;
  hideTags.parentElement.hidden = tags.length === 0;
  hideFooter.parentElement.hidden = !footer;
  options.addEventListener('change', updatePreview);
  // Keep restored form controls and the document in sync after back navigation.
  window.addEventListener('pageshow', updatePreview);
  document.getElementById('pdf-print').addEventListener('click', () => window.print());
  updatePreview();
  options.hidden = false;
  startPageCounter();
})();
