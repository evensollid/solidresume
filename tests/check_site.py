"""Build the example and a standalone CV with the Hugo and Go versions on PATH."""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit


ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "https://cv.example/portfolio/"
MODULE_VERSION = "v0.5.0"


class Page(HTMLParser):
    def __init__(self, path, keep_tags=()):
        super().__init__()
        self.elements = []
        self.content = []
        self.keep_tags = keep_tags
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))
        if tag in self.keep_tags:
            self.content.append(f"<{tag}>")

    def handle_data(self, data):
        if data.strip():
            self.content.append(data.strip())

    def attributes(self, tag):
        return [attrs for name, attrs in self.elements if name == tag]


class SiteTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.work = Path(temporary.name)
        self.output = self.work / "public"

    def build(self, source):
        command = [
            "hugo", "--source", str(source), "--destination", str(self.output),
            "--cacheDir", str(self.work / "cache"), "--baseURL", BASE_URL,
            "--minify", "--panicOnWarning",
        ]
        return subprocess.run(
            command,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )

    def test_checked_out_example(self):
        build = self.build(ROOT / "exampleSite")
        self.assertEqual(build.returncode, 0, build.stdout)
        self.assertTrue((self.output / "index.html").is_file())
        markdown = (self.output / "nb/cv.md").read_text(encoding="utf-8")
        for text in (
            "# Peter Gibbons", "## Om meg", "## Erfaring", "### Initech",
            "#### Leder for arbeidsgruppen mot papirstopp", "2000-01 – 2000-06",
            "### Initrode", "#### Juniorutvikler", "## Utdanning", "1993 – 1997",
            "## Prosjekter", "https://example.com/tps", "## Ferdigheter",
            "- Prosessforenkling", "## Språk", "- Engelsk — Morsmål", "## Kontakt",
        ):
            self.assertIn(text, markdown)
        self.assertEqual(markdown.count("peter.gibbons@example.com"), 1)
        self.assertIn("## 職務経歴", (self.output / "ja/cv.md").read_text(encoding="utf-8"))
        for path, label in [("nb", "jan. 1999"), ("ja", "1999年1月")]:
            with self.subTest(language=path):
                page = Page(self.output / path / "index.html")
                self.assertEqual(page.content.count(label), 1)
                self.assertEqual(sum(t["datetime"] == "1999-01" for t in page.attributes("time")), 1)

    def test_multilingual_project_site(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write(
                '[languages.en]\nweight = 1\n[languages.nb]\nweight = 2\n'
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
                footer = html.read_text(encoding="utf-8").partition("<footer")[2].partition("</footer>")[0]
                self.assertIn(f">SolidResume {MODULE_VERSION}</a>", footer)
                page = Page(html)
                links = page.attributes("link")
                alternates = {a["hreflang"]: a["href"] for a in links if a["rel"] == "alternate" and "hreflang" in a}
                self.assertEqual(alternates, {key: BASE_URL + p for key, p in paths.items()})
                nav = {urljoin(BASE_URL + path, a["href"]) for a in page.attributes("a")}
                markdown_url = BASE_URL + path + "cv.md"
                self.assertIn(markdown_url, nav)
                self.assertEqual([urljoin(BASE_URL + path, a["href"]) for a in links
                                  if a["rel"] == "alternate" and a.get("type") == "text/markdown"], [markdown_url])
                self.assertEqual((self.output / path / "cv.md").read_text(), f"# Alex {lang}\n")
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

    def standalone(self):
        site = self.work / "site"
        (site / "data/cv").mkdir(parents=True)
        (site / "go.mod").write_text(
            "module example.org/my-cv\n\ngo 1.25.0\n\n"
            f"require github.com/evensollid/SolidResume {MODULE_VERSION}\n"
            f"replace github.com/evensollid/SolidResume => {json.dumps(str(ROOT))}\n"
        )
        (site / "hugo.toml").write_text(
            'title = "My New Hugo Project"\ndisableKinds = ["taxonomy", "term"]\n'
            '[[module.imports]]\npath = "github.com/evensollid/SolidResume"\n'
        )
        return site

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
        config.write_text('defaultContentLanguageInSubdir = true\n' + config.read_text())
        cv = {
            "profile": {"name": "Alex & Lee", "summary": "Tools for R&D\n#2 in its class"},
            "projects": [{"name": "R&D [tools]", "url": "https://example.org/a(b)"}],
            "experience": [{"role": "Developer", "start": "2020", "end": "Present"}],
        }
        (site / "data/cv/en.json").write_text(json.dumps(cv))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        page = Page(self.output / "en/index.html")
        self.assertIn("/portfolio/en/cv.md", [a["href"] for a in page.attributes("a")])
        markdown = (self.output / "en/cv.md").read_text(encoding="utf-8")
        self.assertIn("# Alex & Lee\n", markdown)
        self.assertIn(r"### [R&D \[tools\]](<https://example.org/a(b)>)", markdown)
        self.assertIn("### Developer\n\n2020 – Present", markdown)

    def test_markdown_on_separate_language_hosts(self):
        site = self.standalone()
        for lang in ("en", "nb"):
            with (site / "hugo.toml").open("a") as config:
                config.write(f'[languages.{lang}]\nbaseURL = "https://{lang}.example/"\n')
            (site / f"data/cv/{lang}.json").write_text(json.dumps({"profile": {"name": f"Alex {lang}"}}))
        build = self.build(site)
        self.assertEqual(build.returncode, 0, build.stdout)
        for lang in ("en", "nb"):
            host = self.output / lang
            self.assertEqual(list(host.rglob("cv.md")), [host / "cv.md"])
            self.assertEqual((host / "cv.md").read_text(), f"# Alex {lang}\n")
            self.assertIn("/cv.md", [a["href"] for a in Page(host / "index.html").attributes("a")])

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
            "<h3>", "Studio", "<h4>", "Writer", "2015",
            "<h3>", "Agency", "<h4>", "Editor",
        ])
        self.assertEqual([attrs["datetime"] for attrs in page.attributes("time")],
                         ["2016", "2018", "2019-02", "2019-07", "2016", "2018", "2015"])

    def test_email_in_header(self):
        site = self.standalone()
        contact = "contact@example.com"
        profile = "profile@example.com"
        for email in (None, profile):
            with self.subTest(profile_email=email):
                cv = {"profile": {"name": "Alex Rivera"}, "contact": {"email": contact}}
                if email:
                    cv["profile"]["email"] = email
                (site / "data/cv/en.json").write_text(json.dumps(cv))
                build = self.build(site)
                self.assertEqual(build.returncode, 0, build.stdout)
                html = (self.output / "index.html").read_text()
                header = html.partition("<header>")[2].partition("</header>")[0]
                self.assertIn(f"mailto:{email or contact}", header)
                self.assertIn(f">{email or contact}</a>", header)
                self.assertEqual(header.count("mailto:"), 1)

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
