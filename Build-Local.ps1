# Windows PowerShell 5.1 or PowerShell 7. Never modifies GateCar or the source project.
[CmdletBinding()]
param(
    [string]$Editor = $env:UNITY_EDITOR,
    [switch]$CheckOnly
)
$ErrorActionPreference = 'Stop'
$version = '6000.3.30f1'
if ($env:OS -ne 'Windows_NT' -or ![Environment]::Is64BitOperatingSystem) {
    throw 'NeedleMini local builds require Windows x64.'
}
if (!$Editor) {
    $Editor = Join-Path $env:ProgramFiles "Unity\Hub\Editor\$version\Editor\Unity.exe"
}
function Get-RequiredFile([string]$Path) {
    if (!(Test-Path -LiteralPath $Path -PathType Leaf)) {
        throw "Missing file: $Path. Check LOCAL-SETUP.md or specify -Editor with the full path to Unity.exe."
    }
    return (Get-Item -LiteralPath $Path)
}
$exe = Get-RequiredFile $Editor
$product = $exe.VersionInfo.ProductVersion
if ($exe.Name -ne 'Unity.exe' -or $product -notmatch ('^' + [regex]::Escape($version) + '($|[_ +\-])')) {
    throw "Expected Unity Editor $version, found '$product' at $Editor."
}
$mono = 'Data\PlaybackEngines\windowsstandalonesupport\Variations\win64_player_nondevelopment_mono\UnityPlayer.dll'
$null = Get-RequiredFile (Join-Path $exe.DirectoryName $mono)
foreach ($relative in @('engineering\unity\Assets\Editor\NeedleBuild.cs','engineering\tools\Build-Player.ps1',
    'engineering\tools\verify.py','tools\stage_source.py','tools\package.py','runtime\toolchain.xz',
    'runtime\toolchain.json','runtime\ChooseController.exe','runtime\python\python314.zip','LOCAL-SETUP.md')) {
    $null = Get-RequiredFile (Join-Path $PSScriptRoot $relative)
}
$py = (Get-RequiredFile (Join-Path $PSScriptRoot 'runtime\python\python.exe')).FullName
& $py -I -B -X utf8 -c "import sys,zipfile,lzma,hashlib; print('Embedded Python',sys.version.split()[0])"
if ($LASTEXITCODE -ne 0) { throw 'Embedded Python self-check failed.' }
Write-Host "Found $product at $($exe.FullName). Windows Mono support and source files OK."
if ($CheckOnly) {
    Write-Host 'Check only. Unity has not started. Sign in and activate in Unity Hub before building.'
    return
}
$stamp = (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + $PID
$stage = Join-Path $PSScriptRoot "build\$stamp"
$work = Join-Path $stage 'work'
& $py -I -B -X utf8 (Join-Path $PSScriptRoot 'tools\stage_source.py') --target $stage
if ($LASTEXITCODE -ne 0) { throw 'Source staging failed.' }
Write-Host "Unity log: $work\reports\player-build.log"
& (Join-Path $work 'tools\Build-Player.ps1') -Editor $exe.FullName -LogName 'player-build.log'
$zip = Join-Path $work 'plugin\thread-the-needle-local.zip'
& $py -I -B -X utf8 (Join-Path $work 'plugin\tools\package.py') --local-player
if ($LASTEXITCODE -ne 0) { throw 'Packaging failed.' }
& $py -I -B -X utf8 (Join-Path $work 'tools\verify.py') $zip --local-player
if ($LASTEXITCODE -ne 0) { throw 'Package verification failed. Do not install this ZIP.' }
$final = Join-Path $stage 'thread-the-needle-local.zip'
Move-Item -LiteralPath $zip -Destination $final -ErrorAction Stop
Write-Host "LOCAL BUILD OK. Install this ZIP using GateCar: $final"
Write-Host "SHA256 $((Get-FileHash -LiteralPath $final -Algorithm SHA256).Hash)"
Write-Host 'Keep this local build private. This script did not install anything or publish any files.'
