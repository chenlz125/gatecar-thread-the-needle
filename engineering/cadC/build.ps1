param([string]$Name="probe",[string]$Include="",[string]$Target=$PSScriptRoot,[string]$Redist=$env:SW_REDIST)
$ErrorActionPreference='Stop'
$lib=@($Redist,"$env:ProgramFiles\SOLIDWORKS Corp\SOLIDWORKS\api\redist",'D:\Program Files\SOLIDWORKS Corp\SOLIDWORKS\api\redist')|Where-Object {$_ -and (Test-Path -LiteralPath (Join-Path $_ 'SolidWorks.Interop.sldworks.dll'))}|Select-Object -First 1
if(!$lib){throw 'Set SW_REDIST to the SOLIDWORKS 2026 api/redist directory'}
New-Item -ItemType Directory -Force -Path $Target|Out-Null
$cs="$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$extra=@()
if ($Include) { $extra=@($Include.Split(',') | ForEach-Object { Join-Path $PSScriptRoot $_ }) }
& $cs /nologo /target:exe /platform:x64 /optimize+ /debug- /utf8output /codepage:65001 "/link:$lib\SolidWorks.Interop.sldworks.dll" "/link:$lib\SolidWorks.Interop.swconst.dll" /r:System.Web.Extensions.dll /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll /r:System.Drawing.dll /r:System.Windows.Forms.dll "/out:$Target\$Name.exe" "$PSScriptRoot\$Name.cs" @extra
if ($LASTEXITCODE -ne 0){throw 'Compilation error'}
