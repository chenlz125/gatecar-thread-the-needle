"""Exercise both shipped vehicle profiles on the actual Godot worker."""
from pathlib import Path
import json
import math
import tempfile
from world import Client, configurations, grid, preset, scene


def check(client, kind):
    cfg = scene(preset(kind, slow=True), [], origin=(.25, 1.5, 0), gates=[(3.7, 2.3, 0)])
    physics = cfg["physics"]
    assert (physics["vmax"], physics["fanN"]) == (1.5, 25), physics
    client.load(cfg)
    steady = {}
    for fan, expected in [(0, 0), (.2, 1), (.5, 6.25), (1, 25)]:
        car = client.ticks(340, fan=fan)["car"]
        actual = car["suction"]
        assert abs(actual - expected) < .002, (kind, fan, actual)
        steady[str(fan)] = round(actual, 4)
    client.ticks(330, fan=.2)
    frame = client.ticks(200, 1.5, 0, .2)
    assert frame["drive"]["speed"] == 1.5
    assert 1.3 < frame["car"]["speed"] <= 1.51
    observed = frame["car"]["speed"]
    demo = preset(kind, mode="demo", slow=True)
    client.load(demo)
    default_fan = client.ticks(290)["car"]["suction"]
    assert abs(default_fan - 1) < .01, default_fan
    physics.update(vmax=8, fanN=25)
    client.load(cfg)
    full = client.ticks(360, fan=1)["car"]["suction"]
    assert abs(full - 25) < .002
    for speed in (8, -8):
        f = client.ticks(12, speed, 0, 1)
        assert f["drive"]["speed"] == speed and math.isfinite(f["car"]["speed"])
    cfg["map"]["objects"].append(grid(.25, 1.5, .46, .4))
    client.load(cfg)
    covered = client.ticks(360, fan=1)["car"]
    assert covered["mesh"] > .999 and abs(covered["suction"] - 4.0) < .005
    return dict(steady_N=steady, at_1s_mps=observed, full_N=full, grid_N=covered["suction"])


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder, Client(Path(folder)) as w:
        print(json.dumps({name: check(w, name) for name in configurations}, indent=2))
