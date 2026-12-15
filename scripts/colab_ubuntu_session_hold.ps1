# Keeps only the local Ubuntu session resident. No cloud calls or secrets.
param([Parameter(Mandatory=$true)][int]$OwnerPid)
$ErrorActionPreference='Stop'
$owner=Get-Process -Id $OwnerPid -ErrorAction Stop
if ($owner.SessionId -ne (Get-Process -Id $PID).SessionId) { exit 3 }
$ownerHandle=$owner.Handle
$m=[Threading.Mutex]::new($false, "Local\Ai-iClone.UbuntuSession.$OwnerPid")
$own=$false
$p=$null
try {
    try { $own=$m.WaitOne(0) } catch [Threading.AbandonedMutexException] { $own=$true }
    if(-not $own){ exit 0 }
    $p=[Diagnostics.Process]::new()
    $p.StartInfo.FileName=Join-Path $env:SystemRoot 'System32\wsl.exe'
    $p.StartInfo.Arguments='-d Ubuntu --exec /usr/bin/cat'
    $p.StartInfo.UseShellExecute=$false
    $p.StartInfo.CreateNoWindow=$true
    $p.StartInfo.RedirectStandardInput=$true
    if(-not $p.Start()){exit 4}
    while(-not $owner.WaitForExit(2000) -and -not $p.HasExited){}
} finally {
    if($null -ne $p){
        try { $p.StandardInput.Close(); if(-not $p.WaitForExit(3000)){$p.Kill()} } catch {}
        $p.Dispose()
    }
    if($own){$m.ReleaseMutex()}
    $m.Dispose()
    $owner.Dispose()
}
