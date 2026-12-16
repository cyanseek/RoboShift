param(
    [string] $Name = (Get-Date -Format 'yyyyMMdd-HHmmss'),
    [switch] $KeepWave,
    [switch] $BuildOnly
)
$ErrorActionPreference='Stop'
if ($Name -notmatch '^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$') { throw 'Choose an alphanumeric run name.' }
$framework=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319'
if (!(Test-Path "$framework\csc.exe")) {$framework=Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319'}
$exe=Join-Path $PSScriptRoot 'Observe.exe'
& "$framework\csc.exe" /nologo /codepage:65001 /langversion:5 /optimize+ /warn:4 /r:System.Core.dll /r:System.Web.Extensions.dll "/r:$framework\WPF\System.Speech.dll" "/out:$exe" "$PSScriptRoot\Observe.cs"
if ($LASTEXITCODE -ne 0) { throw 'Build failed.' }
if ($BuildOnly) { return }
$run=Join-Path $PSScriptRoot "runs\$Name"
if (Test-Path -LiteralPath $run) {throw 'The named run already exists.'}
$flags=@()
if ($KeepWave) { $flags+='--keep-wave' }
& $exe "$PSScriptRoot\phrases.txt" $run @flags
$exit=$LASTEXITCODE
if (!(Test-Path "$run\observations.json")) { throw 'No observation log. Check the zh-CN desktop recognizer and voice.' }
@('Observe.cs','phrases.txt','protocol.md','run.ps1') | ForEach-Object {
    '{0}  {1}' -f (Get-FileHash -LiteralPath (Join-Path $PSScriptRoot $_)).Hash.ToLowerInvariant(),$_
} | Set-Content -Encoding ASCII "$run\capture.sha256"
if (Test-Path "$PSScriptRoot\summarize.py") {
    & python -B -X utf8 "$PSScriptRoot\summarize.py" $run
    if ($LASTEXITCODE -ne 0) { throw 'Audit failed. Raw events are preserved.' }
}
if ($exit -ne 0) { throw 'Incomplete sequence. Inspect the recorded data before use.' }
