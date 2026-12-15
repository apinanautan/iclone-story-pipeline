# Uses only the current Windows account's DPAPI credential.
# No credential is emitted, written in plaintext, or passed as a command argument.
param([switch]$Silent)
$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Security\Microsoft.PowerShell.Security.psd1') -ErrorAction Stop
$path = Join-Path $env:LOCALAPPDATA 'Ai-iClone\Secure\ColabReset.pin.dpapi'
if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { exit 10 }
$native=Join-Path $PSScriptRoot 'colab_keyring_unlock_native.py'
$linux=(& wsl.exe -d Ubuntu --exec wslpath -a $native | Select-Object -Last 1)
if ($LASTEXITCODE -ne 0 -or -not $linux) { exit 11 }
$secret=ConvertTo-SecureString ([IO.File]::ReadAllText($path))
$ptr=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
try {
  $ok=[Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) | & wsl.exe -d Ubuntu --exec '/usr/bin/timeout' '6' 'python3' $linux 2>$null
  $rc=$LASTEXITCODE
  if (-not $Silent) { $ok | Where-Object { $_ -match '^NATIVE_FAILURE \w+ \d+$' } }
  if ($rc -eq 0 -and $ok -contains 'STORED_PIN_SUBMITTED_TO_NATIVE_DIALOG') {
    if (-not $Silent) { 'Native Colab keyring dialog received saved credential.' }
    exit 0
  }
  exit 12
} finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
