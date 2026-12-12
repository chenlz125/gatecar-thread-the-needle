$ErrorActionPreference='Stop'
$plugin=Split-Path -Parent $PSScriptRoot
$bin=Join-Path $plugin 'runtime\examples'
New-Item -ItemType Directory -Path $bin -Force | Out-Null
$python=Join-Path $plugin 'runtime\python\python.exe'
$kit=Join-Path $plugin 'runtime\compile_controller.py'
$cache=Join-Path (Split-Path -Parent $plugin) 'tmp\build-llvm'
New-Item -ItemType Directory -Path $cache -Force | Out-Null
foreach ($lang in @('c','cpp')){
  & $python -I -B $kit "$plugin\sdk\guide.$lang" "$bin\guide-$lang.exe" $cache
  if($LASTEXITCODE -ne 0){ throw "Example failed: $lang" }
}
