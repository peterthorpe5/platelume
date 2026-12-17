"""Optional offline Chromium integration checks for the embedded JavaScript report."""

import json
import os
from pathlib import Path

import pytest

from platelume import pipeline
from platelume.cli import main
from platelume.demo import simulate
from platelume.design import load_map, study
from platelume.io import addresses, write_tsv
from platelume.qc import Policy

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
        session.set_default_timeout(15000)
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
    assert (
        main(
            argv=[
                "--manifest",
                str(workbook.with_name("synthetic_metadata.xlsx")),
                "--output-dir",
                str(out),
            ]
        )
        == 0
    )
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
    assert "fewer than six doses" in page.locator("main").inner_text()
    page.get_by_text("PCA", exact=True).click()
    assert "Profile eligibility" in page.locator("main").inner_text()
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
    page.get_by_role("button", name="Wells", exact=True).click()
    page.select_option("#scope", "0")
    page.click("#forward")
    assert "101–200" in page.inner_text("#count")
    page.click("#back")
    page.locator("#results th button").nth(5).click()
    page.select_option("#filter", "5")
    assert "low viability signal" in page.locator("#results").inner_text()


def test_editor_exports_reusable_map(page, workbook, tmp_path):
    """Check manual assignment, positive doses, undo and round-trip to Python."""
    out = tmp_path / "editor"
    assert (
        main(
            argv=[
                "--manifest",
                str(workbook.with_name("synthetic_metadata.xlsx")),
                "--output-dir",
                str(out),
            ]
        )
        == 0
    )
    page.goto((out / "index.html").as_uri())
    page.get_by_text("Layout editor", exact=True).click()
    page.click('[data-address="A14"]')
    page.locator('[data-address="H14"]').click(modifiers=["Shift"])
    page.click("#applyRole")
    assert "16 DMSO wells" in page.inner_text("#mapSummary")
    page.click("#undo")
    assert "8 DMSO wells" in page.inner_text("#mapSummary")
    page.fill("#range", "A13:H13")
    page.click("#applyRole")
    page.fill("#range", "I13:P24")
    page.select_option("#role", "sample")
    page.fill("#compoundName", "Named compound")
    page.fill("#dose", "2.5")
    page.click("#applyRole")
    with page.expect_download() as event:
        page.click("#draftExport")
    path = tmp_path / "layout.tsv"
    event.value.save_as(path)
    layout = load_map(path=path, size=384)
    assert layout["A13"]["role"] == "dmso" and layout["H13"]["role"] == "dmso"
    assert layout["I13"]["compound"] == layout["P24"]["compound"] == "Named compound"
    assert layout["P24"]["dose_um"] == 2.5 and not layout["P24"]["source_well"]
    page.get_by_text("Plate view", exact=True).click()
    assert "DMSO CV" in page.locator("main").inner_text()


@pytest.fixture
def app(page, tmp_path, workbook):
    """Build the same offline app users receive and open it without a network."""
    from platelume.web import build_html

    path = tmp_path / "PlateLume.html"
    path.write_text(build_html(examples=workbook.parent), encoding="utf-8")
    page.goto(path.as_uri())
    return page


def compare_engines(*, actual: dict, manifest: Path):
    """Compare every browser output row with a separately executed Python analysis."""
    expected = pipeline.analyse(
        plates=study(files=[], manifest=manifest), policy=Policy(), reference={}
    )
    assert set(actual) == set(expected) | {"run"}
    for key, rows in expected.items():
        assert len(actual[key]) == len(rows), key
        for i, (browser, python) in enumerate(zip(actual[key], rows, strict=True)):
            assert python.keys() == browser.keys(), (key, i)
            for field, value in python.items():
                if isinstance(value, float):
                    tolerance = 5e-6 if key == "curves" else 1e-8
                    assert browser[field] == pytest.approx(value, rel=tolerance, abs=tolerance), (
                        key,
                        i,
                        field,
                    )
                else:
                    assert browser[field] == value, (key, i, field)


def outcome(*, page):
    """Wait for success or a clear stop and return the validated report frame."""
    page.wait_for_selector("#result:visible, #problem:visible")
    assert not page.is_visible("#problem"), page.inner_text("#problem")
    frame = page.frames[1]
    frame.wait_for_selector("#map")
    return frame


@pytest.mark.regression
def test_offline_demo_and_saved_report(app, tmp_path):
    """Calculate the paired series locally, inspect every endpoint and reopen a saved report."""
    app.click("#demo")
    frame = outcome(page=app)
    data = json.loads(frame.locator("#study").text_content())
    assert data["run"]["synthetic"]
    compare_engines(actual=data, manifest=simulate(directory=tmp_path / "source"))
    frame.get_by_text("Study overview", exact=True).click()
    assert frame.locator(".mini").count() == 8
    frame.select_option("#order", index=1)
    frame.fill("#compoundFind", "Demo-03")
    assert frame.locator("#heat tbody tr").count() == 1
    with app.expect_download() as export:
        frame.click("#heatExport")
    assert len(export.value.path().read_text().splitlines()) == 9
    frame.locator("#heat [data-series]").first.click()
    assert "Demo-03" in frame.locator("#curve option:checked").inner_text()
    frame.get_by_text("Study overview", exact=True).click()
    frame.select_option("#condition", index=1)
    frame.locator(".mini").first.click()
    assert frame.locator('[data-metric="pct_dmso"]').get_attribute("aria-pressed") == "true"
    with app.expect_download() as event:
        app.click("#save")
    path = tmp_path / "saved.html"
    event.value.save_as(path)
    app.click("#back")
    assert not app.is_visible("#result")
    app.goto(path.as_uri())
    assert app.locator("#map circle").count() == 384
    app.get_by_text("PCA", exact=True).click()
    assert app.locator("#pca circle").count() == 41
    app.get_by_text("Methods & data", exact=True).click()
    assert "Offline browser" in app.inner_text("#main")
    assert "Python undefined" not in app.inner_text("#main")


@pytest.mark.regression
def test_drag_and_drop_excel(app, workbook):
    """Drop a true FileList and confirm workbook parity and interactive links."""
    source = workbook.with_name("synthetic_metadata.xlsx")
    assert app.is_disabled("#run")
    for index, zone in enumerate(["#metazone", "#rawzone"]):
        transfer = app.evaluate_handle(
            """i => {const t = new DataTransfer(); t.items.add(examples[i]); return t}""",
            index,
        )
        app.dispatch_event(zone, "dragover", {"dataTransfer": transfer})
        app.dispatch_event(zone, "drop", {"dataTransfer": transfer})
    app.click("#run")
    frame = outcome(page=app)
    data = json.loads(frame.locator("#study").text_content())
    compare_engines(actual=data, manifest=source)
    assert "assumed non-randomised" in frame.inner_text("#designNote")
    frame.click('[data-well="A1"]')
    frame.locator("#map").press("ArrowRight")
    assert frame.inner_text("#inspect h2") == "A2"
    frame.click("#wellCurve")
    assert "A2" in frame.locator("#curve option:checked").inner_text()
    frame.get_by_text("Compare reads", exact=True).click()
    frame.locator("#scatter circle").first.dispatch_event("click")
    assert "pinned well" in frame.inner_text("#inspect").lower()
    app.click("#back")
    app.click("#clear")
    assert app.is_disabled("#run")
    app.click("#guide")
    with app.expect_download() as event:
        app.click("#map384")
    assert len(event.value.path().read_text().splitlines()) == 385
    app.click("#sample")
    assert app.is_enabled("#run")
    app.set_viewport_size({"width": 390, "height": 844})
    assert app.evaluate("document.body.scrollWidth") <= 390


def test_folder_permissions_and_manifest(app, workbook, tmp_path):
    """Resolve absolute and relative paths only after granting access to the study folder."""
    folder = tmp_path / "with spaces"
    folder.mkdir()
    for path in [workbook, workbook.with_name("layout.tsv"), workbook.with_name("study.tsv")]:
        (folder / path.name).write_bytes(path.read_bytes())
    app.click("#folderButton")
    app.click("#resolve")
    assert "Choose a local folder" in app.inner_text("#reason")
    app.set_input_files("#folder", folder)
    app.fill("#metaPaths", "study.tsv\nlayout.tsv")
    app.fill("#rawPaths", "../outside.xlsx")
    app.click("#resolve")
    assert "inside" in app.inner_text("#reason")
    app.fill("#rawPaths", str(folder / workbook.name))
    app.click("#resolve")
    app.click("#run")
    frame = outcome(page=app)
    assert frame.locator("#map circle").count() == 384


def test_reject_invalid_inputs_and_override(app, tmp_path):
    """Prevent incomplete results and stale downloads, including after a successful run."""
    positions = addresses(size=96)
    layout = tmp_path / "layout.tsv"
    raw = tmp_path / "read.tsv"
    payload = "</script><script>window.pwned=1</script>"
    read_rows = [
        dict(plate_id=f"KO_n{i}_batch", well=w, raw=100 * i if j < 3 else 21)
        for i in (1, 2)
        for j, w in enumerate(positions)
    ]
    write_tsv(path=raw, rows=read_rows)
    design = [
        dict(
            well=w,
            role="dmso" if j < 3 else "sample",
            compound="DMSO" if j < 3 else payload,
            dose_um=0 if j < 3 else 2.5,
        )
        for j, w in enumerate(positions)
    ]
    write_tsv(path=layout, rows=design)
    app.set_input_files("#metadata", layout)
    app.set_input_files("#raw", raw)
    app.click("#run")
    frame = outcome(page=app)
    assert not frame.evaluate("window.pwned")
    assert "assumed to be independent" in frame.inner_text("#designNote")
    data = json.loads(frame.locator("#study").text_content())
    assert data["doses"][0]["units_valid"] == 2
    assert data["doses"][0]["compound"] == payload
    assert data["doses"][0]["pct_dmso"] == pytest.approx(15.75)
    frame.get_by_text("PCA", exact=True).click()
    assert "PCA unavailable" in frame.inner_text("#main")
    app.click("#back")
    assert not app.evaluate("activeReport")
    for change, message in [
        (dict(role="blank", compound=""), "DMSO"),
        (dict(compound="Thing"), "conflicting DMSO"),
        (dict(role="sample", compound="X", dose_um=""), "positive dose_um"),
        (dict(role="positive", compound="X", dose_um=""), "positive dose_um"),
        (dict(role="control", compound="unknown", dose_um="1"), "compound ID"),
        (dict(role="sample", compound="X", dose_um="1e100"), "dose_um"),
        (dict(role="sample", compound="X", dose_um="10 uM"), "finite number"),
    ]:
        changed = [design[0] | change, *design[1:]]
        write_tsv(path=layout, rows=changed)
        app.click("#metaList button")
        app.set_input_files("#metadata", layout)
        app.click("#run")
        app.wait_for_selector("#problem")
        assert message in app.inner_text("#reason")
        assert not app.is_visible("#save")
    write_tsv(path=layout, rows=design[:-1])
    app.click("#metaList button")
    app.set_input_files("#metadata", layout)
    app.click("#run")
    app.wait_for_selector("#problem")
    assert "unassigned" in app.inner_text("#reason")
    app.click("#settings summary")
    app.fill("#min_dmso", "1")
    app.click("#run")
    app.locator("#reason").filter(has_text="QC limits").wait_for()
    app.click("#resetLimits")
    assert app.input_value("#min_dmso") == "3"
    app.click("#clear")
    invalid = tmp_path / "bad.xlsx"
    invalid.write_bytes(b"broken")
    app.set_input_files("#metadata", invalid)
    app.set_input_files("#raw", raw)
    app.click("#run")
    app.wait_for_selector("#problem")
    assert "Unreadable" in app.inner_text("#reason")
