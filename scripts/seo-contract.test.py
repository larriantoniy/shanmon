"""Synthetic, dependency-free negative unit fixtures for the active SEO checker."""
import importlib.util
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("seo_check", HERE / "seo-growth-check.py")
seo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seo)

SNIPPET = '<script>ym(107081419, "init", {webvisor: true});</script>'
PIXEL = '<noscript><img src="https://mc.yandex.ru/watch/107081419"></noscript>'
PAGE = ('<html lang="ru"><head><title>Synthetic</title>'
        '<meta name="description" content="Synthetic fixture">'
        '<meta name="robots" content="index, follow">'
        '<link rel="canonical" href="https://shanmon74.ru/">' + SNIPPET +
        '</head><body><h1>Fixture</h1><a href="#target">Target</a>'
        '<div id="target"></div><form action="/fixture" method="post">'
        '<input name="phone" type="tel" required><button>Send</button></form>' + PIXEL +
        '</body></html>')


class ContractTests(unittest.TestCase):
    def validate(self, page):
        baseline = {"/": seo.public_contract(seo.HTML(PAGE))}
        checks, _ = seo.validate({"/": seo.HTML(page)}, HERE, baseline, ["/"], tracking_coverage=True)
        return checks

    def assert_detected(self, page, name):
        self.assertNotEqual(page, PAGE, "Mutation must actually apply")
        self.assertTrue(any(c["name"] == name and not c["passed"] for c in self.validate(page)), name)

    def test_synthetic_positive(self):
        self.assertEqual([c for c in self.validate(PAGE) if not c["passed"]], [])

    def test_canonical(self):
        self.assert_detected(PAGE.replace('href="https://shanmon74.ru/"', 'href="http://invalid.example/"'),
                             "absolute HTTPS self canonical")

    def test_anchor(self):
        self.assert_detected(PAGE.replace('href="#target"', 'href="#missing"'), "local href anchor exists")

    def test_duplicate_tracking(self):
        self.assert_detected(PAGE.replace("</head>", SNIPPET + "</head>"),
                             "one exact original Metrika initialization and noscript pixel")

    def test_hidden_h1_ancestor(self):
        self.assert_detected(PAGE.replace("<h1>Fixture</h1>", '<section hidden><h1>Fixture</h1></section>'),
                             "single statically visible nonempty H1")

    def test_form_field(self):
        self.assert_detected(PAGE.replace('name="phone"', 'name="changed-phone"'), "form business contract exact")

    def test_new_price(self):
        self.assert_detected(PAGE.replace("</body>", " Цена 999 ₽</body>"),
                             "no new unapproved numeric prices review rating schema")

    def test_new_rating(self):
        self.assert_detected(PAGE.replace("</head>", '<script type="application/ld+json">'
                             '{"@type":"AggregateRating","ratingValue":5}</script></head>'),
                             "no new unapproved numeric prices review rating schema")


if __name__ == "__main__":
    unittest.main()
