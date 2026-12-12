$ErrorActionPreference='Stop'
$root=Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$out=Join-Path $root 'outputs\验收证据'
New-Item -ItemType Directory -Force -Path $out | Out-Null
$views=Join-Path $PSScriptRoot 'views_NeedleMini'
$names=[ordered]@{Iso='CCD';Analog='PAL';Left='左限位';Right='右限位';Side='侧视';Front='前视';Top='俯视';CCD_LINE_adjust_0_low='CCD抬头5度';CCD_LINE_adjust_20_low='CCD低头5度';ANALOG_VIDEO_adjust_0_low='PAL抬头5度';ANALOG_VIDEO_adjust_20_low='PAL低头5度'}
foreach ($key in $names.Keys){
 $source=Join-Path $views "$key.bmp"
 $dest=Join-Path $out ('SW-'+$names[$key]+'.png')
 ffmpeg.exe -loglevel error -y -i $source -frames:v 1 -compression_level 8 $dest
 if($LASTEXITCODE -ne 0){throw "Cannot convert $source"}
}
Write-Output ($names.Count.ToString()+' SW captures')

