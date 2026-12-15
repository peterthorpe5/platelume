"""Optional offline Chromium integration checks for the embedded JavaScript report."""

import os

import pytest

from platelume.cli import main
from platelume.design import load_map

pytestmark = [pytest.mark.e2e, pytest.mark.browser]


@pytest.fixture
def page():
    """Start a network-disabled Chromium session if browser tests are enabled."""
    if os.environ.get("PLATELUME_BROWSER") != "1":
        pytest.skip("Set PLATELUME_BROWSER=1 to enable the browser suite")
    from playwright.sync_api import sync_playwright

    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=os.environ.get("PLATELUME_CHROMIUM"))
        session = browser.new_page(offline=True, viewport={"width": 1280, "height": 940})
        session.set_default_timeout(6000)
        errors = []
        session.on("pageerror", lambda error: errors.append(str(error)))
        try:
            yield session
        finally:
            browser.close()
        assert not errors


def test_raw_interactions(page, workbook, tmp_path):
    """Exercise keyboard filtering, pinning, SVG download, comparisons and absent analyses."""
    out = tmp_path / "report"
    assert main(argv=["--input", str(workbook), "--output-dir", str(out)]) == 0
    page.goto((out / "index.html").as_uri())
    assert page.locator("#map circle").count() == 384
    page.locator('[data-well="A21"]').click()
    assert "110 RLU" in page.locator("#inspect").inner_text()
    page.locator('[data-well="B1"]').hover()
    assert page.locator("#inspect h2").inner_text() == "A21"
    page.click("#resetWell")
    page.click('[data-metric="role"]')
    with page.expect_download() as event:
        page.click("#svgMap")
    assert "<svg" in event.value.path().read_text()
    page.click("#seeFlags")
    assert page.locator("tbody tr").count() == 8
    page.fill("#find", "B22")
    assert page.locator("tbody tr").count() == 1
    with page.expect_download() as event:
        page.click("#filteredExport")
    assert len(event.value.path().read_text().splitlines()) == 2
    page.locator("tbody button").first.click()
    assert page.locator("#inspect h2").inner_text() == "B22"
    page.select_option("#plate", "0")
    assert page.locator("#inspect h2").inner_text() == "A1"
    page.get_by_text("Compare reads", exact=True).click()
    assert page.locator("#scatter circle").count() == 384
    page.get_by_text("Dose response", exact=True).click()
    assert "confirmed map" in page.locator("main").inner_text()
    page.get_by_text("PCA", exact=True).click()
    assert "needs compound profiles" in page.locator("main").inner_text()
    page.get_by_text("Methods & data", exact=True).click()
    assert page.locator("[data-table]").count() >= 4
    page.set_viewport_size({"width": 390, "height": 844})
    page.get_by_text("Plate view", exact=True).click()
    assert page.evaluate("document.body.scrollWidth") <= 390


def test_paired_interactions(page, tmp_path):
    """Confirm PCA drill-down, interactive profiles and portable tabular downloads."""
    out = tmp_path / "demo"
    assert main(argv=["--demo", "--output-dir", str(out)]) == 0
    page.goto((out / "index.html").as_uri())
    page.click('[data-metric="pct_dmso"]')
    page.get_by_text("PCA", exact=True).click()
    assert page.locator("#pca circle").count() == 41
    page.locator("#pca circle").first.dispatch_event("click")
    assert "Demo-01" in page.locator("#curve option:checked").inner_text()
    page.select_option("#curve", "7")
    assert "Low paired viability" in page.locator("main").inner_text()
    assert page.locator("#response circle").count() == 40
    with page.expect_download() as event:
        page.click("#curveExport")
    assert len(event.value.path().read_text().splitlines()) == 9
    page.click("#nextCurve")
    assert "Demo-06" in page.locator("#curve option:checked").inner_text()
    page.locator("nav button").nth(4).click()
    page.select_option("#scope", "0")
    page.click("#forward")
    assert "101–200" in page.inner_text("#count")
    page.click("#back")
    page.locator("#results th button").nth(5).click()
    page.select_option("#filter", "5")
    assert "low viability signal" in page.locator("#results").inner_text()


def test_editor_exports_reusable_map(page, workbook, tmp_path):
    """Check manual assignment, transfer expansion, undo and round-trip to Python."""
    out = tmp_path / "editor"
    assert main(argv=["--input", str(workbook), "--output-dir", str(out)]) == 0
    page.goto((out / "index.html").as_uri())
    page.get_by_text("Layout editor", exact=True).click()
    page.click('[data-address="A13"]')
    page.locator('[data-address="H13"]').click(modifiers=["Shift"])
    page.click("#applyRole")
    assert "8 DMSO wells" in page.inner_text("#mapSummary")
    page.click("#undo")
    assert "0 DMSO wells" in page.inner_text("#mapSummary")
    page.fill("#range", "A13:H13")
    page.click("#applyRole")
    page.fill("#range", "I13:P24")
    page.select_option("#role", "sample")
    page.select_option("#nameMode", "blocks")
    page.fill("#dose", "2.5")
    page.click("#applyRole")
    with page.expect_download() as event:
        page.click("#draftExport")
    path = tmp_path / "layout.tsv"
    event.value.save_as(path)
    layout = load_map(path=path, size=384)
    assert layout["A13"]["role"] == "dmso" and layout["H13"]["role"] == "dmso"
    assert layout["I13"]["compound"] == "A1" and layout["P24"]["compound"] == "H12"
    assert layout["P24"]["dose_um"] == 2.5 and layout["P24"]["source_well"] == "H12"
    page.get_by_text("Plate view", exact=True).click()
    assert "Raw signal only" in page.locator("main").inner_text()
