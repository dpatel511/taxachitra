"""Browser fixtures: write a chart with the `chart` command and open it in a headless browser.

Playwright is a development-only dependency. Each browser test module skips itself with
pytest.importorskip when it is missing; a skip raised here would skip the whole suite.
"""

import os

import pytest

from taxachitra.cli import main

# Browsers to run every browser test in, comma-separated: chromium (the default), firefox, webkit.
BROWSERS = os.environ.get("TAXACHITRA_BROWSERS", "chromium").split(",")


@pytest.fixture(scope="session", params=BROWSERS)
def browser(request):
    if request.param not in ("chromium", "firefox", "webkit"):
        raise pytest.UsageError(f"TAXACHITRA_BROWSERS: unknown browser {request.param!r}")
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = getattr(p, request.param).launch()
        yield b
        b.close()


@pytest.fixture
def open_chart(browser, tmp_path):
    """open_chart({file name: report text}, fmt, names) -> page showing the chart of those reports.

    names, when given, is passed as --names.

    At teardown, fails on any console error, page error, or request other than the file
    itself, data: and blob:.
    """
    pages = []

    def _open(texts, fmt="kraken2", names=None):
        paths = []
        for name, text in texts.items():
            p = tmp_path / name
            p.write_bytes(text.encode("utf-8"))
            paths.append(str(p))
        out = tmp_path / f"chart{len(pages)}.html"
        extra = [] if names is None else ["--names", ",".join(names)]
        assert main(["chart", "--format", fmt, "--quiet", "-o", str(out), *extra, *paths]) == 0
        url = out.as_uri()
        page = browser.new_page()
        record = {"url": url, "console": [], "errors": [], "requests": []}
        page.on("console", lambda m: m.type == "error" and record["console"].append(m.text))
        page.on("pageerror", lambda e: record["errors"].append(str(e)))
        page.on("request", lambda r: record["requests"].append(r.url))
        pages.append((page, record))
        page.goto(url)
        return page

    yield _open
    for page, record in pages:
        page.close()
        assert record["console"] == []
        assert record["errors"] == []
        assert [u for u in record["requests"]
                if u != record["url"] and not u.startswith(("data:", "blob:"))] == []
