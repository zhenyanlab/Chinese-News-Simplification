param(
    [Parameter(ParameterSetName='Report')][ValidateRange(1,999999)][int]$SourceVersion=104,
    [Parameter(ParameterSetName='Report')][ValidateRange(105,999999)][int]$Version=105,
    [Parameter(ParameterSetName='Report')][ValidateRange(1,999999)][int]$ReplaceGeneration,
    [Parameter(Mandatory=$true,ParameterSetName='Text')][ValidateNotNullOrEmpty()][string]$Text,
    [switch]$News,
    [switch]$Details
)
$ErrorActionPreference='Stop'
$oldEncoding=$OutputEncoding
$oldConsole=[Console]::OutputEncoding
try {
    $OutputEncoding=[System.Text.UTF8Encoding]::new($false)
    [Console]::OutputEncoding=$OutputEncoding
    $cmd='cd /d F:\NewsSimplification\zh-news && .venv\Scripts\python -X utf8 -m backend.publish_h'
    if ($News) {
        $cmd+=' --news'
        if (!$PSBoundParameters.ContainsKey('Version')) { $Version=106 }
    }
    if ($Details) { $cmd+=' --details' }
    if ($PSCmdlet.ParameterSetName -eq 'Text') {
        $Text | ssh.exe -T -o BatchMode=yes -o ConnectTimeout=10 cs5478 ($cmd+' --stdin')
    } else {
        $cmd+=" --source $SourceVersion --version $Version"
        if ($ReplaceGeneration) { $cmd+=" --replace-generation $ReplaceGeneration" }
        ssh.exe -T -o BatchMode=yes -o ConnectTimeout=10 cs5478 $cmd
    }
    if ($LASTEXITCODE -ne 0) { throw 'H pipeline failed. Check the remote project service and input.' }
    if ($PSCmdlet.ParameterSetName -eq 'Report') {
        $sample=if ($News) {18} else {1}
        Write-Output "http://127.0.0.1:8785/report?version=$Version&q=H$sample"
    }
} finally {
    $OutputEncoding=$oldEncoding
    [Console]::OutputEncoding=$oldConsole
}
