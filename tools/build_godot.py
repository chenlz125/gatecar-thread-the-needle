"""Build a Windows Godot worker in a clean copy of the supplied project."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'engineering/godot'
TEMPLATE_SHA='c2e4a65060481139ef212236a500ca5c9a328db8d7eeb5203cdf4cdaa97b4186'
def rebuild(args):
    if os.name!='nt':raise SystemExit('Windows x64 is required for this export.')
    editor=args.godot.resolve(strict=True)
    tools=editor.parent/'GodotSharp/Tools/nupkgs'
    if not (tools/'Godot.NET.Sdk.4.6.3.nupkg').is_file() or editor.suffix.lower()!='.exe':
        raise SystemExit('Point --godot to the 4.6.3 .NET editor with its GodotSharp directory.')
    dotnet=shutil.which('dotnet')
    if not dotnet or not any(v.startswith('8.0.') for v in subprocess.check_output([dotnet,'--list-sdks'],text=True).splitlines()):
        raise SystemExit('Install .NET 8 SDK (x64) to rebuild the project.')
    template=args.template.resolve(strict=True) if args.template else None
    if template and hashlib.sha256(template.read_bytes()).hexdigest()!=TEMPLATE_SHA:
        raise SystemExit('Expected the official Godot 4.6.3 .NET Windows x86_64 release template.')
    offline=args.offline_packages.resolve(strict=True) if args.offline_packages else None
    if not (SOURCE/'project.godot').is_file():raise SystemExit('Missing project.godot')
    if args.check_only:
        print('Godot 4.6.3 .NET editor, .NET SDK and project found. No export performed.')
        return
    dst=ROOT/'build'/('godot-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+str(os.getpid()))
    project=dst/'project'
    export=dst/'export'
    project.mkdir(parents=True);export.mkdir()
    for f in SOURCE.iterdir():
        if f.is_file() and f.suffix in ('.cs','.tscn','.godot','.uid','.sln','.csproj','.cfg'):
            shutil.copyfile(f,project/f.name)
    if template:
        preset=project/'export_presets.cfg'
        preset.write_bytes(preset.read_bytes().replace(b'custom_template/release=""',
            ('custom_template/release="'+template.as_posix()+'"').encode()))
    doc=ET.Element('configuration');sources=ET.SubElement(doc,'packageSources')
    ET.SubElement(sources,'clear')
    ET.SubElement(sources,'add',key='godot',value=str(tools))
    ET.SubElement(sources,'add',key='packages',value=str(offline) if offline else 'https://api.nuget.org/v3/index.json')
    ET.ElementTree(doc).write(project/'NuGet.Config',encoding='utf-8',xml_declaration=True)
    (project/'global.json').write_text(json.dumps({'sdk':{'version':'8.0.100','rollForward':'latestFeature'}}))
    print('Building in',dst,flush=True)
    subprocess.run([dotnet,'build','NeedleMini.csproj','-c','ExportRelease','-v','minimal'],cwd=project,check=True)
    for phase,opts in [('import',['--import']),('export',['--export-release','Windows Desktop',export/'NeedleMini.exe'])]:
        with (dst/(phase+'.txt')).open('wb') as sink:
            subprocess.run([editor,'--headless','--audio-driver','Dummy','--path',project,
                            '--log-file',dst/(phase+'.log'),*opts],cwd=project,check=True,
                           stdout=sink,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
    zip_path=dst/'thread-the-needle.zip'
    for tool,target in [('tools/pack_godot.py',export),('tools/package.py',zip_path),('engineering/tools/verify.py',zip_path)]:
        subprocess.run([sys.executable,'-I','-B','-X','utf8',ROOT/tool,target],cwd=ROOT,check=True)
    print('GODOT BUILD OK',zip_path)
if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--godot',type=Path,required=True)
    cli.add_argument('--template',type=Path)
    cli.add_argument('--offline-packages',type=Path)
    cli.add_argument('--check-only',action='store_true')
    rebuild(cli.parse_args())
