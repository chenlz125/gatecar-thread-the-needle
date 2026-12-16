# Optional rebuild for maintainers only. The installation ZIP includes a ready-to-run engine.
[CmdletBinding()]
param(
    [string]$Godot = $env:GODOT4,
    [string]$Template = $env:GODOT_WIN64_TEMPLATE,
    [string]$OfflinePackages,
    [switch]$CheckOnly
)
$ErrorActionPreference='Stop'
$py=Join-Path $PSScriptRoot 'runtime\python\python.exe'
$builder=Join-Path $PSScriptRoot 'tools\build_godot.py'
if (!$Godot) {throw 'Supply -Godot with the full path of the Godot 4.6.3 .NET editor.'}
$options=@('--godot',$Godot)
if ($Template) {$options+=@('--template',$Template)}
if ($OfflinePackages) {$options+=@('--offline-packages',$OfflinePackages)}
if ($CheckOnly) {$options+='--check-only'}
& $py -I -B -X utf8 $builder @options
if($LASTEXITCODE){throw 'Godot build failed. See the preceding error.'}
