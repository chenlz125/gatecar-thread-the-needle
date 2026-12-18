"""Verify rest after braking, including lateral velocity, travel and yaw on real Godot."""
from pathlib import Path
import json
import math
import tempfile
from world import Client, configurations, grid, preset, scene, distance


def park(client, kind, heading=0, steer=0, moving=True, fan=1, mesh=False, axle="rear"):
    objects = [grid(1.5, 1.5, 1.2, 1.2)] if mesh else []
    cfg = scene(preset(kind, slow=True), objects, origin=(1.5, 1.5, heading))
    cfg["physics"]["driveAxle"] = axle
    start = client.load(cfg)["car"]
    rolling = client.ticks(65, .55, steer, fan)["car"] if moving else start
    a = client.ticks(250, 0, steer, fan)["car"]
    b = client.ticks(550, 0, steer, fan)["car"]
    c = client.ticks(1, 0, steer, fan)["car"]
    row = dict(kind=kind, heading=heading, steer=steer, moving=moving, fan=fan, mesh=mesh, axle=axle,
               drift_mm=1000*distance(a, b), path_mm=1000*(b["dist"]-a["dist"]),
               speed=max(math.hypot(q["vx"], q["vy"]) for q in (a,b,c)),
               yaw_rate=max(abs(q["w"]) for q in (a,b,c)), suction=b["suction"])
    print(json.dumps(row), flush=True)
    if moving:
        assert rolling["speed"] > .1 and distance(rolling, a) > .001, "braking must preserve inertia"
    else:
        assert distance(start, a) < 1e-5
    if fan == 1 and not mesh:
        assert abs(b["suction"]-25) < .002
    assert row["drift_mm"] < .1 and row["path_mm"] < .1, row
    assert row["speed"] < .0001 and row["yaw_rate"] < .001, row


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder, Client(Path(folder)) as worker:
        for kind in configurations:
            park(worker, kind)
            park(worker, kind, moving=False)
            park(worker, kind, 22, 14)
            park(worker, kind, 90, -20, axle="all")
            park(worker, kind, 28, 0, mesh=True)
            for fan in (0, .2, .5):
                park(worker, kind, 45, -10, fan=fan)
