"""Build and validate the sites. Install the validator with npm ci --prefix tests."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "https://cv.example/portfolio/"
MODULE = "github.com/evensollid/SolidResume"
MODULE_VERSION = re.search(
    rf"\b{re.escape(MODULE)} (v\S+)", (ROOT / "exampleSite/go.mod").read_text()
)[1]


class Page(HTMLParser):
    def __init__(self, path, keep_tags=()):
        super().__init__()
        self.elements = []
        self.content = []
        self.in_footer = False
        self.footer_links = []
        self.keep_tags = keep_tags
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))
        if tag == "footer":
            self.in_footer = True
        elif tag == "a" and self.in_footer:
            self.footer_links.append(dict(attrs))
        if tag in self.keep_tags:
            self.content.append(f"<{tag}>")

    def handle_endtag(self, tag):
        if tag == "footer":
            self.in_footer = False

    def handle_data(self, data):
        if data.strip():
            self.content.append(data.strip())

    def attributes(self, tag):
        return [attrs for name, attrs in self.elements if name == tag]

    def structured_data(self):
        return next(json.loads(text) for text in self.content if '"@context"' in text)

    def descriptions(self):
        return [m["content"] for m in self.attributes("meta")
                if m.get("name") == "description" or m.get("property") == "og:description"]


class SiteTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.work = Path(temporary.name)
        self.output = self.work / "public"

    def build(self, source, *, report=False):
        command = [
            "hugo", "--source", str(source), "--destination", str(self.output),
            "--cacheDir", str(self.work / "cache"), "--baseURL", BASE_URL,
            "--minify",
        ]
        env = dict(os.environ, GOMODCACHE=str(self.work / "hugo-modcache"), GOWORK="off")
        if report:
            env["HUGO_PARAMS_JSONRESUMEREPORT"] = "true"
        else:
            command.append("--panicOnWarning")
        build = subprocess.run(
            command, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        if build.returncode == 0:
            resumes = sorted(self.output.rglob("resume.json"))
            if resumes:
                check = subprocess.run(
                    ["node", str(ROOT / "tests/validate-resumes.cjs"), *resumes],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                )
                self.assertEqual(check.returncode, 0, check.stdout)
        return build

    def check_export_links(self, directory, home_url, json_enabled, *, markdown_enabled=True):
        page = Page(directory / "index.html")
        for filename, mime, enabled in [("resume.md", "text/markdown", markdown_enabled),
                                        ("resume.json", "application/json", json_enabled)]:
            with self.subTest(export=filename):
                expected = [urljoin(home_url, filename)] if enabled else []
                alternates = [urljoin(home_url, link["href"]) for link in page.attributes("link")
                              if link.get("rel") == "alternate" and link.get("type") == mime]
                self.assertEqual(alternates, expected)
                for links in (page.footer_links, page.attributes("a")):
                    downloads = [urljoin(home_url, link["href"]) for link in links
                                 if urlsplit(link["href"]).path.rsplit("/", 1)[-1] == filename]
                    self.assertEqual(downloads, expected)
                self.assertEqual((directory / filename).is_file(), enabled)

    def check_profile_page(self, page, home, language, name, person_home):
        canonicals = [link["href"] for link in page.attributes("link") if link.get("rel") == "canonical"]
        self.assertEqual(canonicals, [home])
        profile_page = page.structured_data()
        self.assertEqual(profile_page["@context"], "https://schema.org")
        self.assertEqual(profile_page["@type"], "ProfilePage")
        self.assertEqual(profile_page["@id"], home)
        self.assertEqual(profile_page["url"], home)
        self.assertEqual(profile_page["inLanguage"], language)
        person = profile_page["mainEntity"]
        self.assertEqual(person["@type"], "Person")
        self.assertEqual(person["@id"], person_home + "#person")
        self.assertEqual(person["name"], name)

    def test_checked_out_example(self):
        build = self.build(ROOT / "exampleSite")
        self.assertEqual(build.returncode, 0, build.stdout)
        self.assertTrue((self.output / "index.html").is_file())
        markdown = (self.output / "nb/resume.md").read_text(encoding="utf-8")
        for text in (
            "# Peter Gibbons", "## Om meg", "## Erfaring", "### Initech",
            "#### Leder for arbeidsgruppen mot papirstopp", "2000-01 – 2000-06",
            "### Initrode", "#### Juniorutvikler", "## Utdanning", "1993 – 1997",
            "## Prosjekter", "https://example.com/tps", "Prosessforenkling",
            "Go · Hugo", "Printer-sanering", "## Språk", "- Engelsk — Morsmål", "## Kontakt",
        ):
            self.assertIn(text, markdown)
        self.assertEqual(sum("peter.gibbons@example.com" in line for line in markdown.splitlines()), 1)
        self.assertIn("## 職務経歴", (self.output / "ja/resume.md").read_text(encoding="utf-8"))
        for path, heading, role in [
            ("", "Talks and workshops", "Chair, Anti-Printer-Jam Working Group"),
            ("nb", "Foredrag og verksteder", "Leder for arbeidsgruppen mot papirstopp"),
            ("ja", "講演・ワークショップ", "プリンタ紙詰まり対策ワーキンググループ座長"),
        ]:
            with self.subTest(language=path):
                page = Page(self.output / path / "index.html")
                home = urljoin(BASE_URL, path + "/" if path else "")
                self.check_export_links(self.output / path, home, True)
                resume = json.loads((self.output / path / "resume.json").read_text())
                name = "ピーター・ギボンズ" if path == "ja" else "Peter Gibbons"
                self.assertEqual(resume["basics"]["name"], name)
                self.check_profile_page(page, home, path or "en", name, BASE_URL)
                self.assertEqual(page.descriptions(), [resume["basics"]["summary"]] * 2)
                self.assertEqual(resume["meta"]["canonical"], home + "resume.json")
                self.assertEqual(resume["meta"]["language"], path or "en")
                self.assertIn(role, [job["position"] for job in resume["work"]])
                self.assertIn("application/ld+json", [s.get("type") for s in page.attributes("script")])
                self.assertIn(heading, page.content)
                reference = next(a for a in page.attributes("a") if a["href"] == "#role-initech-printers")
                self.assertIn(role, reference["aria-label"])
                markdown = (self.output / path / "resume.md").read_text(encoding="utf-8")
                self.assertIn(role, markdown.split("## " + heading)[1])
                self.assertNotIn("skills", resume)
                self.assertFalse(any(section.get("id") == "skills" for section in page.attributes("section")))
        self.assertNotIn("## Ferdigheter", (self.output / "nb/resume.md").read_text())
        for path, label in [("nb", "jan. 1999"), ("ja", "1999年1月")]:
            with self.subTest(language=path):
                page = Page(self.output / path / "index.html")
                self.assertEqual(page.content.count(label), 1)
                self.assertEqual(sum(t["datetime"] == "1999-01" for t in page.attributes("time")), 1)
        en = json.loads((self.output / "resume.json").read_text())
        version = json.loads((ROOT / "tests/package.json").read_text())["devDependencies"]["@jsonresume/schema"]
        self.assertEqual(en["$schema"], f"https://cdn.jsdelivr.net/npm/@jsonresume/schema@{version}/schema.json")
        self.assertEqual(en["basics"]["label"], "Software Engineer (TPS Reports Averse)")
        self.assertEqual(en["basics"]["image"], BASE_URL + "img/pgibbons.jpg")
        self.assertNotIn("location", en["basics"])
        self.assertEqual(en["education"], [{
            "institution": "Southwest Texas State University", "studyType": "B.Sc. in Computer Science",
            "startDate": "1993", "endDate": "1997",
        }])
        self.assertEqual(en["projects"][0], {
            "name": "TPS Cover Sheet Generator", "url": "https://example.com/tps",
            "summary": "CLI + web utility to ensure every TPS report has a compliant cover sheet.",
        })
        self.assertEqual(en["languages"][0], {"language": "English", "fluency": "Native"})
        self.assertEqual(en["work"][0]["keywords"], ["Process Simplification", "Go", "Hugo"])
        self.assertEqual(en["work"][1]["keywords"], ["Process Simplification", "Printer Decommissioning"])
        self.assertNotIn("keywords", en["work"][2])

    def test_multilingual_project_site(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write(
                '[languages.en]\nweight = 1\n[languages.nb]\nweight = 2\n'
                '[languages.nb.params]\nmarkdownResume = false\njsonResume = true\n'
                '[params.author]\nimage = "/img/avatar.svg"\n'
            )
        paths = {"en": "", "nb": "nb/"}
        for lang in paths:
            (site / f"data/cv/{lang}.json").write_text(json.dumps({"profile": {"name": f"Alex {lang}"}}))
        (site / "static/img").mkdir(parents=True)
        shutil.copyfile(ROOT / "static/favicon.svg", site / "static/img/avatar.svg")
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        for lang, path in paths.items():
            with self.subTest(language=lang):
                html = self.output / path / "index.html"
                self.check_export_links(html.parent, BASE_URL + path,
                                        json_enabled=lang == "nb", markdown_enabled=lang == "en")
                footer = html.read_text(encoding="utf-8").partition("<footer")[2].partition("</footer>")[0]
                self.assertIn(f">SolidResume {MODULE_VERSION}</a>", footer)
                page = Page(html)
                self.assertNotIn("data-theme", page.attributes("html")[0])
                self.assertFalse(any("role-references" in s.get("src", "") for s in page.attributes("script")))
                links = page.attributes("link")
                alternates = {a["hreflang"]: a["href"] for a in links if a["rel"] == "alternate" and "hreflang" in a}
                self.assertEqual(alternates, {key: BASE_URL + p for key, p in paths.items()})
                nav = {urljoin(BASE_URL + path, a["href"]) for a in page.attributes("a")}
                if lang == "en":
                    self.assertEqual((html.parent / "resume.md").read_text(), "# Alex en\n")
                for key, dest in paths.items():
                    if key != lang:
                        self.assertIn(BASE_URL + dest, nav)
                resources = [a["href"] for a in links if a["rel"] in ("stylesheet", "icon")]
                resources += [img["src"] for img in page.attributes("img")]
                resource_urls = [urljoin(BASE_URL + path, url) for url in resources]
                self.assertIn(BASE_URL + "img/avatar.svg", resource_urls)
                for full_url in resource_urls:
                    self.assertTrue(full_url.startswith(BASE_URL), full_url)
                    relative = urlsplit(full_url).path.removeprefix(urlsplit(BASE_URL).path)
                    self.assertTrue((self.output / relative).is_file(), full_url)

    def standalone(self, *, local_replace=True):
        site = self.work / "site"
        (site / "data/cv").mkdir(parents=True)
        go_mod = f"module example.org/my-cv\n\ngo 1.25.0\n\nrequire {MODULE} {MODULE_VERSION}\n"
        if local_replace:
            go_mod += f"replace {MODULE} => {json.dumps(str(ROOT))}\n"
        (site / "go.mod").write_text(go_mod)
        (site / "hugo.toml").write_text(
            'title = "My New Hugo Project"\ndisableKinds = ["taxonomy", "term"]\n'
            f'[[module.imports]]\npath = "{MODULE}"\n'
        )
        return site

    def package_module(self, site):
        # Tag the working tree (including edits) without modifying the checkout.
        repo = self.work / "theme.git"
        subprocess.run(["git", "init", "--bare", "--quiet", repo], check=True)
        git = ["git", "-c", f"core.hooksPath={os.devnull}", f"--git-dir={repo}", f"--work-tree={ROOT}"]
        subprocess.run([*git, "add", "--all"], cwd=ROOT, check=True)
        subprocess.run([*git, "-c", "user.name=Test", "-c", "user.email=test@example.org",
                        "commit", "--quiet", "--no-gpg-sign", "-m", "Theme under test"], check=True)
        subprocess.run([*git, "update-ref", f"refs/tags/{MODULE_VERSION}", "HEAD"], check=True)

        # Let Go create the module zip with its normal exclusions, entirely offline.
        cache = self.work / "gomodcache"
        env = dict(os.environ, GOMODCACHE=str(cache), GOPROXY="direct", GOSUMDB="off",
                   GOWORK="off", GOFLAGS="-modcacherw", GIT_ALLOW_PROTOCOL="file",
                   GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0=f"url.{repo.as_uri()}.insteadOf",
                   GIT_CONFIG_VALUE_0=f"https://{MODULE}")
        download = subprocess.run(["go", "mod", "download", f"{MODULE}@{MODULE_VERSION}"],
                                  cwd=site, env=env, capture_output=True, text=True)
        self.assertEqual(download.returncode, 0, download.stderr)
        return (cache / "cache/download").as_uri()

    def test_contact_icons_from_module_archive(self):
        site = self.standalone(local_replace=False)
        proxy = self.package_module(site)
        with (site / "hugo.toml").open("a") as config:
            config.write(f'[module]\nproxy = "{proxy}"\n[minify]\ndisableHTML = true\n')
        (site / "data/cv/en.yaml").write_text("profile:\n  name: Alex\n")
        items = [
            ("Website", "https://alex.example/", "world"),
            ("LinkedIn", "https://www.linkedin.com/in/alex", "brand-linkedin"),
            ("Other profile", "https://social.example/alex", "nonexistent-icon"),
        ]
        (site / "data/contact.yaml").write_text("items:\n" + "".join(
            f"  - label: {label}\n    url: {url}\n    icon: {icon}\n" for label, url, icon in items
        ))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)

        html = (self.output / "index.html").read_text()
        contact_list = re.search(r'<ul\b[^>]*\bid="contact".*?</ul>', html, re.S)
        self.assertIsNotNone(contact_list, "Expected the contact list on the home page")
        contacts = ElementTree.fromstring(contact_list[0])
        links = {a.get("href"): a for a in contacts.iter("a")}
        for label, url, icon in items:
            with self.subTest(icon=icon):
                self.assertIn(url, links)
                anchor = links[url]
                self.assertEqual("".join(anchor.itertext()).strip(), label)
                if icon == "nonexistent-icon":
                    self.assertIsNone(anchor.find(".//{*}svg"))
                else:
                    paths = anchor.findall(".//{*}svg//{*}path")
                    self.assertTrue(any(path.get("d") for path in paths), f"Missing SVG path for {label}")

    def test_radix_theme_from_module_archive(self):
        site = self.standalone(local_replace=False)
        proxy = self.package_module(site)
        with (site / "hugo.toml").open("a") as config:
            config.write(f'[module]\nproxy = "{proxy}"\n[params.themes]\ndefault = "radix"\n')
        (site / "data/cv/en.yaml").write_text("profile:\n  name: Alex\n")
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)

        page = Page(self.output / "index.html")
        self.assertEqual(page.attributes("html")[0]["data-theme"], "radix")
        sheet = next(link["href"] for link in page.attributes("link")
                     if link.get("rel") == "stylesheet" and "themes.gen." in link["href"])
        relative = urlsplit(urljoin(BASE_URL, sheet)).path.removeprefix(urlsplit(BASE_URL).path)
        css = (self.output / relative).read_text()
        # Named themes switch palettes on screen and leave printed colors to print.css.
        dark_groups = re.compile(
            r"@media\s*screen\s+and\s*\(prefers-color-scheme:\s*dark\)\s*\{"
            r"((?:[^{}]+\{[^{}]*\}\s*)+)\}"
        )
        light = dark_groups.sub("", css)
        dark = "\n".join(dark_groups.findall(css))
        selector = r'\[data-theme=["\']?radix["\']?\]\s*\{([^}]*)\}'
        for rules, accent in ((light, "#0d74ce"), (dark, "#70b8ff")):
            with self.subTest(accent=accent):
                rule = re.search(selector, rules)
                self.assertIsNotNone(rule, "Expected a Radix theme rule")
                self.assertRegex(rule[1], rf"--accent:\s*{accent}(?:;|$)")
        fixed_theme = r'\[data-theme=["\']?nord["\']?\]'
        self.assertRegex(light, fixed_theme)
        self.assertNotRegex(dark, fixed_theme)

        for name in ("radix-colors.txt", "radix-themes.txt"):
            with self.subTest(license=name):
                source = ROOT / "static/licenses" / name
                self.assertEqual((self.output / "licenses" / name).read_bytes(), source.read_bytes())

    def test_export_formats_are_enabled_independently_per_language(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write(
                '[params]\njsonResume = true\nmarkdownResume = false\nsiteDescription = "Site description"\n'
                '[languages.en]\nlocale = "en-GB"\nweight = 1\n'
                '[languages.nb]\nweight = 2\n[languages.nb.params]\njsonResume = false\nsiteDescription = "Om meg"\n'
                'markdownResume = true\n'
                '[languages.de]\nweight = 3\n[languages.de.params]\nmarkdownResume = true\nsiteDescription = "  "\n'
                '[languages.sv]\nweight = 4\n[languages.sv.params]\njsonResume = false\n'
            )
        paths = {"en": "", "nb": "nb/", "de": "de/", "sv": "sv/"}
        exports = {"en-GB": BASE_URL + "resume.json", "de": BASE_URL + "de/resume.json"}
        for lang in paths:
            profile = {"name": f"Name {lang}", "summary": f"Summary {lang}"}
            (site / f"data/cv/{lang}.json").write_text(json.dumps({"profile": profile}))
        descriptions = {"en": "Site description", "nb": "Om meg", "de": "Summary de", "sv": "Site description"}
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        for lang, path in paths.items():
            with self.subTest(lang=lang):
                directory = self.output / path
                json_enabled = lang in ("en", "de")
                self.check_export_links(directory, BASE_URL + path,
                                        json_enabled, markdown_enabled=lang in ("nb", "de"))
                page = Page(directory / "index.html")
                self.assertEqual(page.descriptions(), [descriptions[lang]] * 2)
                self.assertEqual(page.structured_data()["inLanguage"], "en-GB" if lang == "en" else lang)
                if json_enabled:
                    resume = json.loads((directory / "resume.json").read_text())
                    self.assertEqual(resume["basics"]["name"], f"Name {lang}")
                    locale = "en-GB" if lang == "en" else lang
                    meta = resume["meta"]
                    self.assertEqual(meta["language"], locale)
                    self.assertEqual(meta["canonical"], exports[locale])
                    self.assertEqual(meta["translations"], [
                        {"language": key, "url": url} for key, url in exports.items() if key != locale
                    ])

    def test_project_links_and_skill_list(self):
        site = self.standalone()
        cv = {
            "profile": {"name": "Alex Rivera"},
            "projects": [
                {"name": "Field Notes", "url": "https://example.org/field-notes", "summary": "Offline maps."},
                {"name": "Internal toolkit"},
                {"url": "https://example.org/archive"},
                {"summary": "A project with a summary only."},
            ],
            "skills": ["Go", "C++", "Service design"],
        }
        (site / "data/cv/en.json").write_text(json.dumps(cv))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)

        page = Page(self.output / "index.html", keep_tags=("h3", "a", "ul", "li"))
        start = page.content.index("<h3>")
        end = page.content.index("Service design") + 1
        self.assertEqual(page.content[start:end], [
            "<h3>", "<a>", "Field Notes", "Offline maps.",
            "<h3>", "Internal toolkit",
            "<h3>", "<a>", "https://example.org/archive", "A project with a summary only.",
            "Skills", "<ul>", "<li>", "Go", "<li>", "C++", "<li>", "Service design",
        ])
        urls = [a["href"] for a in page.attributes("a")]
        self.assertIn("https://example.org/field-notes", urls)
        self.assertIn("https://example.org/archive", urls)
        html = (self.output / "index.html").read_text()
        skills = re.search(r'<ul\b[^>]*\bskills-list\b[^>]*>(.*?)</ul>', html, re.S)
        self.assertIsNotNone(skills)
        text = unescape(re.sub(r'<[^>]+>', '', skills[1]))
        self.assertEqual(" ".join(text.split()), "Go C++ Service design")

    def test_markdown_in_default_language_subdirectory(self):
        site = self.standalone()
        config = site / "hugo.toml"
        config.write_text('defaultContentLanguageInSubdir = true\n' + config.read_text()
                          + '[params]\nmarkdownResume = true\njsonResume = true\n')
        cv = {
            "profile": {"name": "Alex & Lee", "summary": "Tools for R&D\n#2 in its class"},
            "projects": [{"name": "R&D [tools]", "url": "https://example.org/a(b)"}],
            "experience": [{"role": "Developer", "start": "2020", "end": "Present"}],
        }
        (site / "data/cv/en.json").write_text(json.dumps(cv))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        page = Page(self.output / "en/index.html")
        self.check_profile_page(page, BASE_URL + "en/", "en", "Alex & Lee", BASE_URL + "en/")
        self.check_export_links(self.output / "en", BASE_URL + "en/", True)
        self.assertFalse((self.output / "resume.json").exists())
        resume = json.loads((self.output / "en/resume.json").read_text())
        self.assertEqual(resume["basics"]["name"], "Alex & Lee")
        self.assertNotIn("endDate", resume["work"][0])
        self.assertFalse(resume["meta"].get("translations"))
        self.assertEqual(resume["meta"]["canonical"], BASE_URL + "en/resume.json")
        self.assertIn("/portfolio/en/resume.md", [a["href"] for a in page.attributes("a")])
        markdown = (self.output / "en/resume.md").read_text(encoding="utf-8")
        self.assertIn("# Alex & Lee\n", markdown)
        self.assertIn(r"### [R&D \[tools\]](<https://example.org/a(b)>)", markdown)
        self.assertIn("### Developer\n\n2020 – Present", markdown)

    def test_custom_sections_and_role_references(self):
        site = self.standalone()
        cv = {
            "profile": {"name": "Alex Rivera"},
            "experience": [
                {"company": "Studio", "role": "Editor", "id": "studio-editor"},
                {"company": "Northstar & Co", "roles": [
                    {"role": "Reporter"},
                    {"role": "Features lead", "id": "features-lead"},
                ]},
            ],
            "sections": [
                {"title": "In public", "entries": [
                    {"title": "Conference talk", "context": "Media Forum", "date": "2021-08",
                     "role_ref": "features-lead", "summary": "A talk about local reporting.",
                     "links": [{"label": "Recording", "url": "https://example.org/talk"}]},
                    {"title": "Community radio", "date": "2024"},
                    {"title": "Oral histories"},
                ]},
                {"title": "Selected results", "layout": "list", "entries": [
                    {"title": "Doubled subscriptions", "role_ref": "studio-editor"},
                    {"title": "Released a free archive", "summary": "Open to all.\n\nNo subscription required."},
                ]},
            ],
        }
        (site / "data/cv/en.json").write_text(json.dumps(cv))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        page = Page(self.output / "index.html", keep_tags=("ul", "li"))
        markdown = (self.output / "resume.md").read_text()
        scripts = [s["src"] for s in page.attributes("script") if "role-references" in s.get("src", "")]
        self.assertEqual(len(scripts), 1)
        self.assertTrue((self.output / urlsplit(scripts[0]).path.removeprefix("/portfolio/")).is_file())

        titles = []
        for section in cv["sections"]:
            titles.append(section["title"])
            titles.extend(entry["title"] for entry in section["entries"])
        for output in (" ".join(page.content), markdown):
            positions = [output.index(title) for title in titles]
            self.assertEqual(positions, sorted(positions))
            talk = output.split("Conference talk", 1)[1].split("Community radio", 1)[0]
            for text in ("Media Forum", "A talk about local reporting.", "Recording", "Features lead", "Northstar & Co"):
                self.assertIn(text, talk)
            result = output.split("Doubled subscriptions", 1)[1].split("Released a free archive", 1)[0]
            self.assertIn("Editor", result)
            self.assertIn("Studio", result)

        roles = ["role-features-lead", "role-studio-editor"]
        links = [link for link in page.attributes("a") if "role-reference" in link.get("class", "").split()]
        self.assertEqual([link["href"] for link in links], ["#" + role for role in roles])
        self.assertTrue(all(link.get("aria-label") for link in links))
        headings = [attrs for tag, attrs in page.elements if tag in ("h3", "h4") and attrs.get("id") in roles]
        self.assertCountEqual([heading["id"] for heading in headings], roles)
        self.assertTrue(all(heading.get("tabindex") == "-1" for heading in headings))
        print_refs = [attrs for _, attrs in page.elements if "role-reference-print" in attrs.get("class", "").split()]
        self.assertEqual(len(print_refs), 2)
        self.assertIn("https://example.org/talk", [link["href"] for link in page.attributes("a")])
        self.assertEqual([attrs["datetime"] for attrs in page.attributes("time")], ["2021-08", "2024"])
        result_list = page.content[page.content.index("Selected results") + 1:]
        self.assertEqual(result_list[:2], ["<ul>", "<li>"])
        self.assertEqual(result_list.count("<li>"), 2)
        self.assertIn("2021-08", markdown)
        self.assertIn("[Recording](<https://example.org/talk>)", markdown)
        self.assertRegex(markdown, r"(?m)^- [^\n]*Doubled subscriptions")
        self.assertIn("- **Released a free archive** – Open to all. No subscription required.", markdown)

    def test_invalid_role_references(self):
        site = self.standalone()
        data = site / "data/cv/en.json"
        for ref in ("missing-id", "duplicate-id"):
            with self.subTest(role=ref):
                experience = [{"id": "duplicate-id", "company": "Studio", "role": "Editor"}]
                if ref == "duplicate-id":
                    experience.append({"company": "Northstar", "roles": [{"id": ref, "role": "Lead"}]})
                data.write_text(json.dumps({
                    "profile": {"name": "Alex Rivera"}, "experience": experience,
                    "sections": [{"title": "Talks", "entries": [{"title": "Media Forum", "role_ref": ref}]}],
                }))
                build = self.build(site)
                self.assertNotEqual(build.returncode, 0, build.stdout)
                self.assertIn("data/cv/en", build.stdout)
                self.assertIn(ref, build.stdout)

    def test_json_resume_section_kinds(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n')
        article = {
            "title": "Field notes", "context": "The Weekly", "date": "2022-06-03",
            "summary": "A report from Oslo.", "role_ref": "editor",
            "links": [{"label": "Article", "url": "https://example.org/article"},
                      {"label": "Transcript", "url": "https://example.org/transcript"}],
        }
        cv = {
            "profile": {"name": "Alex"},
            "experience": [
                {"role": "Editor", "id": "editor", "bullets": ["Copy editing"]},
                {"company": "Newsroom", "roles": [{"role": "Publisher", "id": "publisher"}]},
            ],
            "sections": [
                {"title": "In the news", "kind": "publication", "entries": [
                    article, {"title": "Panel", "kind": "talk", "context": "Open forum", "date": "2024-07"},
                    {"title": "Website only", "kind": "free", "role_ref": "editor"},
                    {"title": "A prize", "kind": "award", "context": "Society", "date": "2024"},
                    {"title": "A credential", "kind": "certificate", "context": "College", "date": "2025-03",
                     "links": [{"label": "Diploma", "url": "https://example.org/diploma"}]},
                    {"title": "Launched the paper", "kind": "work-highlight", "role_ref": "publisher",
                     "summary": "Reached 500 readers."},
                    {"title": "Published again", "kind": "work-highlight", "role_ref": "publisher"},
                ]},
                {"title": "Print extras", "entries": [{"title": "Workshop notes"}]},
            ],
        }
        (site / "data/cv/en.json").write_text(json.dumps(cv))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        build = self.build(site, report=True)
        self.assertEqual(build.returncode, 0, build.stdout)
        resume = json.loads((self.output / "resume.json").read_text())
        self.assertEqual(resume["publications"], [
            {"name": article["title"], "publisher": article["context"], "releaseDate": article["date"],
             "url": article["links"][0]["url"], "summary": article["summary"]},
            {"name": "Panel", "type": "talk", "publisher": "Open forum", "releaseDate": "2024-07"},
        ])
        self.assertEqual(resume["awards"], [{"title": "A prize", "awarder": "Society", "date": "2024"}])
        self.assertEqual(resume["certificates"], [{
            "name": "A credential", "issuer": "College", "date": "2025-03", "url": "https://example.org/diploma",
        }])
        self.assertEqual(resume["work"][0]["highlights"], ["Copy editing"])
        self.assertEqual(resume["work"][1]["highlights"], [
            "Launched the paper – Reached 500 readers.", "Published again",
        ])
        json_text = json.dumps(resume)
        for key in ("_solidresume", "role_ref", "sections", "layout", "kind"):
            self.assertNotIn(f'"{key}"', json_text)
        for section, title in [("In the news", "Website only"), ("Print extras", "Workshop notes")]:
            self.assertNotIn(title, json_text)
            self.assertTrue(any("data/cv/en" in line and section in line and title in line
                                for line in build.stdout.splitlines()), build.stdout)
            self.assertIn(title, (self.output / "resume.md").read_text())
            self.assertIn(title, Page(self.output / "index.html").content)

    def test_invalid_section_export_kind(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n')
        for kind, message in [("work-highlight", "role_ref"), ("typo", "typo")]:
            with self.subTest(kind=kind):
                cv = {"profile": {"name": "Alex"}, "sections": [
                    {"title": "Extras", "entries": [{"title": "Item", "kind": kind}]},
                ]}
                (site / "data/cv/en.json").write_text(json.dumps(cv))
                build = self.build(site)
                self.assertNotEqual(build.returncode, 0)
                for detail in ["data/cv/en", "Extras", "Item", message]:
                    self.assertIn(detail, build.stdout)

    def test_json_resume_optional_field_formats(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n')
        cv = {
            "profile": {"name": "Élodie", "email": "broken", "url": "relative/path", "links": [
                {"label": "Code", "url": "https://example.org/code"}, {"label": "Placeholder", "url": "#"},
            ]},
            "contact": {"email": "elodie@example.org", "website": "https://example.org/"},
            "experience": [
                {"role": "One", "start": "2024-02-29", "end": "Nå"},
                {"role": "Two", "start": "2023-02-29"},
            ],
        }
        (site / "data/cv/en.json").write_text(json.dumps(cv))
        build = self.build(site, report=True)
        self.assertEqual(build.returncode, 0, build.stdout)
        resume = json.loads((self.output / "resume.json").read_text())
        self.assertEqual(resume["basics"], {
            "name": "Élodie", "email": "elodie@example.org", "url": "https://example.org/",
            "profiles": [{"network": "Code", "url": "https://example.org/code"}],
        })
        page = Page(self.output / "index.html")
        person = page.structured_data()["mainEntity"]
        self.assertEqual(person["email"], resume["basics"]["email"])
        self.assertEqual(person["url"], resume["basics"]["url"])
        self.assertEqual(person["sameAs"], ["https://example.org/code"])
        self.assertEqual(resume["work"], [{"position": "One", "startDate": "2024-02-29"}, {"position": "Two"}])

    def test_json_resume_rejects_unrepresentable_end_date(self):
        site = self.standalone()
        cv = {"profile": {"name": "Alex"}, "experience": [{"role": "Editor", "end": "spring 2024"}]}
        (site / "data/cv/en.json").write_text(json.dumps(cv))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        self.assertIn("spring 2024", (self.output / "resume.md").read_text())
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n')
        build = self.build(site, report=True)
        self.assertNotEqual(build.returncode, 0)
        for detail in ("data/cv/en", "experience", "end", "spring 2024"):
            self.assertIn(detail, build.stdout)

    def test_custom_entry_with_toml_date_and_role_without_employer(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n')
        (site / "data/cv/en.toml").write_text(
            '[profile]\nname = "Alex"\n[[experience]]\nid = "rédaction"\nrole = "Editor"\n'
            '[[sections]]\ntitle = "Workshops"\nkind = "talk"\n[[sections.entries]]\ntitle = "Open editing"\n'
            'date = 2024-06-03\nrole_ref = "rédaction"\n', encoding="utf-8",
        )
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        resume = json.loads((self.output / "resume.json").read_text())
        self.assertEqual(resume["publications"][0]["releaseDate"], "2024-06-03")
        page = Page(self.output / "index.html")
        links = [unquote(a["href"]) for a in page.attributes("a")]
        self.assertIn("#role-rédaction", links)
        self.assertIn("role-rédaction", [a.get("id") for a in page.attributes("h3")])
        self.assertEqual([a["datetime"] for a in page.attributes("time")], ["2024-06-03"])
        entry = (self.output / "resume.md").read_text().split("### Open editing")[1]
        self.assertRegex(entry, r"(?m)^2024-06-03$")
        self.assertIn("Editor", entry)

    def test_markdown_on_separate_language_hosts(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n')
        for lang in ("en", "nb"):
            with (site / "hugo.toml").open("a") as config:
                config.write(f'[languages.{lang}]\nbaseURL = "https://{lang}.example/"\n')
            (site / f"data/cv/{lang}.json").write_text(json.dumps({"profile": {"name": f"Alex {lang}"}}))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        for lang in ("en", "nb"):
            host = self.output / lang
            home = f"https://{lang}.example/"
            self.check_export_links(host, home, True)
            self.check_profile_page(Page(host / "index.html"), home, lang, f"Alex {lang}", "https://en.example/")
            resume = json.loads((host / "resume.json").read_text())
            other = "nb" if lang == "en" else "en"
            self.assertEqual(resume["meta"]["canonical"], home + "resume.json")
            self.assertEqual(resume["meta"]["translations"], [
                {"language": other, "url": f"https://{other}.example/resume.json"}
            ])
            self.assertEqual(list(host.rglob("resume.md")), [host / "resume.md"])
            self.assertEqual((host / "resume.md").read_text(), f"# Alex {lang}\n")
            self.assertIn("/resume.md", [a["href"] for a in Page(host / "index.html").attributes("a")])

    def test_profile_without_summary(self):
        site = self.standalone()
        profile = {
            "name": "Alex Rivera",
            "links": [{"label": "Portfolio", "url": "https://alex.example/"}],
        }
        (site / "data/cv/en.json").write_text(json.dumps({"profile": profile}))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        html = self.output / "index.html"
        self.assertRegex(html.read_text(), r"<title>[^<]*Alex Rivera")
        page = Page(html)
        self.assertIn(profile["links"][0]["url"], [a["href"] for a in page.attributes("a")])
        og = {m["property"]: m["content"] for m in page.attributes("meta") if "property" in m}
        self.assertIn(profile["name"], og["og:title"])

    def test_grouped_and_single_roles(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n')
        experience = [
            {
                "company": "Northstar", "start": "2016", "end": "Present",
                "summary": "Led the press office.",
                "roles": [
                    {"role": "Press lead", "start": "2018", "end": "Present",
                     "bullets": ["Handled press inquiries.", "Trained spokespeople."]},
                    {"role": "Interim director", "start": "2019-02", "end": "2019-07",
                     "summary": "Managed the regional team alongside the press office."},
                    {"role": "Press officer", "start": "2016", "end": "2018"},
                ],
            },
            {"company": "Studio", "role": "Writer", "start": "2015"},
            {"company": "Agency", "role": "Editor", "roles": []},
        ]
        cv = {"profile": {"name": "Alex Rivera"}, "experience": experience}
        (site / "data/cv/en.json").write_text(json.dumps(cv))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        jobs = json.loads((self.output / "resume.json").read_text())["work"]
        self.assertEqual(jobs, [
            {"name": "Northstar", "position": "Press lead", "startDate": "2018",
             "highlights": ["Handled press inquiries.", "Trained spokespeople."]},
            {"name": "Northstar", "position": "Interim director", "startDate": "2019-02", "endDate": "2019-07",
             "summary": "Managed the regional team alongside the press office."},
            {"name": "Northstar", "position": "Press officer", "startDate": "2016", "endDate": "2018"},
            {"name": "Studio", "position": "Writer", "startDate": "2015"},
            {"name": "Agency", "position": "Editor"},
        ])

        page = Page(self.output / "index.html", keep_tags=("h3", "h4", "p", "ul", "li"))
        content = page.content
        self.assertEqual(content.count("Northstar"), 1)
        start = content.index("<h3>")
        end = content.index("Editor") + 1
        self.assertEqual(content[start:end], [
            "<h3>", "Northstar", "2016", "–", "Present", "<p>", "Led the press office.",
            "<h4>", "Press lead", "2018", "–", "Present",
            "<ul>", "<li>", "Handled press inquiries.", "<li>", "Trained spokespeople.",
            "<h4>", "Interim director", "Feb 2019", "–", "Jul 2019",
            "<p>", "Managed the regional team alongside the press office.",
            "<h4>", "Press officer", "2016", "–", "2018",
            "<h3>", "Studio", "<h4>", "Writer", "2015", "– Present",
            "<h3>", "Agency", "<h4>", "Editor",
        ])
        self.assertEqual([attrs["datetime"] for attrs in page.attributes("time")],
                         ["2016", "2018", "2019-02", "2019-07", "2016", "2018", "2015"])

    def test_experience_tags_keep_employer_and_role_context(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n')
        cv = {
            "profile": {"name": "Alex Rivera"},
            "experience": [
                {
                    "company": "Northstar", "summary": "Led the press office.",
                    "tags": [" Communications ", "Strategy", "", "Communications"],
                    "roles": [
                        {"role": "Press lead", "bullets": ["Trained spokespeople."],
                         "tags": ["Media [relations]", "R&D <policy>", "Strategy", "Strategy"]},
                        {"role": "Editor", "tags": ["Copy _editing_", " ", "Copy _editing_"]},
                        {"role": "Planner", "tags": []},
                    ],
                },
                {"company": "Studio", "role": "Writer", "tags": ["Features", "Interviews"]},
                {"company": "Agency", "role": "Producer", "roles": [], "tags": ["Podcasts"]},
                {"role": "Freelancer", "tags": ["Research"]},
            ],
            "skills": ["Go"],
        }
        (site / "data/cv/en.json").write_text(json.dumps(cv))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)

        page = Page(self.output / "index.html", keep_tags=("h3", "h4", "p", "ul", "li"))
        start, end = page.content.index("<h3>"), page.content.index("Research") + 1
        self.assertEqual(page.content[start:end], [
            "<h3>", "Northstar", "<p>", "Led the press office.",
            "<ul>", "<li>", "Communications", "<li>", "Strategy",
            "<h4>", "Press lead", "<ul>", "<li>", "Trained spokespeople.",
            "<ul>", "<li>", "Media [relations]", "<li>", "R&D <policy>", "<li>", "Strategy",
            "<h4>", "Editor", "<ul>", "<li>", "Copy _editing_", "<h4>", "Planner",
            "<h3>", "Studio", "<h4>", "Writer", "<ul>", "<li>", "Features", "<li>", "Interviews",
            "<h3>", "Agency", "<h4>", "Producer", "<ul>", "<li>", "Podcasts",
            "<h3>", "Freelancer", "<ul>", "<li>", "Research",
        ])
        tag_lists = [attrs for attrs in page.attributes("ul")
                     if "experience-tags" in attrs.get("class", "").split()]
        self.assertEqual(len(tag_lists), 6)
        self.assertTrue(all(attrs.get("role") == "list" for attrs in tag_lists))

        class TagScopes(HTMLParser):
            def __init__(self):
                super().__init__()
                self.divs, self.scopes = [], []

            def handle_starttag(self, tag, attrs):
                classes = dict(attrs).get("class", "").split()
                if tag == "div":
                    self.divs.append(classes)
                if tag == "ul" and "experience-tags" in classes:
                    self.scopes.append(any("role" in classes for classes in self.divs))

            def handle_endtag(self, tag):
                if tag == "div":
                    self.divs.pop()

        html = (self.output / "index.html").read_text()
        scopes = TagScopes()
        scopes.feed(html)
        self.assertEqual(scopes.scopes, [False, True, True, True, True, True])
        lists = re.findall(r'<ul\b[^>]*\bexperience-tags\b[^>]*>(.*?)</ul>', html, re.S)
        plain_lists = [" ".join(unescape(re.sub(r'<[^>]+>', '', item)).split()) for item in lists]
        self.assertEqual(plain_lists, [
            "Communications Strategy", "Media [relations] R&D <policy> Strategy", "Copy _editing_",
            "Features Interviews", "Podcasts", "Research",
        ])

        markdown = (self.output / "resume.md").read_text()
        for snippet in (
            "### Northstar\n\nLed the press office.\n\nCommunications · Strategy\n\n#### Press lead",
            "- Trained spokespeople.\n\nMedia \\[relations\\] · R&D \\<policy\\> · Strategy\n\n#### Editor",
            "#### Editor\n\nCopy \\_editing\\_\n\n#### Planner",
            "#### Writer\n\nFeatures · Interviews",
            "#### Producer\n\nPodcasts",
            "### Freelancer\n\nResearch",
            "## Skills\n\n- Go",
        ):
            self.assertIn(snippet, markdown)
        self.assertEqual(markdown.count("Communications"), 1)
        self.assertEqual(markdown.count("Podcasts"), 1)
        resume = json.loads((self.output / "resume.json").read_text())
        self.assertEqual([job.get("keywords") for job in resume["work"]], [
            ["Communications", "Strategy", "Media [relations]", "R&D <policy>"],
            ["Communications", "Strategy", "Copy _editing_"],
            ["Communications", "Strategy"], ["Features", "Interviews"], ["Podcasts"], ["Research"],
        ])
        self.assertEqual(resume["work"][0]["highlights"], ["Trained spokespeople."])
        self.assertEqual(resume["skills"], [{"name": "Go"}])

    def test_empty_experience_tags_are_omitted(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n')
        cv = {
            "profile": {"name": "Alex Rivera"},
            "experience": [
                {"company": "Northstar", "tags": [" ", "\t"], "roles": [
                    {"role": "Editor", "tags": []}, {"role": "Writer", "tags": ["", "\n"]},
                ]},
                {"company": "Studio", "role": "Producer"},
                {"company": "Agency", "role": "Reporter", "roles": [], "tags": []},
            ],
        }
        (site / "data/cv/en.json").write_text(json.dumps(cv))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        page = Page(self.output / "index.html")
        self.assertFalse(any("experience-tags" in attrs.get("class", "").split()
                             for attrs in page.attributes("ul")))
        self.assertEqual((self.output / "resume.md").read_text(),
                         "# Alex Rivera\n\n## Experience\n\n### Northstar\n\n#### Editor\n\n#### Writer"
                         "\n\n### Studio\n\n#### Producer\n\n### Agency\n\n#### Reporter\n")
        resume = json.loads((self.output / "resume.json").read_text())
        self.assertFalse(any("keywords" in job for job in resume["work"]))
        self.assertNotIn("skills", resume)

    def test_partial_work_periods_in_html_and_markdown(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[languages.en]\nweight = 1\n[languages.nb]\nweight = 2\n')
        cv = {
            "profile": {"name": "Alex"},
            "experience": [
                {"role": "Editor", "start": "2022"},
                {"role": "Writer", "end": "2022"},
                {"role": "Producer", "start": "2016", "end": "2018"},
                {"role": "Host", "start": "2020", "end": "Current"},
            ],
            "education": [{"degree": "BA", "end": "2015"}],
        }
        for lang in ("en", "nb"):
            (site / f"data/cv/{lang}.json").write_text(json.dumps(cv))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        for directory, present, until in [(self.output, "Present", "Until"), (self.output / "nb", "nå", "Til")]:
            with self.subTest(language=directory):
                markdown = (directory / "resume.md").read_text()
                page = Page(directory / "index.html")
                page_text = " ".join(page.content)
                for role, period in [("Editor", f"2022 – {present}"), ("Writer", f"{until} 2022"),
                                     ("Producer", "2016 – 2018"), ("Host", "2020 – Current"), ("BA", "2015")]:
                    self.assertIn(f"{role}\n\n{period}\n", markdown)
                    self.assertIn(f"{role} {period}", page_text)
                self.assertEqual([time["datetime"] for time in page.attributes("time")],
                                 ["2022", "2022", "2016", "2018", "2020", "2015"])

    def test_per_language_contacts_in_all_formats(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n')
        profile_email, contact_email = "profile@example.com", "contact@example.com"
        profile_url, contact_url = "https://profile.example/", "https://contact.example/"
        account = "https://social.example/alex"
        for profile, contact in [
            ({}, {"email": contact_email, "website": contact_url}),
            ({"email": profile_email, "url": profile_url}, {}),
            ({"email": profile_email, "url": profile_url}, {"email": profile_email, "website": profile_url}),
            ({"email": profile_email, "url": profile_url}, {"email": contact_email, "website": contact_url}),
        ]:
            with self.subTest(profile=profile, contact=contact):
                links = [{"label": "Account", "url": account}, {"label": "Same account", "url": account}]
                if profile and contact:
                    links.append({"label": "Portfolio", "url": profile_url})
                cv = {"profile": {"name": "Alex", "links": links, **profile}, "contact": contact}
                (site / "data/cv/en.json").write_text(json.dumps(cv))
                build = self.build(site)
                self.assertEqual(build.returncode, 0, build.stdout)
                email = profile.get("email") or contact["email"]
                url = profile.get("url") or contact["website"]
                html = self.output / "index.html"
                header = html.read_text().partition("<header>")[2].partition("</header>")[0]
                self.assertIn(f">{email}</a>", header)
                page = Page(html)
                hrefs = [a["href"] for a in page.attributes("a")]
                markdown = (self.output / "resume.md").read_text()
                expected = {account, url, f"mailto:{email}"}
                if contact:
                    expected.update((contact["website"], f"mailto:{contact['email']}"))
                for target in expected:
                    self.assertEqual(hrefs.count(target), 1, target)
                    self.assertEqual(markdown.count(f"](<{target}>)"), 1, target)
                basics = json.loads((self.output / "resume.json").read_text())["basics"]
                person = page.structured_data()["mainEntity"]
                self.assertEqual((basics["email"], basics["url"]), (email, url))
                self.assertEqual((person["email"], person["url"]), (email, url))
                profiles = list(dict.fromkeys(link["url"] for link in links))
                self.assertEqual(person["sameAs"], profiles)
                self.assertEqual([p["url"] for p in basics["profiles"]], profiles)

    def test_shared_contacts_in_all_languages_and_exports(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n[languages.en]\nweight = 1\n[languages.nb]\nweight = 2\n')
        languages = [("en", self.output, "Portfolio"), ("nb", self.output / "nb", "Portefølje")]
        personal = "https://github.com/alex"
        organization = "https://github.com/alex-studio"
        for lang, _, _ in languages:
            cv = {"profile": {
                "name": "Alex", "email": "old@legacy.example", "url": "https://legacy.example/",
                "links": [{"label": "Outdated", "url": "https://legacy.example/profile"},
                          {"label": "Studio", "url": organization}],
            }, "contact": {"email": "office@legacy.example", "website": "https://legacy.example/work"}}
            (site / f"data/cv/{lang}.json").write_text(json.dumps(cv))

        email = "alex@example.org"
        phone = "+4790000000"
        website = "https://alex.example/"
        items = [
            {"label": "Email", "url": f"mailto:{email}", "icon": "mail"},
            {"label": "Phone", "url": f"tel:{phone}"},
            {"label": "Portfolio", "labels": {"nb": "Portefølje"}, "url": website, "kind": "website"},
            {"label": "Personal GitHub", "url": personal, "icon": "brand-github", "kind": "profile"},
            {"label": "Studio GitHub", "url": organization, "icon": "brand-github"},
            {"label": "Audio", "url": "https://radio.example/", "icon": "nonexistent-icon"},
            {"label": "Oslo"},
        ]
        contact_file = site / "data/contact.yaml"
        contact_file.write_text(json.dumps({"items": items}))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        urls = [item["url"] for item in items if "url" in item]
        for lang, directory, portfolio in languages:
            with self.subTest(lang=lang):
                html = directory / "index.html"
                header = html.read_text().partition("<header>")[2].partition("</header>")[0]
                self.assertRegex(header, r'\bid=["\']?contact\b')
                self.assertIn("<ul", header)
                self.assertEqual(header.count("<svg"), 3)
                page = Page(html)
                self.assertTrue(all(svg.get("aria-hidden") == "true" for svg in page.attributes("svg")))
                links = [a for a in page.attributes("a") if a["href"] in urls]
                self.assertEqual([link["href"] for link in links], urls)
                self.assertEqual(links[2].get("data-print-address"), "alex.example/")
                self.assertEqual([link["href"] for link in links if link.get("rel") == "me"], [personal])
                markdown = (directory / "resume.md").read_text()
                self.assertNotIn("<svg", markdown)
                labels = [item.get("labels", {}).get(lang, item["label"]) for item in items]
                for content in (header, markdown):
                    positions = [content.index(label) for label in labels]
                    self.assertEqual(positions, sorted(positions))
                for url in urls:
                    self.assertIn(url, markdown)
                resume = json.loads((directory / "resume.json").read_text())
                basics = resume["basics"]
                self.assertEqual((basics["email"], basics["phone"], basics["url"]), (email, phone, website))
                self.assertEqual([profile["url"] for profile in basics["profiles"]], [personal])
                person = page.structured_data()["mainEntity"]
                self.assertEqual(person["sameAs"], [personal])
                for content in (html.read_text(), markdown, json.dumps(resume)):
                    self.assertNotIn("legacy.example", content)
                self.assertIn(portfolio, page.content)

        # Change and remove entries in the shared file while the old language files still exist.
        items[2]["url"] = "https://new.example/"
        items = [entry for entry in items if entry.get("url") != organization]
        for current in (items, []):
            contact_file.write_text(json.dumps({"items": current}))
            build = self.build(site)
            self.assertEqual(build.returncode, 0, build.stdout)
            for lang, directory, _ in languages:
                with self.subTest(lang=lang, empty=not current):
                    html = (directory / "index.html").read_text()
                    markdown = (directory / "resume.md").read_text()
                    resume = (directory / "resume.json").read_text()
                    for content in (html, markdown, resume):
                        for stale in (website, organization, "legacy.example"):
                            self.assertNotIn(stale, content)
                        if current:
                            self.assertIn("https://new.example/", content)
                    if not current:
                        self.assertNotRegex(html, r'\bid=["\']?contact\b')
                        self.assertEqual(markdown, "# Alex\n")
                        self.assertEqual(json.loads(resume)["basics"], {"name": "Alex"})

    def test_invalid_shared_contacts_identify_the_field(self):
        site = self.standalone()
        (site / "data/cv/en.json").write_text('{"profile": {"name": "Alex"}}')
        for items, field in [({"label": "Alex"}, "items"), ([{"label": "  "}], "label"),
                             ([{"label": "Home", "url": "example.org"}], "url")]:
            with self.subTest(field=field):
                (site / "data/contact.yaml").write_text(json.dumps({"items": items}))
                build = self.build(site)
                self.assertNotEqual(build.returncode, 0, build.stdout)
                self.assertIn("data/contact", build.stdout)
                self.assertIn(field, build.stdout)

    def test_incomplete_translation(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[languages.en]\nweight = 1\n[languages.nb]\nweight = 2\n')
        (site / "data/cv/en.json").write_text('{"profile": {"name": "Alex Rivera"}}')
        for data in (None, {"profile": {"name": "   "}}):
            with self.subTest(data=data):
                if data is not None:
                    (site / "data/cv/nb.json").write_text(json.dumps(data))
                build = self.build(site)
                self.assertNotEqual(build.returncode, 0, build.stdout)
                self.assertIn("data/cv/nb", build.stdout)


if __name__ == "__main__":
    unittest.main()
