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
    def __init__(self, path, keep_tags=(), *, section_id=None):
        super().__init__()
        self.elements = []
        self.content = []
        self.in_footer = False
        self.footer_links = []
        self.keep_tags = keep_tags
        self.section_id = section_id
        self.section_depth = 0
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if self.section_id:
            if tag == "section" and (self.section_depth or attrs.get("id") == self.section_id):
                self.section_depth += 1
            if not self.section_depth:
                return
        self.elements.append((tag, attrs))
        if tag == "footer":
            self.in_footer = True
        elif tag == "a" and self.in_footer:
            self.footer_links.append(attrs)
        if tag in self.keep_tags:
            self.content.append(f"<{tag}>")

    def handle_endtag(self, tag):
        if self.section_id:
            if not self.section_depth:
                return
            if tag == "section":
                self.section_depth -= 1
        if tag == "footer":
            self.in_footer = False

    def handle_data(self, data):
        if self.section_id and not self.section_depth:
            return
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

    def check_export_links(self, directory, home_url, json_enabled, *, markdown_enabled=True, pdf_enabled=True):
        page = Page(directory / "index.html")
        pdf_pages = [urljoin(home_url, a["href"]) for a in page.footer_links
                     if urlsplit(a["href"]).path.rstrip("/").rsplit("/", 1)[-1] == "pdf"]
        self.assertEqual(pdf_pages, [urljoin(home_url, "pdf/")] if pdf_enabled else [])
        self.assertEqual((directory / "pdf/index.html").is_file(), pdf_enabled)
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
            "Perl · SQL", "Feilsøking", "## Språk", "- Engelsk — Morsmål", "## Kontakt",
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
                self.assertEqual(page.attributes("html")[0].get("data-theme"), "modernresume")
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
                section_ids = [attrs.get("id") for attrs in page.attributes("section")]
                self.assertNotIn("employment-history", section_ids)
                self.assertNotIn("cv-details", section_ids)
                self.assertLess(section_ids.index("about"), section_ids.index("core-competencies"))
                self.assertLess(section_ids.index("core-competencies"), section_ids.index("experience"))
                self.assertLess(section_ids.index("experience"), section_ids.index("earlier-experience"))
                self.assertIn("application/ld+json", [s.get("type") for s in page.attributes("script")])
                self.assertIn(heading, page.content)
                reference = next(a for a in page.attributes("a") if a["href"] == "#role-initech-printers")
                self.assertIn(role, reference["aria-label"])
                markdown = (self.output / path / "resume.md").read_text(encoding="utf-8")
                self.assertIn(role, markdown.split("## " + heading)[1])
                selected, = resume["custom"]["solidresume"]["highlights"]
                self.assertEqual(len(selected["entries"]), 2)
                self.assertEqual(len(resume["work"]), 4)
                intro = resume["basics"]["custom"]["solidresume"]["intro"]
                self.assertNotEqual(intro, resume["basics"]["summary"])
                for exported in (markdown, " ".join(page.content)):
                    self.assertLess(exported.index(intro), exported.index(resume["basics"]["summary"]))
                    self.assertEqual(exported.count(selected["title"]), 1)
                    self.assertLess(exported.index(selected["title"]), exported.index(resume["work"][0]["summary"]))
                    for entry in selected["entries"]:
                        self.assertEqual(exported.count(entry["title"]), 1)
                    for job in resume["work"][:-1]:
                        self.assertIn(job["summary"], exported)
                        self.assertIn(job["highlights"][0], exported)
                    self.assertIn(resume["work"][-1]["position"], exported)
                self.assertTrue(any("selected-results" in attrs.get("class", "").split()
                                    for _, attrs in page.elements))
        for path, label in [("nb", "jan. 1999"), ("ja", "1999年1月")]:
            with self.subTest(language=path):
                page = Page(self.output / path / "index.html", section_id="experience")
                self.assertEqual(page.content.count(label), 1)
                self.assertEqual(sum(t["datetime"] == "1999-01" for t in page.attributes("time")), 1)
        en = json.loads((self.output / "resume.json").read_text())
        version = json.loads((ROOT / "tests/package.json").read_text())["devDependencies"]["@jsonresume/schema"]
        self.assertEqual(en["$schema"], f"https://cdn.jsdelivr.net/npm/@jsonresume/schema@{version}/schema.json")
        self.assertEqual(en["basics"]["label"], "Software Engineer")
        self.assertEqual(en["basics"]["image"], BASE_URL + "img/pgibbons.jpg")
        self.assertNotIn("location", en["basics"])
        self.assertEqual(en["education"], [{
            "institution": "Southwest Texas State University", "studyType": "B.Sc. in Computer Science",
            "startDate": "1993", "endDate": "1997",
        }])
        self.assertEqual(en["projects"][0], {
            "name": "TPS Cover Sheet Generator", "url": "https://example.com/tps",
            "summary": "Generates a cover sheet from the report number and department.",
        })
        self.assertEqual(en["languages"][0], {"language": "English", "fluency": "Native"})
        self.assertEqual(en["work"][0]["keywords"], ["Process Simplification", "Perl", "SQL"])
        self.assertEqual(en["work"][1]["keywords"], ["Process Simplification", "Fault diagnosis"])
        self.assertNotIn("keywords", en["work"][2])
        self.assertEqual(en["work"][-1], {"position": "Computer lab assistant", "name": "Southwest Texas State University",
                                          "startDate": "1994", "endDate": "1997-05"})
        self.assertIn({"name": "Automating reporting workflows"}, en["skills"])
        self.assertIn({"name": "Tools", "keywords": ["Perl", "SQL", "Unix shell"]}, en["skills"])

    def test_example_palette_preview(self):
        build = self.build(ROOT / "exampleSite")
        self.assertEqual(build.returncode, 0, build.stdout)
        labels = {
            "": ("Palette", "Appearance", "System", "Light", "Dark"),
            "nb": ("Palett", "Visning", "System", "Lys", "Mørk"),
            "ja": ("配色", "表示", "システム", "ライト", "ダーク"),
        }
        for path, captions in labels.items():
            with self.subTest(language=path or "en"):
                page = Page(self.output / path / "index.html")
                self.assertIn("palette-preview", [attrs.get("id") for _, attrs in page.elements])
                self.assertIn("preview-palette", [field.get("id") for field in page.attributes("fieldset")])
                self.assertIn("preview-mode", [select.get("id") for select in page.attributes("select")])
                radios = [radio.get("value") for radio in page.attributes("input")
                          if radio.get("type") == "radio" and radio.get("name") == "palette"]
                self.assertCountEqual(radios, ("petrol", "skog", "kobber", "lavendel", "mono"))
                self.assertIn("Mono", page.content)
                self.assertCountEqual([opt.get("value") for opt in page.attributes("option")],
                                      ("auto", "light", "dark"))
                for caption in captions:
                    self.assertIn(caption, page.content)

                styles = [link["href"] for link in page.attributes("link")
                          if link.get("rel") == "stylesheet" and "palette-preview" in link["href"]]
                scripts = [script["src"] for script in page.attributes("script")
                           if "palette-preview" in script.get("src", "")]
                self.assertTrue(styles, "Missing palette preview stylesheet")
                self.assertTrue(scripts, "Missing palette preview script")
                home = BASE_URL + (path + "/" if path else "")
                for resource in styles + scripts:
                    url = urljoin(home, resource)
                    self.assertTrue(url.startswith(BASE_URL), url)
                    relative = urlsplit(url).path.removeprefix(urlsplit(BASE_URL).path)
                    self.assertTrue((self.output / relative).is_file(), url)

    def test_intro_and_selected_results_with_optional_overview(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\nemploymentHistory = true\n')
        cv = {
            "profile": {"name": "Alex", "intro": "I maintain the city archives.",
                        "links": [{"label": "Portfolio", "url": "https://alex.example/"}]},
            "experience": [{"role": "Archivist", "company": "City Library", "start": "2018"}],
            "sections": [{"title": "Selected work", "placement": "highlights",
                          "entries": [{"title": "Opened the photo archive"}]}],
            "tag_sections": [{"title": "Empty group", "tags": [" "]}],
            "core_competencies": [],
        }
        (site / "data/cv/en.json").write_text(json.dumps(cv))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        page = Page(self.output / "index.html")
        section_ids = [section.get("id") for section in page.attributes("section")]
        for optional in ("about", "core-competencies", "earlier-experience"):
            self.assertNotIn(optional, section_ids)
        self.assertNotIn("Empty group", page.content)
        self.assertLess(page.content.index("Selected work"), page.content.index("Overview"))
        self.assertLess(page.content.index("Overview"), page.content.index("Details"))
        intro = cv["profile"]["intro"]
        self.assertEqual(page.descriptions(), [intro, intro])
        self.assertLess(page.content.index("Portfolio"), page.content.index("Selected work"))
        markdown = (self.output / "resume.md").read_text()
        self.assertNotIn("## About", markdown)
        self.assertLess(markdown.index("## Contact"), markdown.index("## Selected work"))
        self.assertEqual(markdown.count("- **Opened the photo archive**"), 1)
        self.assertLess(markdown.index("## Selected work"), markdown.index("## Experience"))
        resume = json.loads((self.output / "resume.json").read_text())
        self.assertEqual(resume["basics"]["summary"], intro)
        self.assertEqual(resume["custom"]["solidresume"]["highlights"], [
            {"title": "Selected work", "entries": [{"title": "Opened the photo archive"}]},
        ])
        self.assertNotIn("highlights", resume["work"][0])
        self.assertNotIn("skills", resume)

    def test_profile_employer_in_header_and_exports(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write("[params]\njsonResume = true\n")
        profile = {"name": "Alex", "role": "Editor, Local News", "company": "  City Press  ",
                   "location": "Bergen", "intro": "I report from the harbour.", "summary": "My work spans local news."}
        (site / "data/cv/en.json").write_text(json.dumps({"profile": profile}))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        html = self.output / "index.html"
        header = html.read_text().partition("<header")[2].partition("</header>")[0]
        self.assertIn("Editor, Local News", header)
        self.assertIn("City Press · Bergen", header)
        person = Page(html).structured_data()["mainEntity"]
        self.assertEqual(person["worksFor"], {"@type": "Organization", "name": "City Press"})
        self.assertEqual(person["jobTitle"], profile["role"])
        self.assertIn("Editor, Local News · City Press · Bergen", (self.output / "resume.md").read_text())
        basics = json.loads((self.output / "resume.json").read_text())["basics"]
        self.assertEqual(basics["label"], profile["role"])
        self.assertEqual(basics["custom"]["solidresume"], {"company": "City Press", "intro": profile["intro"]})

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
                self.assertIn("cv-hero", page.attributes("header")[0]["class"].split())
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

    def check_modernresume_palette(self, page, light, dark, *, palette="petrol"):
        html = page.attributes("html")[0]
        self.assertEqual(html.get("data-theme"), "modernresume")
        self.assertEqual(html.get("data-palette"), palette)
        self.assertIn("cv-hero", page.attributes("header")[0]["class"].split())
        theme_colors = {meta.get("media"): meta["content"].lower() for meta in page.attributes("meta")
                        if meta.get("name") == "theme-color"}
        self.assertEqual(theme_colors, {None: light, "(prefers-color-scheme: dark)": dark})
        sheets = [link for link in page.attributes("link") if link.get("rel") == "stylesheet"]
        css = []
        print_css = []
        for sheet in sheets:
            relative = urlsplit(urljoin(BASE_URL, sheet["href"])).path.removeprefix(urlsplit(BASE_URL).path)
            stylesheet = (self.output / relative).read_text()
            if sheet.get("media") == "print":
                print_css.append(stylesheet)
            else:
                css.append(stylesheet)
        styles = "\n".join(css)
        self.assertRegex(styles, rf":root\s*\{{[^}}]*--hero-bg:\s*{light}\b")
        self.assertRegex(styles, r":root\s*\{[^}]*--bg:\s*#fcfcfc\b")
        self.assertRegex(styles, r":root\s*\{[^}]*--fg:\s*#181818\b")
        self.assertRegex(styles, r":root\s*\{[^}]*--panel-bg:\s*#f2f2f2\b")
        self.assertRegex(styles, r"@media\s*screen\s+and\s*\(prefers-color-scheme:\s*dark\)\s*\{"
                                 rf"\s*:root\s*\{{[^}}]*--hero-bg:\s*{dark}\b")
        self.assertRegex("\n".join(print_css), r"\.cv-hero\s*\{[^}]*--hero-bg:\s*transparent\b")
        if palette == "mono":
            roles = {"bg", "fg", "muted", "accent", "border", "hero-bg", "hero-fg", "hero-muted",
                     "panel-bg", "result-heading", "result-marker"}
            gray_names = {"black", "dimgray", "gray", "darkgray", "silver", "lightgray",
                          "gainsboro", "whitesmoke", "white"}
            rules = re.findall(r":root\s*\{([^}]*--hero-bg:[^}]*)\}", styles)
            self.assertEqual(len(rules), 2)
            for rule in rules:
                values = dict(re.findall(r"--([\w-]+):\s*([^;]+)", rule))
                self.assertLessEqual(roles, values.keys())
                for role in roles:
                    color = values[role].strip().lower().replace("grey", "gray")
                    # CSS hex colors have one or two digits per channel.
                    if color not in gray_names:
                        self.assertRegex(color, r"^#([0-9a-f]{1,2})\1\1$", role)

    def test_modernresume_styles_from_module_archive(self):
        site = self.standalone(local_replace=False)
        proxy = self.package_module(site)
        with (site / "hugo.toml").open("a") as config:
            config.write(f'[module]\nproxy = "{proxy}"\n')
        (site / "data/cv/en.yaml").write_text("profile:\n  name: Alex\n")
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        page = Page(self.output / "index.html")
        self.check_modernresume_palette(page, "#286983", "#26233a")
        self.assertNotIn("palette-preview", [attrs.get("id") for _, attrs in page.elements])
        self.assertFalse(any("palette-preview" in attrs.get(key, "") for _, attrs in page.elements
                             for key in ("src", "href")))
        self.assertFalse(list(self.output.rglob("*palette-preview*")))

        sheet, = [link for link in page.attributes("link")
                  if link.get("rel") == "stylesheet" and "modernresume-" in link["href"]]
        sheet_url = urljoin(BASE_URL, sheet["href"])
        stylesheet = (self.output / sheet_url.removeprefix(BASE_URL)).read_text()
        faces = re.findall(r"@font-face\s*\{([^}]*)\}", stylesheet)
        families = []
        files = set()
        for face in faces:
            family = re.search(r"font-family:\s*([^;}]+)", face)
            source = re.search(r"url\(\s*([^)]*)\)", face)
            self.assertIsNotNone(family, face)
            self.assertIsNotNone(source, face)
            families.append(family[1].strip().strip("\"'").lower())
            font_url = urljoin(sheet_url, source[1].strip().strip("\"'"))
            self.assertTrue(font_url.startswith(BASE_URL), font_url)
            path = self.output / font_url.removeprefix(BASE_URL)
            self.assertEqual(path.read_bytes()[:4], b"wOF2", font_url)
            files.add(path)
        self.assertCountEqual(families, ["inter", "inter", "jetbrains mono", "jetbrains mono"])
        self.assertEqual(len(files), 4)

        for filename in ("radix-themes.txt", "radix-colors.txt", "rose-pine.txt", "catppuccin.txt",
                         "inter.txt", "jetbrains-mono.txt"):
            with self.subTest(license=filename):
                license_file = Path("licenses") / filename
                self.assertEqual((self.output / license_file).read_bytes(),
                                 (ROOT / "static" / license_file).read_bytes())

    def test_modernresume_palettes_in_multilingual_site(self):
        site = self.standalone()
        palettes = [
            ("en", "skog", "#203c25", "#1d3a24"),
            ("nb", "kobber", "#815e46", "#3e3128"),
            ("de", "lavendel", "#8839ef", "#313244"),
            ("sv", "petrol", "#286983", "#26233a"),
            ("da", "mono", "#202020", "#242424"),
            ("fr", "", "#286983", "#26233a"),
        ]
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\npalette = "skog"\n')
            for weight, (lang, palette, _, _) in enumerate(palettes, start=1):
                config.write(f'[languages.{lang}]\nweight = {weight}\n')
                if lang != "en":
                    config.write(f'[languages.{lang}.params]\npalette = "{palette}"\n')
                (site / f"data/cv/{lang}.yaml").write_text("profile:\n  name: Alex\n")

        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        for lang, palette, light, dark in palettes:
            with self.subTest(palette=palette):
                directory = self.output if lang == "en" else self.output / lang
                self.check_modernresume_palette(Page(directory / "index.html"), light, dark,
                                                palette=palette or "petrol")

    def test_unknown_palette_identifies_setting_and_value(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\npalette = "wrong-name"\n')
        (site / "data/cv/en.yaml").write_text("profile:\n  name: Alex\n")
        build = self.build(site)
        self.assertNotEqual(build.returncode, 0)
        self.assertIn("palette", build.stdout.lower())
        self.assertIn("wrong-name", build.stdout)

    def test_export_formats_are_enabled_independently_per_language(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write(
                '[params]\njsonResume = true\nmarkdownResume = false\nsiteDescription = "Site description"\n'
                '[languages.en]\nlocale = "en-GB"\nweight = 1\n'
                '[languages.nb]\nweight = 2\n[languages.nb.params]\njsonResume = false\nsiteDescription = "Om meg"\n'
                'markdownResume = true\n'
                '[languages.de]\nweight = 3\n[languages.de.params]\nmarkdownResume = true\n'
                'pdfResume = false\nsiteDescription = "  "\n'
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
                                        json_enabled, markdown_enabled=lang in ("nb", "de"), pdf_enabled=lang != "de")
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

    def test_localized_pdf_configurator(self):
        build = self.build(ROOT / "exampleSite")
        self.assertEqual(build.returncode, 0, build.stdout)
        directory = self.output / "nb"
        home_url = BASE_URL + "nb/"
        export_url = home_url + "pdf/"
        home = Page(directory / "index.html")
        export = Page(directory / "pdf/index.html")
        self.assertEqual(export.attributes("html")[0]["lang"], "nb")
        self.assertIn(home_url, [urljoin(export_url, a["href"]) for a in export.attributes("a")])
        self.assertFalse({export_url, home_url + "resume.md", home_url + "resume.json"} &
                         {urljoin(export_url, a["href"]) for a in export.footer_links})
        for text in ("Peter Gibbons", "Utvalgte resultater", "Tolv skrivere tilbake i bruk",
                     "Foredrag og verksteder", "Verktøy", "Unix-skall", "Metoder", "Årsaksanalyse"):
            self.assertIn(text, export.content)
        self.assertEqual(Page(directory / "pdf/index.html", section_id="experience").content,
                         Page(directory / "index.html", section_id="experience").content)
        self.assertNotIn("employment-history", [s.get("id") for s in export.attributes("section")])
        for label in ("Seksjoner", "Utseende", "Skjul profilbilde", "Skjul tagline", "Skjul kontaktinfo",
                      "Skjul stillingshenvisninger i utvalgte resultater",
                      "Skjul emneknagger i arbeidserfaring", "Skjul bunntekst", "Skriv ut / lagre PDF"):
            self.assertIn(label, export.content)
        self.assertLess(export.content.index("Anslått antall A4-sider"), export.content.index("Seksjoner"))
        self.assertIn("Utskriftsdialogen viser endelig sidetall med dine valg av marger og skalering.", export.content)
        counter = next(el for el in export.attributes("output") if el.get("id") == "pdf-page-count")
        self.assertIn(counter["aria-describedby"], [el.get("id") for el in export.attributes("p")])
        self.assertIn("javascript:window.print()", [a["href"] for a in home.attributes("a")])

        scripts = [s["src"] for s in export.attributes("script") if "src" in s]
        self.assertTrue(scripts)
        resources = scripts + [link["href"] for link in export.attributes("link") if link["rel"] == "stylesheet"]
        for resource in resources:
            url = urljoin(export_url, resource)
            self.assertTrue(url.startswith(BASE_URL), url)
            self.assertTrue((self.output / url.removeprefix(BASE_URL)).is_file(), url)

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

    def test_pdf_links_resolve_from_the_localized_cv(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[languages.en]\nweight = 1\n[languages.nb]\nweight = 2\n')
        (site / "data/cv/en.json").write_text(json.dumps({"profile": {"name": "Alex"}}))
        cv = {
            "profile": {"name": "Alex", "links": [{"label": "Portfolio", "url": "portfolio/"}]},
            "projects": [{"name": "Notes", "url": "notes/?year=2024#talks"}],
            "sections": [{"title": "Talks", "entries": [{"title": "Slides", "links": [
                {"url": "../files/slides.pdf"}, {"url": "https://example.org/recording"},
            ]}]}],
        }
        (site / "data/cv/nb.json").write_text(json.dumps(cv))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        home = BASE_URL + "nb/"
        expected = {home + "portfolio/", home + "notes/?year=2024#talks",
                    BASE_URL + "files/slides.pdf", "https://example.org/recording"}
        for view in ("", "pdf/"):
            with self.subTest(view=view):
                page = Page(self.output / "nb" / view / "index.html")
                urls = {urljoin(home + view, a["href"]) for a in page.attributes("a")}
                self.assertTrue(expected.issubset(urls), expected - urls)
                if view:
                    self.assertIn(home + view + "#pdf-preview-title", urls)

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

    def test_bold_spans_in_experience_bullets(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n')
        bullets = ["Coordinated **R&D <em>** with **two teams** on [SL18].",
                   "Plain _text_ and an unmatched **marker.",
                   "**New trams:** Led the rollout."]
        cv = {"profile": {"name": "Alex"}, "experience": [
            {"company": "Transit", "role": "Communications lead", "bullets": bullets},
        ]}
        (site / "data/cv/en.json").write_text(json.dumps(cv))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)

        html = self.output / "index.html"
        page = Page(html, section_id="experience")
        self.assertEqual(page.attributes("em"), [])
        self.assertIn("<strong>New trams:</strong> Led the rollout.", html.read_text())
        self.assertIn("Coordinated <strong>R&D <em></strong> with <strong>two teams</strong> on [SL18].",
                      unescape(html.read_text()))
        self.assertIn(bullets[1], page.content)
        markdown = (self.output / "resume.md").read_text()
        self.assertIn(r"- Coordinated **R&D \<em\>** with **two teams** on \[SL18\].", markdown)
        self.assertIn(r"- Plain \_text\_ and an unmatched \*\*marker.", markdown)
        self.assertIn("- **New trams:** Led the rollout.", markdown)
        resume = json.loads((self.output / "resume.json").read_text())
        self.assertEqual(resume["work"][0]["highlights"],
                         ["Coordinated R&D <em> with two teams on [SL18].", bullets[1],
                          "New trams: Led the rollout."])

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

    def test_optional_heading_above_grouped_roles(self):
        site = self.standalone()
        config = site / "hugo.toml"
        base = config.read_text() + '[params]\njsonResume = true\n'
        config.write_text(base)
        heading = "Positions <R&D> at Northstar"
        experience = [
            {"company": "Northstar", "roles_heading": heading, "json_resume_group": "Two roles",
             "summary": "Led communications.", "bullets": ["Established a press office."], "tags": ["Media"],
             "roles": [{"role": "Press lead"}, {"role": "Press officer"}]},
            {"company": "Journal", "roles": [{"role": "Editor"}]},
            {"company": "Agency", "roles_heading": "  ", "roles": [{"role": "Adviser"}]},
            {"company": "Studio", "roles_heading": "Unused heading", "role": "Writer"},
            {"company": "Library", "roles_heading": "Empty group", "roles": [], "role": "Archivist"},
        ]
        data = site / "data/cv/en.json"
        cv = {"profile": {"name": "Alex"}, "experience": [
            {key: value for key, value in employer.items() if key != "roles_heading"} for employer in experience
        ]}
        data.write_text(json.dumps(cv))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        baseline_json = json.loads((self.output / "resume.json").read_text())

        cv["experience"] = experience
        data.write_text(json.dumps(cv))
        levels = [(2, "Experience"), (3, "Northstar"), (4, heading), (5, "Press lead"), (5, "Press officer"),
                  (3, "Journal"), (4, "Editor"), (3, "Agency"), (4, "Adviser"), (3, "Studio"), (4, "Writer"),
                  (3, "Library"), (4, "Archivist")]
        heading_tags = tuple(f"h{level}" for level in range(1, 7))
        for overview in (False, True):
            with self.subTest(overview=overview):
                config.write_text(base + f"employmentHistory = {str(overview).lower()}\n")
                build = self.build(site)
                self.assertEqual(build.returncode, 0, build.stdout)
                html = self.output / "index.html"
                page = Page(html, keep_tags=heading_tags, section_id="experience")
                html_headings = [(tag, page.content[i + 1]) for i, tag in enumerate(page.content)
                                 if tag.strip("<>") in heading_tags]
                offset = 1 if overview else 0
                self.assertEqual(html_headings, [(f"<h{level + offset}>", title) for level, title in levels])
                self.assertNotIn(heading, Page(html, section_id="employment-history").content)

                markdown = (self.output / "resume.md").read_text()
                experience_md = markdown[markdown.index("## Experience"):]
                md_heading = r"Positions \<R&D\> at Northstar"
                self.assertEqual(re.findall(r"^(#{2,6})[ \t]*(.*?)$", experience_md, re.MULTILINE),
                                 [("#" * level, md_heading if title == heading else title) for level, title in levels])
                for unused in ("Unused heading", "Empty group"):
                    self.assertNotIn(unused, page.content)
                    self.assertNotIn(unused, experience_md)
                for detail in ("Led communications.", "Established a press office.", "Media"):
                    self.assertLess(page.content.index(detail), page.content.index(heading))
                    self.assertLess(experience_md.index(detail), experience_md.index(md_heading))
                self.assertEqual(json.loads((self.output / "resume.json").read_text()), baseline_json)

    def test_json_resume_employer_group_preserves_shared_work_and_overlapping_roles(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n[languages.en]\nweight = 1\n[languages.nb]\nweight = 2\n')
        cv = {
            "profile": {"name": "Alex Rivera"},
            "experience": [
                {"company": "Northstar", "start": "2015", "json_resume_group": "Four newsroom roles",
                 "summary": "Led the newsroom.", "bullets": ["Opened **three** desks."], "tags": ["Press"],
                 "roles": [
                     {"role": "Editor", "start": "2020"},
                     {"role": "Press officer", "start": "2016-01", "end": "2020", "id": "press-officer",
                      "summary": "Handled inquiries.", "bullets": ["Trained **speakers**."], "tags": ["Training"]},
                     {"role": "Interim R&D lead", "start": "2016-01", "end": "2017",
                      "json_resume_note": "alongside Press officer"},
                     {"role": "Reporter"},
                 ]},
                {"company": "City Press", "role": "Writer", "start": "2014", "end": "2015"},
            ],
            "sections": [{"title": "Results", "kind": "work-highlight", "entries": [
                {"title": "Opened a press office", "role_ref": "press-officer"},
            ]}],
        }
        for lang in ("en", "nb"):
            (site / f"data/cv/{lang}.json").write_text(json.dumps(cv))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)

        roles = [
            {"position": "Editor", "startDate": "2020"},
            {"id": "press-officer", "position": "Press officer", "startDate": "2016-01", "endDate": "2020",
             "summary": "Handled inquiries.", "highlights": ["Trained speakers.", "Opened a press office"],
             "keywords": ["Training"]},
            {"position": "Interim R&D lead", "startDate": "2016-01", "endDate": "2017",
             "note": "alongside Press officer"},
            {"position": "Reporter"},
        ]
        for directory, label, january, present in [
            (self.output, "Role", "Jan 2016", "Present"),
            (self.output / "nb", "Rolle", "jan. 2016", "nå"),
        ]:
            with self.subTest(language=directory):
                work = json.loads((directory / "resume.json").read_text())["work"]
                self.assertEqual(work, [
                    {"name": "Northstar", "position": "Four newsroom roles", "startDate": "2015",
                     "summary": "Led the newsroom.", "keywords": ["Press"],
                     "highlights": [
                         "Opened three desks.",
                         f"{label} · 2020 – {present} · Editor",
                         f"{label} · {january} – 2020 · Press officer",
                         f"{label} · {january} – 2017 · Interim R&D lead (alongside Press officer)",
                         f"{label} · Reporter",
                     ], "custom": {"solidresume": {"roles": roles}}},
                    {"name": "City Press", "position": "Writer", "startDate": "2014", "endDate": "2015"},
                ])

    def test_json_resume_group_requires_readable_headings(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n')
        for heading, title, invalid_field in [
            ("  ", "Editor", "json_resume_group"),
            (True, "Editor", "json_resume_group"),
            ("Editorial roles", "  ", "roles[0].role"),
        ]:
            with self.subTest(heading=heading, title=title):
                employer = {"company": "City Press", "json_resume_group": heading, "roles": [{"role": title}]}
                cv = {"profile": {"name": "Alex Rivera"}, "experience": [employer]}
                (site / "data/cv/en.json").write_text(json.dumps(cv))
                build = self.build(site)
                self.assertNotEqual(build.returncode, 0, build.stdout)
                self.assertIn(f"data/cv/en.experience[0].{invalid_field}", build.stdout)

    def test_employment_history_uses_role_data_without_changing_exports(self):
        site = self.standalone()
        config_path = site / "hugo.toml"
        base_config = config_path.read_text()
        cv = {
            "profile": {"name": "Alex Rivera", "summary": "Profile introduction."},
            "experience": [
                {
                    "company": "Northstar", "start": "1990", "end": "1999",
                    "summary": "Employer description.", "tags": ["Employer tag"],
                    "roles": [
                        {"role": "Press lead", "id": "press-lead", "start": "2018",
                         "summary": "Role description.", "bullets": ["Role achievement."],
                         "tags": ["Role tag"]},
                        {"role": "Interim director", "start": "2019-02", "end": "2019-07"},
                        {"role": "Undated adviser"},
                    ],
                },
                {"company": "Studio", "role": "Writer", "start": "2021-02-03", "end": "2023-05"},
                {"company": "Agency", "role": "Editor", "roles": [], "end": "2015"},
                {"role": "Freelancer", "start": "2022", "end": "Current"},
            ],
            "education": [{"school": "College", "degree": "BA", "start": "2010", "end": "2013"}],
            "projects": [{"name": "Style guide", "summary": "Project description."}],
            "sections": [{"title": "Talks", "entries": [{"title": "Open editing", "summary": "A practical session."}]}],
            "skills": ["Editing"],
            "spoken_languages": [{"name": "English", "level": "Native"}],
        }
        for lang in ("en", "nb"):
            (site / f"data/cv/{lang}.json").write_text(json.dumps(cv))
        exports = {}
        for enabled in (False, True):
            # Omit the setting on the first build to verify that this remains opt-in.
            config_path.write_text(base_config + '[params]\njsonResume = true\nprintVersion = true\n'
                                   + ('employmentHistory = true\n' if enabled else '')
                                   + '[languages.en]\nweight = 1\n[languages.nb]\nweight = 2\n')
            build = self.build(site)
            self.assertEqual(build.returncode, 0, build.stdout)
            for lang, directory, overview, details, experience, present in [
                ("en", self.output, "Overview", "Details", "Experience", "Present"),
                ("nb", self.output / "nb", "Oversikt", "Detaljer", "Erfaring", "nå"),
            ]:
                with self.subTest(language=lang, enabled=enabled):
                    html = directory / "index.html"
                    page = Page(html)
                    history = Page(html, keep_tags=("li",), section_id="employment-history")
                    experience_page = Page(html, section_id="experience")
                    self.assertEqual(experience_page.content[0], experience)
                    for extension in ("md", "json"):
                        current = (directory / f"resume.{extension}").read_bytes()
                        if enabled:
                            self.assertEqual(current, exports[lang, extension])
                        else:
                            exports[lang, extension] = current
                    if not enabled:
                        self.assertEqual(history.elements, [])
                        self.assertEqual(Page(html, section_id="cv-details").elements, [])
                        continue

                    section_ids = [attrs.get("id") for attrs in page.attributes("section")]
                    self.assertEqual(section_ids[:4], ["about", "employment-history", "cv-details", "experience"])
                    self.assertEqual(history.content[0], overview)
                    detail_page = Page(html, section_id="cv-details")
                    self.assertEqual(detail_page.content[0], details)
                    detail_sections = [attrs.get("id") for attrs in detail_page.attributes("section")]
                    self.assertIn("Profile introduction.", Page(html, section_id="about").content)
                    self.assertNotIn("about", detail_sections)
                    for section in ("experience", "education", "projects", "skills", "languages"):
                        self.assertIn(section, detail_sections)
                    for text in ("Employer description.", "Role description.",
                                 "Role achievement.", "Project description.", "Open editing", "Editing"):
                        self.assertIn(text, detail_page.content)
                    self.assertNotIn("Alex Rivera", detail_page.content)
                    self.assertIn("javascript:window.print()", [a["href"] for a in detail_page.attributes("a")])
                    self.assertEqual(len(detail_page.attributes("h2")), 1)
                    headings = Page(html, keep_tags=("h3", "h4", "h5"), section_id="cv-details").content
                    for heading, tag in ((experience, "h3"), ("Northstar", "h4"), ("Press lead", "h5"),
                                         ("Freelancer", "h4"), ("Talks", "h3"), ("Open editing", "h4")):
                        self.assertEqual(headings[headings.index(heading) - 1], f"<{tag}>")
                    self.assertEqual(len(history.attributes("li")), 6)
                    rows = " ".join(history.content).split("<li>")[1:]
                    for row, values in zip(rows, [
                        ("Northstar", "Press lead", "2018", present),
                        ("Northstar", "Interim director", "2019", "2019"),
                        ("Northstar", "Undated adviser", "—", "—"),
                        ("Studio", "Writer", "2021", "2023"),
                        ("Agency", "Editor", "—", "2015"),
                        ("Freelancer", "2022", "Current"),
                    ]):
                        offset = 0
                        for value in values:
                            self.assertIn(value, row[offset:])
                            offset = row.index(value, offset) + len(value)
                    self.assertEqual([attrs["datetime"] for attrs in history.attributes("time")],
                                     ["2018", "2019-02", "2019-07", "2021-02-03", "2023-05",
                                      "2015", "2022"])
                    history_text = " ".join(history.content)
                    for omitted in ("Employer description.", "Employer tag", "Role description.",
                                    "Role achievement.", "Role tag", "1990", "1999"):
                        self.assertNotIn(omitted, history_text)
                    self.assertNotIn(present, rows[2])
                    self.assertNotIn(present, rows[4])
                    ids = [attrs["id"] for _, attrs in page.elements if "id" in attrs]
                    self.assertEqual(len(ids), len(set(ids)))
                    self.assertEqual(ids.count("role-press-lead"), 1)
                    self.assertFalse(history.attributes("script"))

    def test_employment_history_respects_language_override_and_empty_experience(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\nemploymentHistory = true\n'
                         '[languages.en]\nweight = 1\n[languages.en.params]\nemploymentHistory = false\n'
                         '[languages.nb]\nweight = 2\n')
        cv = {"profile": {"name": "Alex"}, "experience": [{"company": "Studio", "role": "Writer"}]}
        (site / "data/cv/en.json").write_text(json.dumps(cv))
        for experience in (None, [], cv["experience"]):
            with self.subTest(experience=experience):
                nb = {"profile": {"name": "Alex"}}
                if experience is not None:
                    nb["experience"] = experience
                (site / "data/cv/nb.json").write_text(json.dumps(nb))
                build = self.build(site)
                self.assertEqual(build.returncode, 0, build.stdout)
                self.assertEqual(Page(self.output / "index.html", section_id="employment-history").elements, [])
                self.assertEqual(Page(self.output / "index.html", section_id="experience").content[0], "Experience")
                history = Page(self.output / "nb/index.html", section_id="employment-history")
                details = Page(self.output / "nb/index.html", section_id="cv-details")
                if experience:
                    self.assertEqual(history.content[0], "Oversikt")
                    self.assertEqual(details.content[0], "Detaljer")
                    self.assertEqual(Page(self.output / "nb/index.html", section_id="experience").content[0], "Erfaring")
                    self.assertEqual(len(history.attributes("li")), 1)
                else:
                    self.assertEqual(history.elements, [])
                    self.assertEqual(details.elements, [])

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

    def test_employment_date_format(self):
        site = self.standalone()
        config = site / "hugo.toml"
        base = config.read_text() + '[params]\nemploymentHistory = true\njsonResume = true\n'
        cv = {
            "profile": {"name": "Alex"},
            "experience": [{"company": "Northstar", "start": "2018-01", "json_resume_group": "Newsroom",
                            "roles": [{"role": "Editor", "start": "2020-02-29", "end": "2022-05"}]}],
            "earlier_experience": [{"role": "Writer", "start": "2015", "end": "2017-09"}],
            "education": [{"degree": "BA", "end": "2014-06"}],
        }
        (site / "data/cv/en.json").write_text(json.dumps(cv))
        for setting in (None, "month-year", "year"):
            with self.subTest(setting=setting):
                config.write_text(base + (f'employmentDateFormat = "{setting}"\n' if setting else ''))
                build = self.build(site)
                self.assertEqual(build.returncode, 0, build.stdout)
                year_only = setting == "year"
                employer = ("2018-01", "2018" if year_only else "Jan 2018")
                role_dates = [("2020-02-29", "2020" if year_only else "Feb 2020"),
                              ("2022-05", "2022" if year_only else "May 2022")]
                earlier = [("2015", "2015"), ("2017-09", "2017" if year_only else "Sep 2017")]
                for section, expected in [("experience", [employer, *role_dates]),
                                          ("employment-history", role_dates), ("earlier-experience", earlier),
                                          ("education", [("2014-06", "Jun 2014")])]:
                    page = Page(self.output / "index.html", keep_tags=("time",), section_id=section)
                    labels = [label for tag, label in zip(page.content, page.content[1:]) if tag == "<time>"]
                    self.assertEqual(labels, [label for _, label in expected], section)
                    self.assertEqual([t["datetime"] for t in page.attributes("time")],
                                     [date for date, _ in expected], section)

                markdown = (self.output / "resume.md").read_text()
                self.assertIn("2020-02-29 – 2022-05", markdown)
                group = json.loads((self.output / "resume.json").read_text())["work"][0]
                self.assertEqual(group["custom"]["solidresume"]["roles"][0]["startDate"], "2020-02-29")
                self.assertEqual(group["highlights"], ["Role · Feb 29, 2020 – May 2022 · Editor"])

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
                header = html.read_text().partition("<header")[2].partition("</header>")[0]
                self.assertIn(f">{email}<", header)
                page = Page(html)
                hrefs = [a["href"] for a in page.attributes("a")]
                markdown = (self.output / "resume.md").read_text()
                expected = {account, url, f"mailto:{email}"}
                if contact:
                    expected.update((contact["website"], f"mailto:{contact['email']}"))
                for target in expected:
                    self.assertIn(target, header)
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
                header = html.read_text().partition("<header")[2].partition("</header>")[0]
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
