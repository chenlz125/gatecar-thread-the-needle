# Release checks

Use an unmodified GateCar host, configured with `GATECAR_SOURCE`.

| Rule | Enforcement |
| --- | --- |
| Applying a scene must update an already-open native viewport, preserving the current vehicle model. | `tests/verify_in_app.py` checks both models, the visible map title and the 3D renderer's source SHA/polygon count. |
| Exported maps preserve editable layout and plugin identity. | `python -m pytest tests -q` |
| Needle maps are explicit open fields; never export a PVC loop or stale sample route. | `tests/test_open_field_editor.py` checks sample/export semantics; host `tests/plugins/test_open_field.py` checks physical camera and stopping behavior. |
| SVG labels fit at desktop, small-window and mobile sizes. | `tests/test_open_field_editor.py` measures visible labels and verifies the checker catches injected bad labels. |

The editor is a standalone V2 plugin. Publish its own package with MIT notices.
