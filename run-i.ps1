param(
    [Parameter(ParameterSetName='Report')][ValidateRange(107,999999)][int]$Version=107,
    [Parameter(ParameterSetName='Report')][ValidateRange(1,999999)][int]$ReplaceGeneration,
    [Parameter(Mandatory=$true,ParameterSetName='Text')][ValidateNotNullOrEmpty()][string]$Text,
    [switch]$Offline,
    [switch]$WarmOnly,
    [switch]$Details
)
$ErrorActionPreference='Stop'
$oldEncoding=$OutputEncoding
$oldConsole=[Console]::OutputEncoding
try {
    $OutputEncoding=[System.Text.UTF8Encoding]::new($false)
    [Console]::OutputEncoding=$OutputEncoding
    $cmd='cd /d F:\NewsSimplification\zh-news && .venv\Scripts\python -X utf8 -m backend.publish_i'
    if ($Offline) { $cmd+=' --offline' }
    if ($Details) { $cmd+=' --details' }
    if ($WarmOnly) { $cmd+=' --warm-only' }
    if ($PSCmdlet.ParameterSetName -eq 'Text') { $cmd+=' --stdin' }
    else {
        $cmd+=" --version $Version"
        if ($ReplaceGeneration) { $cmd+=" --replace-generation $ReplaceGeneration" }
    }
    ([string]$Text) | ssh.exe -T -o BatchMode=yes -o ConnectTimeout=10 cs5478 $cmd
    if ($LASTEXITCODE -ne 0) { throw 'I pipeline failed. No incomplete snapshot can be published.' }
    if (!$WarmOnly -and $PSCmdlet.ParameterSetName -eq 'Report') {
        Write-Output "http://127.0.0.1:8785/report?version=$Version&q=I18"
    }
} finally {
    $OutputEncoding=$oldEncoding
    [Console]::OutputEncoding=$oldConsole
}
