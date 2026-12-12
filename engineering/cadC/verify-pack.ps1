param([string]$Label="SW-C-01")
$ErrorActionPreference='Stop'
$work=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
if($Label -notmatch '^[a-zA-Z0-9-]+$'){throw 'invalid run label'}
$driveRoot=Join-Path $work ('testout\'+$Label)
if(Test-Path -LiteralPath $driveRoot){throw 'test label exists'}
$target=Join-Path $driveRoot '模型复验\微型车'
New-Item -Path $target -ItemType Directory | Out-Null
$files=Get-ChildItem -LiteralPath (Join-Path $work 'release\SWC') -File|Where-Object Extension -Match '^\.(SLDPRT|SLDASM|SLDDRW)$'
if($files.Count -ne 47){throw 'Pack size'}
foreach ($f in $files){Copy-Item -LiteralPath $f.FullName -Destination $target}
if(Test-Path 'R:\'){throw 'R: already mapped'}
& subst.exe 'R:' $driveRoot
if($LASTEXITCODE -ne 0){throw 'test mapping failed'}
try{
 $src='R:\模型复验\微型车'
 if(-not (Test-Path -LiteralPath $src)){throw 'drive mapping unavailable'}
 $fingerprints=(Get-ChildItem $src -File |Sort-Object Name|Get-FileHash).Hash
 & "$PSScriptRoot\assembly.exe" NeedleMini quick $src
 if($LASTEXITCODE -ne 0){throw 'rebuild failed'}
 & "$PSScriptRoot\Sheets.exe" verify $src
 if($LASTEXITCODE -ne 0){throw 'drawing failed'}
 foreach ($cfg in 'CCD_LINE','ANALOG_VIDEO'){
  & "$PSScriptRoot\NeedleSw.exe" "$src\NeedleMini.SLDASM" "$driveRoot\$cfg.glb" $cfg "$PSScriptRoot\views_NeedleMini\occurrences.json"
  if($LASTEXITCODE -ne 0){throw 'GLB conversion failed'}
 }
 $after=(Get-ChildItem $src -File |Sort-Object Name|Get-FileHash).Hash
 if(Compare-Object -ReferenceObject $fingerprints -DifferenceObject $after){throw 'Source hashes changed'}
 Write-Output 'PASS: 47 native source hashes retained'
}finally{
 $mapping=(& subst.exe | Where-Object { $_ -match '^R:\\?:' -or $_ -match '^R:\\' }) -join ''
 if($mapping.Contains($driveRoot)){& subst.exe 'R:' /d; Write-Output 'Released test drive'}
}
