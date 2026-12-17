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


def test_white_post_clearance_and_near_gate_terrain(page, tmp_path):
    scene = exported(page)
    items = {v["id"]:v for v in scene["map"]["objects"]}
    gate, post = items["gate-1"], items["cylinder-1"]
    post.update(x=gate["x"], y=gate["y"]+.6)
    items["bump-1"].update(x=gate["x"]-.27, y=gate["y"])
    items["grid-1"].update(x=gate["x"]+.24, y=gate["y"], length=.23, width=.16, pitch=.004)
    imported(page, tmp_path, scene)
    assert exported(page) == scene
    page.locator('[data-id="cylinder-1"] circle').first.click()
    assert "直径 20 cm" in page.locator("#placement").inner_text()
    assert "保守" in page.locator("#placement").inner_text()
    assert page.locator('[data-property=radius]').is_disabled()
    y = page.locator('[data-property=y]')
    y.fill(str(post["y"]-.001))
    y.press("Tab")
    assert "49.9 cm" in page.locator("#status").inner_text()
    assert exported(page) == scene
    post["radius"] = .04
    imported(page, tmp_path, scene)
    assert "直径 20 cm" in page.locator("#status").inner_text()
    assert next(o for o in exported(page)["map"]["objects"] if o["id"] == post["id"])["radius"] == .1


def test_cut_grid_seed_undo_and_exchange(page, tmp_path):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    original = exported(page)
    assert page.locator("#scatter-grid").count() == 1
    def scatter(seed):
        page.locator("#grid-seed").fill(str(seed))
        page.locator("#grid-count").fill("7")
        page.locator("#scatter-grid").click()
        return exported(page)
    scene = scatter(124)
    fixed = lambda s: [o for o in s["map"]["objects"] if o["type"] != "grid"]
    assert fixed(scene) == fixed(original)
    assert original["map"]["gate_order"] == scene["map"]["gate_order"]
    grids = [o for o in scene["map"]["objects"] if o["type"] == "grid"]
    assert len(grids) == 7 and len({(o["length"],o["width"]) for o in grids}) > 1
    for o in grids:
        assert .1 <= o["length"] <= .50 and .1 <= o["width"] <= .33
        assert .004 <= o["pitch"] <= .010 and "height" not in o
    page.locator("#undo").click()
    assert exported(page) == original
    assert scatter(124) == scene
    assert scatter(125) != scene
    imported(page, tmp_path, scene)
    assert exported(page) == scene
    page.locator("#grid-count").fill("31")
    page.locator("#scatter-grid").click()
    assert "最多" in page.locator("#status").inner_text()
    assert exported(page) == scene
    assert not errors, errors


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
    sample = json.loads((ROOT / "scene.json").read_text(encoding="utf-8"))
    sample.update(id="another-field", name="独立的插件名称")
    imported(page, tmp_path, sample)
    assert exported(page) == sample
    imported(page, tmp_path, sample["map"])
    assert exported(page)["id"] == "thread-the-needle-map"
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


def test_selected_object_bounds_follow_field_resize(page):
    page.locator('#new-map').click()
    page.get_by_role('button',name='G1 · gate-1',exact=True).click()
    for width in ('3','4'):
        page.locator('#width').fill(width)
        page.locator('#width').press('Tab')
        assert page.locator('[data-property="x"]').get_attribute('max')==width


def test_workshop_small_gate_and_native_medium_are_distinct(page, tmp_path):
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.locator('#new-map').click()
    layout=exported(page)
    assert layout['schema']=='needle.field.v1'
    gate=layout['map']['objects'][1]
    assert (gate['width'],gate['height'])==(.27,.27)
    page.locator('#gate-medium').click()
    native=exported(page)
    assert native['schema']=='gatecar.scenario.v1'
    assert native['map']['objects'][1]['width']==.36
    page.locator('#undo').click()
    assert exported(page)==layout
    page.locator('#sample-map').click()
    page.locator('#gate-small').click()
    small=exported(page)
    assert all(a['width']==a['height']==.27 for a in small['map']['objects'] if a['type']=='gate')
    assert 'Godot' in page.locator('#map-scope').inner_text()
    gates=[dict(gate,id='door-'+str(i),x=.64+.64*(i%5),y=.92+1.11*(i//5)) for i in range(10)]
    large={**layout,'map':{**layout['map'],'objects':[layout['map']['objects'][0],*gates],'gate_order':[v['id'] for v in gates]}}
    imported(page,tmp_path,large)
    assert exported(page)==large
    page.locator('#gate-medium').click()
    assert exported(page)['schema']=='needle.field.v1'
    assert '10' in page.locator('#map-scope').inner_text()
    assert not errors
