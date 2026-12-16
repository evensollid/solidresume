# Write the CV and shared contacts

Paths below are relative to the Hugo site. Use the README and examples at the verified SolidResume revision for details specific to that version. The examples here illustrate the file format. Never copy example facts into a user's CV.

## One CV per language

For a new CV, write `data/cv/<language>.yaml` using the Hugo language key, such as `nb` for Norwegian Bokmål. Every active language needs its own nonblank `profile.name`. If data already exists as JSON, TOML or a combined data file, edit the existing source in place unless a migration is agreed. Avoid two sources for the same key.

This example shows a complete `data/cv/en.yaml` file.

```yaml
profile:
  name: "Alex Rivera"
  role: "Service designer"
  intro: "I help families find and apply for local services."
  summary: "I work with residents and caseworkers to simplify applications for public services."

experience:
  - company: "Lakeview Council"
    role: "Service designer"
    id: "lakeview-design"
    start: "2021-08"
    end: "2025-04"
    summary: "Led the redesign of the council's childcare application with a team of caseworkers and developers."
    bullets:
      - "Interviewed parents about where they got stuck."
      - "Tested a single application form with families at two libraries."
    tags: ["User research", "Usability testing"]

earlier_experience:
  - company: "Park Library"
    role: "Library assistant"
    start: "2018"
    end: "2021"

education:
  - school: "Lakeview College"
    degree: "BA in Design"
    end: "2018"

sections:
  - title: "Selected results"
    id: "results"
    placement: highlights
    entries:
      - title: "One childcare application replaced three separate forms"
        role_ref: "lakeview-design"
        kind: work-highlight

core_competencies:
  - "Designing public services"
  - "Testing forms with residents"

spoken_languages:
  - name: "English"
    level: "Native"
```

### Positions and links

- Quote dates and keep the original precision (`YYYY`, `YYYY-MM` or `YYYY-MM-DD`). A start without an end displays as current. Clarify missing end dates before using that form. An end alone is valid.
- For several positions with one employer, replace the top-level `role` with a `roles` list. Give each role its own title and dates. Keep only shared details on the employer. Preserve legitimate overlaps.
- A `role_ref` must resolve in this language's `experience` to a titled position or a named employer with a nonempty `roles` list. Keep IDs stable and unique across employers and roles. Use short strings starting with a letter or digit, followed by letters, digits, hyphens, dots or underscores.
- `earlier_experience` displays only role, company and dates. Before shortening an existing job, explain which details would disappear and agree how to handle incoming links. Keep it detailed if a result should still point to it.
- `placement: highlights` puts results near the top. A link jumps to the job on the web and shows its context in print. For JSON Resume, `kind: work-highlight` requires a `role_ref`. Omit that kind for unlinked results or set `kind: free` to override a section's `work-highlight`. Employer-wide results enter the standard work history only with `json_resume_group`.

### Other fields

- `profile.intro` appears under the name. `profile.summary` supplies About. Optional `profile.company` and `profile.location` are public. If using `profile.updated`, give the actual revision date of that translation in `YYYY-MM-DD`. Clear sample dates.
- Use plain strings for `core_competencies` by default. From v1.2.0, each item can instead have a `label` and a Tabler Outline `icon`. Give every item a valid icon to use the icon layout. Preserve icon names when translating labels and check Hugo’s build warnings.
- Use `projects` for items with `name`, `url` and `summary`. Use `skills` for a single text list or `tag_sections` with `title` and `tags` for named groups.
- For other work, use `sections` with a localized `title` and titled `entries`. Entries can include `date`, `context`, `summary` and `links` with `label` and `url`. Set `kind` on a section or entry for JSON Resume (`talk`, `publication`, `award`, `certificate` or `free`). Keep explicit section IDs unique across `sections` and `tag_sections`.

## Shared contacts

Write only agreed public items to `data/contact.yaml`, in display order. Each needs a default label. Use `labels` for translations and omit `url` for plain text. The list overrides legacy contact fields in every language. Check those fields for private data too. Use `items: []` to show no contacts.

```yaml
items:
  - label: "alex@example.org"
    url: "mailto:alex@example.org"
    icon: mail
  - label: "Portfolio"
    labels:
      nb: "Arbeidsprøver"
    url: "https://example.org/alex/"
    kind: website
```

Use absolute HTTP(S) URLs, `mailto:` or `tel:`. Reserve `kind: website` for a personal site and `kind: profile` for social profiles.

## Site settings and translations

Update the existing Hugo configuration. Keep `defaultContentLanguage` among the enabled languages. Add a language table with a localized `label` and `weight` for each translation. Preserve the user's existing language URLs. Reuse IDs and references across translations. Translate visible text, including custom headings and contact labels, and preserve names, dates, numbers and URLs. Check the theme's `i18n/` for interface support and supply missing labels in the site's `i18n/<language>.toml` when needed.

For a personalized fork, check the site title, demo languages, sample contact links, portrait and palette picker. Replace the sample image with an approved portrait under `static/` and set `params.author.image` relative to that directory, or omit the image setting. Keep the user's own content and unrelated settings intact.
