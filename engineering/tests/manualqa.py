"""Operate the shipped manual slider in an isolated, unmodified GateCar EXE."""
from exeqa import await_click, change, expect, playerop, run_exe, start


def check(pw, endpoint, target, scratch, out, report):
    browser, page, f = start(pw, endpoint, out, report, width=1550, height=970, fast=True)
    loc = f.locator
    try:
        for kind in ("CCD_LINE", "ANALOG_VIDEO"):
            change(f, kind)
            if loc("#controller").input_value() != "manual":
                with page.expect_response(lambda r: playerop(r) == "load") as response:
                    loc("#controller").select_option("manual")
                assert response.value.request.post_data_json["config"]["physics"]["vmax"] == 8
            expect(loc("#manual")).to_be_visible()
            expect(loc("#gas")).to_have_value("1.5")
            expect(loc("#gas")).to_have_attribute("max", "8")
            expect(loc("#gas-v")).to_have_text("1.50 m/s")
            expect(loc("#vac-v")).to_have_text("1.00 N")
            expect(loc("#power-limits [name=vmax]")).to_have_value("1.5")
            expect(loc("#go")).to_be_enabled()
            loc("#manual").screenshot(path=str(out / (kind + "-default.png")))
            for ident in ("gas", "vac"):
                bar = loc("#" + ident)
                bar.click(position={"x": bar.bounding_box()["width"] - 2, "y": 5})
            expect(loc("#gas-v")).to_have_text("8.00 m/s")
            expect(loc("#vac-v")).to_have_text("25.00 N")
            loc("#manual").screenshot(path=str(out / (kind + "-max.png")))
            page.screenshot(path=str(out / (kind + "-full.png")))
            step = await_click(page, f, "#step", "step")["frame"]
            assert step["drive"]["speed"] == 8 and step["drive"]["fan"] == 1
            loc("#brake").click()
            expect(loc("#gas-v")).to_have_text("0.00 m/s")
            await_click(page, f, "#step", "step")
            stopped = await_click(page, f, "#step", "step")["frame"]
            assert stopped["drive"]["speed"] == 0 and stopped["drive"]["fan"] == 1
            reset = await_click(page, f, "#reset", "load")
            assert reset["ok"]
            expect(loc("#gas")).to_have_value("1.5")
            expect(loc("#vac-v")).to_have_text("1.00 N")
            report[kind] = dict(maximum=step["drive"], brake=stopped["drive"])
            print("PASS", kind, report[kind], flush=True)
        with page.expect_response(lambda r: playerop(r) == "load") as response:
            loc("#controller").select_option("demo")
        assert response.value.request.post_data_json["config"]["physics"]["vmax"] == 1.5
        assert not report["errors"], report["errors"]
    except Exception:
        page.screenshot(path=str(out / "failure.png"))
        raise
    finally:
        browser.close()


if __name__ == "__main__":
    run_exe(check, "manual")
