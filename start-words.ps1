param([switch]$NoBrowser)
$ErrorActionPreference='Stop'
$url='http://127.0.0.1:8786/words'
$session=New-Object System.Diagnostics.Process
$session.StartInfo.FileName='ssh.exe'
$session.StartInfo.Arguments='-T -o BatchMode=yes -o ExitOnForwardFailure=yes -o ConnectTimeout=8 -o ServerAliveInterval=20 -L 127.0.0.1:8786:127.0.0.1:8786 cs5478 "cd /d F:\NewsSimplification\zh-news && .venv\Scripts\python -X utf8 -m backend.app --tunnel --words"'
$session.StartInfo.UseShellExecute=$false
$session.StartInfo.RedirectStandardInput=$true
$null=$session.Start()
try {
    $session.StandardInput.WriteLine('')
    for ($i=0; $i -lt 45; $i++) {
        if ($session.HasExited) {throw 'SSH or remote service stopped'}
        try { $resp=Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec 2; if ($resp.StatusCode -eq 200) {break} } catch {}
        Start-Sleep -Milliseconds 500
    }
    if (!$resp) {throw 'Local word service not ready'}
    Write-Output $url
    if (!$NoBrowser) {Start-Process -FilePath $url}
    while (!$session.HasExited) {Start-Sleep -Seconds 2}
} finally {
    if (!$session.HasExited) {
        $session.StandardInput.Close()
        if (!$session.WaitForExit(10000)) { $session.Kill() }
    }
    $session.Dispose()
}
