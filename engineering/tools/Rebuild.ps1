param([string]$Editor=$env:UNITY_EDITOR,[switch]$RebuildSw,[switch]$RebuildCompiler,[switch]$RebuildSamples,[switch]$UseExistingPlayer)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$pkg=Join-Path $root 'plugin'
foreach($name in 'testout','tmp','reports','reports/geometry','reports/sensors'){New-Item -Path (Join-Path $root $name) -ItemType Directory -Force | Out-Null}
if($RebuildCompiler){& python -X utf8 -B "$pkg/tools/toolchain.py";if($LASTEXITCODE){throw 'compiler dist'}}
if($RebuildSw){
 & "$root/cadC/build.ps1" -Name NeedleSw -Include Glb.cs -Target "$pkg/runtime"
 & "$root/cadC/build.ps1" -Name ChooseController -Target "$pkg/runtime"
}
if($RebuildSamples){ & "$pkg/tools/sdk.ps1" }
if(!$UseExistingPlayer){ & "$PSScriptRoot/Build-Player.ps1" -Editor $Editor -LogName 'player-build.log' }
& python -X utf8 -B "$pkg/tools/package.py" --local-player
if($LASTEXITCODE){throw 'package'}
& python -X utf8 -B "$PSScriptRoot/verify.py" "$pkg/thread-the-needle-local.zip" --local-player
if($LASTEXITCODE){throw 'verify'}
