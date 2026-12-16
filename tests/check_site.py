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
FIXTURE = ROOT / "tests/fixtures"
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
        self.in_main = False
        self.main_content = []
        self.in_header = False
        self.header_links = []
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
        if tag == "main":
            self.in_main = True
        elif tag == "header":
            self.in_header = True
        elif tag == "a" and self.in_header:
            self.header_links.append(attrs)
        elif tag == "footer":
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
        if tag == "main":
            self.in_main = False
        elif tag == "header":
            self.in_header = False
        elif tag == "footer":
            self.in_footer = False

    def handle_data(self, data):
        if self.section_id and not self.section_depth:
            return
        if data.strip():
            self.content.append(data.strip())
            if self.in_main:
                self.main_content.append(data.strip())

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
            "--minify", "--cleanDestinationDir",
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

    def check_direct_print(self, page, page_url, enabled):
        self.assertFalse(any(urlsplit(a["href"]).scheme == "javascript" for a in page.attributes("a")))
        buttons = [b for b in page.attributes("button") if b.get("id") == "print-cv"]
        scripts = [urljoin(page_url, s["src"]) for s in page.attributes("script")
                   if Path(urlsplit(s.get("src", "")).path).name.startswith("print.")]
        self.assertEqual(len(buttons), int(enabled))
        self.assertEqual(len(scripts), int(enabled))
        if enabled:
            self.assertIn("hidden", buttons[0])
            self.assertTrue(scripts[0].startswith(BASE_URL), scripts[0])
            self.assertTrue((self.output / scripts[0].removeprefix(BASE_URL)).is_file(), scripts[0])

    def check_color_mode_toggle(self, page, enabled):
        buttons = [b for b in page.attributes("button") if b.get("id") == "color-mode-toggle"]
        scripts = [s for s in page.attributes("script") if Path(s.get("src", "")).name.startswith("color-mode.")]
        self.assertEqual(len(buttons), int(enabled))
        self.assertEqual(len(scripts), int(enabled))
        if enabled:
            button, script = buttons[0], scripts[0]
            self.assertIn("hidden", button)
            self.assertEqual(button.get("type"), "button")
            self.assertTrue(button.get("data-light") and button.get("data-dark"))
            self.assertNotEqual(button["data-light"], button["data-dark"])
            if page.attributes("html")[0]["lang"] == "nb":
                self.assertEqual(button["data-light"], "Bytt til lys modus")
                self.assertEqual(button["data-dark"], "Bytt til mørk modus")
            self.assertTrue(script.get("integrity"))
            self.assertEqual(script.get("data-site"), urlsplit(BASE_URL).path)
            self.assertNotIn("defer", script)
            self.assertNotIn("async", script)
            tags = [tag for tag, _ in page.elements]
            self.assertLess(page.elements.index(("script", script)), tags.index("body"))
            self.assertIn(("button", button), page.elements[tags.index("header"):tags.index("h1")])

    def check_export_links(self, directory, home_url, json_enabled, *, markdown_enabled=True,
                           pdf_enabled=True, print_enabled=False):
        page = Page(directory / "index.html")
        self.check_direct_print(page, home_url, print_enabled)
        expected_pdf = [urljoin(home_url, "pdf/")] if pdf_enabled else []
        self.assertNotIn(urljoin(home_url, "pdf/"), [urljoin(home_url, a["href"]) for a in page.header_links])
        pdf_pages = [urljoin(home_url, a["href"]) for a in page.footer_links
                     if urlsplit(a["href"]).path.rstrip("/").rsplit("/", 1)[-1] == "pdf"]
        self.assertEqual(pdf_pages, expected_pdf)
        self.assertEqual((directory / "pdf/index.html").is_file(), pdf_enabled)
        for filename, mime, enabled in [("resume.md", "text/markdown", markdown_enabled),
                                        ("resume.json", "application/json", json_enabled)]:
            with self.subTest(export=filename):
                expected = [urljoin(home_url, filename)] if enabled else []
                alternates = [link["href"] for link in page.attributes("link")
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

    def test_multilingual_fixture(self):
        build = self.build(FIXTURE)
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
        for path, heading, role, customize, print_cv in [
            ("", "Talks and workshops", "Chair, Anti-Printer-Jam Working Group",
             "Customize PDF", "Print full CV"),
            ("nb", "Foredrag og verksteder", "Leder for arbeidsgruppen mot papirstopp",
             "Tilpass PDF", "Skriv ut hele CV-en"),
            ("ja", "講演・ワークショップ", "プリンタ紙詰まり対策ワーキンググループ座長",
             "PDFをカスタマイズ", "履歴書全体を印刷"),
        ]:
            with self.subTest(language=path):
                page = Page(self.output / path / "index.html")
                self.assertEqual(page.attributes("html")[0].get("data-theme"), "modernresume")
                home = urljoin(BASE_URL, path + "/" if path else "")
                self.check_export_links(self.output / path, home, True, print_enabled=True)
                self.check_color_mode_toggle(page, True)
                self.assertEqual(page.content.count(customize), 1)
                self.assertEqual(page.content.count(print_cv), 1)
                resume = json.loads((self.output / path / "resume.json").read_text())
                name = "ピーター・ギボンズ" if path == "ja" else "Peter Gibbons"
                self.assertEqual(resume["basics"]["name"], name)
                self.check_profile_page(page, home, path or "en", name, BASE_URL)
                self.assertEqual(page.descriptions(), ["Software Engineer · Austin — I automate reporting."] * 2)
                self.assertEqual(resume["meta"]["canonical"], home + "resume.json")
                self.assertEqual(resume["meta"]["source"], home)
                self.assertEqual(resume["meta"]["language"], path or "en")
                self.assertIn(role, [job["position"] for job in resume["work"]])
                section_ids = [attrs.get("id") for attrs in page.attributes("section")]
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
                self.assertIn(name, page.main_content)
                self.assertIn("peter.gibbons@example.com", page.main_content)
                self.assertIn("Perl", page.main_content)
                self.assertNotIn("Hugo", page.main_content)
                self.assertNotIn(customize, page.main_content)
                self.assertEqual(len(page.attributes("main")), 1)
                self.assertEqual(page.attributes("article")[0]["aria-labelledby"], page.attributes("h1")[0]["id"])
                jobs = [job.get("custom", {}).get("solidresume", {}) for job in resume["work"]]
                self.assertEqual(jobs[1], {"id": "initech-printers", "employerId": "initech"})
                self.assertEqual(jobs[2], {"id": "initrode-developer"})
                for entry in selected["entries"]:
                    self.assertTrue(any(entry["role_ref"] in job.values() for job in jobs))
                for exported in (markdown, " ".join(page.main_content)):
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
        self.assertEqual(en["basics"]["image"], BASE_URL + "favicon.svg")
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

    def test_checked_out_example(self):
        # The published example can be replaced with a fork's own CV and languages.
        build = self.build(ROOT / "exampleSite")
        self.assertEqual(build.returncode, 0, build.stdout)
        homes = []
        for path in self.output.rglob("index.html"):
            page = Page(path)
            if any(script.get("type") == "application/ld+json" for script in page.attributes("script")):
                homes.append((path, page))
        self.assertTrue(homes, "Expected a CV home page")
        for path, page in homes:
            with self.subTest(path=path.relative_to(self.output)):
                self.assertTrue(page.structured_data()["mainEntity"]["name"].strip())
                if (ROOT / "exampleSite/layouts/partials/palette-preview.html").is_file():
                    self.check_palette_preview(page)

    def check_palette_preview(self, page):
        labels = {"en": "Palette", "nb": "Palett", "ja": "配色"}
        lang = page.attributes("html")[0]["lang"]
        if lang in labels:
            self.assertIn(labels[lang], page.content)
        self.assertIn("palette-preview", [attrs.get("id") for _, attrs in page.elements])
        self.assertIn("preview-palette", [field.get("id") for field in page.attributes("fieldset")])
        self.assertNotIn("preview-mode", [select.get("id") for select in page.attributes("select")])
        radios = [radio.get("value") for radio in page.attributes("input")
                  if radio.get("type") == "radio" and radio.get("name") == "palette"]
        self.assertCountEqual(radios, ("petrol", "skog", "kobber", "lavendel", "mono"))
        self.assertIn("Mono", page.content)

        styles = [link["href"] for link in page.attributes("link")
                  if link.get("rel") == "stylesheet" and "palette-preview" in link["href"]]
        scripts = [script["src"] for script in page.attributes("script")
                   if "palette-preview" in script.get("src", "")]
        self.assertTrue(styles, "Missing palette preview stylesheet")
        self.assertTrue(scripts, "Missing palette preview script")
        home = page.structured_data()["url"]
        for resource in styles + scripts:
            url = urljoin(home, resource)
            self.assertTrue(url.startswith(BASE_URL), url)
            relative = urlsplit(url).path.removeprefix(urlsplit(BASE_URL).path)
            self.assertTrue((self.output / relative).is_file(), url)

    def test_obsolete_settings_leave_production_exports_unchanged(self):
        site = self.standalone()
        config = site / "hugo.toml"
        with config.open("a") as settings:
            settings.write(
                '[params]\npalette = "skog"\njsonResume = true\n'
                '[languages.en]\nweight = 1\n[languages.nb]\nweight = 2\n'
            )
        for lang in ("en", "nb"):
            (site / f"data/cv/{lang}.json").write_text(json.dumps({
                "profile": {"name": f"Alex {lang}"}, "experience": [{"role": "Editor", "start": "2020"}],
            }))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        files = ("index.html", "pdf/index.html", "resume.md", "resume.json")
        expected = {folder / name: (folder / name).read_bytes()
                    for folder in (self.output, self.output / "nb") for name in files}
        with config.open("a") as settings:
            settings.write(
                '[params.themes]\ndefault = "radix"\n'
                '[languages.nb.params]\nemploymentHistory = false\n'
                '[languages.en.params]\nemploymentHistory = true\n'
            )
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        for path, content in expected.items():
            with self.subTest(path=path.relative_to(self.output)):
                self.assertEqual(path.read_bytes(), content)

    def test_intro_and_selected_results_without_summary(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n')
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
        page = Page(self.output / "index.html", keep_tags=("h2",))
        headings = [title for tag, title in zip(page.content, page.content[1:]) if tag == "<h2>"]
        self.assertEqual(headings, ["Selected work", "Experience"])
        self.assertNotIn("Empty group", page.content)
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

    def test_profile_metadata_uses_only_public_cv_fields(self):
        site = self.standalone()
        config = site / "hugo.toml"
        config.write_text(config.read_text() + '[params]\njsonResume = true\n[params.author]\nimage = "/img/me.jpg"\n')
        cv = {
            "profile": {"name": "Alex & Kim", "role": "R&D lead", "location": "Oslo",
                        "intro": "I build tools.", "summary": "I work on </script> & HTML.",
                        "private_note": "Private draft"},
            "core_competencies": ["Automation", "Go"],
            "tag_sections": [{"title": "Tools", "tags": ["Go", "SQL"]}],
            "skills": ["SQL", "Teaching"],
            "spoken_languages": [{"name": "English", "level": "Native"}, {"name": "English"}, {"name": "  "}],
            "education": [{"school": "North College"}, {"school": "North College"}, {"degree": "BA"}],
        }
        (site / "data/cv/en.json").write_text(json.dumps(cv))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        html = self.output / "index.html"
        page = Page(html)
        title = "Alex & Kim – R&D lead | CV"
        self.assertIn(title, page.content)
        self.assertEqual(page.descriptions(), ["R&D lead · Oslo — I build tools."] * 2)
        meta = {m.get("property", m.get("name")): m.get("content") for m in page.attributes("meta")}
        self.assertEqual(meta["og:title"], title)
        self.assertEqual(meta["og:url"], BASE_URL)
        person = page.structured_data()["mainEntity"]
        self.assertEqual(person["description"], cv["profile"]["summary"])
        self.assertEqual(person["knowsAbout"], ["Automation", "Go", "SQL", "Teaching"])
        self.assertEqual(person["knowsLanguage"], ["English"])
        self.assertEqual(person["alumniOf"], [{"@type": "EducationalOrganization", "name": "North College"}])
        basics = json.loads((self.output / "resume.json").read_text())["basics"]
        for image in (meta["og:image"], meta["twitter:image"], person["image"], basics["image"]):
            self.assertEqual(image, BASE_URL + "img/me.jpg")
        self.assertNotIn("Private draft", html.read_text())
        self.assertFalse((self.output / "llms.txt").exists())
        self.assertNotIn("dateModified", page.structured_data())
        self.assertIsNone(ElementTree.parse(self.output / "sitemap.xml").find(".//{*}lastmod"))
        self.assertFalse(any(a.get("hreflang") == "x-default" for a in page.attributes("link")))
        pdf = Page(self.output / "pdf/index.html")
        self.assertIn({"name": "robots", "content": "noindex"}, pdf.attributes("meta"))
        self.assertFalse(any(s.get("type") == "application/ld+json" for s in pdf.attributes("script")))

    def test_language_specific_updates_and_discovery(self):
        site = self.standalone()
        config = site / "hugo.toml"
        config.write_text('enableRobotsTXT = true\ndefaultContentLanguage = "nb"\n' + config.read_text() +
                          '[outputs]\nhome = ["HTML", "LLMs"]\n[params]\njsonResume = true\n'
                          '[languages.en]\nweight = 1\nlocale = "en-GB"\n[languages.en.params]\njsonResume = false\n'
                          '[languages.nb]\nweight = 2\n')
        (site / "data/cv/nb.yaml").write_text("profile:\n  name: Alex\n  updated: 2024-02-29\n")
        (site / "data/cv/en.yaml").write_text("profile:\n  name: Alex\n")
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        self.assertIn(f"Sitemap: {BASE_URL}sitemap.xml", (self.output / "robots.txt").read_text().splitlines())
        index = ElementTree.parse(self.output / "sitemap.xml")
        self.assertCountEqual([node.text for node in index.findall(".//{*}loc")],
                              [BASE_URL + lang + "/sitemap.xml" for lang in ("en", "nb")])
        alternates = {"nb": BASE_URL, "en-GB": BASE_URL + "en/", "x-default": BASE_URL}
        for lang, directory, updated in [("nb", self.output, "2024-02-29"), ("en", self.output / "en", None)]:
            page = Page(directory / "index.html")
            self.assertEqual(page.structured_data().get("dateModified"), updated)
            self.assertEqual([m["content"] for m in page.attributes("meta") if m.get("name") == "dcterms.modified"],
                             [updated] if updated else [])
            self.assertEqual({a["hreflang"]: a["href"] for a in page.attributes("link") if "hreflang" in a},
                             alternates)
            sitemap = ElementTree.parse(self.output / lang / "sitemap.xml")
            entry, = sitemap.findall("{*}url")
            self.assertEqual(entry.findtext("{*}loc"), page.structured_data()["url"])
            self.assertEqual(entry.findtext("{*}lastmod"), updated)
            self.assertEqual({a.get("hreflang"): a.get("href") for a in entry.findall("{*}link")}, alternates)
            llms = (directory / "llms.txt").read_text()
            self.assertTrue(llms.startswith("# Alex\n"))
            self.assertCountEqual(re.findall(r"\]\(([^)]+)\)", llms),
                                  [BASE_URL + path for path in ("", "resume.md", "resume.json", "en/", "en/resume.md")])
        self.assertIn("· nb · Oppdatert 2024-02-29", (self.output / "resume.md").read_text())
        self.assertTrue((self.output / "en/resume.md").read_text().endswith("· en-GB\n"))
        meta = json.loads((self.output / "resume.json").read_text())["meta"]
        self.assertEqual(meta["lastModified"], "2024-02-29")

    def test_update_rejects_incomplete_or_invalid_days(self):
        site = self.standalone()
        for date in ("2025-02-29", "2024-01", "yesterday", "0000-01-01"):
            with self.subTest(date=date):
                (site / "data/cv/en.json").write_text(json.dumps({"profile": {"name": "Alex", "updated": date}}))
                build = self.build(site)
                self.assertNotEqual(build.returncode, 0)
                self.assertIn("data/cv/en.profile.updated", build.stdout)

    def test_custom_section_anchors(self):
        site = self.standalone()
        cv = {
            "profile": {"name": "Alex"},
            "sections": [{"title": "News!", "entries": [{"title": "First"}]},
                         {"title": "News", "entries": [{"title": "Second"}]},
                         {"title": "講演", "entries": [{"title": "Third"}]}],
            "tag_sections": [{"id": "news", "title": "Latest news", "tags": ["Broadcasting"]}],
        }
        data = site / "data/cv/en.json"
        data.write_text(json.dumps(cv))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        for path in ("index.html", "pdf/index.html"):
            ids = [section["id"] for section in Page(self.output / path).attributes("section")
                   if "section" in section.get("class", "").split()]
            self.assertEqual(ids, ["section-news-2", "section-news-3", "section-講演", "section-news"])
        for anchor, message in [("news", "duplicate section id"), ("two words", "invalid section id")]:
            cv["sections"][0]["id"] = anchor
            data.write_text(json.dumps(cv))
            build = self.build(site)
            self.assertNotEqual(build.returncode, 0)
            self.assertIn(message, build.stdout)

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
                self.assertEqual(alternates, {"en": BASE_URL, "nb": BASE_URL + "nb/", "x-default": BASE_URL})
                nav = {urljoin(BASE_URL + path, a["href"]) for a in page.attributes("a")}
                if lang == "en":
                    self.assertEqual((html.parent / "resume.md").read_text(),
                                     f"# Alex en\n\n[Online CV](<{BASE_URL}>) · en\n")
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

    def test_setup_skill_examples(self):
        skill = ROOT / "skills/solidresume-setup"
        if not skill.is_dir():
            self.skipTest("This checkout omits the optional setup skill")
        guide = (skill / "references/cv-content.md").read_text(encoding="utf-8")
        cv, contacts = re.findall(r"^```yaml\n(.*?)^```$", guide, re.M | re.S)
        site = self.standalone()
        (site / "data/cv/en.yaml").write_text(cv, encoding="utf-8")
        (site / "data/contact.yaml").write_text(contacts, encoding="utf-8")
        with (site / "hugo.toml").open("a") as config:
            config.write("[params]\njsonResume = true\n")
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        self.check_export_links(self.output, BASE_URL, True)

        page = Page(self.output / "index.html")
        resume = json.loads((self.output / "resume.json").read_text())
        self.assertIn("mailto:" + resume["basics"]["email"], [a["href"] for a in page.header_links])
        result = resume["custom"]["solidresume"]["highlights"][0]["entries"][0]
        self.assertIn(result["title"], resume["work"][0]["highlights"])
        anchor = "role-" + result["role_ref"]
        self.assertIn("#" + anchor, [a["href"] for a in page.attributes("a")])
        self.assertIn(anchor, [attrs.get("id") for _, attrs in page.elements])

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
        for mode, color in (("light", light), ("dark", dark)):
            selector = rf':root\[data-color-mode="?{mode}"?\]\s*\{{'
            self.assertRegex(styles, selector + rf"[^}}]*--hero-bg:\s*{color}\b")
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
        self.check_modernresume_palette(page, "#286983", "#123a4a")
        self.check_color_mode_toggle(page, True)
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
            ("sv", "petrol", "#286983", "#123a4a"),
            ("da", "mono", "#202020", "#242424"),
            ("fr", "", "#286983", "#123a4a"),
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

    def test_petrol_palette_overrides(self):
        site = self.standalone()
        (site / "data/cv/en.yaml").write_text("profile:\n  name: Alex\n")
        palette = Path("data/modernresume_palettes/petrol.yaml")
        colors = (ROOT / palette).read_text().replace("#286983", "#124578").replace("#123a4a", "#342178")
        (site / palette).parent.mkdir()
        (site / palette).write_text(colors)
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        self.check_modernresume_palette(Page(self.output / "index.html"), "#124578", "#342178")

        # Older sites can override a single color at the original path.
        (site / "data/themes").mkdir()
        legacy = site / "data/themes/modernresume.yaml"
        legacy.write_text('tokens:\n  hero_bg: "#476921"\n')
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        self.check_modernresume_palette(Page(self.output / "index.html"), "#476921", "#342178")
        (site / palette).unlink()
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        self.check_modernresume_palette(Page(self.output / "index.html"), "#476921", "#123a4a")

    def test_unknown_palette_identifies_setting_and_value(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\npalette = "wrong-name"\n')
        (site / "data/cv/en.yaml").write_text("profile:\n  name: Alex\n")
        build = self.build(site)
        self.assertNotEqual(build.returncode, 0)
        self.assertIn("palette", build.stdout.lower())
        self.assertIn("wrong-name", build.stdout)

    def test_color_mode_toggle_without_languages_or_pdf(self):
        site = self.standalone()
        (site / "data/cv/en.yaml").write_text("profile:\n  name: Alex\n")
        config = site / "hugo.toml"
        base = config.read_text() + "[params]\npdfResume = false\n"
        for enabled, setting in [(True, ""), (False, "showColorModeToggle = false\n")]:
            with self.subTest(enabled=enabled):
                config.write_text(base + setting)
                build = self.build(site)
                self.assertEqual(build.returncode, 0, build.stdout)
                page = Page(self.output / "index.html")
                self.check_color_mode_toggle(page, enabled)
                tools = [a for a in page.attributes("div") if "cv-tools" in a.get("class", "").split()]
                self.assertEqual(len(tools), int(enabled))

    def test_text_flags_respect_language_overrides(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write(
                '[params]\npdfResume = "false"\nmarkdownResume = "false"\njsonResume = "false"\n'
                'printVersion = "false"\njsonResumeReport = "false"\nshowColorModeToggle = "true"\n'
                '[languages.en]\nweight = 1\n[languages.nb]\nweight = 2\n[languages.nb.params]\n'
                'pdfResume = "true"\nmarkdownResume = "true"\njsonResume = "true"\nprintVersion = "true"\n'
                'showColorModeToggle = "false"\n'
            )
        # JSON-only warnings must stay off when the corresponding setting is "false".
        (site / "data/cv/en.json").write_text(json.dumps({"profile": {"name": "Alex", "email": "invalid"}}))
        (site / "data/cv/nb.json").write_text(json.dumps({
            "profile": {"name": "Alex"},
            "sections": [{"title": "Extras", "entries": [{"title": "Unmapped"}]}],
        }))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        self.check_export_links(self.output, BASE_URL, False, markdown_enabled=False, pdf_enabled=False)
        self.check_export_links(self.output / "nb", BASE_URL + "nb/", True, print_enabled=True)
        self.check_color_mode_toggle(Page(self.output / "index.html"), True)
        nb = Page(self.output / "nb/index.html")
        self.check_color_mode_toggle(nb, False)
        self.assertIn(BASE_URL, [a["href"] for a in nb.header_links])
        self.assertNotIn("cv-exports", (self.output / "index.html").read_text())

    def test_flags_from_environment(self):
        from unittest.mock import patch

        site = self.standalone()
        (site / "data/cv/en.yaml").write_text("profile:\n  name: Alex\n")
        with patch.dict(os.environ, {
            "HUGO_PARAMS_PDFRESUME": "false", "HUGO_PARAMS_MARKDOWNRESUME": "false",
            "HUGO_PARAMS_JSONRESUME": "true", "HUGO_PARAMS_PRINTVERSION": "true",
            "HUGO_PARAMS_SHOWCOLORMODETOGGLE": "false",
        }):
            build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        self.check_export_links(self.output, BASE_URL, True, markdown_enabled=False, pdf_enabled=False,
                                print_enabled=True)
        self.check_color_mode_toggle(Page(self.output / "index.html"), False)

    def test_invalid_flags_identify_parameter_and_language(self):
        site = self.standalone()
        for lang in ("en", "nb"):
            (site / f"data/cv/{lang}.yaml").write_text("profile:\n  name: Alex\n")
        config = site / "hugo.toml"
        base = config.read_text() + "[languages.en]\nweight = 1\n[languages.nb]\nweight = 2\n[languages.nb.params]\n"
        for name, value in (("pdfResume", '"no"'), ("markdownResume", '""'), ("jsonResume", 1),
                            ("printVersion", 0), ("jsonResumeReport", '["true"]'), ("showColorModeToggle", '"no"')):
            with self.subTest(parameter=name):
                config.write_text(base + f"{name} = {value}\n")
                build = self.build(site)
                self.assertNotEqual(build.returncode, 0, build.stdout)
                self.assertIn(f'params.{name} for language "nb" must be true or false', build.stdout)

    def test_rebuild_removes_disabled_exports(self):
        site = self.standalone()
        config = site / "hugo.toml"
        base = config.read_text() + "[params]\n"
        (site / "data/cv/en.yaml").write_text("profile:\n  name: Alex\n")
        config.write_text(base + "jsonResume = true\n")
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        self.check_export_links(self.output, BASE_URL, True)
        config.write_text(base + "pdfResume = false\nmarkdownResume = false\njsonResume = false\n")
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        self.check_export_links(self.output, BASE_URL, False, markdown_enabled=False, pdf_enabled=False)

    def test_export_formats_are_enabled_independently_per_language(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write(
                '[params]\njsonResume = true\nmarkdownResume = false\nsiteDescription = "Site description"\n'
                '[languages.en]\nlocale = "en-GB"\nweight = 1\n'
                '[languages.nb]\nweight = 2\n[languages.nb.params]\njsonResume = false\nsiteDescription = "Om meg"\n'
                'markdownResume = true\n'
                '[languages.de]\nweight = 3\n[languages.de.params]\nmarkdownResume = true\n'
                'pdfResume = false\nprintVersion = true\nsiteDescription = "  "\n'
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
                self.check_export_links(directory, BASE_URL + path, json_enabled,
                                        markdown_enabled=lang in ("nb", "de"),
                                        pdf_enabled=lang != "de", print_enabled=lang == "de")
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
        build = self.build(FIXTURE)
        self.assertEqual(build.returncode, 0, build.stdout)
        directory = self.output / "nb"
        home_url = BASE_URL + "nb/"
        export_url = home_url + "pdf/"
        export = Page(directory / "pdf/index.html")
        self.assertEqual(export.attributes("html")[0]["lang"], "nb")
        back = next(a for a in export.attributes("a") if "pdf-back" in a.get("class", "").split())
        self.assertEqual(urljoin(export_url, back["href"]), home_url)
        self.assertEqual(back.get("aria-keyshortcuts"), "Escape")
        self.assertFalse({export_url, home_url + "resume.md", home_url + "resume.json"} &
                         {urljoin(export_url, a["href"]) for a in export.header_links + export.footer_links})
        self.check_color_mode_toggle(export, False)
        self.check_direct_print(export, export_url, False)
        for text in ("Peter Gibbons", "Utvalgte resultater", "Tolv skrivere tilbake i bruk",
                     "Foredrag og verksteder", "Verktøy", "Unix-skall", "Metoder", "Årsaksanalyse"):
            self.assertIn(text, export.content)
        self.assertEqual(Page(directory / "pdf/index.html", section_id="experience").content,
                         Page(directory / "index.html", section_id="experience").content)
        for label in ("Seksjoner", "Andre detaljer", "Profilbilde", "Kort introduksjon under navnet",
                      "Kontaktinformasjon", "Stillinger og arbeidsgivere i utvalgte resultater",
                      "Emneknagger i arbeidserfaring", "Bunntekst", "Tilbakestill", "Skriv ut / lagre PDF",
                      "Anslått antall A4-sider", "Endelige sideskift avhenger av marger og skalering.",
                      "Bruk nettleserens utskriftsfunksjon for å lagre hele CV-en som PDF."):
            self.assertIn(label, export.content)
        options, = [attrs for _, attrs in export.elements if attrs.get("id") == "pdf-options"]
        self.assertIn("hidden", options)
        groups = [el.get("id") for el in export.attributes("details")]
        for group in ("pdf-sections", "pdf-details"):
            self.assertEqual(groups.count(group), 1)
        includes = [el for el in export.attributes("input") if "data-include" in el]
        self.assertEqual(len(includes), 6)
        for el in includes:
            self.assertEqual(el.get("type"), "checkbox")
            self.assertIn("checked", el)
        buttons = [el.get("id") for el in export.attributes("button")]
        for action in ("pdf-reset", "pdf-print", "pdf-toggle"):
            self.assertEqual(buttons.count(action), 1)
        self.assertIn("pdf-preview-title", [attrs.get("id") for _, attrs in export.elements])
        counter = next(el for el in export.attributes("output") if el.get("id") == "pdf-page-count")
        self.assertEqual(counter["aria-describedby"], "pdf-count-hint")
        self.assertIn(counter["aria-describedby"], [el.get("id") for el in export.attributes("p")])

        scripts = [s["src"] for s in export.attributes("script") if "src" in s]
        self.assertEqual(sum("pdf-export" in src for src in scripts), 1)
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
        markdown = (self.output / "nb/resume.md").read_text()
        self.assertEqual(set(re.findall(r"\]\(<([^>]+)>\)", markdown)), expected | {home})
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
                {"company": "Studio", "role": "Editor", "id": "studio-editor", "roles": []},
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
        self.assertTrue(all(heading["class"] == "role-title" for heading in headings))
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

    def test_employer_reference_with_separate_json_roles(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n[languages.nb]\nweight = 1\n')
        company = "Nord & Sør [Media]"
        result = {"title": "Åpnet arkivet", "role_ref": "sør.media"}
        cv = {
            "profile": {"name": "Alex"},
            "experience": [{"company": company, "id": "sør.media",
                            "roles": [{"role": "Redaktør"}, {"role": "Journalist"}]}],
            "sections": [{"title": "Utvalgte resultater", "placement": "highlights",
                          "kind": "work-highlight", "entries": [result]}],
        }
        (site / "data/cv/nb.json").write_text(json.dumps(cv))
        build = self.build(site, report=True)
        self.assertEqual(build.returncode, 0, build.stdout)
        self.assertIn("json_resume_group", build.stdout)
        page = Page(self.output / "index.html")
        self.assertTrue(any("role-references" in s.get("src", "") for s in page.attributes("script")))
        link, = [a for a in page.attributes("a") if unquote(a["href"]) == "#role-sør.media"]
        self.assertEqual(link["aria-label"], f"Åpnet arkivet — Gå til arbeidserfaring hos {company}")
        self.assertEqual(link["data-role-hint"], company)
        target, = [(tag, attrs) for tag, attrs in page.elements if attrs.get("id") == "role-sør.media"]
        self.assertEqual(target[0], "h3")
        self.assertEqual(target[1]["class"], "employer-title")
        self.assertEqual(target[1]["tabindex"], "-1")
        self.assertIn(f"Hos {company}", Page(self.output / "pdf/index.html").content)
        self.assertIn("- **Åpnet arkivet**  \n  Hos Nord & Sør \\[Media\\]", (self.output / "resume.md").read_text())
        resume = json.loads((self.output / "resume.json").read_text())
        self.assertEqual(resume["custom"]["solidresume"]["highlights"][0]["entries"], [result])
        self.assertEqual(resume["work"], [
            {"name": company, "position": role, "custom": {"solidresume": {"employerId": "sør.media"}}}
            for role in ("Redaktør", "Journalist")
        ])

    def test_employer_ids_share_validation_with_role_ids(self):
        site = self.standalone()
        group = {"company": "Studio", "id": "studio", "roles": [{"role": "Editor"}]}
        for experience, message in [
            ([{**group, "roles": [{"id": "studio", "role": "Editor"}]}], "duplicate role id"),
            ([group, {"id": "studio", "role": "Reporter"}], "duplicate role id"),
            ([group, {**group, "company": "Press"}], "duplicate role id"),
            ([{**group, "id": "bad id"}], "invalid role id"),
            ([{**group, "id": 42}], "invalid role id"),
            ([{**group, "roles": {"first": {"role": "Editor"}}}], "needs a roles list"),
            ([{**group, "company": "  "}], "non-empty company name"),
            ([{"id": "studio", "roles": group["roles"]}], "non-empty company name"),
        ]:
            with self.subTest(experience=experience):
                cv = {"profile": {"name": "Alex"}, "experience": experience}
                (site / "data/cv/en.json").write_text(json.dumps(cv))
                build = self.build(site)
                self.assertNotEqual(build.returncode, 0, build.stdout)
                self.assertIn("data/cv/en", build.stdout)
                self.assertIn(message, build.stdout)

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

    def test_json_resume_highlights_only_export_public_fields(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n')
        links = [{"label": "Recording", "url": "https://example.org/talk"},
                 {"url": "https://example.org/slides"}]
        talk = {"title": "Open archives", "kind": "talk", "date": "2024-06", "context": "City Library",
                "summary": "Opening the collection to readers.", "role_ref": "editor", "links": links}
        result = {"title": "Digitized the archive", "role_ref": "editor"}
        cv = {
            "profile": {"name": "Alex"},
            "experience": [{"role": "Editor", "id": "editor"}],
            "sections": [{
                "title": "Selected results", "kind": "work-highlight", "placement": "highlights",
                "internal_note": "Private section notes",
                "entries": [
                    {**talk, "internal_note": "Private speaker notes",
                     "links": [{**link, "source": {"note": "Private link notes"}} for link in links]},
                    {**result, "reviewer": "Private reviewer"},
                ],
            }],
        }
        (site / "data/cv/en.json").write_text(json.dumps(cv))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        resume = json.loads((self.output / "resume.json").read_text())
        self.assertEqual(resume["custom"]["solidresume"]["highlights"], [
            {"title": "Selected results", "kind": "work-highlight", "entries": [talk, result]},
        ])
        self.assertNotIn("Private", json.dumps(resume))
        self.assertEqual(resume["publications"][0]["url"], links[0]["url"])
        self.assertEqual(resume["work"][0]["highlights"], [result["title"]])

    def test_json_resume_section_kinds(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n')
        article = {
            "title": "Field notes", "context": "The Weekly", "date": "2022-06-03",
            "summary": "A report from Austin.", "role_ref": "editor",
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

    def test_assets_on_separate_language_hosts(self):
        site = self.standalone()
        homes = {"en": "https://en.example/english/", "nb": "https://nb.example/norsk/"}
        cv = {
            "profile": {"name": "Alex"},
            "experience": [{"id": "editor", "role": "Editor"}],
            "sections": [{"title": "Results", "entries": [{"title": "New edition", "role_ref": "editor"}]}],
        }
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\nprintVersion = true\n')
            for lang, home in homes.items():
                config.write(f'[languages.{lang}]\nbaseURL = "{home}"\n')
                (site / f"data/cv/{lang}.json").write_text(json.dumps(cv))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)

        for lang, home in homes.items():
            host = self.output / lang
            for view in ("", "pdf/"):
                with self.subTest(language=lang, view=view):
                    page = Page(host / view / "index.html")
                    sheets = [link["href"] for link in page.attributes("link") if link["rel"] == "stylesheet"]
                    scripts = [script["src"] for script in page.attributes("script") if "src" in script]
                    self.assertTrue(sheets)
                    self.assertCountEqual([Path(src).name.split(".")[0] for src in scripts],
                                          ["pdf-export"] if view else ["color-mode", "pdf-return", "print", "role-references"])
                    fonts = set()
                    for src in sheets + scripts:
                        url = urljoin(home + view, src)
                        self.assertTrue(url.startswith(home), url)
                        asset = host / url.removeprefix(home)
                        self.assertTrue(asset.is_file(), url)
                        if src in sheets:
                            for raw in re.findall(r"url\(\s*([^)]*\.woff2[\"']?)\s*\)", asset.read_text()):
                                fonts.add(urljoin(url, raw.strip("\"'")))
                    self.assertEqual(len(fonts), 4)
                    for url in fonts:
                        self.assertTrue(url.startswith(home + "fonts/"), url)
                        self.assertEqual((host / url.removeprefix(home)).read_bytes()[:4], b"wOF2", url)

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
            label = "Online CV" if lang == "en" else "CV på nett"
            self.assertEqual((host / "resume.md").read_text(), f"# Alex {lang}\n\n[{label}](<{home}>) · {lang}\n")
            self.assertEqual(resume["meta"]["source"], home)
            self.assertIn("/resume.md", [a["href"] for a in Page(host / "index.html").attributes("a")])

    def test_core_competencies_across_formats(self):
        site = self.standalone()
        config = site / "hugo.toml"
        settings = config.read_text() + "[params]\njsonResume = true\n"
        labels = ["Reporting", "R&D"]
        with_icons = [{"label": " Reporting ", "icon": " report "}, {"label": "R&D", "icon": "book"},
                      {"label": " "}, "Reporting"]
        for items, icons, minified in [
            ([" Reporting ", "R&D", "", "Reporting"], False, True),
            ([{"label": "Reporting"}, {"label": "R&D", "icon": " "}], False, True),
            (with_icons, True, True),
            (with_icons, True, False),
        ]:
            with self.subTest(items=items, minified=minified):
                config.write_text(settings + ("" if minified else "[minify]\ndisableHTML = true\n"))
                cv = {"profile": {"name": "Alex"}, "core_competencies": items}
                (site / "data/cv/en.json").write_text(json.dumps(cv))
                build = self.build(site)
                self.assertEqual(build.returncode, 0, build.stdout)
                for view in ("index.html", "pdf/index.html"):
                    path = self.output / view
                    section = Page(path, section_id="core-competencies")
                    self.assertEqual(section.content, ["Core competencies", *labels])
                    listing = section.attributes("ul")[0]
                    self.assertEqual(listing.get("role"), "list")
                    classes = listing["class"].split()
                    self.assertIn("competency-list", classes)
                    show_icons = icons and view == "index.html"
                    self.assertEqual("competency-list--icons" in classes, show_icons)
                    self.assertEqual(len(section.attributes("svg")), len(labels) if show_icons else 0)
                    for svg in section.attributes("svg"):
                        self.assertEqual(svg.get("aria-hidden"), "true")
                    body = re.search(r'<ul\b[^>]*\bcompetency-list\b[^>]*>(.*?)</ul>', path.read_text(), re.S)
                    text = unescape(re.sub(r'<[^>]+>', '', body[1]))
                    self.assertEqual(" ".join(text.split()), "Reporting R&D")
                person = Page(self.output / "index.html").structured_data()["mainEntity"]
                self.assertEqual(person["knowsAbout"], labels)
                self.assertIn("## Core competencies\n\nReporting · R&D\n", (self.output / "resume.md").read_text())
                resume = json.loads((self.output / "resume.json").read_text())
                self.assertEqual(resume["skills"], [{"name": label} for label in labels])

    def test_core_competency_icon_fallback(self):
        site = self.standalone()
        for item, reason in [
            ("Research", "Research"),
            ({"label": "Research", "icon": "missing-icon"}, "missing-icon"),
        ]:
            with self.subTest(item=item):
                cv = {"profile": {"name": "Alex"},
                      "core_competencies": [{"label": "Reporting", "icon": "report"}, item]}
                (site / "data/cv/en.json").write_text(json.dumps(cv))
                build = self.build(site, report=True)
                self.assertEqual(build.returncode, 0, build.stdout)
                warnings = [line for line in build.stdout.splitlines() if "core_competencies" in line]
                self.assertEqual(len(warnings), 1, build.stdout)
                self.assertIn("data/cv/en", warnings[0])
                self.assertIn(reason, warnings[0])
                section = Page(self.output / "index.html", section_id="core-competencies")
                self.assertEqual(section.content, ["Core competencies", "Reporting", "Research"])
                self.assertNotIn("competency-list--icons", section.attributes("ul")[0]["class"].split())
                self.assertFalse(section.attributes("svg"))

    def test_invalid_core_competencies(self):
        site = self.standalone()
        for items, field in [
            ("Reporting", "core_competencies"), ([42], "core_competencies[0]"),
            ([{"icon": "report"}], "core_competencies[0].label"),
            ([{"label": False}], "core_competencies[0].label"),
            ([{"label": "Reporting", "icon": 42}], "core_competencies[0].icon"),
        ]:
            with self.subTest(items=items):
                cv = {"profile": {"name": "Alex"}, "core_competencies": items}
                (site / "data/cv/en.json").write_text(json.dumps(cv))
                build = self.build(site)
                self.assertNotEqual(build.returncode, 0, build.stdout)
                self.assertIn(f"data/cv/en.{field}", build.stdout)

    def test_blank_summary_and_standalone_skills_across_formats(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n')
        profile = {"name": "Alex", "intro": "I build tools.", "summary": " \t\n "}
        for values, expected in [(["  Go ", "SQL", "", "Go", " SQL ", "  "], ["Go", "SQL"]),
                                 (["", "  "], [])]:
            with self.subTest(skills=values):
                (site / "data/cv/en.json").write_text(json.dumps({"profile": profile, "skills": values}))
                build = self.build(site)
                self.assertEqual(build.returncode, 0, build.stdout)
                for view in ("index.html", "pdf/index.html"):
                    path = self.output / view
                    ids = [section.get("id") for section in Page(path).attributes("section")]
                    self.assertNotIn("about", ids)
                    self.assertEqual("skills" in ids, bool(expected))
                    self.assertEqual(Page(path, section_id="skills").content, ["Skills", *expected] if expected else [])
                markdown = (self.output / "resume.md").read_text()
                self.assertNotIn("## About", markdown)
                self.assertEqual("## Skills" in markdown, bool(expected))
                self.assertEqual([line[2:] for line in markdown.splitlines() if line.startswith("- ")], expected)
                resume = json.loads((self.output / "resume.json").read_text())
                self.assertEqual(resume["basics"]["summary"], profile["intro"])
                self.assertEqual(resume.get("skills", []), [{"name": skill} for skill in expected])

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
        bullets = ["Coordinated **R&D <em>** with **two teams** on [TPS].",
                   "Plain _text_ and an unmatched **marker.",
                   "**TPS reports:** Automated cover sheets."]
        cv = {"profile": {"name": "Peter Gibbons"}, "experience": [
            {"company": "Initech", "role": "Software Engineer", "bullets": bullets},
        ]}
        (site / "data/cv/en.json").write_text(json.dumps(cv))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)

        html = self.output / "index.html"
        page = Page(html, section_id="experience")
        self.assertEqual(page.attributes("em"), [])
        self.assertIn("<strong>TPS reports:</strong> Automated cover sheets.", html.read_text())
        self.assertIn("Coordinated <strong>R&D <em></strong> with <strong>two teams</strong> on [TPS].",
                      unescape(html.read_text()))
        self.assertIn(bullets[1], page.content)
        markdown = (self.output / "resume.md").read_text()
        self.assertIn(r"- Coordinated **R&D \<em\>** with **two teams** on \[TPS\].", markdown)
        self.assertIn(r"- Plain \_text\_ and an unmatched \*\*marker.", markdown)
        self.assertIn("- **TPS reports:** Automated cover sheets.", markdown)
        resume = json.loads((self.output / "resume.json").read_text())
        self.assertEqual(resume["work"][0]["highlights"],
                         ["Coordinated R&D <em> with two teams on [TPS].", bullets[1],
                          "TPS reports: Automated cover sheets."])

    def test_grouped_and_single_roles(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n')
        experience = [
            {
                "company": "Initech", "start": "1997", "end": "Present",
                "summary": "Maintained the reporting system.",
                "roles": [
                    {"role": "Software Engineer", "start": "1999", "end": "Present",
                     "bullets": ["Tested year-end payroll.", "Automated cover sheets."]},
                    {"role": "Printer working group chair", "start": "2000-01", "end": "2000-06",
                     "summary": "Investigated paper jams alongside the engineering role."},
                    {"role": "Support Engineer", "start": "1997", "end": "1999"},
                ],
            },
            {"company": "Initrode", "role": "Junior Developer", "start": "1996"},
            {"company": "Computer lab", "role": "Lab assistant", "roles": []},
        ]
        cv = {"profile": {"name": "Peter Gibbons"}, "experience": experience}
        (site / "data/cv/en.json").write_text(json.dumps(cv))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        jobs = json.loads((self.output / "resume.json").read_text())["work"]
        self.assertEqual(jobs, [
            {"name": "Initech", "position": "Software Engineer", "startDate": "1999",
             "highlights": ["Tested year-end payroll.", "Automated cover sheets."]},
            {"name": "Initech", "position": "Printer working group chair", "startDate": "2000-01", "endDate": "2000-06",
             "summary": "Investigated paper jams alongside the engineering role."},
            {"name": "Initech", "position": "Support Engineer", "startDate": "1997", "endDate": "1999"},
            {"name": "Initrode", "position": "Junior Developer", "startDate": "1996"},
            {"name": "Computer lab", "position": "Lab assistant"},
        ])

        page = Page(self.output / "index.html", keep_tags=("h3", "h4", "p", "ul", "li"))
        content = page.content
        self.assertEqual(content.count("Initech"), 1)
        start = content.index("<h3>")
        end = content.index("Lab assistant") + 1
        self.assertEqual(content[start:end], [
            "<h3>", "Initech", "1997", "–", "Present", "<p>", "Maintained the reporting system.",
            "<h4>", "Software Engineer", "1999", "–", "Present",
            "<ul>", "<li>", "Tested year-end payroll.", "<li>", "Automated cover sheets.",
            "<h4>", "Printer working group chair", "Jan 2000", "–", "Jun 2000",
            "<p>", "Investigated paper jams alongside the engineering role.",
            "<h4>", "Support Engineer", "1997", "–", "1999",
            "<h3>", "Initrode", "<h4>", "Junior Developer", "1996", "– Present",
            "<h3>", "Computer lab", "<h4>", "Lab assistant",
        ])
        self.assertEqual([attrs["datetime"] for attrs in page.attributes("time")],
                         ["1997", "1999", "2000-01", "2000-06", "1997", "1999", "1996"])

    def test_optional_heading_above_grouped_roles(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n')
        heading = "Positions <R&D> at Initech"
        experience = [
            {"company": "Initech", "roles_heading": heading, "json_resume_group": "Two roles",
             "summary": "Maintained the reporting system.", "bullets": ["Automated the TPS cover sheet."], "tags": ["Automation"],
             "roles": [{"role": "Software Engineer"}, {"role": "Printer Technician"}]},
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
        levels = [(2, "Experience"), (3, "Initech"), (4, heading), (5, "Software Engineer"), (5, "Printer Technician"),
                  (3, "Journal"), (4, "Editor"), (3, "Agency"), (4, "Adviser"), (3, "Studio"), (4, "Writer"),
                  (3, "Library"), (4, "Archivist")]
        heading_tags = tuple(f"h{level}" for level in range(1, 7))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        html = self.output / "index.html"
        page = Page(html, keep_tags=heading_tags, section_id="experience")
        html_headings = [(tag, page.content[i + 1]) for i, tag in enumerate(page.content)
                         if tag.strip("<>") in heading_tags]
        self.assertEqual(html_headings, [(f"<h{level}>", title) for level, title in levels])

        markdown = (self.output / "resume.md").read_text()
        experience_md = markdown[markdown.index("## Experience"):]
        md_heading = r"Positions \<R&D\> at Initech"
        self.assertEqual(re.findall(r"^(#{2,6})[ \t]*(.*?)$", experience_md, re.MULTILINE),
                         [("#" * level, md_heading if title == heading else title) for level, title in levels])
        for unused in ("Unused heading", "Empty group"):
            self.assertNotIn(unused, page.content)
            self.assertNotIn(unused, experience_md)
        for detail in ("Maintained the reporting system.", "Automated the TPS cover sheet.", "Automation"):
            self.assertLess(page.content.index(detail), page.content.index(heading))
            self.assertLess(experience_md.index(detail), experience_md.index(md_heading))
        self.assertEqual(json.loads((self.output / "resume.json").read_text()), baseline_json)

    def test_json_resume_employer_group_preserves_shared_work_and_overlapping_roles(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n[languages.en]\nweight = 1\n[languages.nb]\nweight = 2\n')
        cv = {
            "profile": {"name": "Peter Gibbons"},
            "experience": [
                {"company": "Initech", "id": "initech", "start": "1998", "json_resume_group": "Four technical roles",
                 "summary": "Maintained the reporting system.",
                 "bullets": ["Updated **three** servers."], "tags": ["Reporting"],
                 "roles": [
                     {"role": "Senior Engineer", "start": "2001"},
                     {"role": "Software Engineer", "start": "1999-01", "end": "2001", "id": "software-engineer",
                      "summary": "Maintained payroll.", "bullets": ["Tested **batch jobs**."], "tags": ["Testing"]},
                     {"role": "Printer R&D lead", "start": "1999-01", "end": "2000",
                      "json_resume_note": "alongside Software Engineer"},
                     {"role": "Support Engineer"},
                 ]},
                {"company": "Initrode", "role": "Junior Developer", "start": "1997", "end": "1998"},
            ],
            "sections": [{"title": "Results", "kind": "work-highlight", "entries": [
                {"title": "Reduced costs", "summary": "Across four teams.", "role_ref": "initech"},
                {"title": "Automated cover sheets", "role_ref": "software-engineer"},
            ]}],
        }
        for lang in ("en", "nb"):
            (site / f"data/cv/{lang}.json").write_text(json.dumps(cv))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)

        roles = [
            {"position": "Senior Engineer", "startDate": "2001"},
            {"id": "software-engineer", "position": "Software Engineer", "startDate": "1999-01", "endDate": "2001",
             "summary": "Maintained payroll.", "highlights": ["Tested batch jobs.", "Automated cover sheets"],
             "keywords": ["Testing"]},
            {"position": "Printer R&D lead", "startDate": "1999-01", "endDate": "2000",
             "note": "alongside Software Engineer"},
            {"position": "Support Engineer"},
        ]
        for directory, label, january, present in [
            (self.output, "Role", "Jan 1999", "Present"),
            (self.output / "nb", "Rolle", "jan. 1999", "nå"),
        ]:
            with self.subTest(language=directory):
                work = json.loads((directory / "resume.json").read_text())["work"]
                self.assertEqual(work, [
                    {"name": "Initech", "position": "Four technical roles", "startDate": "1998",
                     "summary": "Maintained the reporting system.", "keywords": ["Reporting"],
                     "highlights": [
                         "Updated three servers.",
                         "Reduced costs – Across four teams.",
                         f"{label} · 2001 – {present} · Senior Engineer",
                         f"{label} · {january} – 2001 · Software Engineer",
                         f"{label} · {january} – 2000 · Printer R&D lead (alongside Software Engineer)",
                         f"{label} · Support Engineer",
                     ], "custom": {"solidresume": {"roles": roles, "employerId": "initech"}}},
                    {"name": "Initrode", "position": "Junior Developer", "startDate": "1997", "endDate": "1998"},
                ])

    def test_json_resume_group_requires_a_nonempty_roles_list(self):
        site = self.standalone()
        config = site / "hugo.toml"
        base = config.read_text()
        for roles in ({}, {"roles": []}):
            with self.subTest(roles=roles):
                employer = {"company": "City Press", "role": "Editor", "json_resume_group": "Newsroom", **roles}
                cv = {"profile": {"name": "Alex"}, "experience": [employer]}
                (site / "data/cv/en.json").write_text(json.dumps(cv))
                config.write_text(base)
                build = self.build(site)
                self.assertEqual(build.returncode, 0, build.stdout)
                config.write_text(base + '[params]\njsonResume = true\n')
                build = self.build(site)
                self.assertNotEqual(build.returncode, 0, build.stdout)
                self.assertIn("data/cv/en.experience[0].json_resume_group", build.stdout)
                self.assertIn("non-empty roles list", build.stdout)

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

    def test_experience_tags_keep_employer_and_role_context(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n')
        cv = {
            "profile": {"name": "Alex Rivera"},
            "experience": [
                {
                    "company": "Initech", "summary": "Maintained the reporting system.",
                    "tags": [" Automation ", "SQL", "", "Automation"],
                    "roles": [
                        {"role": "Software Engineer", "bullets": ["Tested year-end payroll."],
                         "tags": ["Perl [scripts]", "R&D <printers>", "SQL", "SQL"]},
                        {"role": "Printer Technician", "tags": ["Fault _diagnosis_", " ", "Fault _diagnosis_"]},
                        {"role": "Support Engineer", "tags": []},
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
            "<h3>", "Initech", "<p>", "Maintained the reporting system.",
            "<ul>", "<li>", "Automation", "<li>", "SQL",
            "<h4>", "Software Engineer", "<ul>", "<li>", "Tested year-end payroll.",
            "<ul>", "<li>", "Perl [scripts]", "<li>", "R&D <printers>", "<li>", "SQL",
            "<h4>", "Printer Technician", "<ul>", "<li>", "Fault _diagnosis_", "<h4>", "Support Engineer",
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
            "Automation SQL", "Perl [scripts] R&D <printers> SQL", "Fault _diagnosis_",
            "Features Interviews", "Podcasts", "Research",
        ])

        markdown = (self.output / "resume.md").read_text()
        for snippet in (
            "### Initech\n\nMaintained the reporting system.\n\nAutomation · SQL\n\n#### Software Engineer",
            "- Tested year-end payroll.\n\nPerl \\[scripts\\] · R&D \\<printers\\> · SQL\n\n#### Printer Technician",
            "#### Printer Technician\n\nFault \\_diagnosis\\_\n\n#### Support Engineer",
            "#### Writer\n\nFeatures · Interviews",
            "#### Producer\n\nPodcasts",
            "### Freelancer\n\nResearch",
            "## Skills\n\n- Go",
        ):
            self.assertIn(snippet, markdown)
        self.assertEqual(markdown.count("Automation"), 1)
        self.assertEqual(markdown.count("Podcasts"), 1)
        resume = json.loads((self.output / "resume.json").read_text())
        self.assertEqual([job.get("keywords") for job in resume["work"]], [
            ["Automation", "SQL", "Perl [scripts]", "R&D <printers>"],
            ["Automation", "SQL", "Fault _diagnosis_"],
            ["Automation", "SQL"], ["Features", "Interviews"], ["Podcasts"], ["Research"],
        ])
        self.assertEqual(resume["work"][0]["highlights"], ["Tested year-end payroll."])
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
                         "\n\n### Studio\n\n#### Producer\n\n### Agency\n\n#### Reporter\n"
                         f"\n[Online CV](<{BASE_URL}>) · en\n")
        resume = json.loads((self.output / "resume.json").read_text())
        self.assertFalse(any("keywords" in job for job in resume["work"]))
        self.assertNotIn("skills", resume)

    def test_json_resume_accepts_localized_present_dates(self):
        site = self.standalone()
        languages = sorted(path.stem for path in (ROOT / "i18n").glob("*.toml"))
        languages.append("en-gb")
        (site / "i18n").mkdir()
        (site / "i18n/en-gb.toml").write_text('[work_period_present]\nother = "Still in post"\n')
        cv = {"profile": {"name": "Alex"}, "experience": [{"role": "Editor", "start": "2020-02"}]}
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n')
            for lang in languages:
                config.write(f'[languages.{lang}]\n')
                (site / f"data/cv/{lang}.json").write_text(json.dumps(cv))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)

        # Round-trip the label Hugo actually renders for each language.
        for lang in languages:
            directory = self.output if lang == "en" else self.output / lang
            markdown = (directory / "resume.md").read_text()
            label = markdown.split("2020-02 – ", 1)[1].splitlines()[0]
            self.assertTrue(label.strip(), lang)
            if lang == "en-gb":
                self.assertEqual(label, "Still in post")
            cv["experience"][0]["end"] = f"  {label.upper()}  "
            (site / f"data/cv/{lang}.json").write_text(json.dumps(cv))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        for lang in languages:
            directory = self.output if lang == "en" else self.output / lang
            resume = json.loads((directory / "resume.json").read_text())
            self.assertEqual(resume["work"], [{"position": "Editor", "startDate": "2020-02"}], lang)

    def test_invalid_employment_date_format_without_experience(self):
        site = self.standalone()
        config = site / "hugo.toml"
        base = config.read_text() + '[languages.en]\n[languages.nb]\n[languages.nb.params]\n'
        for lang in ("en", "nb"):
            (site / f"data/cv/{lang}.json").write_text('{"profile":{"name":"Alex"}}')
        for value in ('"day"', '"   "', 'false', '["year"]'):
            with self.subTest(value=value):
                config.write_text(base + f'employmentDateFormat = {value}\n')
                build = self.build(site)
                self.assertNotEqual(build.returncode, 0, build.stdout)
                self.assertIn('params.employmentDateFormat for language "nb"', build.stdout)
                self.assertIn("month-year", build.stdout)
                self.assertIn('"year"', build.stdout)

    def test_employment_date_format(self):
        site = self.standalone()
        config = site / "hugo.toml"
        base = config.read_text() + '[params]\njsonResume = true\n'
        cv = {
            "profile": {"name": "Alex"},
            "experience": [{"company": "Northstar", "start": "2018-01", "json_resume_group": "Newsroom",
                            "roles": [{"role": "Editor", "start": "2020-02-29", "end": "2022-05"}]}],
            "earlier_experience": [{"role": "Writer", "start": "2015", "end": "2017-09"}],
            "education": [{"degree": "BA", "end": "2014-06"}],
        }
        (site / "data/cv/en.json").write_text(json.dumps(cv))
        for setting in (None, "month-year", "year", "  YeAr ", " MOnTH-YeAr "):
            with self.subTest(setting=setting):
                config.write_text(base + (f'employmentDateFormat = "{setting}"\n' if setting else ''))
                build = self.build(site)
                self.assertEqual(build.returncode, 0, build.stdout)
                year_only = (setting or "").strip().lower() == "year"
                employer = ("2018-01", "2018" if year_only else "Jan 2018")
                role_dates = [("2020-02-29", "2020" if year_only else "Feb 2020"),
                              ("2022-05", "2022" if year_only else "May 2022")]
                earlier = [("2015", "2015"), ("2017-09", "2017" if year_only else "Sep 2017")]
                for section, expected in [("experience", [employer, *role_dates]),
                                          ("earlier-experience", earlier),
                                          ("education", [("2014-06", "Jun 2014")])]:
                    for view in ("index.html", "pdf/index.html"):
                        page = Page(self.output / view, keep_tags=("time",), section_id=section)
                        labels = [label for tag, label in zip(page.content, page.content[1:]) if tag == "<time>"]
                        self.assertEqual(labels, [label for _, label in expected], (view, section))
                        self.assertEqual([t["datetime"] for t in page.attributes("time")],
                                         [date for date, _ in expected], (view, section))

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

    def test_first_valid_email_in_shared_and_per_language_contacts(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write('[params]\njsonResume = true\n')
        address = "alex.rivera+jobs@example.org"
        second = "editor@example.org"
        mailto = f"mailto:{address}"
        secondary = f"mailto:{second}"
        data = site / "data/cv/en.json"
        data.write_text(json.dumps({
            "profile": {"name": "Alex", "email": "broken@-host.org", "links": [
                {"label": "Bad link", "url": "mailto:broken"},
                {"label": "Editor", "url": secondary},
            ]},
            "contact": {"email": f"  {address}  "},
        }))
        for shared in (False, True):
            with self.subTest(shared=shared):
                primary = mailto
                field = "data/cv/en.profile.email"
                if shared:
                    primary += "?subject=Job%20offer"
                    field = "data/contact.items[0].url"
                    (site / "data/contact.json").write_text(json.dumps({"items": [
                        {"label": "Bad email", "url": "mailto:broken@-host.org"},
                        {"label": "Contact", "url": primary},
                        {"label": "Editor", "url": secondary},
                        {"label": "Invalid secondary", "url": "mailto:broken"},
                    ]}))
                build = self.build(site, report=True)
                self.assertEqual(build.returncode, 0, build.stdout)
                self.assertIn(f"omitted {field}", build.stdout)
                self.assertIn("solidresume-jsonresume-field", build.stdout)
                for name in ("index.html", "pdf/index.html"):
                    page = Page(self.output / name)
                    links = [a["href"] for a in page.header_links if a["href"].startswith("mailto:")]
                    self.assertEqual(links, [primary, secondary])
                markdown = (self.output / "resume.md").read_text()
                self.assertEqual(re.findall(r"\]\(<(mailto:[^>]+)>\)", markdown), [primary, secondary])
                basics = json.loads((self.output / "resume.json").read_text())["basics"]
                person = Page(self.output / "index.html").structured_data()["mainEntity"]
                for metadata in (basics, person):
                    self.assertEqual(metadata["email"], address)
                    self.assertNotIn("broken", json.dumps(metadata))

    def test_invalid_email_without_json_never_restores_a_legacy_contact(self):
        site = self.standalone()
        data = site / "data/cv/en.json"
        for shared in (False, True):
            with self.subTest(shared=shared):
                email = "hidden@example.org" if shared else "not-an-email"
                data.write_text(json.dumps({"profile": {"name": "Alex", "email": email}}))
                if shared:
                    (site / "data/contact.json").write_text(json.dumps({"items": [
                        {"label": "Email", "url": "mailto:not-an-email"},
                    ]}))
                build = self.build(site)
                self.assertEqual(build.returncode, 0, build.stdout)
                self.assertNotIn("email", Page(self.output / "index.html").structured_data()["mainEntity"])
                for name in ("index.html", "pdf/index.html", "resume.md"):
                    content = (self.output / name).read_text()
                    self.assertNotIn("mailto:", content)
                    self.assertNotIn(email, content)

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
            {"label": "Austin"},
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
                contacts = re.search(r'<ul\b[^>]*\bid=["\']?contact\b.*?</ul>', header, re.S)
                self.assertIsNotNone(contacts, "Expected a contact list in the header")
                self.assertEqual(contacts[0].count("<svg"), 3)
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
                        self.assertNotIn("## ", markdown)
                        self.assertTrue(markdown.startswith("# Alex\n\n["))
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
