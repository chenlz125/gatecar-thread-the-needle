"""Browser regressions for authoring and preserving scene plugin data."""
import json
from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api")
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def page():
    with playwright.sync_playwright() as runtime:
        browser = runtime.chromium.launch()
        page = browser.new_page(accept_downloads=True)
        page.goto((ROOT / "map-editor.html").as_uri())
        yield page
        browser.close()


def exported(page):
    with page.expect_download() as download:
        page.locator("#export").click()
    return json.loads(Path(download.value.path()).read_text(encoding="utf-8"))


def imported(page, tmp_path, data):
    path = tmp_path / "scene.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    page.locator("#file").set_input_files(str(path))
    page.wait_for_function("document.getElementById('file').value === ''")


def test_new_scene_settings_and_undo(page):
    original = exported(page)
    page.locator("#new-map").click()
    created = exported(page)
    assert created["id"].startswith("field-")
    assert len(created["map"]["objects"]) == 2
    assert created["map"]["gate_order"] == ["gate-1"]
    page.locator("#plugin-id").fill("my-training-map")
    page.locator("#plugin-id").press("Tab")
    page.locator("#plugin-name").fill("我的插件")
    page.locator("#plugin-name").press("Tab")
    page.locator("#width").fill("3")
    page.locator("#width").press("Tab")
    changed = exported(page)
    assert changed["id"] == "my-training-map" and changed["name"] == "我的插件"
    assert changed["map"]["width"] == 3
    page.locator("#sample-map").click()
    assert exported(page) == original
    page.locator("#undo").click()
    assert exported(page) == changed


def test_manifest_identity_and_legacy_map_import(page, tmp_path):
    sample = json.loads((ROOT / "gatecar-plugin.json").read_text(encoding="utf-8"))
    sample.update(id="another-field", name="独立的插件名称")
    imported(page, tmp_path, sample)
    assert exported(page) == sample
    imported(page, tmp_path, sample["map"])
    assert exported(page)["id"] == "thread-the-needle"
    page.locator("#undo").click()
    assert exported(page) == sample
    imported(page, tmp_path, {**sample, "id": "Invalid_ID"})
    assert exported(page) == sample


def test_gate_order_and_object_settings(page):
    original = exported(page)
    page.get_by_role("button", name="G1 延后", exact=True).click()
    changed = exported(page)
    assert changed["map"]["gate_order"][:2] == ["gate-2", "gate-1"]
    page.get_by_role("button", name="G1 · gate-2", exact=True).click()
    page.locator("#guided").uncheck()
    height = page.locator('[data-property="height"]')
    height.fill("0.5")
    height.press("Tab")
    result = exported(page)
    gate = next(obj for obj in result["map"]["objects"] if obj["id"] == "gate-2")
    assert gate["height"] == .5
    page.locator("#undo").click()
    page.locator("#undo").click()
    assert exported(page) == original


def test_add_all_scene_elements(page):
    page.locator("#new-map").click()
    board = page.locator("#board")
    for kind, x, y in (("grid", 2, 2), ("bump", 3, 2), ("cylinder", 3, 3), ("gate", 2, 2.8)):
        page.locator('[data-tool="' + kind + '"]').click()
        point = board.evaluate("""(svg, xy) => {
            const p = new DOMPoint(xy[0] * 150, (3.65 - xy[1]) * 150).matrixTransform(svg.getScreenCTM());
            const box = svg.getBoundingClientRect();
            return {x: p.x - box.x, y: p.y - box.y};
        }""", [x, y])
        board.click(position=point)
    scene = exported(page)["map"]
    assert len(scene["objects"]) == 6
    assert {obj["type"] for obj in scene["objects"]} == {"start", "gate", "grid", "bump", "cylinder"}
    assert len(scene["gate_order"]) == 2


def test_launcher_uses_its_assigned_plugin_id(page):
    def serve(route):
        if "/launcher.html?" in route.request.url:
            html = (ROOT / "launcher.html").read_text(encoding="utf-8")
        else:
            html = """<iframe src="/launcher.html?id=my-editor%2Feditor"></iframe>
                <script>window.addEventListener('message', event => window.lastCommand=event.data);</script>"""
        route.fulfill(status=200, content_type="text/html", body=html)
    page.route("https://editor.test/**", serve)
    page.goto("https://editor.test/")
    page.frame_locator("iframe").get_by_role("button", name="打开完整编辑器").click()
    page.wait_for_function("window.lastCommand?.type === 'gatecar:command'")
    assert page.evaluate("window.lastCommand.id") == "my-editor/bridge"
