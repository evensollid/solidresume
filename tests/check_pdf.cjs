// Run with node --test tests/check_pdf.cjs after installing the Playwright browser.
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const { existsSync, mkdtempSync, rmSync } = require('node:fs');
const { tmpdir } = require('node:os');
const { join } = require('node:path');
const { before, after, describe, test } = require('node:test');
const playwright = require('playwright');

const engine = process.env.PDF_BROWSER || 'chromium';
const base = 'https://cv.example/portfolio/';
const home = base + 'nb/';
const pdf = home + 'pdf/';
const work = mkdtempSync(join(tmpdir(), 'solidresume-browser-'));
const hasDemo = existsSync(join(__dirname, '../exampleSite/layouts/partials/palette-preview.html'));
let browser;

function buildSite(source, directory) {
  execFileSync('hugo', ['--source', join(__dirname, source), '--minify', '--panicOnWarning',
    '--destination', join(work, directory), '--cacheDir', join(work, 'cache'), '--baseURL', base]);
}

before(async () => {
  buildSite('fixtures', 'public');
  if (hasDemo) buildSite('../exampleSite', 'demo');
  browser = await playwright[engine].launch();
});

after(async () => {
  await browser?.close();
  rmSync(work, { recursive: true, force: true });
});

async function openPage(t, {
  url = pdf, directory = 'public', failStyle = false, width = 1360, instance = browser, ...options
} = {}) {
  const page = await instance.newPage({ viewport: { width, height: 900 }, ...options });
  page.setDefaultTimeout(10000);
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  t.after(async () => {
    await page.close();
    assert.deepEqual(errors, []);
  });

  // Serve only the local build. Fail a child frame request without breaking the main preview.
  await page.route('**/*', route => {
    const request = route.request();
    if (!request.url().startsWith(base)) return route.abort();
    if (failStyle && request.frame() !== page.mainFrame() && request.resourceType() === 'stylesheet') {
      failStyle = false;
      return route.abort();
    }
    const file = request.url().slice(base.length).replace(/\/$/, '/index.html') || 'index.html';
    return route.fulfill({
      path: join(work, directory, file),
      headers: { 'content-security-policy': "script-src 'self'" },
    });
  });
  await page.addInitScript(() => {
    window.print = () => {
      window.printed = { measuring: !!document.querySelector('.pdf-measure-frame') };
      window.dispatchEvent(new Event('afterprint'));
    };
  });
  await page.goto(url);
  return page;
}

function headerColor(page) {
  return page.locator('.cv-hero').evaluate(header => getComputedStyle(header).backgroundColor);
}

test('mobile demo shows the current palette in one row and keeps the choice on reload', async t => {
  if (!hasDemo) return t.skip('This site has opted out of the demo palette picker');
  const page = await openPage(t, { url: base, directory: 'demo', width: 320, hasTouch: true });
  const toggle = page.locator('#preview-toggle');
  const group = page.locator('#preview-palette');
  const current = page.locator('#preview-current');
  assert.ok(await group.isHidden());
  assert.ok((await toggle.boundingBox()).height >= 44);
  assert.ok((await page.locator('#palette-preview').boundingBox()).height < 60);
  await toggle.press('Enter');
  assert.equal(await toggle.getAttribute('aria-expanded'), 'true');
  assert.ok(await group.isVisible());
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  const rows = await group.locator('label').evaluateAll(labels => labels.map(label => label.offsetTop));
  assert.equal(rows[3], rows[4], 'Mono shares its row with Lavendel');
  await group.locator('[value="lavendel"]').check();
  assert.equal(await current.innerText(), 'Lavendel');
  await page.keyboard.press('Escape');
  assert.ok(await group.isHidden());
  assert.ok(await toggle.evaluate(el => el === document.activeElement));
  await page.reload();
  assert.equal(await current.innerText(), 'Lavendel');
  assert.equal(await page.locator('html').getAttribute('data-palette'), 'lavendel');
  await page.setViewportSize({ width: 1280, height: 800 });
  assert.ok(await toggle.isHidden());
  assert.ok(await group.isVisible());
  await page.emulateMedia({ media: 'print' });
  assert.ok(await group.isHidden());
});

// Changing the root style would not exercise the user's default font in media queries.
for (const size of [24, 32]) describe(`Firefox with a ${size}px default font`, { skip: engine !== 'firefox' }, () => {
  let instance;
  before(async () => {
    instance = await playwright.firefox.launch({ firefoxUserPrefs: { 'font.size.variable.x-western': size } });
  });
  after(async () => { await instance?.close(); });

  test('all five demo palettes fit with the longest name selected', { skip: !hasDemo }, async t => {
    const page = await openPage(t, { instance, url: base, directory: 'demo', width: 320, hasTouch: true });
    await page.locator('#preview-toggle').click();
    await page.locator('#preview-palette [value="lavendel"]').check();
    await page.evaluate(() => document.fonts.ready);
    for (const width of [320, 390]) {
      await page.setViewportSize({ width, height: 844 });
      assert.equal(await page.locator('#preview-palette label:visible').count(), 5);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    }
  });

  test('the portrait leaves room for whole words in the profile title', async t => {
    const page = await openPage(t, { instance, url: home, width: 320, hasTouch: true });
    await page.evaluate(() => document.fonts.ready);
    for (const width of [320, 390]) {
      await page.setViewportSize({ width, height: 844 });
      assert.ok(await page.locator('.author-img').isVisible());
      assert.ok(await page.locator('.profile-role').evaluate(el =>
        el.offsetHeight <= 2 * parseFloat(getComputedStyle(el).lineHeight) + 1), 'Software Engineer fits in two lines');
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    }
  });

  test('PDF controls scale independently of A4 layout, measurement and print', async t => {
    const normal = await openPage(t, { width: 320 });
    const large = await openPage(t, { instance, width: 320 });
    const font = (root, selector) => root.locator(selector).evaluate(el => parseFloat(getComputedStyle(el).fontSize));
    await waitForCounter(normal);
    await waitForCounter(large);
    await large.evaluate(() => document.fonts.ready);
    assert.equal(await large.locator('.pdf-back').evaluate(link => {
      const text = link.lastChild;
      const start = text.data.indexOf('Tilbake');
      const word = document.createRange();
      word.setStart(text, start);
      word.setEnd(text, start + 'Tilbake'.length);
      return word.getClientRects().length;
    }), 1, 'Tilbake stays on one line');
    for (const panel of ['.pdf-workspace', '.pdf-actions']) {
      assert.ok(await large.locator(panel).evaluate(el => el.scrollWidth <= el.clientWidth), panel);
    }
    const paper = root => font(root, '#about p');
    assert.ok(await paper(large) > await paper(normal), 'The reading view follows the default font');
    for (const page of [normal, large]) {
      await page.locator('#pdf-toggle').click();
    }
    for (const selector of ['#pdf-sections summary', '#pdf-print', '#pdf-print-hint']) {
      assert.ok(await font(large, selector) > await font(normal, selector), selector);
    }
    const count = page => page.locator('#pdf-page-count').textContent();
    assert.equal(await count(large), await count(normal));
    const expected = await paper(normal);
    assert.equal(await paper(large), expected);
    const frame = large.frameLocator('.pdf-measure-frame');
    assert.equal(await paper(frame), expected);
    for (const root of [large, frame]) {
      assert.equal(await root.locator('.section-entry-dated').first().evaluate(el =>
        el.ownerDocument.defaultView.getComputedStyle(el).display), 'grid');
    }
    await large.emulateMedia({ media: 'print' });
    assert.equal(await paper(large), expected);
  });
});

test('languages and color mode align with opposite header edges on mobile and desktop', async t => {
  for (const width of [320, 1280]) {
    const page = await openPage(t, { url: home, width, hasTouch: width === 320 });
    const row = await page.locator('.cv-tools').boundingBox();
    const nav = await page.locator('.lang-switcher').boundingBox();
    const toggle = page.locator('#color-mode-toggle');
    const button = await toggle.boundingBox();
    const icon = await toggle.locator('svg:visible').boundingBox();
    assert.ok(Math.abs(nav.x - row.x) < 1);
    assert.ok(Math.abs(icon.x + icon.width - (row.x + row.width)) < 1);
    if (await page.evaluate(() => matchMedia('(pointer: coarse)').matches)) {
      assert.ok(button.width >= 44 && button.height >= 44);
    }
    assert.ok(icon.x >= nav.x + nav.width + 18 && button.x + button.width <= width);
  }
});

test('color mode survives a language switch, returns to the system and keeps print light', async t => {
  const page = await openPage(t, { url: home, colorScheme: 'light', width: 320, hasTouch: true });
  const toggle = page.locator('#color-mode-toggle');
  const light = await headerColor(page);
  assert.equal(await toggle.getAttribute('aria-label'), 'Bytt til mørk modus');
  await toggle.press('Enter');
  const dark = await headerColor(page);
  assert.notEqual(dark, light);
  assert.equal(await toggle.getAttribute('aria-label'), 'Bytt til lys modus');
  assert.equal(await toggle.locator('svg:visible').count(), 1);
  await page.evaluate(() => sessionStorage.clear());
  await page.locator('.lang-switcher a[hreflang="ja"]').click();
  await page.waitForURL(base + 'ja/');
  assert.equal(await headerColor(page), dark);
  assert.equal(await toggle.getAttribute('aria-label'), 'ライトモードに切り替える');
  await page.emulateMedia({ media: 'print' });
  assert.ok(await toggle.isHidden());
  assert.equal(await page.locator('body').evaluate(body => getComputedStyle(body).backgroundColor),
    'rgb(255, 255, 255)');

  await page.emulateMedia({ media: 'screen' });
  await toggle.click();
  assert.equal(await headerColor(page), light);
  await page.goBack();
  await page.waitForURL(home);
  assert.equal(await headerColor(page), light);
  assert.equal(await toggle.getAttribute('aria-label'), 'Bytt til mørk modus');
  await page.emulateMedia({ colorScheme: 'dark' });
  await page.getByRole('button', { name: 'Bytt til lys modus' }).waitFor();
  assert.equal(await headerColor(page), dark);
  await toggle.click();
  assert.equal(await headerColor(page), light);
});

test('the color mode button works with blocked storage', async t => {
  const page = await openPage(t, { url: home });
  await page.addInitScript(() => {
    Object.defineProperty(window, 'localStorage', { get() { throw new DOMException('Blocked', 'SecurityError'); } });
  });
  await page.reload();
  const initial = await headerColor(page);
  await page.locator('#color-mode-toggle').click();
  assert.notEqual(await headerColor(page), initial);
});

test('without JavaScript the system still controls colors and the button stays hidden', async t => {
  const page = await openPage(t, { url: home, colorScheme: 'dark', javaScriptEnabled: false });
  assert.ok(await page.locator('#color-mode-toggle').isHidden());
  const dark = await headerColor(page);
  await page.emulateMedia({ colorScheme: 'light' });
  assert.notEqual(await headerColor(page), dark);
});

test('the visible main text contains the complete CV without JavaScript', async t => {
  const page = await openPage(t, { url: home, javaScriptEnabled: false });
  const main = page.locator('main');
  const text = await main.innerText();
  for (const value of ['Peter Gibbons', 'Software Engineer', 'Austin', 'peter.gibbons@example.com',
    'Automating reporting workflows', 'Tolv skrivere tilbake i bruk', 'Initech', 'jan. 1999',
    'Moved reconciliation to the nightly batch.', 'Perl', 'SQL', 'Engelsk']) {
    assert.ok(text.includes(value), value);
  }
  assert.equal(await main.locator('footer').count(), 0);
  assert.equal(await main.locator('time[datetime="1999-01"]').innerText(), 'jan. 1999');
  const result = main.locator('.selected-results a[href="#role-initech-printers"]');
  assert.equal((await result.innerText()).trim(), 'Tolv skrivere tilbake i bruk');
});

test('competency labels stand out from tool and experience tags in both color modes', async t => {
  const page = await openPage(t, { url: home });
  const appearance = selector => page.locator(selector).first().evaluate(el => {
    const style = getComputedStyle(el);
    return { font: style.fontFamily, size: parseFloat(style.fontSize), weight: Number(style.fontWeight),
      fill: style.backgroundColor, border: parseFloat(style.borderTopWidth) };
  });
  for (const colorScheme of ['light', 'dark']) {
    await page.emulateMedia({ colorScheme });
    const label = await appearance('.competency-list li');
    assert.match(label.font, /\bInter\b/i);
    assert.equal(label.border, 0);
    for (const selector of ['.experience-tags li', '.skills-list li']) {
      const tag = await appearance(selector);
      assert.match(tag.font, /JetBrains Mono/i);
      assert.ok(tag.border > 0 && tag.fill !== label.fill);
      assert.ok(label.size > tag.size && label.weight > tag.weight);
    }
  }
});

test('competencies wrap on narrow screens and stay text-only in print and PDF', async t => {
  for (const url of [home, base + 'ja/']) {
    const page = await openPage(t, { url });
    const list = page.locator('.competency-list');
    const labels = () => list.locator('li').evaluateAll(items => items.map(item => item.innerText.trim()));
    const expected = await labels();
    assert.equal(await list.locator('svg:visible').count(), url === home ? 0 : 3);
    await page.emulateMedia({ media: 'print' });
    assert.equal(await list.locator('svg:visible').count(), 0);
    assert.deepEqual(await labels(), expected);
    await page.emulateMedia({ media: 'screen' });
    await list.evaluate(el => {
      const items = [...el.children];
      for (let i = items.length; i < 15; i++) el.append(items[i % items.length].cloneNode(true));
      el.lastElementChild.lastElementChild.append('LongUnbrokenCompetency'.repeat(4));
      return document.fonts.ready;
    });
    for (const width of [320, 1280]) {
      await page.setViewportSize({ width, height: 900 });
      assert.ok(await list.evaluate(el => el.scrollWidth <= el.clientWidth));
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    }
    await page.goto(url + 'pdf/');
    await waitForCounter(page);
    assert.equal(await list.locator('svg').count(), 0);
    assert.deepEqual(await labels(), expected);
  }
});

test('footer dots separate only visible export options', async t => {
  const page = await openPage(t, { url: home });
  const options = page.locator('.cv-exports > :visible');
  const dots = () => options.evaluateAll(items =>
    items.map(item => getComputedStyle(item, '::before').content.includes('·')));
  assert.deepEqual(await dots(), [false, true, true, true]);
  await page.locator('#print-cv').evaluate(button => { button.hidden = true; });
  assert.deepEqual(await dots(), [false, true, true]);
  await options.first().evaluate(link => link.remove());
  assert.deepEqual(await dots(), [false, true]);
  await options.first().evaluate(link => link.remove());
  assert.deepEqual(await dots(), [false]);
});

test('mobile contact links use the full width below the portrait and wrap long addresses', async t => {
  const page = await openPage(t, { url: home, width: 320, hasTouch: true });
  await page.evaluate(() => document.fonts.ready);
  const email = page.locator('#contact a[href^="mailto:"] span');
  const photo = await page.locator('.author-img').boundingBox();
  const contact = await page.locator('#contact').boundingBox();
  assert.ok(contact.y >= photo.y + photo.height);
  assert.ok(contact.x + contact.width >= photo.x + photo.width - 1);
  if (await page.evaluate(() => matchMedia('(pointer: coarse)').matches)) {
    for (const link of await page.locator('#contact a').all()) {
      assert.ok(await link.evaluate(el => {
        const box = el.getBoundingClientRect();
        const x = box.x + box.width / 2;
        return box.height >= 44 && [box.top + 1, box.bottom - 1].every(y =>
          el.contains(document.elementFromPoint(x, y)));
      }), 'Both edges of each touch target belong to the right link');
    }
  }
  const lines = () => email.evaluate(el => Math.round(el.offsetHeight / parseFloat(getComputedStyle(el).lineHeight)));
  assert.equal(await lines(), 1);
  await email.evaluate(el => { el.textContent = 'verylongaddress'.repeat(5) + '@example.com'; });
  const lineCount = await lines();
  assert.ok(lineCount > 1);
  const icon = await page.locator('#contact a[href^="mailto:"] svg').boundingBox();
  const address = await email.boundingBox();
  assert.ok(icon.y >= address.y && icon.y + icon.height <= address.y + address.height / lineCount);
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await page.locator('.author-img').evaluate(el => el.remove());
  assert.equal((await page.locator('#contact').boundingBox()).width, contact.width);
});

test('result and talk titles link to roles with dismissible hints for mouse and keyboard', async t => {
  const page = await openPage(t, { url: home, width: 320 });
  const links = page.locator('.entry-title a.role-reference');
  const result = links.first();
  const hint = page.locator('.role-hint');
  assert.equal((await result.textContent()).trim(), 'Færre påminnelser');
  assert.match(await result.getAttribute('aria-label'), /^Færre påminnelser.*Juniorutvikler.*Initrode/);
  await result.hover();
  await hint.waitFor();
  assert.equal(await hint.textContent(), 'Juniorutvikler hos Initrode');
  await hint.hover();
  await page.keyboard.press('Escape');
  assert.ok(await hint.isHidden());
  await page.mouse.move(0, 0);
  await page.keyboard.press(engine === 'webkit' ? 'Alt+Tab' : 'Tab');
  await links.last().focus();
  await hint.waitFor();
  assert.match(await hint.textContent(), /arbeidsgruppen mot papirstopp hos Initech/);
  const box = await hint.boundingBox();
  assert.ok(box.x >= 0 && box.x + box.width <= 320);
  const talk = await links.last().boundingBox();
  assert.ok(box.y + box.height < talk.y || box.y > talk.y + talk.height);
  await page.keyboard.press('Escape');
  assert.ok(await hint.isHidden());
  assert.ok(await links.last().evaluate(link => document.activeElement === link));
  await page.keyboard.press('Enter');
  await page.locator('#role-initech-printers.role-highlight:focus').waitFor();
});

test('employer and nested role links focus and highlight their own headings', async t => {
  const page = await openPage(t, { url: base });
  const result = page.locator('.selected-results a[href="#role-initech"]');
  const employer = page.locator('h3.employer-title#role-initech.role-highlight:focus');
  assert.equal(await result.getAttribute('aria-label'), 'Fewer reminders — Go to work experience at Initech');
  await page.evaluate(() => document.fonts.ready);
  await page.keyboard.press(engine === 'webkit' ? 'Alt+Tab' : 'Tab');
  await result.focus();
  assert.equal(await page.locator('.role-hint').innerText(), 'Initech');
  await page.keyboard.press('Enter');
  await employer.waitFor();
  assert.equal(page.url(), base + '#role-initech');
  assert.equal(await employer.locator('.role-title-text').innerText(), 'Initech');
  await page.goBack();
  await result.and(page.locator(':focus')).waitFor();
  assert.equal(await page.locator('.role-highlight').count(), 0);
  await page.goForward();
  await employer.waitFor();
  await page.locator('.selected-results a[href="#role-initech-printers"]').click();
  await page.locator('.role-title#role-initech-printers.role-highlight:focus').waitFor();
  assert.equal(await page.locator('.role-highlight').count(), 1);

  await page.goto(base + 'pdf/');
  await waitForCounter(page);
  const reference = page.locator('.selected-results .role-reference-print').first();
  assert.equal(await reference.innerText(), 'At Initech');
  assert.ok(await reference.isVisible());
  assert.equal(await page.locator('a.role-reference').count(), 0);
});

test('role hints use free space beside results and dated talks on wide screens', async t => {
  const page = await openPage(t, { url: home });
  const result = page.locator('.selected-results a.role-reference').last();
  const talk = page.locator('.section-entry-dated a.role-reference').first();
  const hint = page.locator('.role-hint');
  await result.evaluate(link => {
    const summary = document.createElement('span');
    summary.className = 'section-entry-summary';
    summary.textContent = ' – Åtte rundskriv ble erstattet av én påminnelse.';
    link.parentElement.after(summary);
    return document.fonts.ready;
  });
  await result.hover();
  const left = await hint.boundingBox();
  const title = await result.boundingBox();
  assert.ok(left.x >= 0 && left.x + left.width < title.x);
  assert.ok(left.y < title.y + title.height && left.y + left.height > title.y);
  await page.mouse.move(left.x + left.width / 2, left.y + left.height / 2, { steps: 20 });
  assert.ok(await hint.isVisible());
  await page.keyboard.press('Escape');
  assert.ok(await hint.isHidden());
  await page.keyboard.press(engine === 'webkit' ? 'Alt+Tab' : 'Tab');
  await talk.focus();
  await hint.waitFor();
  const right = await hint.boundingBox();
  const heading = await talk.boundingBox();
  assert.ok(right.x > heading.x + heading.width && right.x + right.width <= page.viewportSize().width);
  assert.ok(right.y < heading.y + heading.height && right.y + right.height > heading.y);
});

test('role hints leave headings readable and keep whole words at intermediate widths', async t => {
  const page = await openPage(t, { url: home });
  const result = page.locator('.selected-results a.role-reference').first();
  await result.evaluate(link => {
    const summary = document.createElement('span');
    summary.className = 'section-entry-summary';
    summary.textContent = ' – En kort oppsummering på samme linje.';
    link.parentElement.after(summary);
    return document.fonts.ready;
  });
  for (const width of [1100, 1024, 960, 390]) {
    await page.setViewportSize({ width, height: 800 });
    await result.evaluate(el => el.scrollIntoView({ block: 'center' }));
    await result.hover();
    const hint = page.locator('.role-hint');
    await hint.waitFor();
    const box = await hint.boundingBox();
    const title = await result.boundingBox();
    const heading = await page.locator('.selected-results h2').evaluate(el => {
      const range = document.createRange();
      range.selectNodeContents(el);
      return range.getBoundingClientRect().toJSON();
    });
    assert.ok(box.x >= 0 && box.x + box.width <= width);
    assert.ok(box.x + box.width <= heading.left || box.x >= heading.right ||
      box.y + box.height <= heading.top || box.y >= heading.bottom, 'Section heading is clear at ' + width);
    if (width === 1100) assert.ok(box.x + box.width < title.x, 'Use the available side margin');
    assert.equal(await hint.evaluate(el => {
      const word = document.createRange();
      word.setStart(el.firstChild, 0);
      word.setEnd(el.firstChild, 'Juniorutvikler'.length);
      return word.getClientRects().length;
    }), 1, 'Juniorutvikler stays in one piece at ' + width);
  }
});

test('the result arrow follows the same role link with a mouse or touch', async t => {
  for (const hasTouch of [false, true]) {
    const page = await openPage(t, { url: home, width: hasTouch ? 320 : 1280, hasTouch });
    const item = page.locator('.selected-results li').first();
    const link = item.locator('a.role-reference');
    await page.evaluate(() => document.fonts.ready);
    const [x, y] = await item.evaluate(li => {
      li.scrollIntoView({ block: 'center' });
      const rect = li.getBoundingClientRect();
      const style = getComputedStyle(li);
      // The chevron sits about one em before the first line of text.
      return [rect.left - parseFloat(style.fontSize), rect.top + parseFloat(style.lineHeight) / 2];
    });
    if (hasTouch) await page.touchscreen.tap(x, y);
    else await page.mouse.click(x, y);
    await page.locator('#role-initrode-developer.role-highlight:focus').waitFor();
    await page.goBack();
    await link.and(page.locator(':focus')).waitFor();
  }
});

test('print and PDF retain titles without interactive role controls', async t => {
  const page = await openPage(t, { url: home, width: 390 });
  const title = page.locator('.selected-results .entry-title').first();
  const reference = page.locator('.selected-results .role-reference-print').first();
  await title.locator('a').focus();
  await page.emulateMedia({ media: 'print' });
  assert.equal((await title.innerText()).trim(), 'Færre påminnelser');
  assert.equal(await title.locator('a').evaluate(el => getComputedStyle(el).outlineStyle), 'none');
  assert.ok(await title.locator('svg').isHidden());
  assert.ok(await page.locator('.role-hint').isHidden());
  assert.ok(await reference.isVisible());
  await page.emulateMedia({ media: 'screen' });
  await page.goto(pdf);
  await waitForCounter(page);
  assert.equal(await page.locator('a.role-reference').count(), 0);
  assert.ok(await reference.isVisible());
  await page.locator('#pdf-details summary').click();
  await page.locator('[data-include$=".role-reference-print"]').uncheck();
  assert.ok(await reference.isHidden());
  await page.locator('#pdf-toggle').click();
  assert.equal((await title.innerText()).trim(), 'Færre påminnelser');
});

test('a role highlight survives a one-pixel adjustment in either direction', async t => {
  const page = await openPage(t, { url: home });
  const highlights = await page.locator('a.role-reference').first().evaluate(link => {
    link.click();
    const heading = document.querySelector(link.hash);
    const landing = window.scrollY;
    return [-1, 1, 2].map(offset => {
      window.scrollTo(0, landing + offset);
      document.dispatchEvent(new Event('scroll'));
      return heading.classList.contains('role-highlight');
    });
  });
  assert.deepEqual(highlights, [true, true, false]);
});

test('role history restores the result, its scroll position and the next tab stop', async t => {
  const page = await openPage(t, { url: home });
  const results = page.locator('.selected-results .role-reference');
  await page.evaluate(() => {
    history.replaceState({ existing: true }, '');
    return document.fonts.ready;
  });
  await results.first().evaluate(link => link.scrollIntoView({ block: 'center' }));
  await results.first().focus();
  const before = await page.evaluate(() => ({ y: scrollY, length: history.length }));
  await page.keyboard.press('Enter');
  for (let round = 0; round < 2; round++) {
    if (round) await page.goForward();
    await page.locator('#role-initrode-developer.role-highlight:focus').waitFor();
    assert.equal(page.url(), home + '#role-initrode-developer');
    await page.goBack();
    await results.first().and(page.locator(':focus')).waitFor();
    await page.waitForFunction(y => Math.abs(scrollY - y) <= 1, before.y);
    assert.equal(await page.locator('.role-highlight').count(), 0);
    assert.equal(await page.evaluate(() => history.state.existing), true);
    assert.equal(await page.evaluate(() => history.length), before.length + 1);
    await page.keyboard.press(engine === 'webkit' ? 'Alt+Tab' : 'Tab');
    assert.ok(await results.nth(1).evaluate(link => link === document.activeElement));
  }
});

test('role history distinguishes results and talks that reference the same role', async t => {
  const page = await openPage(t, { url: home });
  const links = page.locator('.role-reference[href="#role-initech-printers"]');
  assert.equal(await links.count(), 2);
  for (const link of await links.all()) {
    await link.press('Enter');
    await page.locator('#role-initech-printers:focus').waitFor();
  }
  for (const link of [links.last(), links.first()]) {
    await page.goBack();
    await link.and(page.locator(':focus')).waitFor();
  }
  assert.equal(page.url(), home);
});

test('direct links center and highlight the employer or role without adding history', async t => {
  const page = await openPage(t);
  // WebKit can repeat the native fragment jump during the first frame after fonts load.
  await page.addInitScript(() => window.addEventListener('load', () => {
    window.addEventListener('pageshow', async () => {
      await document.fonts.ready;
      requestAnimationFrame(() => document.querySelector(':target')?.scrollIntoView());
    }, { once: true });
  }));
  for (const hash of ['#role-initech', '#role-initech-printers']) {
    await page.goto(home + hash);
    const heading = page.locator(hash + '.role-highlight:focus');
    await heading.waitFor();
    const box = await heading.boundingBox();
    assert.ok(Math.abs(box.y + box.height / 2 - page.viewportSize().height / 2) <= 2);
    assert.equal(await page.evaluate(() => history.state), null);
    await page.goBack();
    assert.equal(page.url(), pdf);
  }
});

test('a direct role link does not take focus back after early interaction', async t => {
  const page = await openPage(t);
  await page.addInitScript(() => window.addEventListener('pageshow', () => {
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Tab', bubbles: true }));
    document.querySelector('.role-reference').focus();
  }));
  await page.goto(home + '#role-initech-printers');
  await page.evaluate(async () => {
    await document.fonts.ready;
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  });
  assert.equal(await page.locator('.role-highlight').count(), 0);
  assert.ok(await page.locator('.role-reference').first().evaluate(link => link === document.activeElement));
});

test('malformed and unrelated fragments do not trigger role navigation', async t => {
  for (const hash of ['#role-%ZZ', '#about']) {
    const page = await openPage(t, { url: home + hash });
    await page.evaluate(() => document.fonts.ready);
    assert.equal(await page.locator('.role-highlight').count(), 0);
    assert.equal(page.url(), home + hash);
  }
});

test('modified clicks retain native navigation and Back restores a link on a role URL', async t => {
  const url = home + '#role-initech-printers';
  const page = await openPage(t, { url });
  await page.locator('#role-initech-printers.role-highlight:focus').waitFor();
  const prevented = await page.locator('.role-reference').first().evaluate(link => {
    const intercepted = [];
    for (const init of [{ metaKey: true }, { ctrlKey: true }, { shiftKey: true }, { altKey: true }, { button: 1 }]) {
      document.addEventListener('click', event => {
        intercepted.push(event.defaultPrevented);
        event.preventDefault(); // Observe the handler without opening another window.
      }, { once: true });
      link.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, ...init }));
    }
    return intercepted;
  });
  assert.deepEqual(prevented, [false, false, false, false, false]);
  assert.equal(page.url(), url);
  assert.equal(await page.evaluate(() => history.state), null);
  const first = page.locator('.role-reference').first();
  await first.evaluate(link => {
    document.getElementById(link.hash.slice(1)).id = 'role-utvikler-Øst';
    link.hash = '#role-utvikler-Øst';
  });
  await first.press('Enter');
  await page.goBack();
  await first.and(page.locator(':focus')).waitFor();
  assert.equal(page.url(), url);
  await page.goForward();
  await page.locator('#role-utvikler-Øst.role-highlight:focus').waitFor();
});

async function waitForCounter(page) {
  await page.waitForFunction(() => {
    const doc = document.querySelector('.pdf-measure-frame')?.contentDocument;
    return doc?.querySelector('.pdf-paper') && doc.fonts.status === 'loaded'
      && Number(document.querySelector('#pdf-page-count').value) > 0;
  });
}

test('the last PDF choice offers a keyboard shortcut that focuses print without printing', async t => {
  for (const width of [390, 1360]) {
    const page = await openPage(t, { width });
    await waitForCounter(page);
    const jump = page.getByRole('link', { name: 'Hopp til utskrift' });
    assert.ok(await jump.evaluate(link => getComputedStyle(link).clipPath !== 'none'));
    const summary = page.locator('#pdf-details summary');
    if (width === 1360) await summary.click();
    await page.locator('#pdf-details :is(summary, input:enabled):visible').last().focus();
    await page.keyboard.press(engine === 'webkit' ? 'Alt+Tab' : 'Tab');
    assert.ok(await jump.evaluate(link => {
      const rect = link.getBoundingClientRect();
      return link.matches(':focus-visible') && getComputedStyle(link).clipPath === 'none' &&
        link.contains(document.elementFromPoint(rect.x + rect.width / 2, rect.y + rect.height / 2));
    }));
    await page.keyboard.press('Enter');
    await page.locator('#pdf-print:focus').waitFor();
    assert.equal(await page.evaluate(() => window.printed), undefined);
  }
});

test('Tab and Shift+Tab stay on the selected A4 sheet until the reader changes pages', async t => {
  const page = await openPage(t);
  await waitForCounter(page);
  const buttons = page.locator('.pdf-pagination button');
  const skipped = page.locator('.pdf-paper a[tabindex="-1"]');
  if (await page.locator('.pdf-pagination').isVisible()) {
    const tab = engine === 'webkit' ? 'Alt+Tab' : 'Tab';
    await buttons.last().press('Enter');
    await page.keyboard.press(tab);
    assert.equal(await buttons.last().getAttribute('aria-current'), 'page');
    assert.ok(await page.locator('.pdf-paper a:focus').isVisible());
    assert.equal(await page.locator('#contact a').first().getAttribute('tabindex'), '-1');
    await page.keyboard.press('Shift+' + tab);
    assert.ok(await buttons.last().evaluate(button => button.matches(':focus')));
    await buttons.first().press('Enter');
    await page.locator('#pdf-print').focus();
    await page.keyboard.press('Shift+' + tab);
    assert.equal(await buttons.first().getAttribute('aria-current'), 'page');
    assert.ok(await page.locator('.pdf-paper a:focus').isVisible());
    assert.equal(await page.locator('.site-footer a').last().getAttribute('tabindex'), '-1');
  } else {
    assert.equal(await skipped.count(), 0, 'Stacked sheets allow all links');
  }
  await page.locator('#pdf-toggle').click();
  assert.equal(await skipped.count(), 0, 'Reading view restores all links');
});

test('filled PDF buttons use a dark keyboard focus ring outside the button', async t => {
  const page = await openPage(t);
  await waitForCounter(page);
  await page.keyboard.press('Tab');
  for (const button of await page.locator('#pdf-print, .pdf-pagination [aria-current]').all()) {
    await button.focus();
    assert.ok(await button.evaluate(el => {
      const style = getComputedStyle(el);
      return el.matches(':focus-visible') && parseFloat(style.outlineWidth) >= 2 &&
        parseFloat(style.outlineOffset) > 0 && style.outlineColor === style.backgroundColor;
    }));
  }
});

test('closed PDF groups identify restored omissions and exclude unavailable details', async t => {
  const page = await openPage(t, { width: 390 });
  await waitForCounter(page);
  const details = page.locator('#pdf-details');
  const sections = page.locator('#pdf-sections');
  const note = details.locator('.pdf-omitted');
  assert.equal(await page.locator('.pdf-omitted:visible').count(), 0);
  await details.locator('summary').click();
  await details.locator('[data-include$=".contact-items"]').uncheck();
  await page.reload();
  await waitForCounter(page);
  assert.ok(await note.isVisible());
  assert.match(await note.innerText(), /Utelatt.*Kontaktinformasjon/);
  await note.click();
  assert.ok(await note.isHidden());
  await details.locator('[data-include=".experience-tags"]').uncheck();
  await details.locator('summary').click();
  assert.match(await note.innerText(), /Emneknagger/);
  await sections.locator('summary').click();
  await sections.getByLabel('Erfaring', { exact: true }).uncheck();
  await sections.locator('summary').click();
  assert.match(await sections.locator('.pdf-omitted').innerText(), /Erfaring/);
  assert.doesNotMatch(await note.innerText(), /Emneknagger/);
  await note.click();
  await details.locator('[data-include$=".author-img"]').uncheck();
  await details.locator('[data-include$=".profile-intro"]').uncheck();
  await page.reload();
  await waitForCounter(page);
  assert.match(await note.innerText(), /Kontaktinformasjon.*\+1/);
  await page.locator('#pdf-reset').click();
  assert.equal(await page.locator('.pdf-omitted:visible').count(), 0);
});

test('double-clicking the PDF details heading never changes or saves a choice', async t => {
  const page = await openPage(t);
  await waitForCounter(page);
  const heading = page.locator('#pdf-details summary');
  const omitted = () => page.locator('#pdf-options input:not(:checked)').evaluateAll(
    inputs => inputs.map(el => el.dataset.include));
  for (const [width, height] of [[1360, 900], [1360, 768], [1280, 720]]) {
    await page.setViewportSize({ width, height });
    // Both clicks must land at the same coordinates, even if the heading moves.
    await heading.dblclick({ delay: 50 });
    assert.deepEqual(await omitted(), [], `${width} × ${height}`);
    assert.equal(await page.locator('#pdf-details[open]').count(), 0);
  }
  await heading.click();
  await page.locator('[data-include=".site-footer"]').uncheck();
  await page.locator('[data-include$=".profile-intro"]').uncheck();
  await page.reload();
  await waitForCounter(page);
  // The bottom of the two-line omission note becomes a checkbox when it opens.
  await heading.scrollIntoViewIfNeeded();
  const box = await heading.boundingBox();
  await page.mouse.dblclick(box.x + 90, box.y + box.height - 5, { delay: 50 });
  if (await heading.evaluate(el => el.parentElement.open)) {
    // Closing at the end of the list can put a section under the pointer.
    await page.locator('#pdf-details input').last().scrollIntoViewIfNeeded();
    await heading.dblclick({ delay: 50 });
  }
  await page.reload();
  await waitForCounter(page);
  assert.deepEqual(await omitted(), ['.cv-profile .profile-intro', '.site-footer']);
});

test('both PDF groups scroll together on a laptop while print stays reachable', async t => {
  const page = await openPage(t, { viewport: { width: 1280, height: 720 } });
  await waitForCounter(page);
  const heading = page.locator('#pdf-details summary');
  await heading.scrollIntoViewIfNeeded();
  const before = await heading.boundingBox();
  await heading.click();
  assert.ok(Math.abs((await heading.boundingBox()).y - before.y) < 1);
  assert.equal(await page.locator('#pdf-options details[open]').count(), 2);
  const reachable = el => {
    const r = el.getBoundingClientRect();
    return el.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2));
  };
  const choices = page.locator('#pdf-options input');
  const span = () => choices.evaluateAll(inputs =>
    inputs.at(-1).getBoundingClientRect().top - inputs[0].getBoundingClientRect().top);
  const distance = await span();
  for (const item of await page.locator('#pdf-options summary, #pdf-options input').all()) {
    await item.scrollIntoViewIfNeeded();
    assert.ok(await item.evaluate(reachable));
    assert.ok(await page.locator('#pdf-print').evaluate(reachable));
    assert.ok(Math.abs(await span() - distance) < 1, 'First and last choices move together');
  }
});

test('PDF selections update a single measuring copy and survive printing', async t => {
  const page = await openPage(t);
  await waitForCounter(page);
  const copy = await page.evaluateHandle(() => document.querySelector('iframe').contentDocument.querySelector('.pdf-paper'));
  const count = page.locator('#pdf-page-count');
  const initial = Number(await count.textContent());
  assert.ok(initial > 1, 'The full fixture should span several sheets');
  await page.locator('#pdf-details summary').click();
  const details = page.locator('#pdf-details input');
  assert.equal(await details.count(), 6);
  for (const input of await details.all()) {
    await input.uncheck();
    const selector = await input.getAttribute('data-include');
    for (const root of [page, page.frameLocator('.pdf-measure-frame')]) {
      const hidden = await root.locator(selector).evaluateAll(nodes => nodes.length > 0 && nodes.every(n => n.hidden));
      assert.ok(hidden, selector);
    }
  }
  for (const input of await page.locator('#pdf-sections input').all()) await input.uncheck();
  assert.equal(await count.textContent(), '1');
  assert.ok(await copy.evaluate(node => node.isConnected && !node.querySelector('section:not([hidden])')));
  assert.ok(await page.locator('[data-include=".experience-tags"]').isDisabled());
  await page.locator('#pdf-print').click();
  assert.deepEqual(await page.evaluate(() => window.printed), { measuring: false });
  await waitForCounter(page);
  assert.equal(await count.textContent(), '1');
  await page.locator('#pdf-reset').click();
  await page.waitForFunction(n => Number(document.querySelector('#pdf-page-count').value) === n, initial);
  assert.equal(await page.locator('#pdf-options input:not(:checked)').count(), 0);
  if (engine === 'chromium') {
    const bytes = await page.pdf({ preferCSSPageSize: true });
    assert.equal(bytes.toString('latin1').match(/\/Type\s*\/Page\b/g).length, initial);
  }
});

test('a failed measurement stylesheet can be retried by changing the selection', async t => {
  const page = await openPage(t, { failStyle: true });
  await page.locator('#pdf-page-count.error').waitFor();
  assert.equal(await page.locator('.pdf-measure-frame').count(), 0);
  await page.locator('#pdf-sections input').first().uncheck();
  await waitForCounter(page);
  assert.equal(await page.locator('#pdf-page-count.error').count(), 0);
  assert.ok(await page.locator('#pdf-toggle').isVisible());
  assert.equal(await page.frameLocator('.pdf-measure-frame').locator('section[hidden]').count(), 1);
});

test('only the mobile PDF reading view balances the profile introduction', async t => {
  const page = await openPage(t, { width: 390 });
  await waitForCounter(page);
  const wrap = root => root.locator('.profile-intro').evaluate(el => getComputedStyle(el).textWrap);
  assert.equal(await wrap(page), 'balance');
  const measured = await wrap(page.frameLocator('.pdf-measure-frame'));
  assert.notEqual(measured, 'balance');
  await page.locator('#pdf-toggle').click();
  assert.equal(await wrap(page), measured);
  await page.locator('#pdf-toggle').click();
  await page.emulateMedia({ media: 'print' });
  assert.equal(await wrap(page), measured);
  await page.emulateMedia({ media: 'screen' });
  await page.setViewportSize({ width: 800, height: 900 });
  assert.equal(await wrap(page), measured);
});

test('reading views keep the school together without changing A4 line breaks', async t => {
  const page = await openPage(t, { url: home, width: 390 });
  const school = page.locator('#education .entry-detail');
  const wrapping = root => root.locator('#about p, .description p, .description li').evaluateAll(
    elements => elements.map(el => getComputedStyle(el).textWrap));
  for (const url of [home, pdf]) {
    if (url === pdf) {
      await page.goto(pdf);
      await waitForCounter(page);
    }
    await page.evaluate(() => document.fonts.ready);
    assert.ok(await school.evaluate(el => {
      const box = el.getBoundingClientRect();
      const line = parseFloat(getComputedStyle(el).lineHeight);
      return box.top >= el.parentElement.getBoundingClientRect().top + line - 1 && box.height <= line + 1;
    }));
    const styles = await wrapping(page);
    assert.ok(styles.length && styles.every(style => ['balance', 'pretty'].includes(style)));
  }
  await page.locator('#pdf-toggle').click();
  const measured = await wrapping(page.frameLocator('.pdf-measure-frame'));
  assert.deepEqual(await wrapping(page), measured);
  await page.emulateMedia({ media: 'print' });
  assert.deepEqual(await wrapping(page), measured);
  assert.equal(await school.evaluate(el => getComputedStyle(el).display), 'inline');
});

test('PDF saving guidance follows the layout and stays out of the printed CV', async t => {
  const page = await openPage(t, { width: 320 });
  await waitForCounter(page);
  const print = page.locator('#pdf-print');
  const hint = page.locator('#pdf-print-hint');
  assert.equal(await print.getAttribute('aria-describedby'), 'pdf-print-hint');
  assert.match(await hint.textContent(), /Lagre som PDF/);
  for (const [width, height, parent] of [
    [320, 640, '.pdf-preview-heading'], [1280, 900, '.pdf-actions'], [1280, 390, '.pdf-preview-heading'],
  ]) {
    await page.setViewportSize({ width, height });
    await page.locator(parent + ' #pdf-print-hint').waitFor();
    assert.equal(await hint.count(), 1);
    const box = await hint.boundingBox();
    assert.ok(box.x >= 0 && box.x + box.width <= width);
    assert.ok(await print.evaluate(button => button.getBoundingClientRect().bottom <= innerHeight));
  }
  await page.emulateMedia({ media: 'print' });
  assert.ok(await hint.isHidden());
});

test('Back to CV and Escape return to the export link across PDF jumps and reloads', async t => {
  for (const width of [390, 1360]) {
    const page = await openPage(t, { url: home, width });
    const link = page.locator('#pdf-customize');
    await page.evaluate(() => document.fonts.ready);
    if (width === 390) await link.evaluate(el => { el.rel = 'noreferrer'; });
    await link.evaluate(el => el.scrollIntoView({ block: 'end' }));
    const y = await page.evaluate(() => scrollY);
    // A fractional pixel at the viewport edge can make Playwright scroll again before clicking.
    await link.click({ scroll: 'none' });
    await waitForCounter(page);
    if (width === 390) {
      await page.locator('.pdf-jump[href="#pdf-preview-title"]').press('Enter');
      await page.locator('#pdf-preview-title:focus').waitFor();
      await page.keyboard.press('Escape');
    } else {
      await page.reload();
      await waitForCounter(page);
      await page.locator('.pdf-jump[href="#pdf-print"]').press('Enter');
      await page.locator('#pdf-print:focus').waitFor();
      await page.locator('.pdf-back').click();
    }
    await page.waitForURL(home + '#pdf-customize');
    await page.evaluate(() => document.fonts.ready);
    await page.locator('#pdf-customize:focus').waitFor();
    // Firefox can finish its fragment scroll after both focus and font loading.
    await page.waitForFunction(expected => Math.abs(scrollY - expected) <= 1, y);
  }
});

test('PDF return corrects a late fragment jump unless the reader has started scrolling', async t => {
  for (const interrupted of [false, true]) {
    const page = await openPage(t, { url: home });
    await page.evaluate(() => document.fonts.ready);
    const y = await page.locator('#pdf-customize').evaluate(link => {
      link.scrollIntoView({ block: 'end' });
      link.focus({ preventScroll: true });
      return scrollY;
    });
    await page.keyboard.press('Enter');
    await waitForCounter(page);

    // Simulate a late native fragment jump that ignores the saved scroll margin.
    // WebKit can repeat this jump, so every native jump must use the same alignment.
    await page.addInitScript(stop => window.addEventListener('pageshow', async () => {
      await document.fonts.ready;
      requestAnimationFrame(() => {
        if (stop) window.dispatchEvent(new WheelEvent('wheel'));
        const target = document.querySelector(':target');
        target.style.scrollMarginTop = '0px';
        target.scrollIntoView();
        window.footerY = scrollY;
      });
    }), interrupted);
    await page.locator('.pdf-back').click();
    await page.waitForURL(home + '#pdf-customize');
    await page.waitForFunction(() => window.footerY !== undefined);
    const result = await page.evaluate(async () => {
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      return { bottom: window.footerY, restored: scrollY };
    });
    assert.ok(result.bottom > y + 1);
    const expected = interrupted ? result.bottom : y;
    assert.ok(Math.abs(result.restored - expected) <= 1, `expected ${expected}, got ${result.restored}`);
  }
});

test('mobile A4 view, per-language choices, Escape and direct print work under CSP', async t => {
  const page = await openPage(t, { width: 390 });
  await waitForCounter(page);
  assert.equal(await page.locator('.pdf-paged').count(), 0);
  await page.locator('#pdf-toggle').click();
  await page.locator('.pdf-paged').waitFor();
  assert.ok(await page.evaluate(() => document.querySelector('.pdf-flow').offsetWidth ===
    document.querySelector('iframe').contentDocument.body.offsetWidth));
  await page.locator('#pdf-details summary').click();
  await page.locator('[data-include$=".contact-items"]').uncheck();
  await page.reload();
  await waitForCounter(page);
  assert.ok(await page.locator('#contact').isHidden());
  await page.goto(base + 'ja/pdf/');
  await waitForCounter(page);
  assert.ok(await page.locator('#contact').isVisible());
  await page.goto(pdf);
  await waitForCounter(page);
  assert.ok(await page.locator('#contact').isHidden());
  await page.keyboard.press('Escape');
  await page.waitForURL(home);
  assert.ok(await page.locator('#contact').isVisible());
  await page.locator('#print-cv').click();
  assert.deepEqual(await page.evaluate(() => window.printed), { measuring: false });
});
