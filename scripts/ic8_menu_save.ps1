# Save the open iClone project by REAL mouse clicks on the visible File menu (user 2026-11-30:
# "ก็ทำ script ไว้แล้ว" / "ทำไมต้องมาคอยบอกใหม่ทุกครั้ง"). No Ctrl+S, no RLPy save API.
#   ic8_menu_save.ps1 save                 -> File > Save Project
#   ic8_menu_save.ps1 probe                -> open the File menu, print where it is, close it (no save)
#   ic8_menu_save.ps1 saveas "<new path>"  -> File > Save Project As, type the path, press the dialog's OK button
# Prints OK/FAIL lines; exit 0 only when the file on disk changed and iClone's title shows it.
param([string]$cmd = "save", [string]$path = "")
$ErrorActionPreference = "Stop"
Add-Type -TypeDefinition @'
using System; using System.Text; using System.Collections.Generic; using System.Runtime.InteropServices;
public class MS {
  public struct R { public int L, T, Rr, B; }
  public struct P { public int X, Y; }
  public delegate bool CB(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool EnumWindows(CB cb, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr p, CB cb, IntPtr l);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out R r);
  [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr h, ref P p);
  [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern IntPtr WindowFromPoint(P p);
  [DllImport("user32.dll")] public static extern IntPtr GetAncestor(IntPtr h, int f);
  [DllImport("user32.dll")] public static extern IntPtr GetParent(IntPtr h);
  [DllImport("user32.dll")] public static extern IntPtr GetDlgItem(IntPtr h, int id);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int x, int y, int w, int hh, int f);
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(int f, int x, int y, int d, int e);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetClassName(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr SendMessage(IntPtr h, int m, IntPtr w, string l);
  [DllImport("user32.dll")] public static extern IntPtr PostMessage(IntPtr h, int m, IntPtr w, IntPtr l);
  public static string Cls(IntPtr h) { var s = new StringBuilder(256); GetClassName(h, s, 256); return s.ToString(); }
  public static List<IntPtr> Tops(uint pid) { var r = new List<IntPtr>(); EnumWindows((h, l) => { uint p; GetWindowThreadProcessId(h, out p); if (p == pid && IsWindowVisible(h)) r.Add(h); return true; }, IntPtr.Zero); return r; }
  public static List<IntPtr> Kids(IntPtr p) { var r = new List<IntPtr>(); EnumChildWindows(p, (h, l) => { r.Add(h); return true; }, IntPtr.Zero); return r; }
}
'@
[MS]::SetProcessDPIAware() | Out-Null
function Fail($m) { "FAIL: $m"; exit 1 }
function Click($x, $y) { [MS]::SetCursorPos($x, $y) | Out-Null; Start-Sleep -Milliseconds 120; [MS]::mouse_event(2,0,0,0,0); Start-Sleep -Milliseconds 60; [MS]::mouse_event(4,0,0,0,0) }

$p = @(Get-Process iClone -ErrorAction SilentlyContinue | ? { $_.MainWindowHandle -ne 0 })
if ($p.Count -ne 1) { Fail "need exactly one iClone window (found $($p.Count))" }
$p = $p[0]; $h = $p.MainWindowHandle; $ipid = [uint32]$p.Id
if ($cmd -eq "saveas") {
  if (-not $path) { Fail "saveas needs a path" }
  if (Test-Path -LiteralPath $path) { Fail "already exists, will not overwrite: $path" }
  New-Item -ItemType Directory -Force (Split-Path $path) | Out-Null
  $target = $path
} else {
  $target = ($p.MainWindowTitle -replace '^iClone 8 - ', '').TrimEnd(' ', '*')
  # the title may show only the file name (2026-11-30: "ท่อน1.iProject" -> save looked unconfirmed for 600 s);
  # pass the full project path as 2nd arg: ic8_menu_save.ps1 save "<full path>"
  if (-not [IO.Path]::IsPathRooted($target)) {
    if ($path -and (Split-Path $path -Leaf) -eq $target) { $target = $path } else { Fail "title shows only '$target': pass the full project path: save `"<path>`"" }
  }
}
$scale = [Math]::Max(1, [MS]::GetDpiForWindow($h)) / 96.0

# 1) File menu: first item of the menu bar at the top-left of the client area
[MS]::SetForegroundWindow($h) | Out-Null; Start-Sleep -Milliseconds 400
$o = New-Object MS+P; [MS]::ClientToScreen($h, [ref]$o) | Out-Null
$fx = $o.X + [int](15 * $scale); $fy = $o.Y + [int](9 * $scale)   # 96-dpi units (measured at 125%: 19,11 px)
$pt = New-Object MS+P; $pt.X = $fx; $pt.Y = $fy
$hit = [MS]::GetAncestor([MS]::WindowFromPoint($pt), 2)
if ($hit -ne $h) {   # something (e.g. the Ai-iclone Preview window) covers the File menu: move it right
  $r = New-Object MS+R; [MS]::GetWindowRect($hit, [ref]$r) | Out-Null
  [MS]::SetWindowPos($hit, [IntPtr]::Zero, $o.X + [int](1300 * $scale), $r.T + [int](300 * $scale), 0, 0, 0x0005) | Out-Null
  Start-Sleep -Milliseconds 300; [MS]::SetForegroundWindow($h) | Out-Null; Start-Sleep -Milliseconds 300
  if ([MS]::GetAncestor([MS]::WindowFromPoint($pt), 2) -ne $h) { Fail "File menu is covered by another window" }
}
$old = [MS]::Tops($ipid)
Click $fx $fy; Start-Sleep -Milliseconds 700
# the opened Qt menu is a new top-level iClone window right below the File item
$menu = [MS]::Tops($ipid) | ? { $old -notcontains $_ } | ? { $r = New-Object MS+R; [MS]::GetWindowRect($_, [ref]$r) | Out-Null; [Math]::Abs($r.L - $o.X) -lt 40 * $scale -and $r.T -gt $fy -and $r.T -lt $fy + 40 * $scale } | select -First 1
if (-not $menu) { Fail "File menu did not open" }
$mr = New-Object MS+R; [MS]::GetWindowRect($menu, [ref]$mr) | Out-Null
if ($cmd -eq "probe") { "OK probe: File at $fx,$fy menu $($mr.L),$($mr.T)-$($mr.Rr),$($mr.B) scale $scale"; Click $fx $fy; exit 0 }   # test only: closes the menu again
# items (iClone 8, 96-dpi units below the menu top): Save Project 65, Save Project As 86
$dy = if ($cmd -eq "saveas") { 86 } else { 65 }
$mtime0 = if (Test-Path -LiteralPath $target) { (Get-Item -LiteralPath $target).LastWriteTimeUtc } else { [datetime]::MinValue }
$old = [MS]::Tops($ipid)
Click ($mr.L + [int](88 * $scale)) ($mr.T + [int]($dy * $scale))

# 2) Save As dialog: the Win32 file dialog of the iClone process
if ($cmd -eq "saveas") {
  $sw = [Diagnostics.Stopwatch]::StartNew(); $dlg = $null
  while (-not $dlg -and $sw.Elapsed.TotalSeconds -lt 20) { Start-Sleep -Milliseconds 400; $dlg = [MS]::Tops($ipid) | ? { [MS]::Cls($_) -eq "#32770" } | select -First 1 }
  if (-not $dlg) { Fail "Save Project As dialog did not open" }
  $edit = [MS]::Kids($dlg) | ? { [MS]::Cls($_) -eq "Edit" -and [MS]::Cls([MS]::GetParent($_)) -eq "ComboBox" } | select -First 1
  if (-not $edit) { Fail "file name box not found in the Save dialog" }
  [MS]::SendMessage($edit, 0x000C, [IntPtr]::Zero, $path) | Out-Null; Start-Sleep -Milliseconds 300
  [MS]::PostMessage([MS]::GetDlgItem($dlg, 1), 0x00F5, [IntPtr]::Zero, [IntPtr]::Zero) | Out-Null   # IDOK = Save
}

# 3) proof: file on disk changed and iClone's title names it without '*'
$name = Split-Path $target -Leaf
$sw = [Diagnostics.Stopwatch]::StartNew(); $last = -2
do {
  Start-Sleep 2
  $f = Get-Item -LiteralPath $target -ErrorAction SilentlyContinue
  $t = (Get-Process -Id $ipid).MainWindowTitle
  $ok = $f -and $f.LastWriteTimeUtc -gt $mtime0 -and $t.EndsWith($name) -and $f.Length -eq $last
  $last = if ($f) { $f.Length } else { -1 }   # size must hold still for one poll (iClone keeps writing after the title changes)
} while (-not $ok -and $sw.Elapsed.TotalSeconds -lt 600)
if (-not $ok) { Fail "save not confirmed after $([int]$sw.Elapsed.TotalSeconds) s (title: $t)" }
"OK menu save: {0} {1:n0} MB at {2} ({3} s)" -f $target, ($f.Length / 1MB), $f.LastWriteTime, [int]$sw.Elapsed.TotalSeconds
exit 0
