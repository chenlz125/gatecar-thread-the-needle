param([string]$Tag='C',[string[]]$Cases=@('driving','contact_sweep','rulesworld','exercises','race','control_world','ipc','collect_replay','terrain','acquisition','instance','world'))
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1';$env:OPENBLAS_NUM_THREADS='1'
$report=Join-Path (Split-Path -Parent $PSScriptRoot) 'reports'
$errorsSeen=@()
foreach($name in $Cases){
 if($name -notmatch '^(driving|contact_sweep|rulesworld|exercises|race|control_world|ipc|collect_replay|terrain|acquisition|instance|world)$'){throw "test $name"}
 $extra=@()
 if($name -eq 'driving'){$extra=@('--all')}
 if($name -eq 'collect_replay'){$extra=@('--godot')}
 $file=Join-Path $report ($name+'-'+$Tag+'.log')
 Write-Output ((Get-Date -Format HH:mm:ss)+' Start '+$name)
 & python -X utf8 -B -u "$PSScriptRoot/$name.py" @extra 2>&1 | Out-File -Encoding utf8 $file
 if($LASTEXITCODE -ne 0){$errorsSeen+=$name;Get-Content $file -Tail 8}else{Write-Output ('PASS '+$name)}
}
if($errorsSeen){throw ('Tests failed: '+($errorsSeen -join ', '))}
