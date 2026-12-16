param(
 [ValidateSet('Sim','Suite','Bench','Loop','LocalChannel','ProbeSdk')][string]$Test='Suite',
 [string]$Additional=''
)
$ErrorActionPreference='Stop'
# Standalone numerical checks share the model and IPC code, but have no Jolt or editor dependency.
# Game-engine contact tests use run-world.ps1 against the packaged executable.
$project=Join-Path $PSScriptRoot 'CoreChecks.csproj'
$files=@()
if($Test -eq 'Suite'){$files+='SuiteBank.cs','SuiteDrive.cs','SuiteTrace.cs'}
if($Test -in 'Suite','LocalChannel','Loop','ProbeSdk'){$files+='FreeSpace.cs'}
if ($Additional) {
 foreach($item in $Additional.Split(',')){
  if($item -notin 'FreeSpace.cs','SuiteBank.cs','SuiteDrive.cs','SuiteTrace.cs'){throw "Unsupported helper $item"}
  if($item -notin $files){$files+=$item}
 }
}
$props=@("-p:Check=$Test","-p:BaseIntermediateOutputPath=obj/$Test/","-p:BaseOutputPath=bin/$Test/")
foreach($item in $files){$props+=("-p:Include"+[IO.Path]::GetFileNameWithoutExtension($item)+"=true")}
if ($Test -eq 'LocalChannel') {
 $target=Join-Path $PSScriptRoot 'bin\LocalChannel\standalone'
 if($env:NEEDLE_NUGET){$props+=@('--source',$env:NEEDLE_NUGET)}
 & dotnet publish $project -c Release -r win-x64 --self-contained true -p:DisableTransitiveFrameworkReferenceDownloads=true -o $target @props
 if($LASTEXITCODE){throw 'LocalChannel export failed'}
 Write-Output (Join-Path $target 'LocalChannel.exe')
 return
}
& dotnet build $project -c Release -v minimal --nologo @props
if($LASTEXITCODE -ne 0){throw "Compilation error"}
Write-Output (Join-Path $PSScriptRoot "bin\$Test\Release\net8.0\$Test.dll")
