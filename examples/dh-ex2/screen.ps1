# Operator screen of DH-ex2: three panels side by side (SCL, function block diagram, ladder), drawn by one
# function, DhPanel, called three times. Run after `tia.sh hmi`:  tia.sh run - < screen.ps1
# In pieces (each under two minutes): tia.sh run '$global:DhNoRun = $true', run the file (defines the functions),
# then  DhTags; DhNew  /  DhPanel 0  /  DhPanel 1  /  DhPanel 2  /  DhDone   one per command.
$global:DhCtl = @(@('ST', 'SCL', 'DH_ST'), @('FBD', 'Function block diagram', 'DH_FBD'), @('LD', 'Ladder', 'DH_LD'))
$global:DhMembers = 'TE2B','TE2B_F','TE1','TE2A','HEAT_SP','DHW_SP','TV1','TV2','P1_RUN','P2_RUN','SUMMER','TE2B_FAULT','TE1_FAULT',
  'TE2A_FAULT','DHW_TEMP_ALM','HEAT_TEMP_ALM','P1_FAULT','P2_FAULT','ALARM_SUM','P1_TRIP','P2_TRIP','SIM_TOUT','SIM_TAP'

function DhTags { foreach($c in $DhCtl){ foreach($m in $DhMembers){ HmiTag $hmi ($c[0] + '_' + $m) ('"' + $c[2] + '_DB".' + $m) | Out-Null } }; 'tags ' + @($hmi.Tags).Count }
function DhNew { $old = $hmi.Screens.Find('Main'); if($old){ $old.Delete() }
  $global:DhS = $hmi.Screens.Create('Main'); $DhS.Width = 1280; $DhS.Height = 800; try { $DhS.BackColor = [Drawing.ColorTranslator]::FromHtml('#DDE2E7') } catch { }
  $hmi.RuntimeSettings.StartScreen = 'Main'; 'screen Main' }

# ---- small parts; $q = tag and item prefix of the panel, $x0 = its left edge
function DhTxt($n, $x, $y, $w, $t, $size = 0, $bold = $false){ $i = HmiItem $DhS HmiText $n @{ Left=$x; Top=$y; Width=$w; Height=$(if($size -gt 16){ 30 } else { 22 }); Text=$t; ForeColor='#1E2A35'; HorizontalTextAlignment='Left' }
  if($size){ try { $i.Font.Size = $size } catch { } }; if($bold){ try { $i.Font.Weight = 'Bold' } catch { } } }
function DhVal($n, $x, $y, $tag, $in = $false, $fmt = '{F1}'){ $i = HmiItem $DhS HmiIOField $n @{ Left=$x; Top=$y; Width=62; Height=26; IOFieldType=$(if($in){ 'InputOutput' } else { 'Output' }) }
  try { $i.OutputFormat = $fmt } catch { }; HmiBind $i ProcessValue $tag }
function DhPipe($n, $x, $y, $len, $col, $vert = $false){ if($vert){ HmiWidget $DhS 'PipeVertical' $n @{ Left=$x; Top=$y; Width=12; Height=$len; BasicColor=$col } | Out-Null }
  else { HmiWidget $DhS 'PipeHorizontal' $n @{ Left=$x; Top=$y; Width=$len; Height=12; BasicColor=$col } | Out-Null } }
# a flashing lamp: a dark lamp, and over it a red flashing one that is visible only while the tag is true
function DhFlashLamp($n, $x, $y, $tag){
  HmiWidget $DhS 'SignalLampRed' $n @{ Left=$x; Top=$y; Width=24; Height=24; BasicColor='#E02020'; LightOff=$true } | Out-Null
  $w = HmiWidget $DhS 'SignalLampRed' ($n + 'f') @{ Left=$x; Top=$y; Width=24; Height=24; BasicColor='#FF2020'; LightOff=$false }
  $f = HmiGen (HmiDyn $w 'BasicColor') (HmiType 'FlashingDynamization') @('BasicColor')     # its own Color is black by default: set both
  $f.Color = [Drawing.ColorTranslator]::FromHtml('#FF2020'); $f.AlternateColor = [Drawing.ColorTranslator]::FromHtml('#501010'); $f.FlashingRate = 'Medium'; $f.FlashingCondition = 'Always'
  HmiBind $w Visible $tag }
function DhLamp($n, $x, $y, $tag, $text, $flash = $false){
  if($flash){ DhFlashLamp $n $x $y $tag }                                                   # a tripped pump's alarm flashes
  else { $w = HmiWidget $DhS 'SignalLampRed' $n @{ Left=$x; Top=$y; Width=24; Height=24; BasicColor='#E02020'; LightOff=$true }
    HmiScript $w LightOff "return !Tags('$tag').Read();" @($tag) }
  DhTxt ($n + 't') ($x + 30) ($y + 1) 170 $text }
# one control loop: district heating side (supply red, return dark red), control valve, heat exchanger, pump, sensor
function DhLoop($q, $x0, $y, $k, $title, $tv, $te, $sp, $pump){
  $n = "${q}_L${k}"
  DhTxt "${n}_h" ($x0 + 116) $y 230 $title 0 $true
  DhPipe "${n}_ps1" ($x0 + 8) ($y + 44) 50 '#D03A2A';  DhPipe "${n}_ps2" ($x0 + 104) ($y + 44) 50 '#D03A2A'
  DhPipe "${n}_pr" ($x0 + 8) ($y + 124) 146 '#8A4A40'
  DhPipe "${n}_so1" ($x0 + 222) ($y + 44) 34 '#E07A30'; DhPipe "${n}_so2" ($x0 + 308) ($y + 44) 104 '#E07A30'
  DhPipe "${n}_si" ($x0 + 222) ($y + 124) 190 '#3A78C8'
  $v = HmiWidget $DhS 'ControlValve' "${n}_valve" @{ Left=($x0 + 56); Top=($y + 14); Width=50; Height=50 }
  HmiScript $v BasicColor "return Tags('${q}_$tv').Read() > 0.5 ? 0xFF2E9E5B : 0xFF8A949E;" @("${q}_$tv")       # open green, closed grey
  HmiWidget $DhS 'HeatExchangerStandard' "${n}_hx" @{ Left=($x0 + 150); Top=($y + 28); Width=76; Height=124 } | Out-Null
  $p = HmiWidget $DhS 'Pump' "${n}_pump" @{ Left=($x0 + 254); Top=($y + 22); Width=56; Height=50 }
  HmiScript $p BasicColor "return Tags('${q}_${pump}_RUN').Read() ? 0xFF2E9E5B : 0xFFD63B2F;" @("${q}_${pump}_RUN")   # running green, stopped or tripped red
  HmiWidget $DhS 'TemeratureSensorVertical' "${n}_ts" @{ Left=($x0 + 350); Top=($y + 6); Width=22; Height=44; BasicColor='#F0C040' } | Out-Null
  DhTxt "${n}_tvl" ($x0 + 10) ($y + 70) 44 "$tv %";    DhVal "${n}_tvv" ($x0 + 56) ($y + 68) "${q}_$tv"
  DhTxt "${n}_pl" ($x0 + 268) ($y + 74) 40 $pump 0 $true
  DhTxt "${n}_tel" ($x0 + 300) ($y + 70) 46 $te;         DhVal "${n}_tev" ($x0 + 348) ($y + 68) "${q}_$te"
  DhTxt "${n}_spl" ($x0 + 300) ($y + 98) 46 'set';       DhVal "${n}_spv" ($x0 + 348) ($y + 96) "${q}_$sp"
  $b1 = HmiItem $DhS HmiButton "${n}_trip" @{ Left=($x0 + 10); Top=($y + 150); Width=96; Height=32; Text="Trip $pump" };   HmiEvent $b1 Tapped "Tags('${q}_${pump}_TRIP').Write(true);"
  $b2 = HmiItem $DhS HmiButton "${n}_reset" @{ Left=($x0 + 112); Top=($y + 150); Width=96; Height=32; Text="Reset $pump" }; HmiEvent $b2 Tapped "Tags('${q}_${pump}_TRIP').Write(false);" }

# DhPanel <0..2>: one controller's panel
function DhPanel([int]$k){ $c = $DhCtl[$k]; $q = $c[0]; $x0 = 4 + 426 * $k
  HmiItem $DhS HmiRectangle "${q}_bg" @{ Left=$x0; Top=4; Width=420; Height=792; BackColor='#F7F9FB' } | Out-Null
  DhTxt "${q}_title" ($x0 + 10) 8 400 $c[1] 20 $true
  DhTxt "${q}_sub" ($x0 + 10) 40 400 ('block ' + $c[2] + ', data block ' + $c[2] + '_DB')
  # outdoor temperature
  HmiWidget $DhS 'TemeratureSensorVertical' "${q}_ots" @{ Left=($x0 + 12); Top=66; Width=22; Height=44; BasicColor='#F0C040' } | Out-Null
  DhTxt "${q}_ol" ($x0 + 40) 68 92 'Outdoor TE2B';  DhVal "${q}_ov" ($x0 + 134) 66 "${q}_TE2B"
  DhTxt "${q}_ofl" ($x0 + 204) 68 50 'filtered';    DhVal "${q}_ofv" ($x0 + 258) 66 "${q}_TE2B_F"
  DhTxt "${q}_osl" ($x0 + 40) 98 180 'Plant: outdoor temperature';  DhVal "${q}_osv" ($x0 + 258) 96 "${q}_SIM_TOUT" $true
  DhLoop $q $x0 132 1 'TC1 domestic hot water' 'TV1' 'TE1' 'DHW_SP' 'P1'
  DhTxt "${q}_tapl" ($x0 + 222) 288 122 'Plant: tapping l/s';       DhVal "${q}_tapv" ($x0 + 348) 284 "${q}_SIM_TAP" $true '{F2}'
  DhLoop $q $x0 336 2 'TC2 heating' 'TV2' 'TE2A' 'HEAT_SP' 'P2'
  $sl = HmiWidget $DhS 'SignalLampYellow' "${q}_sum" @{ Left=($x0 + 224); Top=490; Width=24; Height=24; LightOff=$true }
  HmiScript $sl LightOff "return !Tags('${q}_SUMMER').Read();" @("${q}_SUMMER");  DhTxt "${q}_sumt" ($x0 + 254) 491 150 'SUMMER stop'
  # alarms by name
  DhTxt "${q}_ah" ($x0 + 10) 540 200 'Alarms' 0 $true
  $rows = @(@('TE2B_FAULT', 'outdoor'), @('TE1_FAULT', 'sensor'), @('DHW_TEMP_ALM', ''), @('P1_FAULT', 'tripped'),
            @('TE2A_FAULT', 'sensor'), @('HEAT_TEMP_ALM', ''), @('P2_FAULT', 'tripped'), @('ALARM_SUM', 'common'))
  for($i = 0; $i -lt 8; $i++){ $a = $rows[$i][0]
    DhLamp "${q}_a$i" ($x0 + 12 + 206 * [Math]::Floor($i / 4)) (568 + 34 * ($i % 4)) "${q}_$a" (($a + ' ' + $rows[$i][1]).Trim()) ($a -like 'P?_FAULT') }
  "panel $k ($q): items now " + $DhS.ScreenItems.Count }
function DhDone { "items " + $DhS.ScreenItems.Count + ", findings " + @($DhS.Validate()).Count; TiaCompile $hdev; $proj.Save(); 'saved' }

if(-not $global:DhNoRun){ DhTags; DhNew; DhPanel 0; DhPanel 1; DhPanel 2; DhDone }
