# Release checks

Use an unmodified GateCar host, configured with `GATECAR_SOURCE`.

| Rule | Enforcement |
| --- | --- |
| Applying a scene must update an already-open native viewport, preserving the current vehicle model. | `tests/verify_in_app.py` checks both models, the visible map title and the 3D renderer's source SHA/polygon count. |
| Exported maps preserve editable layout and plugin identity. | `python -m pytest tests -q` |

The editor is a standalone V2 plugin. Publish its own package with MIT notices.
