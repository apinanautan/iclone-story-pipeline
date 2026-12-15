[CmdletBinding()]
param(
  [switch]$Describe,
  [switch]$Preflight,
  [string]$OutputPath,
  [ValidatePattern('^QA_[A-Za-z0-9_]+$')][string]$CameraName='QA_Pose_Multiview',
  [int]$FrameNumber=-1,
  [int]$CenterX,
  [int]$CenterY,
  [int]$FloorZ=0,
  [int]$MoveRow=348,
  [int]$RotateRow=403
)
# Native viewport contact sheet. Setup: iClone foreground on 1920×1080 DISPLAY1,
# Minimal mode; create/select a temporary Linear Camera, not assigned in Switch.
# Position fields must be visible at the given rows. This script never saves,
# renders, deletes a camera, changes actor keys, or edits a production camera.
$ErrorActionPreference='Stop'
$rows=@(
 @{label='FRONT';offset=@(0,-290,105);rot=@('84','0','0')},
 @{label='LEFT';offset=@(-266,-71,109);rot=@('83','0','-74')},
 @{label='RIGHT';offset=@(260,-68,106);rot=@('83','0','75')},
 @{label='TOP';offset=@(0,0,298);rot=@('0','0','0')},
 @{label='REAR 3/4';offset=@(213,131,175);rot=@('67','0','120')}
)
if($Describe){
 [pscustomobject]@{tool='iclone-pose-views';views=@($rows|ForEach-Object{$_.label});capture='native viewport';writes_project=$false;required_setup='Minimal; active and selected temporary QA_ camera not on Switch; known Transform rows; CenterX and CenterY in world cm';options=@('Preflight','FrameNumber','CenterX','CenterY','FloorZ','OutputPath','MoveRow','RotateRow')} | ConvertTo-Json -Compress
 return
}
$root=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$bridge=Join-Path $root 'mcp_server/server.py'
$env:PYTHONIOENCODING='utf-8'
$projectTitle=(Get-Process iClone -ErrorAction Stop).MainWindowTitle
if(!$projectTitle.StartsWith('iClone 8 - ')){throw 'Open the exact iClone 8 project first.'}
function SceneRead([string[]]$ops){
  $body=@{expected_scene=$projectTitle;ops=$ops;timeout_ms=3500}|ConvertTo-Json -Compress
  python -B -X utf8 $bridge --cli scene_command $body | ConvertFrom-Json
}
$v=SceneRead @('scene','cuts','accupose_ui','cameras')
if($v.status -ne 'ok' -or !$v.data.scene){throw 'Live scene identity could not be confirmed.'}
if($FrameNumber -eq -1){$FrameNumber=[int]$v.data.scene.frame}
$sel=$v.data.accupose_ui.selected
if($v.data.scene.frame -ne $FrameNumber -or $v.data.scene.active_camera -ne $CameraName -or
  $sel.Count -ne 1 -or $sel[0].name -ne $CameraName -or @($v.data.cuts|Where-Object {$_[0] -eq $CameraName}).Count){
  throw 'Select the separate QA_ camera at the desired frame. It must be active and not on the Switch track.'
}
$cameraId=$sel[0].object_id
if($Preflight){
 [pscustomobject]@{status='preflight_ok';frame=$FrameNumber;camera=$CameraName;capture_performed=$false}|ConvertTo-Json -Compress
 return
}
if(!$PSBoundParameters.ContainsKey('CenterX') -or !$PSBoundParameters.ContainsKey('CenterY')){throw 'Supply CenterX and CenterY, measured in the current scene.'}
if(!$OutputPath){$OutputPath=Join-Path $env:TEMP ('iClone-Pose5-'+[DateTime]::UtcNow.ToString('yyyyMMdd-HHmmss-fff')+'.png')}
if([IO.Path]::GetExtension($OutputPath) -ine '.png' -or (Test-Path -LiteralPath $OutputPath)){throw 'Specify a new PNG output path, without overwriting an existing file.'}
foreach($r in $rows){$r.pos=@([string]($CenterX+$r.offset[0]),[string]($CenterY+$r.offset[1]),[string]($FloorZ+$r.offset[2]))}
Add-Type -AssemblyName System.Windows.Forms; Add-Type -Namespace PoseTap -Name W -MemberDefinition '[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern System.IntPtr GetForegroundWindow(); [System.Runtime.InteropServices.DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(System.IntPtr h,out uint id); [System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool SetCursorPos(int x,int y); [System.Runtime.InteropServices.DllImport("user32.dll")] public static extern void mouse_event(uint f,uint x,uint y,uint d,System.UIntPtr e);'; $h=[PoseTap.W]::GetForegroundWindow();[uint32]$w=0;[void][PoseTap.W]::GetWindowThreadProcessId($h,[ref]$w);if($w -ne (Get-Process iClone -ErrorAction Stop).Id){throw 'Wrong foreground'};$q=([Windows.Forms.Screen]::AllScreens|Where-Object DeviceName -match 'DISPLAY1$').Bounds; if($q.Width -ne 1920){throw 'Geometry changed'};function Tap([int]$x,[int]$y){[void][PoseTap.W]::SetCursorPos($q.Left+$x,$q.Top+$y);[PoseTap.W]::mouse_event(2,0,0,0,[UIntPtr]::Zero);[PoseTap.W]::mouse_event(4,0,0,0,[UIntPtr]::Zero)};
if($q.Height -ne 1080){throw 'Viewport capture layout requires 1920×1080 DISPLAY1.'}
Add-Type -AssemblyName System.Drawing
function Guard {
  [uint32]$pidNow=0;[void][PoseTap.W]::GetWindowThreadProcessId([PoseTap.W]::GetForegroundWindow(),[ref]$pidNow)
  if($pidNow -ne (Get-Process iClone).Id){throw 'iClone lost foreground.'}
  $r=SceneRead @('scene','accupose_ui')
  if($r.status -ne 'ok' -or $r.data.scene.active_camera -ne $CameraName -or $r.data.accupose_ui.selected.Count -ne 1 -or $r.data.accupose_ui.selected[0].object_id -ne $cameraId -or $r.data.scene.frame -ne $FrameNumber){throw 'Temporary camera, selection or frame changed.'}
}
function Field([int]$x,[int]$y,[string]$value) {
  Tap $x $y
  Start-Sleep -Milliseconds 100
  [Windows.Forms.SendKeys]::SendWait('^a')
  Start-Sleep -Milliseconds 100
  foreach($ch in $value.ToCharArray()){[Windows.Forms.SendKeys]::SendWait([string]$ch);Start-Sleep -Milliseconds 38}
  [Windows.Forms.SendKeys]::SendWait('{ENTER}')
  Start-Sleep -Milliseconds 110
}
$sw=[Diagnostics.Stopwatch]::StartNew()
$w=620;$h=495;$pad=8
$outBmp=[Drawing.Bitmap]::new([int]($w*3+$pad*4),[int](($h+34)*2+$pad*3))
$g=[Drawing.Graphics]::FromImage($outBmp)
$g.Clear([Drawing.Color]::FromArgb(24,27,32))
$font=New-Object Drawing.Font('Segoe UI',16,[Drawing.FontStyle]::Bold)
try{
 for($i=0;$i -lt $rows.Count;$i++){
   Guard
   $r=$rows[$i]
   for($j=0;$j -lt 3;$j++){
      $x=@(1505,1658,1820)[$j]
      Field $x $MoveRow $r.pos[$j]
      Field $x $RotateRow $r.rot[$j]
   }
   Start-Sleep -Milliseconds 650
   Guard
   $raw=New-Object Drawing.Bitmap(766,611)
   $sg=[Drawing.Graphics]::FromImage($raw)
   try{
      $sg.CopyFromScreen(($q.Left+622),($q.Top+135),0,0,$raw.Size)
      $x=$pad+($w+$pad)*($i%3)
      $y=$pad+($h+34+$pad)*[math]::Floor($i/3)
      $g.DrawString($r.label,$font,[Drawing.Brushes]::White,[single]$x,[single]$y)
      $g.DrawImage($raw,[Drawing.Rectangle]::new($x,($y+30),$w,$h))
   } finally {$sg.Dispose();$raw.Dispose()}
 }
 $g.DrawString("FRAME $FrameNumber | MINIMAL VIEWPORT",$font,[Drawing.Brushes]::White,[single](2*($w+$pad)+$pad),[single](($h+34+$pad)+21))
 $outBmp.Save($OutputPath,[Drawing.Imaging.ImageFormat]::Png)
 "views=$($rows.Count), frame=$FrameNumber, seconds=$([math]::Round($sw.Elapsed.TotalSeconds,1))"
}finally{$font.Dispose();$g.Dispose();$outBmp.Dispose()}

"output=$OutputPath"
