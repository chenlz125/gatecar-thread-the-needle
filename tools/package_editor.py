"""Build the installable editor companion from the repository's shared editor."""
from pathlib import Path
import zipfile

root = Path(__file__).resolve().parents[1]
files = {
    "gatecar-plugin.json": "editor-plugin.json",
    "editor_plugin.py": "editor_plugin.py",
    "launcher.html": "launcher.html",
    "map-editor.html": "map-editor.html",
    "scene.json": "gatecar-plugin.json",
    "LICENSE": "LICENSE",
}
output = root / "thread-the-needle-editor.zip"
with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
    for target, source in files.items():
        info = zipfile.ZipInfo(target, date_time=(2026, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        archive.writestr(info, (root / source).read_text(encoding="utf-8").encode("utf-8"))
print(output)
