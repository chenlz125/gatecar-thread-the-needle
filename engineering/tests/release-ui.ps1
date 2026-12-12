param([int]$Seconds=240,[int]$Warmup=120)
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:GATECAR_SOURCE=(Resolve-Path "$PSScriptRoot/../deps/gatecar-simulator-1.4.5").Path
$folder=(Resolve-Path "$PSScriptRoot/../reports").Path
$zip=(Resolve-Path "$PSScriptRoot/../plugin/thread-the-needle.zip").Path
Write-Output ((Get-FileHash -LiteralPath $zip).Hash)
$fail=@()
foreach($name in @('offline','actionqa','stepqa','cycleqa','portsqa','rigqa','garageqa','endurance')){
   $extra=@()
   if($name -eq 'actionqa'){$extra=@('--crash')}
   if($name -in @('stepqa','portsqa','rigqa','garageqa')){$extra=@('--film')}
   if($name -eq 'endurance'){$extra=@('--seconds',$Seconds,'--warmup',$Warmup)}
   Write-Output ((Get-Date -Format HH:mm:ss)+' Start '+$name)
   $log=Join-Path $folder ($name+'-release.log')
   & python -X utf8 -B -u "$PSScriptRoot/$name.py" --zip $zip @extra 2>&1 | Out-File -Encoding utf8 $log
   if($LASTEXITCODE -ne 0){$fail+=$name;Get-Content $log -Tail 5}else{Write-Output ('PASS '+$name)}
}
if($fail){throw ('Tests failed: '+($fail -join ', '))}
