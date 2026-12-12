# Run after the full steering and bracket scans on a new model.
param([string]$VerifyLabel="SW-C-01")
$ErrorActionPreference='Stop'
$cad=$PSScriptRoot
$base=Split-Path -Parent $cad
$release=Join-Path $base 'release\SWC'
if(Test-Path -LiteralPath $release){throw 'Expected a new release directory.'}
$canonical=Join-Path $cad 'native'
New-Item -Type Directory -Path $canonical -Force | Out-Null
function Export-NeedleAssemblyStage([string]$program,[string]$stage,[string[]]$parameters){
 & (Join-Path $cad "$program.exe") @parameters 2>&1 | Tee-Object -FilePath (Join-Path $base "reports\revC-$stage.log")
 if ($LASTEXITCODE -ne 0){throw "Stage $stage failed"}
}
Export-NeedleAssemblyStage Sheets draw-ccd @('CCD_LINE','NeedleMini_CCD')
Export-NeedleAssemblyStage Sheets draw-pal @('ANALOG_VIDEO','NeedleMini_PAL')
foreach ($mode in 'CCD_LINE','ANALOG_VIDEO') {
 $path=Join-Path $canonical "$mode.glb"
 Export-NeedleAssemblyStage NeedleSw "source-$mode" @((Join-Path $cad 'model\NeedleMini.SLDASM'),$path,$mode,(Join-Path $cad 'views_NeedleMini\occurrences.json'))
 Copy-Item -LiteralPath $path -Destination (Join-Path $cad "$mode.glb")
}
Export-NeedleAssemblyStage Sheets pack @('pack',$release)
& "$cad\verify-pack.ps1" $VerifyLabel 2>&1 | Tee-Object -FilePath (Join-Path $base "reports\revC-reopen.log")
Export-NeedleAssemblyStage ImportAudit import @()
Export-NeedleAssemblyStage StepFile step @()
Write-Output 'Assembly, both drawings, reference checks and read-only import complete.'
