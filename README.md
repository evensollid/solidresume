# SolidResume

**Publish your full CV online. Send a tailored PDF with each application.**

SolidResume is an open-source [Hugo](https://gohugo.io/) theme that turns one YAML file per language into a CV that works on phones, desktops and paper. Add a new role once, then choose what to include in each PDF without changing your website or keeping a second document up to date.

**Live demos on GitHub Pages** · [English](https://evensollid.github.io/solidresume/) · [Norsk](https://evensollid.github.io/solidresume/nb/) · [日本語](https://evensollid.github.io/solidresume/ja/) · **[Customize a PDF](https://evensollid.github.io/solidresume/pdf/)**

<p>
  <img src="exampleSite/screenshots/cv-desktop.png" width="74%" alt="English CV on desktop in light mode, with a short introduction and two results linked to past roles">
  <img src="exampleSite/screenshots/cv-mobile-dark.png" width="24%" alt="Norwegian version of the same CV on a phone in dark mode">
</p>

- **Lead with your best work.** Put [selected results](#custom-sections-and-role-references) above your work history and link each one to a role or employer.
- **Share a link in the reader’s language.** Each translation gets its own URL. SolidResume includes interface text in [13 languages](#languages).
- **Choose your look.** Try five [color palettes](#modernresume) in the demo. Each adapts to light and dark mode.
- **Keep your CV in Git.** Publish to GitHub Pages or any static host. Offer [Markdown](https://evensollid.github.io/solidresume/resume.md) and [JSON Resume](https://evensollid.github.io/solidresume/resume.json) downloads from the same source.

## Quickstart

[Publish from a GitHub fork](#publish-from-a-github-fork) without installing anything locally, or [use the Hugo module](#use-the-module-in-your-own-hugo-site) to build your own site.

Once you have a fork or a site with the module installed, you can [set up your CV with an agent](#set-up-your-cv-with-an-agent) or edit the files yourself.

### Publish from a GitHub fork

1. [Fork SolidResume](https://github.com/evensollid/solidresume/fork). In your fork, go to **Settings → Pages** and select **GitHub Actions** as the source. Enable workflows in **Actions** if prompted.
2. Replace the sample [English CV](exampleSite/data/cv/en.yaml) and any other translations you want to publish in `exampleSite/data/cv/`. Set or remove `profile.updated` in each file and update the [shared contact links](exampleSite/data/contact.yaml).
3. In [`exampleSite/config/_default/hugo.toml`](exampleSite/config/_default/hugo.toml), set the site title, remove unused languages and set `defaultContentLanguage` to one you kept. Replace `exampleSite/static/img/pgibbons.jpg` with your portrait or remove the `[params.author]` block to omit the photo.
4. Choose a [palette](#modernresume) in the [configuration](#configuration). To hide the demo’s palette picker, remove `exampleSite/layouts/partials/palette-preview.html`.
5. Commit to `main`. Open **Actions → Check and publish the example CV** and follow the deployment link when the workflow finishes. Later pushes to `main` update the site automatically.

Only commit information you’re comfortable making public. Sections you leave out of a PDF remain visible on the website and in the source files.

### Use the module in your own Hugo site

Install Hugo 0.158.0 or later and Go 1.25 or later. The standard Hugo edition is sufficient.

1. Create a site and initialize its module. For an existing site, run `hugo mod init` with your repository path only if you don’t already have a `go.mod`.

   ```sh
   hugo new site MyCV --format toml
   cd MyCV
   hugo mod init example.org/my-cv
   ```

2. Add the following to `hugo.toml`. Keep `disableKinds` above any table headings. For split configuration, use `config/_default/hugo.toml`.

   ```toml
   disableKinds = ["taxonomy", "term"]

   [[module.imports]]
     path = "github.com/evensollid/SolidResume"
   ```

3. Install the module and create the directory for your CV.

   ```sh
   hugo mod get github.com/evensollid/SolidResume@latest
   hugo mod tidy
   mkdir -p data/cv
   ```

4. Save this as `data/cv/en.yaml`. Only `profile.name` is required. For a more complete starting point, copy the [demo CV](exampleSite/data/cv/en.yaml) and add a [shared contact list](#shared-contact-list).

   ```yaml
   profile:
     name: "Peter Gibbons"
     role: "Software Engineer"
     intro: "I build tools that get office work out of the way."
   ```

5. Run `hugo server` and open the local address Hugo prints. As you edit your [CV data](#cv-data-format), the browser refreshes automatically.
6. Set `baseURL` in `hugo.toml` to your public address, including any project path such as `https://username.github.io/my-cv/`. Run `hugo --minify` and publish the contents of `public/` to your static host. For automated deployment, see [Hugo’s GitHub Pages guide](https://gohugo.io/host-and-deploy/deploy-to-github-pages/).

Hugo records the module version in `go.mod`. Repeat the two `hugo mod` commands in step 3 to update it. Run `hugo mod graph` to inspect the dependencies or `hugo mod vendor` to keep a local copy for offline builds.

### Set up your CV with an agent

The optional [SolidResume setup skill](skills/solidresume-setup/SKILL.md) checks your installation, then helps you review one job at a time. Start with a PDF, a Word document, pasted text or a blank CV. The agent can also update an existing CV or translate it.

In a fork or clone, ask your agent to read `skills/solidresume-setup/SKILL.md`. For any installation, an agent with web access can read the skill directly from GitHub.

> Read https://github.com/evensollid/solidresume/blob/main/skills/solidresume-setup/SKILL.md and follow it to help me set up my CV.

Or install the skill with the [Skills CLI](https://github.com/vercel-labs/skills) and ask your agent to use `solidresume-setup`.

```sh
npx skills add evensollid/solidresume --skill solidresume-setup
```

To use a specific release, append `@<tag>` to `evensollid/solidresume` in the command or replace `main` in the prompt with a [tag](https://github.com/evensollid/solidresume/tags) that includes the skill.

Give the agent your local site path or GitHub repository URL when prompted. Keep source documents outside the repository and review what will be public before sharing your changes.

## Tailor a PDF

Open **Customize PDF** in the CV footer or [try it in the demo](https://evensollid.github.io/solidresume/pdf/). For a shorter application, you might keep your results, recent experience and education while leaving out earlier jobs and talks. Under **Additional details** you can also hide the photo, introduction, contact details, role and employer names beneath selected results, experience tags or footer.

[![PDF export with five of eleven sections selected and an estimated length of one A4 page](exampleSite/screenshots/pdf-preview.png)](https://evensollid.github.io/solidresume/pdf/)

Choose **Show A4 pages** on smaller screens to check page breaks. The preview estimates the page count at 100% scale. Select **Print / save PDF** and check the final margins and scale in your browser’s print dialog.

The browser remembers your choices for each CV and language in the current tab when session storage is available. Each collapsed group lists up to two omissions, always including contact information if you left it out. Open the group to review all choices. **Reset** includes everything again. The optional **Print full CV** button always prints the complete CV.

## CV data format

Write one file per language in `data/cv/`. Hugo accepts YAML, JSON and TOML. The examples below use paths relative to your Hugo site, which is `exampleSite/` in a fork.

Start with the [English](exampleSite/data/cv/en.yaml), [Norwegian](exampleSite/data/cv/nb.yaml) or [Japanese](exampleSite/data/cv/ja.yaml) example. Omit any section you don’t need.

### Profile and experience

Use `intro` for a line under your name and `summary` for the About section. A blank line starts a new paragraph. Add `profile.company` to show your current employer alongside your location.

```yaml
profile:
  name: "Peter Gibbons"
  role: "Software Engineer"
  location: "Austin, TX"
  updated: "2026-12-15"
  intro: "I build tools that get office work out of the way."
  summary: "I work with the people who file reports to find steps we can remove."

core_competencies:
  - "Automating reporting workflows"
  - "Maintaining legacy applications"

experience:
  - company: "Initrode"
    role: "Junior Developer"
    id: "initrode-developer"
    start: "1997-06"
    end: "1998-12"
    summary: "Maintained the forms that branches used to submit TPS reports."
    bullets:
      - "Built a **cover sheet check** into the submission form."
    tags: ["Perl", "SQL"]

earlier_experience:
  - role: "Computer lab assistant"
    company: "Southwest Texas State University"
    start: "1994"
    end: "1997-05"
```

- Put your main areas of work in [`core_competencies`](#core-competencies). Use `summary` on each role for its scope, `bullets` for contributions and `tags` for tools or responsibilities. Double asterisks in bullets add bold text on the web, in print and in Markdown.
- For several positions at one employer, replace `role` with a `roles` list. Put shared dates, descriptions, bullets and tags on the employer, then add the details of each role in the order you want. Dates can overlap. An optional `roles_heading` introduces the list. See the [grouped roles example](#grouped-employment-in-json-resume).
- Use `earlier_experience` for a compact list of older jobs with just the role, employer and dates.

### Core competencies

SolidResume chooses the layout from each language’s CV data. You don’t need a setting in `hugo.toml`.

**Text labels** are the default in the [demo](https://evensollid.github.io/solidresume/). Their larger type and tinted backgrounds distinguish your main areas of work from the smaller, outlined tags for tools and methods.

![Three core competencies shown as filled labels in the Petrol palette](exampleSite/screenshots/competencies-labels.png)

```yaml
core_competencies:
  - "Automating reporting workflows"
  - "Maintaining legacy applications"
  - "Diagnosing recurring equipment faults"
```

**Icons with text** appear when every entry has a `label` and a valid [Tabler Outline](https://tabler.io/icons) `icon`. On wider screens, up to three competencies get larger icons above the text. Longer lists and narrow screens use smaller icons beside the text.

![The same competencies with report, database and printer icons above the text](exampleSite/screenshots/competencies-icons.png)

```yaml
core_competencies:
  - label: "Automating reporting workflows"
    icon: report-analytics
  - label: "Maintaining legacy applications"
    icon: database-cog
  - label: "Diagnosing recurring equipment faults"
    icon: printer
```

If only some entries have icons or Hugo can’t find an icon, it warns you and displays the entire list as text labels. Fix the missing or unknown name before publishing with `--panicOnWarning`, which treats warnings as build failures.

Both layouts use the same compact text list in print and PDF. Markdown, JSON Resume and structured data keep the labels without icon names.

### Employment date format

Use `YYYY`, `YYYY-MM` or `YYYY-MM-DD`. Omit `end` for a current position or provide only `end` if the start date is unknown.

Employment dates show the month and year when available. Set `employmentDateFormat = "year"` to show only the year on the website and in print. The HTML `datetime` attributes, Markdown and JSON Resume keep the original precision.

### Custom sections and role references

Use `role_ref` in a `sections` entry to link to an `id` in `experience`. For a single job like the Initrode example above, the ID points to the role title. When the employer has a `roles` list, you can give the employer and each role a separate ID.

```yaml
experience:
  - company: "Initech"
    id: "initech"
    roles:
      - role: "Software Engineer"
      - role: "Chair, Anti-Printer-Jam Working Group"
        id: "initech-printers"

sections:
  - title: "Selected results"
    id: "results"
    placement: highlights
    entries:
      - title: "Reduced costs across two teams"
        role_ref: "initech"
      - title: "Twelve printers back in service"
        role_ref: "initech-printers"
        kind: work-highlight
  - title: "Talks and workshops"
    entries:
      - title: "What does PC LOAD LETTER actually mean?"
        kind: talk
        date: "2000-04"
        context: "Initech lunch talk"
        links:
          - label: "Slides"
            url: "https://example.org/talks/printers"
```

- Give each section and entry a `title`. The other entry fields are optional. Use `layout: list` for compact bullets or `placement: highlights` for a list near the top of the CV.
- Set `id: "results"` to make the section linkable at `#section-results`. You can reuse the same ID across translations. Within each language, IDs must be unique across `sections` and `tag_sections`. Without an ID, SolidResume uses the heading and adds a number for repeats. Set an explicit ID to keep shared links working when you rename a heading.
- The first result links to the [Initech heading](https://evensollid.github.io/solidresume/#role-initech). The second links to [Chair, Anti-Printer-Jam Working Group](https://evensollid.github.io/solidresume/#role-initech-printers). Select a result or press Enter on its link to highlight the heading. Use Back to return to the result.
- An employer ID requires a company name and a nonempty `roles` list. A role ID requires a role title. All IDs must be unique across employers and roles in the same language file. Start with a letter or digit, then use letters, digits, periods, underscores or hyphens.
- Print, PDF and Markdown show “At Initech” beneath the first result and the role and employer beneath the second. The `kind` field controls the [JSON Resume export](#exporting-custom-sections).

### Education, projects, skills and languages

```yaml
education:
  - school: "Southwest Texas State University"
    degree: "B.Sc. in Computer Science"
    start: "1993"
    end: "1997"

projects:
  - name: "TPS Cover Sheet Generator"
    url: "https://example.com/tps"
    summary: "Generates a cover sheet from the report number and department."

skills: ["Technical writing", "Troubleshooting"]
tag_sections:
  - title: "Tools"
    tags: ["Perl", "SQL", "Unix shell"]

spoken_languages:
  - name: "English"
    level: "Native"
```

Use `skills` for a single list or `tag_sections` for named groups. SolidResume trims labels and skips blanks and duplicates within each list of skills, competencies or tags.

## Shared contact list

Edit `data/contact.yaml` once to update the header in every language. Items appear in the order you list them. Each needs a `label`. Use `labels` to translate it and omit `url` for plain text.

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
  - label: "Mastodon"
    url: "https://social.example.org/@pgibbons"
    icon: brand-mastodon
    kind: profile
```

Choose an optional Outline icon from [Tabler Icons](https://tabler.io/icons). Hugo embeds it in the page. Use absolute web addresses, `mailto:` for email and `tel:` for phone numbers. Set `items: []` to hide all contacts.

For JSON Resume and structured data, mark your personal website with `kind: website` and social accounts with `kind: profile`. Both formats use the first valid email, phone number and website. Leave `kind` off other links such as a project repository.

## Languages

To add Norwegian to an English site, create `data/cv/nb.yaml` with the Norwegian text. Each language needs a nonblank `profile.name` in its own file. Add these language tables to `hugo.toml`.

```toml
[languages.en]
  label = "English"
  weight = 1

[languages.nb]
  label = "Norsk"
  weight = 2
```

By default, English lives at the site root and Norwegian at `nb/`. To make Norwegian the default, set `defaultContentLanguage = "nb"`. To give every language its own subdirectory, set `defaultContentLanguageInSubdir = true`. Put these settings above all table headings in `hugo.toml`.

The header links the translations. Each page has its own canonical URL, alternate language links and structured data describing the same person. On multilingual sites, the `x-default` link points to the default language.

Built-in interface translations cover Chinese (`zh`), Danish (`da`), Dutch (`nl`), English (`en`), Finnish (`fi`), French (`fr`), German (`de`), Icelandic (`is`), Japanese (`ja`), Norwegian Bokmål (`nb`), Portuguese (`pt`), Spanish (`es`) and Swedish (`sv`). To add or override labels, create `i18n/<lang>.toml` using the [English strings](i18n/en.toml) as a guide.

If languages use separate domains, include each site’s subdirectory in its `baseURL`. Keep `relativeURLs = false` when the paths have different depths so links to downloads and PDF settings resolve correctly.

## Configuration

Set these options under `[params]` in `hugo.toml`. Override them for one language under `[languages.<lang>.params]`. The [demo configuration](exampleSite/config/_default/hugo.toml) enables both direct printing and JSON Resume.

| Setting | Default | What it controls |
| --- | --- | --- |
| `palette` | `"petrol"` | [Colors](#modernresume) for light and dark mode |
| `showColorModeToggle` | `true` | Light and dark mode button in the header |
| `author.image` | None | Portrait URL or a path relative to `static/` |
| `siteDescription` | Role, company and location followed by the introduction or summary | Search and social sharing description |
| `employmentDateFormat` | `"month-year"` | [Employment dates](#employment-date-format) on screen and in print |
| `pdfResume` | `true` | [PDF settings](#tailor-a-pdf) at `pdf/` and the **Customize PDF** link |
| `printVersion` | `false` | **Print full CV** button when JavaScript is available |
| `markdownResume` | `true` | Markdown download at `resume.md` |
| `jsonResume` | `false` | [JSON Resume download](#json-resume-export) at `resume.json` |
| `jsonResumeReport` | `false` | Build warnings for custom entries omitted from JSON Resume |

Use booleans for switches. Environment overrides also accept the strings `"true"` and `"false"`. Each enabled Markdown or JSON download has a footer link and an alternate link in the page metadata.

When you remove a language or disable an export, build into a fresh directory or run `hugo --cleanDestinationDir` in a directory reserved for Hugo output. Make sure your host removes files that are no longer in the build.

### Search and machine-readable CVs

The page title uses your name, role and the local word for CV. Write a short `profile.intro` about the work you do, or set `siteDescription` per language for a custom search description. Your portrait also supplies the image for link previews.

The HTML contains your complete CV without JavaScript. Its [ProfilePage metadata](https://developers.google.com/search/docs/appearance/structured-data/profile-page) describes your public profile, skills, schools and spoken languages. Each Markdown download links back to its HTML page, identifies its language and resolves relative links against that page.

Set `profile.updated` to the day you last revised that translation, in `YYYY-MM-DD` format. The date appears in the HTML metadata, JSON-LD, sitemap and enabled downloads. Omit it to leave the date unspecified. Rebuilding the site never advances it.

The example enables two optional outputs in `hugo.toml`. Put `enableRobotsTXT` above the first table. If you already configure `outputs.home`, add `"LLMs"` to its list to keep your existing formats.

```toml
enableRobotsTXT = true

[outputs]
home = ["HTML", "LLMs"]
```

- `llms.txt` lists the HTML pages and enabled Markdown and JSON downloads for all languages. Hugo places a copy next to each language’s home page. This optional directory is for tools that read it. [Google Search ignores it](https://developers.google.com/search/docs/fundamentals/ai-optimization-guide).
- `robots.txt` allows crawling and links to the sitemap when enabled. Crawlers check [the root of the host](https://developers.google.com/crawling/docs/robots-txt/create-robots-txt). For a GitHub Pages project at `https://username.github.io/my-cv/`, put crawler rules at `https://username.github.io/robots.txt` if you control it. You can also submit `https://username.github.io/my-cv/sitemap.xml` in Google Search Console.

To allow ChatGPT search and opt out of OpenAI training crawls, copy the theme’s [robots template](layouts/robots.txt) to `layouts/robots.txt` in your site and add this group above the existing wildcard group. The wildcard still allows `OAI-SearchBot`. See [OpenAI’s crawler documentation](https://developers.openai.com/api/docs/bots).

```text
User-agent: GPTBot
Disallow: /
```

Crawl rules cannot keep a public CV private. Only publish contact details you want to share.

### ModernResume

Try **Petrol** (teal), **Skog** (forest green), **Kobber** (copper), **Lavendel** (violet) and **Mono** (grayscale) in the [live demo](https://evensollid.github.io/solidresume/). The palette picker belongs to the example site. To use Skog and a 4:5 portrait from `static/img/author.jpg`, set the following in your site configuration.

```toml
[params]
  palette = "skog"

[params.author]
  image = "img/author.jpg"
```

The CV follows the reader’s system colors. The sun or moon button saves a preference across visits and languages on the same site. Choosing the current system mode restores automatic switching. With the button disabled or JavaScript unavailable, the CV follows the system. Print and PDF always use a light background.

For custom colors, copy a [palette file](data/modernresume_palettes) to the same path in your site. Edit `tokens` for light mode and `dark_tokens` for dark mode. The [Petrol file](data/modernresume_palettes/petrol.yaml) shows the header and results panel colors.

## JSON Resume export

Set `jsonResume = true` under `[params]` to publish a machine-readable [JSON Resume](https://jsonresume.org/schema) for each language. [View the demo export](https://evensollid.github.io/solidresume/resume.json). Each file links to itself in `meta.canonical`, to its HTML page in `meta.source` and to available JSON translations in `meta.translations`. If supplied, `profile.updated` becomes `meta.lastModified`.

| CV data | JSON Resume output |
| --- | --- |
| Profile and contacts | `basics` includes the name, role, image, contacts and summary. If there’s no summary, the introduction takes its place. Otherwise the introduction goes in `basics.custom.solidresume.intro`. The employer goes in `basics.custom.solidresume.company`. |
| Experience | Each role becomes a `work` item with dates, summary, bullets in `highlights` and combined employer and role tags in `keywords`. Earlier jobs follow the detailed history. |
| Education and projects | The school becomes `institution` and the degree becomes `studyType`. Projects keep their name, URL and summary. |
| Skills and languages | Competencies and skills become named `skills` entries. Tag groups become skills with `keywords`. Spoken languages use `language` and `fluency`. |

Use absolute URLs for external links. An invalid end date stops the export so a finished job can’t appear as current.

### Grouped employment in JSON Resume

To export several positions as one job, set `json_resume_group` on the employer. Its value becomes the exported `position`. Use `roles_heading` separately for the heading on the website, in print and in Markdown.

```yaml
experience:
  - company: "Initech"
    start: "1999-01"
    end: "2001-05"
    summary: "Maintained reporting tools and investigated printer faults."
    roles_heading: "Positions at Initech"
    json_resume_group: "Initech engineering (2 roles)"
    roles:
      - role: "Software Engineer"
        start: "1999-01"
        end: "2001-05"
      - role: "Chair, Anti-Printer-Jam Working Group"
        start: "2000-01"
        end: "2000-06"
        json_resume_note: "concurrent with the software engineer role"
```

Give the employer its own dates for the full period. The single `work` item uses the employer’s dates, summary and tags. Its `highlights` list contains the shared bullets, any `work-highlight` entries linked to the employer, then one line per role with its dates, title and optional note.

The same item keeps individual roles in `custom.solidresume.roles`, including their IDs, dates, summaries, highlights, notes and keywords. Omit `json_resume_group` to export one job per role.

### Exporting custom sections

Set `kind` on a section or override it on an individual entry. This lets you choose a heading in any language.

| Kind | Export |
| --- | --- |
| `publication` or `talk` | Adds a `publications` item with the context as publisher, date as `releaseDate` and first link as URL. A talk also sets `type` to `talk`. |
| `award` | Adds an `awards` item with the context as the awarding organization. |
| `certificate` | Adds a `certificates` item with the context as issuer and the first link as URL. |
| `work-highlight` | Adds the title and summary to the linked role’s `highlights` or to the employer’s `highlights` when using `json_resume_group`. Requires `role_ref`. |
| `free` (default) | Skips the standard JSON Resume fields. Use this to opt out of an inherited kind. |

Sections with `placement: highlights` also appear in `custom.solidresume.highlights`, including `free` entries. Each group keeps its title, kind and ordered entries. Entries retain their title, kind, date, context, summary, `role_ref` and links.

To resolve a `role_ref`, look for `custom.solidresume.id` or `custom.solidresume.employerId` on a `work` item. Grouped positions keep their individual IDs in `custom.solidresume.roles[].id`. The same reference links to `#role-<id>` on the HTML page.

When exporting one job per role, there’s no shared `work` item. Employer references stay in selected results, and SolidResume leaves employer-wide highlights out of individual roles. Set [`json_resume_group`](#grouped-employment-in-json-resume) to include them in `work`.

Run `HUGO_PARAMS_JSONRESUMEREPORT=true hugo` with JSON Resume enabled to list omitted entries as build warnings.

## Contributing

To preview the [example site](exampleSite/README.md) against your checkout, run `hugo server --source exampleSite` from the repository root. The example uses the local module through its `go.mod`.

With Node.js 20 or later and Python 3 installed, run the integration and browser tests from the repository root.

```sh
npm ci --prefix tests --ignore-scripts
python3 tests/check_site.py
tests/node_modules/.bin/playwright install chromium
node --test tests/check_pdf.cjs
```

The tests check the example site, fixed CV fixtures, module installation, JSON exports and browser controls. For WebKit or Firefox, install the corresponding Playwright browser and set `PDF_BROWSER=webkit` or `PDF_BROWSER=firefox` when running the browser tests.

## License and credits

[MIT](license) © Even Roland Sollid

SolidResume serves [Inter](static/licenses/inter.txt) and [JetBrains Mono](static/licenses/jetbrains-mono.txt) from your site. Both use the SIL Open Font License 1.1. The bundled fonts cover Latin and Latin Extended. Other scripts use system fonts. The type scale draws on [Lindsey Bieda’s résumé stylesheet](https://github.com/LindseyB/resume/blob/d9ea7f2559691546a898bf327cf93d69cf285500/resume.css).

Petrol uses colors from [Rosé Pine](static/licenses/rose-pine.txt), Skog and Kobber from [Radix Colors](static/licenses/radix-colors.txt), and Lavendel from [Catppuccin](static/licenses/catppuccin.txt). Mono was designed for SolidResume.
