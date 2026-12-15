# SolidResume

**SolidResume** turns a data file into a responsive, printable, single-page CV. Each language gets its own URL. Alongside work history and education, you can add your own sections for talks, launches, results or other work. The site publishes static HTML and CSS, with small scripts for color mode, role links, optional direct printing and PDF settings.

Choose **Customize PDF** in the footer to open the current language’s print settings at `pdf/` (for example, `/nb/pdf/`). Checked items appear in the PDF. The browser remembers your choices for this CV and language in the current tab when session storage is available. **Reset** includes everything again.

The preview estimates A4 page breaks at 100% scale with the CV’s print margins. On smaller screens, the text fits the screen by default. Choose **Show A4 pages** to check the layout. Depending on your browser, you can scroll through the sheets or select a page by number. **Print / save PDF** opens the browser’s print dialog, where margins and scale determine the final page count.

Set `pdfResume = false` in `[params]` or `[languages.<lang>.params]` to disable the settings page and its footer link. The independent `printVersion = true` option adds a **Print full CV** button to the footer when JavaScript is available. This prints the complete CV regardless of the choices on the settings page.

By default, each CV publishes a `resume.md` beside its HTML page. Set `markdownResume = false` in `[params]` to turn off the file, its footer link and its `text/markdown` alternate link. Each language can override this setting in its own parameters. Hugo generates the Markdown from the language-specific CV data, preserving sections, employer and role headings, and the precision of the original dates. When upgrading, update any direct links from `cv.md` to `resume.md`.

To offer a machine-readable download beside the Markdown version, enable the [JSON Resume export](#json-resume-export).

## Quickstart

### Publish from a GitHub fork

1. Fork this repository. In your fork, open **Settings → Pages** and select **GitHub Actions** as the source. Enable workflows in the **Actions** tab if GitHub prompts you.
2. Replace the sample profile and work history in `exampleSite/data/cv/en.yaml`. Edit the other language files you want to publish and set your shared contact links in `exampleSite/data/contact.yaml`. Remove unused language entries from `exampleSite/config/_default/hugo.toml` and set the default content language to one you kept. Update the site title and author image in the same config.
3. Commit your changes to `main`. Open the Pages workflow in **Actions** and follow the deployment URL when it finishes. The workflow uses the Pages address of your fork, including a configured custom domain.

### Use the module in your own Hugo site

SolidResume v0.11.1 requires Hugo 0.158.0 or later and Go 1.25 or later. The standard Hugo edition is sufficient. If upgrading from v0.2.0, update Hugo first, replace `languageCode` with `locale` and rename each configured language’s `languageName` to `label`.

1. Create a site and initialize its module. Use your site's repository path if you have one.

   ```bash
   hugo new site MyCV --format toml
   cd MyCV
   hugo mod init example.org/my-cv
   ```

2. Add the following to the generated `hugo.toml`. For a site using split configuration, put these settings in `config/_default/hugo.toml`.
   ```toml
   disableKinds = ["taxonomy", "term"]

   [module]
     [[module.imports]]
       path = "github.com/evensollid/SolidResume"
   ```

3. Install the published release. To preview ModernResume, use the [local test site](#local-test-site-examplesite).

   ```bash
   hugo mod get github.com/evensollid/SolidResume@v0.11.1
   hugo mod tidy
   ```

4. Create the directory `data/cv/` and save this example as `data/cv/en.yaml`. Replace the sample values with your own. Only `profile.name` is required.

   ```yaml
   profile:
     name: "Peter Gibbons"
     role: "Software Engineer"
   ```

   To show an email address or social profiles under your name, add a [shared contact list](#shared-contact-list).

5. Preview your CV.

   ```bash
   hugo server
   ```

   Open http://localhost:1313 in your browser.

6. Set `baseURL` in `hugo.toml` to your production URL, including any project subdirectory (for example `https://username.github.io/my-cv/`). Run `hugo --minify --cleanDestinationDir` and publish the contents of `public/` to that address with your static host. For automated builds of a standalone site on GitHub Pages, follow [Hugo’s deployment guide](https://gohugo.io/host-and-deploy/deploy-to-github-pages/).

### Local test site (exampleSite)

The example site builds the module from the current checkout. To preview the sample CVs locally or build a static copy, see the [example site guide](exampleSite/README.md). With Node.js 20 or later installed, run the integration tests from the repository root.

```sh
npm ci --prefix tests --ignore-scripts
python3 tests/check_site.py
```

The suite builds your example site and validates its JSON exports. Tests for specific CV content use fixed data in `tests/fixtures/`, so you can change the example profile and languages in a fork. The suite also checks that contact icons render when a site installs the theme from a Go module archive.

To check color mode, print controls, A4 preview and the page counter in a browser, install Chromium once and run the browser tests.

```sh
tests/node_modules/.bin/playwright install chromium
node --test tests/check_pdf.cjs
```

CI also runs the browser tests in WebKit and Firefox. Install either browser with the same Playwright command and set `PDF_BROWSER=webkit` or `PDF_BROWSER=firefox` when running the tests locally.

## Configuration Boundary

Your site owns its address, content, languages and preferences. The module supplies the ModernResume layout and styles, translations, a favicon and an archetype. The example configuration shows how to set the language labels, author image and print control. [Example configuration](exampleSite/config/_default/hugo.toml)

Use boolean values for `showColorModeToggle`, `pdfResume`, `markdownResume`, `jsonResume`, `jsonResumeReport` and `printVersion`. SolidResume checks these values after Hugo reads the configuration. It also accepts the exact strings `"true"` and `"false"` for environment overrides. Other values stop the build with the setting and language.

## ModernResume

ModernResume follows the reader’s system preference for light or dark mode. Choose the moon in the header to switch to dark mode or the sun to switch to light mode. The browser saves the choice in local storage across visits and languages on the same site. Switching back to the system’s current mode clears the saved choice and restores automatic changes. If storage is blocked, the button still works for the current page.

The button is visible by default. Set `showColorModeToggle = false` in `[params]` or `[languages.<lang>.params]` to hide it. With the button disabled or JavaScript unavailable, the CV follows the system and ignores saved choices. Print and PDF always use the light paper layout.

In light mode, all five palettes share an off-white page and a light gray selected results panel. **Petrol**, the default, has a teal header in light mode and pale turquoise accents on deep plum in dark mode. **Skog** uses forest green, **Kobber** copper brown, and **Lavendel** violet. **Mono** uses neutral grays throughout, including the portrait and role highlights. [Example site](exampleSite/README.md)

If you used an older release, remove `[params.themes]` and its `default` key. Remove `employmentHistory` as well. The separate employment overview has been retired. During local preview, `hugo server` reports these settings for each affected language.

Choose a palette in your site’s `hugo.toml` under `[params]`. The accepted names are `petrol`, `skog`, `kobber`, `lavendel` and `mono`.

```toml
[params]
palette = "skog"
```

To customize the colors, copy the selected palette file into the same path in your Hugo site. Edit `tokens` for light mode and `dark_tokens` for dark mode. The `hero_bg`, `hero_fg` and `hero_muted` values set the header colors. The `panel_bg`, `result_heading` and `result_marker` values control the selected results panel. [Petrol](data/modernresume_palettes/petrol.yaml) · [All palette files](data/modernresume_palettes)

If you customized Petrol in `data/themes/modernresume.yaml`, move your overrides to `data/modernresume_palettes/petrol.yaml`. The previous path still works and takes precedence for overlapping values while both files exist.

Mono was designed for SolidResume. The other palettes use colors from three MIT-licensed projects. Petrol uses Rosé Pine, Skog and Kobber use Radix Colors, and Lavendel uses Catppuccin. [Rosé Pine palette](https://rosepinetheme.com/palette/) and [license](static/licenses/rose-pine.txt) · [Radix Colors](https://www.radix-ui.com/colors) and [license](static/licenses/radix-colors.txt) · [Catppuccin palette](https://catppuccin.com/palette/) and [license](static/licenses/catppuccin.txt)

All palettes use Inter for headings, dates and body text, and JetBrains Mono for tags. In light mode, primary text uses `#181818`. On screen, role descriptions have a maximum width of `60ch`. The type scale draws on [Lindsey Bieda’s résumé stylesheet](https://github.com/LindseyB/resume/blob/d9ea7f2559691546a898bf327cf93d69cf285500/resume.css).

Hugo publishes the variable WOFF2 fonts alongside your CV, so visitors load them from your own site. The bundled Latin and Latin Extended subsets cover languages such as English and Norwegian. For other scripts, including Japanese, the browser uses a system fallback. Both fonts use the SIL Open Font License 1.1. [Inter license](static/licenses/inter.txt) · [JetBrains Mono license](static/licenses/jetbrains-mono.txt)

## Install & Update (Hugo Modules)

- Install (after adding the import in Quickstart):
  ```bash
  hugo mod get github.com/evensollid/SolidResume@latest
  hugo mod tidy
  ```

- Pin a version:
  - Choose a tag and pin in your module cache:
    ```bash
    hugo mod get github.com/evensollid/SolidResume@vX.Y.Z
    hugo mod tidy
    ```
  - Your site’s `go.mod` will record the pinned version.

- Update later:
  - Get the newest compatible version:
    ```bash
    hugo mod get -u github.com/evensollid/SolidResume
    hugo mod tidy
    ```
  - Or jump to a specific tag:
    ```bash
    hugo mod get github.com/evensollid/SolidResume@vX.Y.Z
    ```

- Optional: Vendor the module (offline/CI stability):
  ```bash
  hugo mod vendor
  ```
  This writes dependencies to `/_vendor/`. Commit that directory to keep builds reproducible without network access. To stop using vendor, remove `/_vendor/` and run `hugo mod tidy`.

## Troubleshooting Modules

- Check module graph: See what Hugo resolves and from where.
  ```bash
  hugo mod graph
  ```

- Clean cache: Fix stale downloads or version drift.
  ```bash
  hugo mod clean
  hugo mod tidy
  ```

- Clear vendored deps: If using `/_vendor/`, remove it to force re-resolve.
  ```bash
  rm -rf _vendor/
  hugo mod tidy
  ```

- Cache directory errors: If you see “cacheDir must resolve to an absolute directory”, pass an absolute path.
  ```bash
  hugo --cacheDir "$PWD/.hugo_cache"
  ```

- Network-restricted builds: Prefer vendoring for CI/offline.
  ```bash
  hugo mod vendor
  ```

- Update Hugo: Module issues often clear up by updating to a recent Hugo Extended.
  ```bash
  hugo version
  # Install or upgrade per your OS
  ```

- Local development against a fork: Use in your own site only (not in production) to test local changes.
  ```toml
  [module]
    [[module.imports]]
      path = "github.com/evensollid/SolidResume"
  # go.mod in your site (not in this module)
  # replace github.com/evensollid/SolidResume => ../path/to/local/module
  ```

## Languages

SolidResume supports multilingual sites. Each language needs:

- A language entry in your `config/_default/hugo.toml` under `[languages]`.
- A corresponding CV data file at `data/cv/<lang>.yaml` (or `.json`/`.toml`).
- Optional: an i18n translation file at `i18n/<lang>.toml` for UI strings.

Each HTML page declares its own canonical URL and links to its translations. Its search and Open Graph descriptions use the local `profile.summary`, falling back to `profile.intro`. To supply a shorter description for a language, set `siteDescription` under that language’s parameters (for example, `[languages.nb.params]`). The JSON-LD describes each translation as a `ProfilePage` and uses the same person identifier across languages.

When languages use separate domains, include each site's subdirectory in its own `baseURL`. Keep Hugo's default `relativeURLs = false` if these directories have different depths. Otherwise, Hugo can generate incorrect relative links to downloads and the PDF settings page.

### Enable multiple languages

```toml
defaultContentLanguage = "en"
defaultContentLanguageInSubdir = true

[languages]
  [languages.en]
    label = "English"
    weight = 1

  [languages.nb]
    label = "Norsk"
    weight = 2

  # Add more languages as needed
  [languages.de]
    label = "Deutsch"
    weight = 3
```

### Add a new language’s content

1) Create a data file `data/cv/<lang>.yaml`, e.g. `data/cv/de.yaml`.
2) Include a nonblank `profile.name` in each configured language. The build reports which language needs data if the file or name is missing.
3) If your language isn’t bundled, add `i18n/<lang>.toml` in your site with keys used by the theme (e.g., `about`, `experience`, `education`, `projects`, `skills`, `languages`, `contact`, `color_mode_light`, `color_mode_dark`, `print_cv`, `pdf_customize`). See [the English translations](i18n/en.toml) for the full list.

The language switcher shows all configured languages and links to the other translations.

### Built-in UI translations

This module ships with i18n files for these languages. Add the language under `[languages]` in your site config to use them; site-level `i18n/<lang>.toml` files override the module’s strings.

- en (English)
- nb (Norwegian Bokmål)
- ja (Japanese)
- zh (Chinese)
- es (Spanish)
- fr (French)
- pt (Portuguese)
- de (German)
- da (Danish)
- sv (Swedish)
- fi (Finnish)
- nl (Dutch)
- is (Icelandic)

## Author Image

Place your avatar in `static/` and set:

```toml
[params.author]
image = "img/author.jpg"  # path below static/ or a full URL
```

ModernResume crops the image to a 4:5 portrait beside the name and introduction.

## Shared contact list

Create `data/contact.yaml` in your Hugo site. Each language shows these items under the name and role, in the order you write them. Editing a link in this file updates every language on the next build.

```yaml
items:
  - label: "peter.gibbons@example.com"
    url: "mailto:peter.gibbons@example.com"
    icon: mail
  - label: "Personal website"
    labels:
      nb: "Personlig nettside"
    url: "https://initech.example.com/~pgibbons"
    icon: world
    kind: website
  - label: "Mastodon · @pgibbons"
    url: "https://social.example.org/@pgibbons"
    icon: brand-mastodon
    kind: profile
  - label: "Austin, TX"
    icon: map-pin
```

- `label` is required. Each entry in `labels` overrides the text for one configured language code. In the example, the Norwegian CV displays “Personlig nettside” and every other language displays “Personal website”.
- Omit `url` for plain text such as a location. Use an absolute web address for a website or social profile, `mailto:` for email and `tel:` for a phone number. Give each account its own row, including multiple accounts on the same service.
- Set `icon` to an Outline icon name from Tabler’s catalog. Hugo embeds the selected SVG from the version of Tabler Icons pinned by SolidResume. A missing or unknown name leaves the label and link usable. [Browse Tabler Icons](https://tabler.io/icons)
- Contact links inherit the header text color, `hero_fg`. The language switcher and the employer and location line use `hero_muted`. Printed CVs include the address beside a short web link label. Markdown uses ordinary links.
- The optional `kind` field identifies your `website` or a personal `profile` for JSON Resume and structured data. Leave it out for links such as a project repository. Email addresses and phone numbers are recognized from their URLs.

When the site has a shared `items` list, it supplies all contact entries. Move any contacts you want to publish from `profile.email`, `profile.url`, `profile.links`, `contact.email` and `contact.website` into this list. Set `items: []` to hide contacts across all languages. If the file or the `items` key is absent, each CV uses its original per-language contact fields, including the `label` and `url` pairs in `profile.links`.

The HTML header, print view and Markdown contact list include secondary addresses. All formats skip malformed email links. JSON-LD and JSON Resume use the first valid email and website, checking `profile` before `contact` for per-language contacts. A shared link such as `mailto:alex+jobs@example.org?subject=Interview` keeps its subject in the CV and supplies just `alex+jobs@example.org` to both JSON formats.

## CV Data Format

Store CV data per language, e.g. `data/cv/en.yaml`, `data/cv/nb.yaml`.

An `experience` list can mix single-role entries and employers with several roles. For a single role, put `role` beside `company`. Omitting `roles` or setting `roles: []` keeps this layout.

To group roles, give the employer a `roles` list. Use the employer's `start`, `end`, `summary` and `bullets` for the full employment period. Give each role its own title and dates. Add a role description or bullets for contributions specific to that role. Roles appear in the order you list them, and their dates can overlap. To keep shared contributions together in the JSON download, set `json_resume_group` on that employer. [Grouped employment in JSON Resume](#grouped-employment-in-json-resume)

To introduce the individual positions, add an optional `roles_heading` beside `roles` in the employer's YAML. Write the heading in the CV’s language, such as `"Positions at Initech"` in English or `"Stillinger hos Initech"` in Norwegian. When the employer has roles and the heading contains text, the website, print view and `resume.md` display it after the employer’s details and tags, directly above the roles. Use `json_resume_group` separately to choose a group title for the JSON Resume export.

In experience bullets, wrap any phrase in double asterisks to make it bold, for example `"Moved a Saturday reconciliation job into **the nightly batch**."`. Quote the YAML string when it starts with an asterisk or contains a colon followed by a space. The emphasis appears on screen, in print and in `resume.md`. JSON Resume exports the words as plain text.

Add an optional `tags` list to an employer or an individual role to describe its main tasks, areas of responsibility or tools. Tags appear as small labels beneath the description, including when no summary or bullets are supplied. Employer tags appear once above the grouped roles; role tags stay with their role. For a single-role entry, put `tags` beside `role`.

Use a few short labels, such as `"Perl"`, `"SQL"` or `"Fault diagnosis"`. Omit `tags` or use `tags: []` to leave them out. Tags are included in print and Markdown exports. You can also list standalone skills under `skills`. For `tags`, `skills` and `core_competencies`, SolidResume trims each label and ignores blanks and duplicates within each list.

On wide screens, ModernResume aligns each role's dates to the right of its title. On narrow screens, dates appear below the title. If the employer's dates exactly match one of its roles, the page shows that period once, beside the role.

### Employment date format

The HTML and printed CV show the month and year for employment dates by default (`employmentDateFormat = "month-year"`). For example, `2020-02-29` appears as “Feb 2020” on an English CV. To show “2020” instead, add this to your site's `hugo.toml`:

```toml
[params]
employmentDateFormat = "year"
```

The setting applies to employer and role dates in both `experience` and `earlier_experience`. A date supplied as just a year always displays as a year. You can override the format per language under `[languages.<lang>.params]`. SolidResume ignores capitalization and surrounding spaces, then stops the build if the value is neither `month-year` nor `year`. HTML `datetime` attributes, Markdown and JSON Resume exports retain the precision of the dates in your CV data.

### Introduction, highlights and competencies

Use `profile.role` for the title and `profile.company` for the current employer. The header shows the employer and location together beneath the role. All three fields are optional.

`profile.intro` is a short statement accompanying the name and role. Use `profile.summary` for the optional About section. Separate paragraphs with a blank line. A blank summary leaves out the About section and lets the introduction supply the description and JSON Resume summary.

Set `placement: highlights` on a custom section to display its entries as a list before experience. Choose the results in the order you want them read. Their role references also work in that position. [Custom sections and role references](#custom-sections-and-role-references)

```yaml
profile:
  name: "Peter Gibbons"
  role: "Software Engineer"
  intro: "I build tools that get office work out of the way."
  summary: "At Initech and Initrode I worked with the people who filed reports and repaired printers. Watching them work usually revealed which part of the process we could remove."
sections:
  - title: "Selected results"
    placement: highlights
    kind: work-highlight
    entries:
      - title: "Eight reminders down to one"
        role_ref: "initrode-developer"
core_competencies:
  - "Automating reporting workflows"
  - "Maintaining legacy applications"
  - "Diagnosing recurring equipment faults"
experience:
  - company: "Initrode"
    role: "Junior Developer"
    id: "initrode-developer"
    start: "1997-06"
    end: "1998-12"
    summary: "Maintained the forms that branches used to submit TPS reports."
    bullets:
      - "Built a cover sheet check into the submission form."
earlier_experience:
  - role: "Computer lab assistant"
    company: "Southwest Texas State University"
    start: "1994"
    end: "1997-05"
tag_sections:
  - title: "Tools"
    tags: ["Perl", "SQL", "Unix shell"]
  - title: "Methods"
    tags: ["Regression testing", "Root cause analysis"]
```

`core_competencies` lists the areas of work you want readers to notice first. Use each role’s `summary` to explain its scope and `bullets` for specific contributions. Put older jobs that only need a title, employer and dates in `earlier_experience`. They appear together below the detailed job history. Use `tag_sections` for named groups of tools, methods or domains. All of these fields are optional. [English example CV](exampleSite/data/cv/en.yaml)

### Example data

This example uses Peter Gibbons’s fictional work history from the [demo CV](exampleSite/data/cv/en.yaml).

```yaml
profile:
  name: "Peter Gibbons"       # required (used for the page title)
  role: "Software Engineer"   # optional
  # company: "Initech"        # optional for a current employer
  location: "Austin, TX"      # optional
  summary: |
    At Initech and Initrode I worked with the people who filed reports and repaired printers.

experience:                    # optional list; omit to hide section
  - company: "Initech"
    start: "1999-01"          # use ISO dates (YYYY or YYYY-MM)
    end: "2001-05"            # omit for a current role
    summary: "Maintained office reporting tools and investigated printer faults."
    tags: ["Process Simplification"]
    roles_heading: "Positions at Initech"
    roles:
      - role: "Software Engineer"
        start: "1999-01"
        end: "2001-05"
        summary: "Maintained the reporting system during the transition to the year 2000."
        bullets:
          - "Replayed December transactions with January dates to catch year-end errors before payroll closed."
          - "Moved a Saturday reconciliation job into **the nightly batch**."
        tags: ["Perl", "SQL"]
      - role: "Chair, Anti-Printer-Jam Working Group"
        start: "2000-01"
        end: "2000-06"
        summary: "Led a six-month investigation into recurring paper jams alongside my engineering role."
        bullets:
          - "Compared service logs with test prints to trace breakdowns to worn feed rollers."
        tags: ["Fault diagnosis"]
  - company: "Initrode"
    role: "Junior Developer"
    start: "1997-06"
    end: "1998-12"
    summary: "Maintained the forms that branches used to submit TPS reports."
    bullets:
      - "Built a cover sheet check into the submission form."
    tags: ["Form validation"]

education:                     # optional list
  - school: "Southwest Texas State University"
    degree: "B.Sc. in Computer Science"
    start: "1993"
    end: "1997"

projects:                      # optional list
  - name: "TPS Cover Sheet Generator"
    url: "https://example.com/tps"
    summary: "Generates a cover sheet from the report number and department."

spoken_languages:              # optional list
  - name: "English"
    level: "Native"
  - name: "Norwegian"
    level: "Basic"
```

Notes:
- The profile and its name are required. Omit other sections to leave them off the page.
- Dates:
  - Use ISO formats `YYYY`, `YYYY-MM`, or `YYYY-MM-DD` for `start`/`end`. The page displays dates in the current language and preserves their original precision in `<time datetime="…">`.
  - For a current role with a start date, omit `end`. HTML and Markdown label the role as ongoing in the CV’s language. If you know only when a role ended, supply just `end` to display it as an end date.
  - JSON Resume also recognizes `end: "Present"` and the CV language’s `work_period_present` translation, including a site override. These labels appear as plain text in HTML and leave out `endDate` in JSON.
- Data is read from the consuming site, not from within the module.

### Custom sections and role references

Add `sections` to the CV data file for each language you publish. Give each section a title and list its entries in the order you want readers to see them. By default these sections appear after projects. A section with `placement: highlights` appears once near the top of the CV. The built-in `projects` field still works on its own.

```yaml
experience:
  - company: "Initech"
    roles:
      - id: "initech-printers"
        role: "Chair, Anti-Printer-Jam Working Group"
        start: "2000-01"
        end: "2000-06"

sections:
  - title: "Talks and workshops"
    entries:
      - title: "What does PC LOAD LETTER actually mean?"
        kind: talk
        date: "2000-04"
        context: "Initech lunch talk"
        role_ref: "initech-printers"
      - title: "Repair your own office printer"
        context: "Austin repair café"
        links:
          - label: "Workshop notes"
            url: "https://example.org/repair-notes"
  - title: "Selected results"
    layout: list
    entries:
      - title: "Twelve printers back in service"
        summary: "Each repaired printer passed a ten-page test before it went back to its department."
```

- A title is enough for an entry. Add `date` for a dated row, `context` for the venue or publication, `summary` for a description, and `links` for recordings or supporting material. Entry dates display the year, month or day precision supplied in the data. An undated entry uses the full text column.
- Set `layout: list` for compact bullet points. A section with several dated or undated entries uses individual headings by default.
- To link an entry to a role, put an `id` beside its `role` and copy that ID into the entry’s `role_ref`. This works for both a role under `roles` and a single role beside `company`. Use a unique string within each language file, such as `"initech-printers"`. Begin with a letter or digit. Subsequent characters may also include periods, underscores and hyphens. Hugo reports an error for a duplicate ID or an unresolved reference.
- On screen, a chain icon beside an entry title jumps to the role and highlights its title. Clicking, tapping or scrolling elsewhere dismisses the highlight. Print, PDF and `resume.md` spell out the role and employer beneath the entry. An entry without a `role_ref` stands on its own.

## JSON Resume export

Set `jsonResume` in the consuming site's Hugo configuration to publish a UTF-8 `resume.json` beside each enabled CV. The HTML page links to the file and advertises it as an `application/json` alternate. The export uses the existing SolidResume data and runs locally in Hugo. The output follows [JSON Resume 1.11.0](https://jsonresume.org/schema).

```toml
[params]
markdownResume = true
jsonResume = true

# Offer only the JSON download for the Norwegian CV.
[languages.nb.params]
pdfResume = false
markdownResume = false
```

Each file describes one language. Its `meta.canonical` points to the JSON file itself, and `meta.translations` links to the other published JSON versions. Only enable the export for CVs whose contact details and work history you want to make available for download.

When you disable an export or remove a language, publish from a fresh output directory or use `hugo --cleanDestinationDir` in a directory reserved for Hugo. Make sure your host also removes obsolete files. Otherwise old copies of `pdf/`, `resume.md` and `resume.json` can remain accessible by URL after their links disappear.

| SolidResume data | JSON Resume output |
| --- | --- |
| Profile and contact | `basics` contains the name, headline, summary, author image and contacts. The About paragraph supplies `basics.summary`. With an introduction only, that line becomes the summary. With both present, the introduction is retained in `basics.custom.solidresume.intro`. The current employer appears in `basics.custom.solidresume.company`. With shared contact items, `mailto:` supplies email, `tel:` supplies phone, `kind: website` supplies the URL and `kind: profile` adds a profile. With per-language contacts, profile email and URL take precedence over the contact block. Free-text locations appear in HTML and Markdown. |
| Experience | By default, each detailed role becomes a `work` entry with its employer, position, dates, `summary` and bullet points in `highlights`. Employer-wide descriptions for a group appear in the full CV. Opt in with `json_resume_group` to export one entry for the whole employer as described below. Entries from `earlier_experience` follow the detailed history. |
| Experience tags | By default, each work entry's `keywords` contains the employer's tags followed by the role's tags, with duplicates removed. A grouped work entry uses only the employer's tags, with each role's own tags under that role in the extension. |
| Education and projects | The school maps to `institution` and the full degree label to `studyType`. Projects use `name`, `url` and `summary`. |
| Skills and spoken languages | Each standalone skill and core competency becomes a named `skills` entry. Each tag section becomes a named skill whose `keywords` contain its tags. Language names and levels map to `language` and `fluency`. |
| Selected results | Sections marked `placement: highlights` retain their titles and entries in `custom.solidresume.highlights`. A result with `kind: work-highlight` also appears under its linked job. |

Dates retain their original year, month or day precision. Omit `end` for an ongoing role. If a populated end date is unrecognizable, the export reports the source field and stops, so a finished role cannot be published as current. Use absolute URLs for external profiles and project links.

Each group in `custom.solidresume.highlights` contains its title, optional kind and ordered entries. Entries include only `title`, `kind`, `date`, `context`, `summary`, `role_ref` and `links`. Each link includes only its label and URL. Extra fields such as editorial notes are omitted.

### Grouped employment in JSON Resume

Use `json_resume_group` when several roles share a body of work that you want readers to see once. In each `data/cv/<language>.yaml`, set it on the employer to a nonblank heading in that CV’s language. The heading becomes the exported `position`. A label such as “Initech engineering (2 roles)” tells readers that the entry covers several positions. Omit the field for employers whose roles should import as separate jobs. Grouping requires a nonempty `roles` list.

```yaml
experience:
  - company: "Initech"
    start: "1999-01"
    end: "2001-05"
    json_resume_group: "Initech engineering (2 roles)"
    summary: "Maintained office reporting tools and investigated printer faults."
    bullets:
      - "Used transaction records and printer service logs to trace recurring failures."
    tags: ["Process Simplification"]
    roles:
      - role: "Software Engineer"
        start: "1999-01"
        end: "2001-05"
      - role: "Chair, Anti-Printer-Jam Working Group"
        start: "2000-01"
        end: "2000-06"
        json_resume_note: "concurrent with the software engineer role"
```

Set the employer’s own dates for the whole period, including `end` when the employment has finished. The exporter reads these dates directly. Keep the actual dates on each role, including any overlap. Write each shared contribution once on the employer. Hugo generates the website, Markdown and JSON from these CV data files.

The exporter writes one `work` item with the company in `name`, the group heading in `position`, the employer’s dates in `startDate` and `endDate`, and its description in `summary`. The item’s `highlights` starts with the employer’s bullets, followed by one line per role in source order. Each line reads `Role · <period> · <title>` with the role label translated for the CV. An optional `json_resume_note` on the role appears in parentheses after its title. A reader that displays standard highlights can show all the titles and dates. A tool that counts `work` items counts one job for this employer.

Consumers that need individual roles can read the same entry’s `custom.solidresume.roles` array. Each object carries its `position`, available `startDate` and `endDate`, and any `id`, `note`, role-specific `summary`, `highlights` or `keywords`. Role highlights include the role’s bullets and results linked to its `id` by `kind: work-highlight` and `role_ref`. Its keywords come from that role’s tags.

Generic importers may ignore the extension. A renderer that uses it can draw the timeline from the role objects. For a group of N roles, the last N items in `work[].highlights` are the generated role lines. The preceding items are the shared contributions.

### Exporting selected section entries

Set `kind` on a section to classify all its entries, or on one entry to override its section. You can choose a heading in any language. A mixed section such as “Talks and workshops” can mark a presentation as `talk` and leave its workshops untyped.

| Kind | Export |
| --- | --- |
| `publication` or `talk` | A `publications` entry. The context becomes the publisher or event, the date becomes `releaseDate`, and the first link supplies the URL. A talk also sets `type` to `talk`. |
| `award` | An `awards` entry with the title, date, summary and the context as the awarding organization. |
| `certificate` | A `certificates` entry with the name, date, summary, first link and the context as the issuer. |
| `work-highlight` | Appends the title and optional summary to the linked role's `highlights`. This kind requires a `role_ref`. |
| `free` (default) | Publishes the entry in HTML, print and Markdown. A section with `placement: highlights` also retains its entries in the JSON extension described above. Use `free` on an entry to opt out of an inherited kind. |

Run `HUGO_PARAMS_JSONRESUMEREPORT=true hugo` for an export report. Hugo lists the section and entry titles left out of each language’s JSON file as build warnings. Regular builds can use `--panicOnWarning` with reporting off. Role links, section layouts, and additional supporting links belong to the full CV. Keep editing the SolidResume source files to preserve those details.

## Roadmap

- [x] Basic Hugo module scaffolding
- [x] Data-driven CV content (YAML/JSON) in consuming project
- [x] Multilingual setup
- [x] ModernResume with light and dark palettes
- [x] Print stylesheet for PDF export
- [x] SEO + structured data integration

## Contributing

Contributions, ideas, and feedback are welcome! Please note that the project is in an early stage, so discussions and issue reports are especially valuable.

## License

MIT © Even Roland Sollid
