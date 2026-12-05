import re
import unittest

from tests import web_sources

_BANNED_JS_APIS = ("innerHTML", "insertAdjacentHTML", "outerHTML", "document.write")
_EVENT_HANDLER_ATTR_RE = re.compile(r"<[^>]+\son[a-z]+\s*=", re.IGNORECASE)
_SCRIPT_TAG_RE = re.compile(r"<script\b([^>]*)>(.*?)</script>", re.IGNORECASE | re.DOTALL)


_SCRIPTS = ("app.js", "history.js", "progress.js")
_PAGES = ("index.html", "history.html", "progress.html")


def _read(name):
    if name.endswith(".js"):
        return web_sources.page_js(name)
    return (web_sources.WEB_DIR / name).read_text()


class PageScriptSafeRenderingTests(unittest.TestCase):
    def test_never_uses_banned_html_injection_apis(self):
        for name in _SCRIPTS:
            source = _read(name)
            for banned in _BANNED_JS_APIS:
                with self.subTest(script=name, api=banned):
                    self.assertNotIn(banned, source)

    def test_builds_nodes_with_create_element(self):
        for name in _SCRIPTS:
            with self.subTest(script=name):
                self.assertIn("document.createElement", _read(name))

    def test_sets_text_with_text_content(self):
        for name in _SCRIPTS:
            with self.subTest(script=name):
                self.assertIn(".textContent", _read(name))

    def test_never_writes_inline_styles_or_handler_attributes(self):
        for name in _SCRIPTS:
            source = _read(name)
            with self.subTest(script=name):
                self.assertNotIn(".style", source)
                self.assertNotIn("setAttribute", source)
                self.assertNotIn("eval(", source)
                self.assertNotIn("new Function", source)


class PageScriptWriteTests(unittest.TestCase):
    def test_sends_the_session_token_header(self):
        for name in _SCRIPTS:
            with self.subTest(script=name):
                self.assertIn("X-Guild-Token", _read(name))

    def test_never_persists_the_token_beyond_the_tab(self):
        for name in _SCRIPTS:
            source = _read(name)
            for banned in ("localStorage", "document.cookie", "/api/session"):
                with self.subTest(script=name, api=banned):
                    self.assertNotIn(banned, source)


class AppJsWriteTests(unittest.TestCase):
    def setUp(self):
        self.source = web_sources.page_js("app.js")

    def test_party_summary_renders_the_remaining_badge(self):
        self.assertIn('"ui", "remaining"', self.source)
        self.assertIn('"ui", "allDone"', self.source)

    def test_notice_buttons_use_the_notice_routes(self):
        self.assertIn('"/api/notices/"', self.source)
        self.assertIn('"/api/notices/seen-all"', self.source)
        for label in ("Mark seen", "Mark unseen", "Mark all seen"):
            with self.subTest(label=label):
                self.assertIn('"{}"'.format(label), self.source)

    def test_asks_for_confirmation_before_dismissing(self):
        self.assertIn("window.confirm", self.source)


class HtmlCspComplianceTests(unittest.TestCase):
    def test_no_inline_script_bodies(self):
        for name in _PAGES:
            for attrs, body in _SCRIPT_TAG_RE.findall(_read(name)):
                with self.subTest(page=name, attrs=attrs):
                    self.assertIn("src=", attrs)
                    self.assertEqual(body.strip(), "")

    def test_no_inline_style_attributes_or_style_tags(self):
        for name in _PAGES:
            source = _read(name)
            with self.subTest(page=name):
                self.assertNotIn("style=", source)
                self.assertNotIn("<style", source)

    def test_no_inline_event_handler_attributes(self):
        for name in _PAGES:
            with self.subTest(page=name):
                self.assertIsNone(_EVENT_HANDLER_ATTR_RE.search(_read(name)))

    def test_no_external_resources(self):
        for name in _PAGES:
            source = _read(name)
            with self.subTest(page=name):
                self.assertNotIn("http://", source)
                self.assertNotIn("https://", source)

    def test_references_local_static_assets(self):
        index = (web_sources.WEB_DIR / "index.html").read_text()
        self.assertIn('href="/app.css"', index)
        self.assertIn('src="/app.js"', index)

    def test_app_js_loads_as_a_module_without_an_iife_wrapper(self):
        self.assertIn('<script type="module" src="/app.js"></script>', _read("index.html"))
        source = (web_sources.WEB_DIR / "app.js").read_text()
        self.assertFalse(source.startswith("(function"))
        self.assertNotIn('"use strict"', source)
        self.assertFalse(source.rstrip().endswith("})();"))

    def test_every_page_loads_the_theme_script_and_has_a_toggle(self):
        for name in _PAGES:
            source = _read(name)
            with self.subTest(page=name):
                self.assertIn('<script src="/theme.js"></script>', source)
                self.assertIn('id="theme-toggle"', source)


class AppCssTests(unittest.TestCase):
    def setUp(self):
        self.source = (web_sources.WEB_DIR / "app.css").read_text()

    def test_dark_is_the_default_and_light_is_opt_in(self):
        self.assertNotIn("prefers-color-scheme", self.source)
        self.assertTrue(self.source.startswith(":root {\n  color-scheme: dark;"))
        self.assertIn(':root[data-theme="light"] {\n  color-scheme: light;', self.source)

    def test_guild_theme_is_dark_schemed(self):
        self.assertIn(':root[data-theme="guild"] {\n  color-scheme: dark;', self.source)

    def test_defines_elevation_tokens_in_both_themes(self):
        light = self.source[self.source.index(':root[data-theme="light"]') :]
        for token in ("--shadow-1:", "--surface-raised:"):
            with self.subTest(token=token):
                self.assertIn(token, self.source.split(':root[data-theme="light"]')[0])
                self.assertIn(token, light)

    def test_every_page_links_the_served_favicon(self):
        for name in _PAGES:
            with self.subTest(page=name):
                self.assertIn('<link rel="icon" href="/favicon.svg" type="image/svg+xml">', _read(name))

    def test_is_responsive_down_to_phone_width(self):
        self.assertIn("@media (max-width:", self.source)

    def test_does_not_load_external_fonts(self):
        self.assertNotIn("http://", self.source)
        self.assertNotIn("https://", self.source)
        self.assertNotIn("@font-face", self.source)


if __name__ == "__main__":
    unittest.main()
