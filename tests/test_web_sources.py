import re
import tempfile
import unittest
from pathlib import Path

from tests import web_sources


class ModuleGraphTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / "lib").mkdir()

    def _write(self, name, text):
        (self.root / name).write_text(text)

    def _names(self, entry):
        return [p.relative_to(self.root).as_posix() for p in web_sources.module_graph(self.root / entry)]

    def test_file_without_imports_is_alone(self):
        self._write("app.js", "const a = 1;\n")
        self.assertEqual(self._names("app.js"), ["app.js"])

    def test_dependencies_come_before_dependents(self):
        self._write("app.js", 'import { a } from "./a.js";\nimport "./lib/b.js";\n')
        self._write("a.js", 'import x from "./lib/b.js";\n')
        self._write("lib/b.js", 'import { c } from "../c.js";\n')
        self._write("c.js", "")
        self.assertEqual(self._names("app.js"), ["c.js", "lib/b.js", "a.js", "app.js"])

    def test_each_file_appears_once_and_cycles_end(self):
        self._write("app.js", 'import "./a.js";\nimport "./b.js";\n')
        self._write("a.js", 'import "./b.js";\n')
        self._write("b.js", 'import "./a.js";\n')
        self.assertEqual(self._names("app.js"), ["b.js", "a.js", "app.js"])

    def test_non_relative_and_dynamic_imports_are_ignored(self):
        self._write("app.js", 'import pkg from "pkg";\nconst m = import("./a.js");\n')
        self._write("a.js", "")
        self.assertEqual(self._names("app.js"), ["app.js"])

    def test_page_js_reads_the_real_app(self):
        self.assertIn("sendPost", web_sources.page_js("app.js"))


class RealWebSourcesTests(unittest.TestCase):
    def test_every_relative_import_resolves_to_a_file(self):
        sources = [
            web_sources.WEB_DIR / "app.js",
            web_sources.WEB_DIR / "history.js",
            web_sources.WEB_DIR / "progress.js",
            *sorted((web_sources.WEB_DIR / "js").glob("*.js")),
        ]
        for source in sources:
            for specifier in web_sources._IMPORT_RE.findall(source.read_text()):
                with self.subTest(source=source.name, specifier=specifier):
                    self.assertTrue((source.parent / specifier).resolve().is_file())

    def test_index_loads_app_as_module_and_theme_as_classic(self):
        html = (web_sources.WEB_DIR / "index.html").read_text()
        tags = re.findall(r"<script\b[^>]*>", html)
        self.assertIn('<script type="module" src="/app.js">', tags)
        self.assertIn('<script src="/theme.js">', tags)
        for tag in tags:
            if 'src="/theme.js"' not in tag:
                self.assertIn('type="module"', tag)


class RealPagesTests(unittest.TestCase):
    def test_entry_scripts_have_no_import_cycle(self):
        for name in ("app.js", "history.js", "progress.js"):
            cycle = web_sources.import_cycle(web_sources.WEB_DIR / name)
            readable = None if cycle is None else [p.name for p in cycle]
            self.assertIsNone(readable, name)
