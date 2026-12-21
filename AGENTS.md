# Release checks

Use an unmodified GateCar host, configured with `GATECAR_SOURCE`.

| Rule | Enforcement |
| --- | --- |
| The studio occupies the area below the main navigation. Test tab switching, transfer visibility, pause and draft preservation. | `tests/verify_in_app.py` and `engineering/tests/inlineqa.py` |
| Applying a scene must update an already-open native viewport, preserving the current vehicle model. | `tests/verify_in_app.py` checks both models, the visible map title and the 3D renderer's source SHA/polygon count. |
| Exported maps preserve editable layout and plugin identity. | `python -m pytest tests -q` |
| Keep the 200 mm diameter and height, check only posts for the 500 mm setback, preserve seeded cuts, and deliver selected PAL raster sizes. | `tests/test_editor.py`, Suite R22-06, R22-11 and PAL-OUT, `engineering/tests/rulesqa.py` and `engineering/tests/rulesworld.py` |
| Needle maps are explicit open fields; never export a PVC loop or stale sample route. | `tests/test_open_field_editor.py` checks sample/export semantics; host `tests/plugins/test_open_field.py` checks physical camera and stopping behavior. |
| The original host only receives compatible scenes. Keep 270 mm gates and 9–10-gate layouts intact. | `tests/test_editor.py::test_workshop_small_gate_and_native_medium_are_distinct` and `engineering/tests/rulesqa.py` |
| Draws count visits, including repeated gates. Check trigger, timeout, interruptions, penalties and the final timestamp on both cars. | Suite R22-01 through R22-10, `engineering/tests/rulesworld.py`, and `engineering/tests/rules.mjs` |
| Check the settings dialog and toolbar at four viewport sizes. | `engineering/tests/rulesqa.py` checks actual text runs with the hardware list open and closed, plus injected overlap and overflow. |
| SVG labels fit at desktop, small-window and mobile sizes. | `tests/test_open_field_editor.py` measures visible labels and verifies the checker catches injected bad labels. |

The editor is a standalone V2 plugin. Include the GPL-3.0-only LICENSE, NOTICE.md and all required third-party notices in the standalone package.
