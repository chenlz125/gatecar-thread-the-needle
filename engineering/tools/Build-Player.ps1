param([string]$Editor=$env:UNITY_EDITOR,[string]$LogName='build.log',[string]$Output='')
$ErrorActionPreference='Stop'
$work=[IO.Path]::GetFullPath("$PSScriptRoot/..")
if(!$Editor){
  $Editor=@("$work/deps/Unity/Editor/Unity.exe","$work/deps/Unity/Unity.exe","$env:ProgramFiles/Unity/Hub/Editor/6000.3.30f1/Editor/Unity.exe")|Where-Object {Test-Path -LiteralPath $_ -PathType Leaf}|Select-Object -First 1
}
if(!$Editor){throw 'Set UNITY_EDITOR to a licensed Unity 6000.3.30f1 editor'}
if(!$Output){$Output="$work/plugin/runtime/player/NeedleMini.exe"}
$project=[IO.Path]::GetFullPath("$work/unity")
$reports=New-Item -ItemType Directory -Force -Path "$work/reports"
$log=Join-Path $reports $LogName
$arguments=@('-batchmode','-nographics','-quit','-projectPath',('"{0}"' -f $project),'-buildTarget','Win64','-executeMethod','NeedleBuild.BuildWindows',('"-needleOutput={0}"' -f ([IO.Path]::GetFullPath($Output))),'-logFile',('"{0}"' -f $log))
Write-Output ("Building Windows x64 with {0}" -f $Editor)
# Keep machine-specific paths out of the CodeView record embedded by Roslyn.
$rsp=Join-Path $project 'Assets\csc.rsp'
$oldRsp=if(Test-Path -LiteralPath $rsp){[IO.File]::ReadAllText($rsp)}else{''}
if($oldRsp -and !($oldRsp.Contains('/pathmap:'))){throw 'Merge the pathmap with the existing custom csc.rsp before using this build script.'}
try{
[IO.File]::WriteAllText($rsp,('/pathmap:"'+$project+'=NeedleMini"'),[Text.UTF8Encoding]::new($false))
$task=Start-Process -WindowStyle Hidden -FilePath $Editor -WorkingDirectory $project -ArgumentList $arguments -PassThru
Write-Output ("PID {0}, log {1}" -f $task.Id,$log)
$task.WaitForExit()
}finally{
 [IO.File]::WriteAllText($rsp,[string]$oldRsp,[Text.UTF8Encoding]::new($false))
}
if(Test-Path $log){
    Select-String -Path $log -Pattern 'error CS[0-9]{4}|warning CS[0-9]{4}|NEEDLE BUILD|Batchmode quit|aborting batchmode' | ForEach-Object {$_.Line} | Select-Object -Last 30
}
if($task.ExitCode -eq 198){
   throw "Unity Editor returned 198. Sign in and activate this editor in Unity Hub, then retry. See $log"
}
if($task.ExitCode -or !(Test-Path -LiteralPath $Output) -or !(Select-String -Path $log -Pattern 'NEEDLE BUILD Succeeded' -Quiet)){
   throw ("Build failed with exit code {0}. See log." -f $task.ExitCode)
}
Get-FileHash $Output -Algorithm SHA256
