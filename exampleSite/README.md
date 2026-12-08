# SolidResume example site

This is the site published by the repository’s GitHub Pages workflow. Its English, Norwegian and Japanese CVs live in `data/cv/`. The example imports the module from the parent checkout through a local `replace` in `go.mod`.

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

To use the example as a standalone site, remove the local `replace` directive from its `go.mod`, then run `hugo mod get github.com/evensollid/SolidResume@v0.4.0` and `hugo mod tidy`.
