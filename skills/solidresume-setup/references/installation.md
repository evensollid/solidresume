# Check the SolidResume installation

## Find the site and the active theme

Start at the location the user supplied. For GitHub, identify the repository, branch, commit and site directory. If you lack access, ask for a local checkout or the relevant configuration files. For a local checkout, note existing changes. Either location can contain either setup. If several sites match, ask which one to use.

Read the Hugo configuration (`hugo.toml`, `config/_default/` or its equivalent), module imports and any build workflow. Identify the actual source directory, language keys, default language, data mounts and production `baseURL`. Resolve CV and contact paths relative to that site.

- **Standalone Hugo site.** Look for the import `github.com/evensollid/SolidResume` and the site's `go.mod`. A standalone copy of the example can use this setup too.
- **SolidResume checkout or fork.** The supplied workflow builds `exampleSite/`. Its `go.mod` usually contains `replace github.com/evensollid/SolidResume => ../`, so the parent directory supplies the theme. Keep the user's CV under `exampleSite/data/`.

If there is no configured site, confirm the location and offer the appropriate [Quickstart](https://github.com/evensollid/solidresume#quickstart) before creating files.

Check for other replacements, workspace overrides and vendored modules in `_vendor/`. When available, run `hugo mod graph` from the site in the isolated copy described below. Follow the resolved source. A `require` line alone can be misleading. Never edit a module cache or vendored theme to customize a CV.

## Check the release

Query the [official SolidResume tags](https://github.com/evensollid/solidresume/tags) for the highest stable semantic version. Ignore prereleases and retracted releases. For a published Go module, you can also run this outside the user's module and workspace.

```sh
go list -m -json github.com/evensollid/SolidResume@latest
```

Check that the result is a stable release. Investigate any disagreement between sources before recommending an update. Use the release's README, `go.mod` and `config/_default/hugo.toml` to check requirements against `go version` and `hugo version` or the CI logs.

Compare the resolved module version with the release. For a checkout, check whether its history includes the official tag's commit and compare the theme files with that revision. Distinguish user CV edits from theme changes. The theme's `data/solidresume.toml` and rendered footer are useful clues. Neither proves the code matches a release.

Report the site, active source, installed and latest stable versions, build result and any uncertainty. If upstream, files or build tools are unavailable, say exactly which checks remain open. Never infer freshness from a cached tag or a successful build.

Only upgrade with the user's approval. For a direct module dependency, set `tag` to the verified release tag and run `hugo mod get "github.com/evensollid/SolidResume@$tag"` from the site, then `hugo mod tidy`. Review the diff. For a fork, propose integrating the tagged changes while preserving the user's site and overrides. Recheck the active source and build after updating.

## Build before and after editing

Use a private temporary copy that preserves local changes and relative module paths. Set `output` to the absolute path of a fresh directory outside the site. From the copied site directory, run `hugo --minify --destination "$output"`. Keep the user's existing output untouched. If a new site lacks CV data, supply only missing language files in the copy with `profile: {name: "Example"}`. Report this as a test build. Never publish placeholders.

After editing, rebuild from a fresh copy with the actual files and no placeholders. Verify the expected name on each language's home page, navigation under the production path, contact details and every `#role-` link. Check the PDF preview, Markdown and JSON Resume where enabled. Flag leftover demo content, unexpected personal details and build warnings.

With GitHub access alone, inspect checks that build the target site at the relevant commit. A previous green run cannot verify pending edits. The supplied Pages workflow tests pull requests and can deploy on pushes or manual runs on `main`. Check the actual workflow and Pages source before suggesting publication. Even a branch or pull request in a public repository exposes its contents.
