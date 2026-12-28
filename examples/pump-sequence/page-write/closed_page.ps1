# TIA host: a page that, when the CPU asks (Ga.Order = 300), writes ONCE into every member of the charts that was harmful on 2026-12-27.
# $GcDbs = the charts' instance data blocks, set before. Needs $hmi (tia.sh hmi) and 50_ga.scl in the program. Then: closed_test.ps1 on the simulator host
$global:GcBad = 'SW_MAN','SW_TAP','OFF_SQ','RT_DATA.MOP.MAN','RT_DATA.MOP.TAP','RT_DATA.MOP.HALT','RT_DATA.MOP.OFF','RT_DATA.MOP.INIT','RT_DATA.MOP.OPS_ZERO','RT_DATA.MOP.TMS_HALT','RT_DATA.MOP.SACT_DISP'
foreach($t in 'Order','Done','Val','Got','Err','Quality'){ HmiTag $hmi "Ga_$t" ('"Ga".' + $t) | Out-Null }
$names = @(); foreach($d in $GcDbs){ foreach($m in $GcBad){ $n = "gc_$($names.Count)"; HmiTag $hmi $n "`"$d`".$m" | Out-Null; $names += "['$n', $(if($m -like '*SACT_DISP'){ 0 } else { 1 })]" } }
$old = $hmi.Screens.Find('GcMain'); if($old){ $old.Delete() }; $s = $hmi.Screens.Create('GcMain'); $s.Width = 1280; $s.Height = 800
HmiItem $s HmiText 'info' @{ Left = 20; Top = 20; Width = 600; Height = 30; Text = 'chart write test'; ForeColor = '#202020' } | Out-Null
$s.EventHandlers.Create([Enum]::Parse((HmiType 'HmiScreenEventType'), 'Loaded')).Script.ScriptCode = @"
let names = [$($names -join ',')], last = 0;
HMIRuntime.Timers.SetInterval(function(){
  let o = Tags('Ga_Order').Read(); if(o == last || !o){ last = o; return; } last = o; let good = 0, thrown = 0;
  for(let i = 0; i < names.length; i++){ let t = Tags(names[i][0]); try { t.Read(); if(Number(t.QualityCode) == 192) good++; if(o == 300) t.Write(names[i][1]); } catch(x) { thrown++; } }
  Tags('Ga_Got').Write(good); Tags('Ga_Err').Write(thrown); Tags('Ga_Done').Write(o);
}, 500);
"@
$hmi.RuntimeSettings.StartScreen = 'GcMain'; TiaCompile $hdev | select -last 1; $proj.Save(); "page: $($names.Count) tags"
