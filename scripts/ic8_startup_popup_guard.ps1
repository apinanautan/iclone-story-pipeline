param([switch]$Once,[switch]$DryRun,[int]$IntervalMs=700,[switch]$MissingHairOnly)
# iClone popup guard: closes KNOWN popups automatically so no AI/human has to screenshot + click them.
# Runs forever in the background (installed as a logon task by install_ic8_startup_popup_guard.ps1).
# Reads popup text with UI Automation (iClone popups are Qt, not Win32), presses the whitelisted button
# with UIA Invoke, and falls back to a DPI-aware mouse click (needed for the FBX "Convert All" button).
# Log: %LOCALAPPDATA%\iCloneStartupGuard\guard.log
#
# To add a popup: add a row to $RULES (text that must appear, button name regex). Never add Save/Delete/Overwrite.
$ErrorActionPreference='Continue'
$logDir=Join-Path $env:LOCALAPPDATA 'iCloneStartupGuard'; New-Item -ItemType Directory -Force -Path $logDir|Out-Null
$log=Join-Path $logDir 'guard.log'
function Log([string]$s){Add-Content -Path $log -Encoding UTF8 -Value ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss')+' '+$s)}

Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
Add-Type -Namespace G -Name U -MemberDefinition @'
[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
[DllImport("user32.dll")] public static extern bool SetCursorPos(int x,int y);
[DllImport("user32.dll")] public static extern bool GetCursorPos(out POINT p);
[DllImport("user32.dll")] public static extern void mouse_event(int f,int x,int y,int d,int e);
[DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
public struct POINT{public int X,Y;}
public delegate bool EnumProc(IntPtr h,IntPtr l);
[DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc e,IntPtr l);
[DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr w,out uint p);
[DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr w);
'@
[G.U]::SetProcessDPIAware()|Out-Null
$A=[Windows.Automation.AutomationElement]; $TS=[Windows.Automation.TreeScope]

# name = log tag; text = regex that must match the popup's text; button = regex for the button to press;
# mouse = use a real click (UIA Invoke does not work on that dialog); anyProcess = popup is not owned by iClone.exe
$RULES=@(
 @{name='offline';      text='Failed to establish a connection|proper internet connection'; button='^OK$'},
 @{name='signup';       text='SIGN UP|Sign up|sign up|Sign me up|Why Register'; button='^(No, thank you\.?|No Thanks|Not Now)$'},
 @{name='plugin_compat';text='not compatible with this version of iClone'; button='^(OK|Yes)$'},
 @{name='fbx_import';   text='Import Settings|FBX Import Settings|Convert All'; button='^Convert All$'; mouse=$true},
 @{name='render_reminder'; text='^Reminder'; button='^Discard$'},
 # crash-recovery offer at startup; the saved project file is the source of truth (user 2026-12-17)
 @{name='crash_restore'; text='Unsaved project data found'; button='^Cancel$'},
 # multi-mesh set FBX (room + furniture from Angelo): keep pieces as sub-props so chairs stay movable
 @{name='fbx_subprops'; text='break up the meshes into sub-props'; button='^Yes$'}
)

function TextOf($el){
 $parts=New-Object System.Collections.Generic.List[string]
 $parts.Add($el.Current.Name)
 try{ $el.FindAll($TS::Descendants,[Windows.Automation.Condition]::TrueCondition)|%{ if($_.Current.Name){$parts.Add($_.Current.Name)} } }catch{}
 ($parts -join "`n")
}
# Require the exact live missing-hair report, not a generic OK or a progress/save dialog.
function MissingHairReport([string]$dialogClass,[string]$title,[string[]]$labels,[string[]]$buttons){
 if($dialogClass -ne 'IC::CPluginDialog' -or $title -ne 'iClone 8'){return $false}
 if($buttons.Count -ne 3 -or @(Compare-Object @('Auto Search','Browse','OK') @($buttons|Sort-Object)).Count -ne 0){return $false}
 if($labels -notcontains 'Missing file(s) :' -or $labels -notcontains 'File Path' -or $labels -notcontains 'File Extension'){return $false}
 if(@($labels|Where-Object {$_ -eq 'Missing'}).Count -ne 3){return $false}
 $paths=@($labels|Where-Object {$_ -match '^[A-Za-z]:\\'})
 $expected=@('id','root','specular')|ForEach-Object {"A:\3D\projects\reallusion\male hair\textures\tex_short_straight_hair_$_.tga"}
 if($paths.Count -ne 3 -or @(Compare-Object @($expected|Sort-Object) @($paths|Sort-Object)).Count -ne 0){return $false}
 return $true
}
function Press($el,$btn,$mouse){
 if(-not $mouse){ try{ $btn.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke(); return 'invoke' }catch{} }
 $r=$btn.Current.BoundingRectangle; if($r.Width -le 0){return 'no-rect'}
 $p=New-Object G.U+POINT; [G.U]::GetCursorPos([ref]$p)|Out-Null
 try{[G.U]::SetForegroundWindow([IntPtr]$el.Current.NativeWindowHandle)|Out-Null}catch{}
 Start-Sleep -Milliseconds 150
 [G.U]::SetCursorPos([int]($r.X+$r.Width/2),[int]($r.Y+$r.Height/2))|Out-Null; Start-Sleep -Milliseconds 80
 [G.U]::mouse_event(2,0,0,0,0); [G.U]::mouse_event(4,0,0,0,0)
 Start-Sleep -Milliseconds 80; [G.U]::SetCursorPos($p.X,$p.Y)|Out-Null   # put the user's mouse back
 'click'
}

$seen=@{}
Log "START once=$Once dryrun=$DryRun"
do{
 try{
  $ic=@(Get-Process -Name iClone -ErrorAction SilentlyContinue|%{$_.Id})
  if($ic.Count -gt 0){
   # Win32 EnumWindows sees every visible top-level window of iClone.exe, including owned dialogs that
   # UIA does not list under the desktop (FBX "Import Settings" = IC::CExternalImportDlg on the primary display)
   $script:hw=New-Object 'System.Collections.Generic.List[System.IntPtr]'
   $cb=[G.U+EnumProc]{ param([IntPtr]$h,[IntPtr]$l); [uint32]$p=0; [void][G.U]::GetWindowThreadProcessId($h,[ref]$p)
     if(($ic -contains [int]$p) -and [G.U]::IsWindowVisible($h)){ $script:hw.Add($h) }; return $true }
   [void][G.U]::EnumWindows($cb,[IntPtr]::Zero)
   $cands=@(); foreach($h in $script:hw){ try{ $cands+=$A::FromHandle($h) }catch{} }
   foreach($w in @(1)){
    foreach($d in $cands){
     $rc=$d.Current.BoundingRectangle
     if($rc.Width -le 0 -or $rc.Width -gt 1300 -or $rc.Height -gt 1000){continue}   # popups are small; big = panels
     if($d.Current.ClassName -eq 'IC::CPluginDialog' -and $d.Current.Name -eq 'iClone 8'){
      $all=$d.FindAll($TS::Descendants,[Windows.Automation.Condition]::TrueCondition)
      $labels=@($all|ForEach-Object {$_.Current.Name}|Where-Object {$_})
      $buttons=@($all|Where-Object {$_.Current.ControlType -eq [Windows.Automation.ControlType]::Button -and $_.Current.IsEnabled -and -not $_.Current.IsOffscreen -and -not [string]::IsNullOrWhiteSpace($_.Current.Name)})
      if(MissingHairReport $d.Current.ClassName $d.Current.Name $labels @($buttons|ForEach-Object {$_.Current.Name.Trim()})){
       $b=@($buttons|Where-Object {$_.Current.Name.Trim() -eq 'OK'})
       $id=[IntPtr]$d.Current.NativeWindowHandle
       $key="$id-missing_hair"
       if($b.Count -eq 1 -and -not $seen.ContainsKey($key)){
        $seen[$key]=1
        if($DryRun){Log "DRYRUN missing_hair -> 'OK'";}
        else{
         $pattern=$null
         if($b[0].TryGetCurrentPattern([Windows.Automation.InvokePattern]::Pattern,[ref]$pattern)){
          try{
           $pattern.Invoke()
           for($wait=0;$wait -lt 15 -and [G.U]::IsWindowVisible($id);$wait++){Start-Sleep -Milliseconds 100}
           if(-not [G.U]::IsWindowVisible($id)){Log "CLOSED missing_hair -> 'OK' (verified)"}
           else{Log "NOTICE missing_hair invoked, dialog still visible; no further click"}
          }catch{Log "NOTICE missing_hair could not invoke; no further click"}
         }else{Log "NOTICE missing_hair lacks accessible OK; no automatic click"}
        }
       }
       continue
      }
     }
     if($MissingHairOnly){continue}
     $txt=TextOf $d
     foreach($rule in $RULES){
      if($txt -notmatch $rule.text){continue}
      $cond=New-Object Windows.Automation.PropertyCondition($A::ControlTypeProperty,[Windows.Automation.ControlType]::Button)
      $btn=$d.FindAll($TS::Descendants,$cond)|?{ $_.Current.Name.Trim() -match $rule.button }|select -First 1
      if(-not $btn){continue}
      $key="$($d.Current.NativeWindowHandle)-$($rule.name)-"+[int]((Get-Date).TimeOfDay.TotalSeconds/3)
      if($seen.ContainsKey($key)){continue}; $seen[$key]=1
      if($DryRun){Log "DRYRUN $($rule.name) -> '$($btn.Current.Name)'"; continue}
      $how=Press $d $btn $rule.mouse
      Log "CLOSED $($rule.name) -> '$($btn.Current.Name)' ($how)"
      break
     }
    }
   }
  }
 }catch{Log ('ERROR '+$_.Exception.Message)}
 if($seen.Count -gt 500){$seen=@{}}
 if(-not $Once){Start-Sleep -Milliseconds ([Math]::Max(300,$IntervalMs))}
}while(-not $Once)
Log 'END'
