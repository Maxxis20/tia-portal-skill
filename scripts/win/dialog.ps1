# dialog.ps1 - answer a dialog by its window title and button name (UI Automation, no screen positions).
#   dialog.ps1 list                         top-level windows with their buttons
#   dialog.ps1 press "<title part>" "<button>" [wait seconds]   press the button; waits for the window (default 0)
param([string]$cmd='list', [string]$title='', [string]$button='OK', [int]$wait=0)
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$A = [Windows.Automation.AutomationElement]; $T = [Windows.Automation.TreeScope]
function Wins { $A::RootElement.FindAll($T::Children, [Windows.Automation.Condition]::TrueCondition) }
function Buttons($w){ $w.FindAll($T::Descendants, (New-Object Windows.Automation.PropertyCondition ($A::ControlTypeProperty, [Windows.Automation.ControlType]::Button))) }
if($cmd -eq 'list'){ foreach($w in Wins){ $n = $w.Current.Name; if($n){ $b = try { (Buttons $w | % { $_.Current.Name } | ? { $_ } | select -First 12) -join ' | ' } catch { '' }; "[$n] pid $($w.Current.ProcessId): $b" } }; exit 0 }
$end = (Get-Date).AddSeconds($wait)
do {
  foreach($w in Wins){ if($w.Current.Name -like "*$title*"){
    foreach($b in Buttons $w){ if($b.Current.Name -eq $button){
      $p = $null; if($b.TryGetCurrentPattern([Windows.Automation.InvokePattern]::Pattern, [ref]$p)){ $p.Invoke(); "pressed '$button' in [$($w.Current.Name)]"; exit 0 } } }
    # a dialog that shows no buttons to UI Automation (a plain message box of another program): find its button
    # windows and send the click message to the one with that text (the first one when the text is empty)
    Add-Type @'
using System; using System.Text; using System.Collections.Generic; using System.Runtime.InteropServices;
public class DlgW32 {
  delegate bool P(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr p, P f, IntPtr l);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
  public static string Click(IntPtr top, string text){
    var found = new List<string>(); IntPtr hit = IntPtr.Zero;
    EnumChildWindows(top, (h, l) => { var c = new StringBuilder(64); GetClassName(h, c, 64); if(c.ToString() == "Button"){ var t = new StringBuilder(128); GetWindowText(h, t, 128); string n = t.ToString().Replace("&", ""); found.Add(n); if(hit == IntPtr.Zero && (text == "" || n == text)) hit = h; } return true; }, IntPtr.Zero);
    if(hit == IntPtr.Zero) return "buttons: " + string.Join(" | ", found.ToArray());
    SendMessage(hit, 0x00F5, IntPtr.Zero, IntPtr.Zero); return "clicked";
  }
}
'@ -ErrorAction SilentlyContinue
    $r = [DlgW32]::Click([IntPtr]$w.Current.NativeWindowHandle, $button)
    if($r -eq 'clicked'){ "pressed '$button' in [$($w.Current.Name)] (by window message)"; exit 0 } else { "[$($w.Current.Name)] $r" } } }
  if((Get-Date) -lt $end){ Start-Sleep -Milliseconds 500 }
} while((Get-Date) -lt $end)
"no window like '$title' with a button '$button'"; exit 1
