param([switch]$Check,[switch]$NoBrowser,[switch]$Report)
$ErrorActionPreference = 'Stop'
$url='http://127.0.0.1:8785/'
$view=if ($Report) { $url+'report' } else { $url }
$existing=$null
try {
    $existing=Invoke-RestMethod -Uri ($url+'api/report/pdf') -TimeoutSec 2 -UseBasicParsing
} catch { $existing=$null }
if ($existing.edition -eq 'pdf' -and $existing.groups.Count -eq 36 -and $existing.source_sha -eq 'e06d9e9989e5a187cbc126a79803c8ac9e0fa68e3bfb56d0eb97c542df057565') {
    Write-Output "工作台已连接 $view"
    if (!$Check -and !$NoBrowser) { Start-Process -FilePath $view }
    return
}
$secret = $env:DEEPSEEK_API_KEY
if (-not $secret) {
    $config = Join-Path (Split-Path -LiteralPath $PSScriptRoot) '嘉淇项目\.local\harness-home\.env'
    if (Test-Path -LiteralPath $config) {
        $line = Select-String -LiteralPath $config -Pattern '^\s*DEEPSEEK_API_KEY\s*=' | Select-Object -First 1
        if ($line) { $secret = $line.Line.Split('=',2)[1].Trim().Trim([char]34,[char]39) }
    }
}
if ($secret -and $secret -notmatch '^sk-[A-Za-z0-9_-]+$') {throw '模型密钥格式错误。'}
$session = New-Object System.Diagnostics.Process
$session.StartInfo.FileName = 'ssh.exe'
$session.StartInfo.Arguments = '-T -o BatchMode=yes -o ExitOnForwardFailure=yes -o ConnectTimeout=10 -o ServerAliveInterval=20 -L 127.0.0.1:8785:127.0.0.1:8785 cs5478 "cd /d F:\NewsSimplification\zh-news && .venv\Scripts\python -X utf8 -m backend.app --tunnel"'
$session.StartInfo.UseShellExecute = $false
$session.StartInfo.RedirectStandardInput = $true
if ($session.StartInfo.PSObject.Properties['StandardInputEncoding']) {
    $session.StartInfo.StandardInputEncoding = [System.Text.UTF8Encoding]::new($false)
}
$null=$session.Start()
try {
    $session.StandardInput.WriteLine([string]$secret)
    $session.StandardInput.Flush()
    $secret=$null
    $ok=$false
    for ($n=0;$n -lt 60;$n++) {
        if ($session.HasExited) {throw '远端程序未启动，请检查 SSH、端口和模型配置。'}
        Start-Sleep -Milliseconds 800
        try {
            $res=Invoke-WebRequest -Uri ($url+'api/news') -TimeoutSec 2 -UseBasicParsing
            if ($res.StatusCode -eq 200) {$ok=$true;break}
        } catch {continue}
    }
    if (!$ok) {throw '工作台连接超时。'}
    Write-Output "已连接 $url"
    if ($Check) {
        $body=[Text.Encoding]::UTF8.GetBytes('{"text":"今天下雨。明天放晴。"}')
        $reply=Invoke-WebRequest -UseBasicParsing -DisableKeepAlive -Uri ($url+'api/check') -Method Post -Body $body -ContentType 'application/json; charset=utf-8'
        $resp=[Text.Encoding]::UTF8.GetString($reply.RawContentStream.ToArray()) | ConvertFrom-Json
        if ($resp.segments.Count -ne 2) {throw '分句检查失败'}
        Write-Output '通过启动与分句检查。'
    } else {
        if (!$NoBrowser) { Start-Process -FilePath $view }
        Write-Output '使用时请保持窗口打开。按 Ctrl+C 关闭工作台。'
        while (!$session.HasExited) {Start-Sleep -Seconds 1}
    }
} finally {
    if (!$session.HasExited) {
        $session.StandardInput.Close()
        if (!$session.WaitForExit(10000)) { $session.Kill() }
    }
    $session.Dispose()
}
