# SolidResume example site

**Live demos on GitHub Pages** · [English](https://evensollid.github.io/solidresume/) · [Norsk](https://evensollid.github.io/solidresume/nb/) · [日本語](https://evensollid.github.io/solidresume/ja/) · [Customize a PDF](https://evensollid.github.io/solidresume/pdf/)

The three CVs live in [`data/cv/`](data/cv/). Edit the [shared contact list](data/contact.yaml) once to update links on all three CVs. You can translate any label in the same file.

The example imports the module from the parent checkout through a local `replace` in `go.mod`.

Each translation uses the ModernResume theme. A one-line introduction sits under Peter’s role. A short About section and two selected results introduce his work before the detailed job history. Follow the printer result to jump to Peter’s role as chair, or the lunchtime talk to jump to the Initech heading. Both use [`role_ref`](../README.md#custom-sections-and-role-references).

Use the palette picker above the example CV to try Petrol, Skog, Kobber, Lavendel and Mono. Choose Mono for a grayscale CV. The palette stays selected in the current tab when you switch languages.

Switch languages at the top left of the CV. Use the moon or sun at the top right to switch between dark and light mode. Choosing your device’s current mode restores automatic switching.

The screenshots show the Norwegian CV with the default Petrol palette. [Desktop preview](screenshots/modernresume-desktop.png) · [Mobile preview](screenshots/modernresume-mobile.png) · [Configure your own CV](../README.md#modernresume)

The three core competencies describe Peter’s main areas of work. Each recent role has a short description and specific accomplishments. His campus job takes one line in Earlier experience. Tools and methods have their own tag lists. A project and a lunchtime talk show how to include selected work. [CV fields](../README.md#cv-data-format)

Print the page or open the Markdown version to see the role and employer written beneath a linked result. The JSON Resume download includes each selected result under the corresponding job and the lunchtime talk under publications. [Export configuration and field mappings](../README.md#json-resume-export)

If your CV describes contributions shared across several roles at one employer, you can publish them once in the JSON download. The main README includes a YAML example with overlapping roles. [Grouped employment in JSON Resume](../README.md#grouped-employment-in-json-resume)

## Prerequisites

Install Hugo 0.158.0 or later and Go 1.25 or later. The standard Hugo edition is sufficient.

## Preview

Start the preview from the root of your SolidResume checkout.

```bash
cd exampleSite
hugo server
```

Visit the local address printed by Hugo. Each language enabled in `config/_default/hugo.toml` needs a matching CV file with a nonblank `profile.name`.

## Publish

For GitHub Pages, follow the [fork instructions](../README.md#publish-from-a-github-fork). To build for another static host, run this from `exampleSite/` with your own production address, then upload the contents of `public/`.

```bash
hugo --minify --cleanDestinationDir --baseURL "https://example.org/my-cv/"
```

To use a standalone copy of `exampleSite/`, remove the `require` and `replace` lines for SolidResume from the copy’s `go.mod`. From that directory, install the published module.

```sh
hugo mod get github.com/evensollid/SolidResume@latest
hugo mod tidy
```
