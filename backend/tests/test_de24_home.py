"""DE-24: one home page with a student door and a teacher door; the classic page is retired (release/final)."""
from html.parser import HTMLParser
from urllib.parse import urlparse

from fastapi.testclient import TestClient
import pytest

from algoxray.api import app
from algoxray.paths import WEB


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.append(dict(attrs).get("href"))


def links(html):
    parser = Links()
    parser.feed(html)
    return parser.links


@pytest.fixture
def client():
    return TestClient(app)


def test_home_has_two_doors_and_no_retired_links(client):
    home = client.get("/")
    assert home.status_code == 200 and 'id="door-student"' in home.text and 'id="door-teacher"' in home.text
    found = links(home.text)
    assert "/v4/catalog" in found and "/v4/teacher" in found and "/classic" not in found and "/docs" not in found
    assert client.get("/classic").status_code == 404 and client.get("/docs").status_code == 404
    for href in found:
        if href and href.startswith("/") and not href.startswith("/static"):
            assert client.get(href).status_code == 200, href


def test_teacher_door_never_dead_ends(client):
    reply = client.get("/v4/teacher", follow_redirects=False)
    if (WEB / "v4-teacher.html").is_file():
        assert reply.status_code == 200
    else:
        assert reply.status_code == 307 and reply.headers["location"] == "/v4"


def test_every_page_links_back_home():
    for name in ("v4-catalog.html", "v4.html", "home.html"):
        assert "/" in links((WEB / name).read_text(encoding="utf-8")), name


def test_home_static_links_resolve(client):
    for href in links(client.get("/").text):
        target = client.get(href, follow_redirects=False)
        assert target.status_code in (200, 307), href


@pytest.mark.parametrize("width", [1280, 390])
def test_home_layout_fits_the_screen(width):
    playwright = pytest.importorskip("playwright.sync_api")
    with playwright.sync_playwright() as pw:
        try:
            browser = pw.chromium.launch(headless=True)
        except playwright.Error as exc:
            pytest.skip("Chromium executable unavailable: " + str(exc))
        try:
            page = browser.new_page(viewport={"width": width, "height": 900})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))

            def route(request):
                path = urlparse(request.request.url).path
                if path.startswith("/static/") and (WEB / path.lstrip("/")).is_file():
                    request.fulfill(path=WEB / path.lstrip("/"))
                elif path == "/":
                    request.fulfill(path=WEB / "home.html", content_type="text/html")
                else:
                    request.fulfill(status=404, body="")
            page.route("**/*", route)
            page.goto("http://algoxray.test/")
            assert page.evaluate("document.documentElement.scrollWidth") <= width
            doors = page.locator(".home-door")
            assert doors.count() == 2
            first, second = doors.nth(0).bounding_box(), doors.nth(1).bounding_box()
            if width < 740:
                assert second["y"] > first["y"]  # stacked on a phone
            else:
                assert abs(second["y"] - first["y"]) < 2  # side by side
            assert not errors
        finally:
            browser.close()


def test_advanced_page_links_home_student_and_teacher_only():
    page = (WEB / "v4.html").read_text(encoding="utf-8")
    script = (WEB / "static" / "v4-guided.js").read_text(encoding="utf-8")
    assert 'id="home-link" href="/"' in page and 'id="teacher-link"' in page and 'href="/classic"' not in page
    assert 'by("home-link")' in script and "/classic" not in script
