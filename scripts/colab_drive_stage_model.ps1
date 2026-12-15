param(
  [Parameter(Mandatory=$true)][string]$RelativeModelPath,
  [string]$DriveModels = 'G:\ไดรฟ์ของฉัน\Colab\Models'
)
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath $DriveModels).Path.TrimEnd('\')
if ([IO.Path]::IsPathRooted($RelativeModelPath)) { throw 'Use a path relative to the Models folder.' }
$model=Get-Item -LiteralPath (Join-Path $root $RelativeModelPath)
if ($model.PSIsContainer -or -not $model.FullName.StartsWith($root+'\',[StringComparison]::OrdinalIgnoreCase) -or $model.Extension -notin '.safetensors','.pth','.pt','.onnx','.ckpt','.bin','.gguf','.npz') { throw 'Not an allowed model file inside the Models folder.' }
$cli='/home/apinan/.local/bin/colab'
$s='ai-iclone-l4'
$rows=& wsl -d Ubuntu -- timeout 15s $cli sessions
if ($LASTEXITCODE -ne 0 -or -not ($rows -match '^\[ai-iclone-l4\].*Hardware:\s*L4\s*\|')) { throw 'No existing L4. No rental was requested.' }
$hash=(Get-FileHash -LiteralPath $model.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
$filename='drivecache_'+($model.BaseName -replace '[^a-zA-Z0-9_.-]','_')+'_'+$hash.Substring(0,12)+$model.Extension.ToLowerInvariant()
if($model.Name -eq 'osnet_x0_25_msmt17.pth'){ $filename='drivecache_osnet_'+$hash.Substring(0,12)+'.pth' }
$remote='/content/colab_studio/'+$filename
function Test-RemoteModel {
  $q="from pathlib import Path; import hashlib; p=Path('$remote'); print('MODEL_CACHE_OK' if p.is_file() and p.stat().st_size==$($model.Length) and hashlib.file_digest(p.open('rb'),'sha256').hexdigest()=='$hash' else 'MODEL_CACHE_MISSING')"
  $out=$q | & wsl -d Ubuntu -- timeout 130s $cli exec -s $s --timeout 120
  if ($LASTEXITCODE -ne 0) { throw 'Could not check the existing L4 model cache.' }
  return (($out -join "\n") -match 'MODEL_CACHE_OK')
}
if (Test-RemoteModel) { Write-Output "VERIFIED $remote"; return }
$tmp=Join-Path ([IO.Path]::GetTempPath()) ('colab-drive-'+[guid]::NewGuid()+$model.Extension)
try {
 Copy-Item -LiteralPath $model.FullName -Destination $tmp
 $w=(& wsl -d Ubuntu -- wslpath -a ($tmp -replace '\\','/')).Trim()
 if($LASTEXITCODE -ne 0 -or -not $w){throw 'Cannot map temporary file to Ubuntu.'}
 & wsl -d Ubuntu -- timeout 900s $cli upload -s $s $w $remote
 if($LASTEXITCODE -ne 0){throw "Colab upload failed (exit $LASTEXITCODE)."}
 if(-not (Test-RemoteModel)){throw 'Uploaded data did not match the Drive file.'}
 Write-Output "VERIFIED $remote"
} finally {
 if (Test-Path -LiteralPath $tmp -PathType Leaf) { Remove-Item -LiteralPath $tmp }
}
