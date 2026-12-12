param([string]$Test="",[string]$Additional="")
$ErrorActionPreference='Stop'
$files=@(Get-ChildItem "$PSScriptRoot\..\unity\Assets\Needle\*.cs"|ForEach-Object {$_.FullName})
$flag='/target:library'
$name='Sim.dll'
if ($Test) { $files+="$PSScriptRoot\$Test.cs";$flag='/target:exe';$name="$Test.exe" }
if ($Additional) { $files+=@($Additional.Split(',')|ForEach-Object {"$PSScriptRoot\$_"}) }
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /codepage:65001 /utf8output /optimize+ /platform:x64 /debug:pdbonly /r:System.Web.Extensions.dll /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll $flag "/out:$PSScriptRoot\$name" @files
if($LASTEXITCODE -ne 0){throw "Compilation error"}
