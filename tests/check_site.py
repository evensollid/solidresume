"""Build the example and a standalone CV with the Hugo and Go versions on PATH."""

import json
import shutil
import subprocess
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit


ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "https://cv.example/portfolio/"
MODULE_VERSION = "v0.4.0"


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

    def test_multilingual_project_site(self):
        site = self.standalone()
        with (site / "hugo.toml").open("a") as config:
            config.write(
                '[languages.en]\nweight = 1\n[languages.nb]\nweight = 2\n'
                '[params.author]\nimage = "/img/avatar.svg"\n'
            )
        paths = {"en": "", "nb": "nb/"}
        for lang in paths:
            (site / f"data/cv/{lang}.json").write_text('{"profile": {"name": "Alex Rivera"}}')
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
                alternates = {a["hreflang"]: a["href"] for a in links if a["rel"] == "alternate"}
                self.assertEqual(alternates, {key: BASE_URL + p for key, p in paths.items()})
                nav = {urljoin(BASE_URL + path, a["href"]) for a in page.attributes("a")}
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
        end = content.index("Editor — Agency") + 1
        self.assertEqual(content[start:end], [
            "<h3>", "Northstar", "2016", "—", "Present", "<p>", "Led the press office.",
            "<h4>", "Press lead", "2018", "—", "Present",
            "<ul>", "<li>", "Handled press inquiries.", "<li>", "Trained spokespeople.",
            "<h4>", "Interim director", "2019-02", "—", "2019-07",
            "<p>", "Managed the regional team alongside the press office.",
            "<h4>", "Press officer", "2016", "—", "2018",
            "<h3>", "Writer — Studio", "2015", "<h3>", "Editor — Agency",
        ])
        self.assertEqual([attrs["datetime"] for attrs in page.attributes("time")],
                         ["2016", "2018", "2019-02", "2019-07", "2016", "2018", "2015"])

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
