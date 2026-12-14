(() => {
  const paper = document.querySelector('.pdf-paper');
  const options = document.getElementById('pdf-options');
  const sectionOptions = document.getElementById('pdf-sections');
  const hideTags = document.getElementById('pdf-hide-tags');
  const hideFooter = document.getElementById('pdf-hide-footer');
  const tags = paper.querySelectorAll('.experience-tags');
  const footer = paper.querySelector('.site-footer');
  const details = paper.querySelector('#cv-details');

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
})();
