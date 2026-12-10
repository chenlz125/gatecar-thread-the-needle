"""Build the single installable APP editor package."""
from pathlib import Path
import zipfile
ROOT = Path(__file__).resolve().parents[1]
output = ROOT/'thread-the-needle.zip'
with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as package:
    for name in ('gatecar-plugin.json','entry.py','editor.js','map-editor.html','scene.json','README.md','NOTICE.md','LICENSE','CHANGELOG.md'):
        package.write(ROOT/name,name)
print(output)
