# SolidResume example site

This is the site published by the repository’s GitHub Pages workflow. Its English, Norwegian and Japanese CVs live in `data/cv/`. Edit the shared contact list once to change links on all three CVs. You can translate any label in the same file. [Shared contact data](data/contact.yaml)

The example imports the module from the parent checkout through a local `replace` in `go.mod`.

Each CV opens with an **Overview** of employers, roles and dates, followed by the full CV under **Details**. Both sections are visible on the same page. This is enabled with `employmentHistory = true`; see the [employment overview configuration](../README.md#employment-overview).

Each CV includes talks and workshops, a field guide and selected results. Follow the chain icon next to a talk or result to find Peter’s role at the time. Print the page or open its Markdown version to see the role and employer written out. The [custom sections example](../README.md#custom-sections-and-role-references) shows how to add your own.

Open the JSON Resume link in the footer to download the same language’s `resume.json`. The example exports the lunchtime talk as a publication and the reminder result as a highlight of the Initrode role. The repair workshop and field guide remain in the full CV. See the [export configuration and field mappings](../README.md#json-resume-export).

## Prerequisites

Install Hugo 0.158.0 or later and Go 1.25 or later. The standard Hugo edition is sufficient.

## Preview

```bash
git clone https://github.com/evensollid/SolidResume.git
cd SolidResume/exampleSite
hugo server
```

Visit the local address printed by Hugo. Each language enabled in `config/_default/hugo.toml` needs a matching CV file with a nonblank `profile.name`.

## Publish

For GitHub Pages, follow the [fork instructions](../README.md#publish-from-a-github-fork). To build for another static host, run this from `exampleSite/` with your own production address, then upload the contents of `public/`.

```bash
hugo --minify --baseURL "https://example.org/my-cv/"
```

To use the example as a standalone site, remove the local `replace` directive from its `go.mod`, then run `hugo mod get github.com/evensollid/SolidResume@v0.8.2` and `hugo mod tidy`.
