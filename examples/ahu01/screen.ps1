# Operator screens of AHU01 (WinCC Unified, 1280 x 800). Run after `tia.sh hmi`:
#   tia.sh run - 900 < screen.ps1                       everything (several minutes: an item takes 0.2 to 0.4 s)
# or one part per command (copy the file to the machine first, vm.sh put):
#   tia.sh run '$global:ScPart = "overview"; . "C:\<folder>\ahu_screen.ps1"'
# parts: overview, sequences, alarms, trend, test, pops, finish (alarms of the panel, start screen, compile, save)
# Screens: Overview, Sequences, Alarms, Trend, Test, and one pop-up screen per device (Pop_SF ... Pop_FZ2).
if(-not $global:ScPart){ $global:ScPart = 'all' }
function ScCol([string]$h){ [Drawing.ColorTranslator]::FromHtml($h) }
function ScTag([string]$t){ if(-not $global:ScTags){ $global:ScTags = @{} }; if(-not $global:ScTags[$t]){ HmiTag $hmi $t ('"AHU".' + $t) | Out-Null; $global:ScTags[$t] = 1 } }
function ScTagsIn([string]$js){ $l = @([regex]::Matches($js, "Tags\('([A-Za-z0-9_]+)'\)") | % { $_.Groups[1].Value } | sort -Unique); foreach($t in $l){ ScTag $t }; ,$l }
function ScNew([string]$name){ $old = $hmi.Screens.Find($name); if($old){ $old.Delete() }; $global:scr = $hmi.Screens.Create($name); $scr.Width = 1280; $scr.Height = 800; $scr.BackColor = ScCol '#EEF1F4'; $global:ScN = 0; $scr }
function ScId([string]$p){ $global:ScN++; $p + $global:ScN }
function ScFont($i, [double]$size, [bool]$bold = $false){ try { $i.Font.Size = $size; if($bold){ $i.Font.Weight = 'Bold' } } catch { } }
function ScTxt($x, $y, $w, [string]$t, [string]$col = '#22313F', [double]$size = 0, [bool]$bold = $false, [string]$al = 'Left', $h = 22){
  $i = HmiItem $scr HmiText (ScId 't') @{ Left=$x; Top=$y; Width=$w; Height=$h; Text=$t; ForeColor=$col; HorizontalTextAlignment=$al }
  if($size -gt 0 -or $bold){ ScFont $i $(if($size -gt 0){ $size } else { 12 }) $bold }; $i }
function ScDyn($i, [string]$prop, [string]$js){ $l = ScTagsIn $js; HmiScript $i $prop $js $l }
function ScVal($x, $y, [string]$tag, [string]$fmt = '{F1}', $w = 62, [bool]$in = $false, [string]$back = ''){
  ScTag $tag; $p = @{ Left=$x; Top=$y; Width=$w; Height=24; IOFieldType=$(if($in){ 'InputOutput' } else { 'Output' }); OutputFormat=$fmt }
  if($in){ $p.BackColor = '#FFF3C4' } elseif($back){ $p.BackColor = $back }
  $i = HmiItem $scr HmiIOField (ScId 'v') $p; HmiBind $i ProcessValue $tag; $i }
function ScLV($x, $y, [string]$label, [string]$tag, [string]$fmt = '{F1}', $w = 62, [bool]$in = $false){   # label above a value
  ScTxt $x ($y - 18) ($w + 30) $label '#5A6672' 10 | Out-Null; ScVal $x $y $tag $fmt $w $in }
function ScRow($x, $y, $wl, [string]$label, [string]$tag, [string]$fmt = '{F1}', [bool]$in = $false, $w = 70){   # label left of a value
  ScTxt $x ($y + 2) $wl $label | Out-Null; ScVal ($x + $wl) $y $tag $fmt $w $in }
function ScRect($x, $y, $w, $h, [string]$col, [string]$border = '', [int]$bw = 1){ $p = @{ Left=$x; Top=$y; Width=$w; Height=$h; BackColor=$col; BorderWidth=$bw }
  if($border){ $p.BorderColor = $border } else { $p.BorderColor = $col }; HmiItem $scr HmiRectangle (ScId 'r') $p }
function ScLine($x1, $y1, $x2, $y2, [string]$col, $w = 3){ HmiItem $scr HmiLine (ScId 'l') @{ X1=$x1; Y1=$y1; X2=$x2; Y2=$y2; LineColor=$col; LineWidth=$w } }
function ScLamp($x, $y, [string]$js, $rad = 8){ $c = HmiItem $scr HmiCircle (ScId 'c') @{ CenterX=$x; CenterY=$y; Radius=$rad; BackColor='#9AA5B1' }; ScDyn $c BackColor $js; $c }
function ScBool([string]$tag, [string]$on = '0xFF2E9E5B', [string]$off = '0xFF9AA5B1'){ "return Tags('$tag').Read() ? $on : $off;" }
function ScBtn($x, $y, $w, [string]$t, [string]$js, $h = 34, [string]$name = ''){ [void](ScTagsIn $js); $b = HmiItem $scr HmiButton $(if($name){ $name } else { ScId 'b' }) @{ Left=$x; Top=$y; Width=$w; Height=$h; Text=$t }; HmiEvent $b Tapped $js; $b }
function ScSel($x, $y, $w, [string]$t, [string]$tag, [int]$val, $h = 34){   # a button that writes a value and is dark while the tag has it
  $b = ScBtn $x $y $w $t "Tags('$tag').Write($val);" $h
  ScDyn $b BackColor "return Tags('$tag').Read() == $val ? 0xFF22313F : 0xFFE4E8EC;"; ScDyn $b ForeColor "return Tags('$tag').Read() == $val ? 0xFFFFFFFF : 0xFF22313F;"; $b }
function ScFlash($i, [string]$alt){ $f = HmiGen $i.Dynamizations (HmiType 'FlashingDynamization') @('BackColor'); $f.AlternateColor = ScCol $alt; $f.FlashingRate = 'Medium'; $f.FlashingCondition = 'Always' }
function ScPop([string]$dev, [string]$title){ "HMIRuntime.UI.SysFct.OpenScreenInPopup('pop_$dev', 'Pop_$dev', true, '$title', 860, 150, false, undefined);" }
$global:ScSteps = "['Stopped','Dampers open','Extract fan','Supply fan','Pressure up','Pre-heat','Run','Fans off','Run-on, dampers']"
$global:ScDevs = @(@('SF','TF01 supply fan','M'), @('EF','PF01 extract fan','M'), @('RO','SC3 rotor','M'), @('P1','P1 heating coil pump','M'),
                   @('TV1','TV1 heating valve','V'), @('TV2','TV2 cooling valve','V'), @('FZ1','FZ01 outdoor air damper','D'), @('FZ2','FZ02 exhaust air damper','D'))

# the dark band on top of every main screen: unit state, mode, reset, alarm counts, screen buttons
function ScHeader([string]$page){
  ScRect 0 0 1280 70 '#22313F' | Out-Null
  $i = ScTxt 16 8 120 'AHU01' '#FFFFFF' 22 $true; $i.Height = 32
  ScTxt 16 44 220 "Air handling unit - $page" '#B8C4CF' 10 | Out-Null
  $st = ScTxt 190 8 230 'state' '#FFFFFF' 18 $true; $st.Height = 30
  ScDyn $st Text "return ['Stopped','Starting','Running','Stopping','TRIPPED','Stopped by alarm'][Tags('UNIT_ST').Read()];"
  ScDyn $st ForeColor "let u = Tags('UNIT_ST').Read(); return u == 4 ? 0xFFFF6B5B : (u == 5 ? 0xFFFFC04D : 0xFFFFFFFF);"
  ScTxt 190 44 34 'step' '#B8C4CF' 10 | Out-Null; ScVal 224 42 'SQ_STEP' '{I}' 30 | Out-Null
  ScTxt 266 44 30 'TE2' '#B8C4CF' 10 | Out-Null; ScVal 294 42 'TE2' '{F1}' 46 | Out-Null
  ScTxt 348 44 24 'set' '#B8C4CF' 10 | Out-Null; ScVal 370 42 'ACTIVE_SP' '{F1}' 46 | Out-Null
  ScTxt 440 4 100 'UNIT MODE' '#B8C4CF' 9 | Out-Null
  ScSel 440 24 62 'Off' 'AOM' 0 | Out-Null; ScSel 502 24 74 'Manual' 'AOM' 1 | Out-Null; ScSel 576 24 62 'Auto' 'AOM' 2 | Out-Null
  ScBtn 656 24 70 'Reset' "Tags('RESET_CMD').Write(true);" 34 'btn_reset' | Out-Null
  $k = 0; foreach($c in @(@('A','N_A','0xFFD63B2F'), @('B','N_B','0xFFE08A00'), @('C','N_C','0xFF2F6FD6'))){
    $r = ScRect (742 + 44 * $k) 24 38 34 '#3A4A5A'; ScDyn $r BackColor ("return Tags('{0}').Read() > 0 ? {1} : 0xFF3A4A5A;" -f $c[1], $c[2])
    ScTxt (746 + 44 * $k) 26 12 $c[0] '#FFFFFF' 9 $true | Out-Null
    $v = ScVal (758 + 44 * $k) 30 $c[1] '{I}' 20; $k++ }
  $k = 0; foreach($n in 'Overview','Sequences','Alarms','Trend','Test'){
    $b = ScBtn (886 + 78 * $k) 24 76 $n "HMIRuntime.UI.SysFct.ChangeScreen('$n', '~');" 34 ('nav_' + $n)
    if($n -eq $page){ $b.BackColor = ScCol '#FFFFFF' } else { $b.BackColor = ScCol '#C9D2DA' }; $k++ }
}

# symbols of the Industry Graphic Library. State colour: grey off, green running / open, red fault, orange moving.
function ScSt([string]$d){ "let s = Tags('${d}_ST').Read(); return s == 2 ? 0xFFD63B2F : (s == 1 ? 0xFF2E9E5B : (s == 0 ? 0xFF6B7783 : 0xFFE08A00));" }
function ScTitle([string]$d){ ($ScDevs | ? { $_[0] -eq $d })[1] }
# ISA symbol of a device (pump, valve, flap): colour by state, hand icon when not in Auto, alarm icon on a fault, click opens the pop-up
function ScSym([string]$d, [string]$widget, $x, $y, $w, $h, [hashtable]$extra = @{}){
  $p = @{ Left=$x; Top=$y; Width=$w; Height=$h; ShowBackground=$false; ShowSmallIndicator=$false; ShowIconLock=$false; ShowIconMaintenance=$false; ShowIconManual=$false; ShowIconAlarm='3' }
  foreach($k in $extra.Keys){ $p[$k] = $extra[$k] }
  $i = HmiWidget $scr $widget ("sym_$d") $p
  ScDyn $i ColorSymbol (ScSt $d); ScDyn $i ShowIconManual "return Tags('${d}_MODE').Read() != 2;"; ScDyn $i ShowIconAlarm "return Tags('${d}_ST').Read() == 2 ? 0 : 3;"
  HmiEvent $i Tapped (ScPop $d (ScTitle $d)); $i }
function ScDamper([string]$d, [string]$label, $x, $y){ ScSym $d 'FlapValveSymbol' ($x - 39) ($y + 6) 78 72 @{ ActuatorType='6' } | Out-Null }
function ScFan([string]$d, [string]$spd, $x, $y){           # fan wheel coloured by the module state, turned by the screen's timer
  $i = HmiWidget $scr 'MotorVentilator' ("fan_$d") @{ Left=($x - 31); Top=($y - 31); Width=62; Height=62 }
  ScDyn $i BasicColor "let s = Tags('${d}_ST').Read(); return s == 2 ? 0xFFD63B2F : (s == 1 ? 0xFF2E9E5B : (s == 0 ? 0xFFEEEEEE : 0xFFE08A00));"
  HmiEvent $i Tapped (ScPop $d (ScTitle $d)); ScTag $spd
}

function ScOverview {
  ScNew 'Overview' | Out-Null; ScHeader 'Overview'
  ScRect 10 80 880 710 '#FFFFFF' '#D5DBE1' | Out-Null
  ScTxt 24 88 400 'AIR HANDLING UNIT AHU01' '#5A6672' 10 $true | Out-Null
  ScTxt 250 88 300 '- click a device to operate it' '#5A6672' 10 | Out-Null
  # ducts: extract on top (right to left), supply below (left to right), rotor across both
  ScRect 40 170 290 66 '#E6EAEE' '#22313F' | Out-Null;  ScRect 365 170 505 66 '#FBE3D2' '#22313F' | Out-Null
  $sd = ScRect 40 350 290 66 '#DCE9F7' '#22313F';       $sw = ScRect 365 350 505 66 '#F4F6F8' '#22313F'
  ScDyn $sw BackColor "return Tags('TE2').Read() > Tags('TE3').Read() + 1 ? 0xFFFBE3D2 : 0xFFF4F6F8;"
  ScTxt 250 194 80 'Exhaust air' '#5A6672' 10 | Out-Null; ScTxt 790 194 76 'Extract air' '#5A6672' 10 | Out-Null
  ScTxt 250 374 80 'Outdoor air' '#5A6672' 10 | Out-Null; ScTxt 790 374 76 'Supply air' '#5A6672' 10 | Out-Null
  $ro = ScRect 325 150 46 296 '#DCEFE6' '#22313F' 2
  ScDyn $ro BackColor "let s = Tags('RO_ST').Read(); return s == 2 ? 0xFFF3B7B1 : (s == 1 ? 0xFFBFE6CF : 0xFFE4E8EC);"
  foreach($k in 0..6){ HmiItem $scr HmiRectangle ("rot_$k") @{ Left=331; Top=(170 + 38 * $k); Width=34; Height=4; BackColor='#5A6672'; BorderWidth=0; RotationAngle=20 } | Out-Null }
  ScDamper 'FZ2' 'FZ02' 75 170; ScDamper 'FZ1' 'FZ01' 75 350
  ScFan 'EF' 'NEF' 180 203; ScFan 'SF' 'NSF' 720 383
  $k = 0; foreach($f in @(@(560, 170), @(140, 350), @(200, 350))){ $k++; HmiWidget $scr 'FilterSymbol' ("flt_$k") @{ Left=($f[0] - 28); Top=($f[1] + 8); Width=70; Height=64; ShowBackground=$false; ShowSmallIndicator=$false; ShowIconLock=$false; ShowIconManual=$false; ShowIconMaintenance=$false; ShowIconAlarm='3' } | Out-Null }
  HmiWidget $scr 'HeatExchangerWarm' 'coil_HC' @{ Left=428; Top=340; Width=70; Height=86 } | Out-Null
  HmiWidget $scr 'HeatExchangerCold' 'coil_CC' @{ Left=558; Top=340; Width=70; Height=86 } | Out-Null
  ScTxt 490 424 40 'HC1' '#E0661F' 10 $true | Out-Null; ScTxt 620 424 40 'CC1' '#2F6FD6' 10 $true | Out-Null
  # water side: heating coil with pump P1 and valve TV1, cooling coil with valve TV2
  ScLine 452 420 452 700 '#F0A77C' 5 | Out-Null; ScLine 474 420 474 700 '#E0661F' 5 | Out-Null
  ScLine 582 420 582 700 '#9DC0EE' 5 | Out-Null; ScLine 604 420 604 700 '#2F6FD6' 5 | Out-Null
  ScTxt 410 704 60 'return' '#5A6672' 9 | Out-Null; ScTxt 468 704 100 'heating water' '#E0661F' 9 | Out-Null
  ScTxt 556 704 44 'return' '#5A6672' 9 | Out-Null; ScTxt 598 704 100 'chilled water' '#2F6FD6' 9 | Out-Null
  ScSym 'P1' 'PumpSymbol' 441 462 66 60 @{ PumpType='1' } | Out-Null
  ScSym 'TV1' 'ValveSymbol' 419 598 66 60 @{ ActuatorType='6'; SymbolOrientation='1' } | Out-Null
  ScSym 'TV2' 'ValveSymbol' 549 598 66 60 @{ ActuatorType='6'; SymbolOrientation='1' } | Out-Null
  # values
  ScLV 150 130 'PF01 %' 'EF_SPD' '{F0}' 50 | Out-Null;  ScLV 385 130 'TE8' 'TE8' | Out-Null;  ScLV 530 130 'FLT3 Pa' 'PDE2' '{F0}' | Out-Null
  ScLV 680 130 'TE7' 'TE7' | Out-Null;  ScLV 790 110 'PE2 set / Pa' 'SP_PE2' '{F0}' 62 $true | Out-Null;  ScVal 790 136 'PE2' '{F0}' | Out-Null
  ScLV 150 262 'Flow m3/s' 'Q_EXT' '{F2}' | Out-Null
  ScLV 385 262 'SC3 rotor %' 'RO_SPD' '{F0}' | Out-Null;  ScLV 470 262 'Efficiency %' 'HRU_EFF' '{F0}' | Out-Null;  ScLV 560 262 'PDE4 rotor Pa' 'PDE4' '{F0}' | Out-Null
  $hold = ScTxt 640 264 150 'held at 100 %' '#0E8F86' 10; ScDyn $hold Visible "return Tags('HRU_HOLD').Read() || Tags('PREHEAT').Read();"
  ScLV 112 322 'FLT1 Pa' 'PDE3' '{F0}' 50 | Out-Null;  ScLV 176 322 'FLT2 Pa' 'PDE1' '{F0}' 50 | Out-Null
  ScLV 378 322 'TE3' 'TE3' | Out-Null;  ScLV 500 322 'TE4' 'TE4' | Out-Null;  ScLV 630 322 'TE5' 'TE5' | Out-Null
  ScLV 790 296 'TE2 set / degC' 'ACTIVE_SP' '{F1}' 62 | Out-Null;  ScVal 790 322 'TE2' | Out-Null
  ScLV 110 446 'TE6' 'TE6' | Out-Null;  ScLV 690 446 'TF01 %' 'SF_SPD' '{F0}' 50 | Out-Null;  ScLV 790 446 'PE1 set / Pa' 'SP_PE1' '{F0}' 62 $true | Out-Null;  ScVal 790 472 'PE1' '{F0}' | Out-Null
  ScLV 690 500 'Flow m3/s' 'Q_SUP' '{F2}' | Out-Null
  ScLV 378 510 'TE1 return' 'TE1' | Out-Null;  ScLV 372 620 'TV1 %' 'TV1_POS' '{F0}' 50 | Out-Null;  ScLV 620 620 'TV2 %' 'TV2_POS' '{F0}' 50 | Out-Null
  # device names: buttons that open the pop-up of the device
  $pos = @{ SF=@(690, 532, 'TF01'); EF=@(206, 128, 'PF01'); RO=@(305, 450, 'SC3 rotor'); P1=@(500, 476, 'P1'); TV1=@(372, 650, 'TV1'); TV2=@(620, 650, 'TV2'); FZ1=@(44, 424, 'FZ01'); FZ2=@(44, 134, 'FZ02') }
  foreach($d in $ScDevs){ $p = $pos[$d[0]]; $b = ScBtn $p[0] $p[1] $(if($d[0] -eq 'RO'){ 86 } else { 60 }) $p[2] (ScPop $d[0] $d[1]) 28 ('dev_' + $d[0])
    ScDyn $b BackColor ("return Tags('{0}_MODE').Read() == 2 ? 0xFFE4E8EC : 0xFFFFD27A;" -f $d[0]) }
  # box bottom right of the schematic: step, stage, alarms
  ScRect 690 570 190 210 '#F4F6F8' '#D5DBE1' | Out-Null
  ScTxt 700 576 170 'START / STOP STEP' '#5A6672' 9 $true | Out-Null
  $i = ScTxt 700 594 174 'step' '#22313F' 13 $true; ScDyn $i Text "let s = Tags('SQ_STEP').Read(); return s + ' - ' + $ScSteps[s];"
  ScTxt 700 624 174 'TEMPERATURE STAGE' '#5A6672' 9 $true | Out-Null
  $i = ScTxt 700 642 174 'stage' '#E0661F' 13 $true; ScDyn $i Text "let s = Tags('TSTAGE').Read(); return s == 9 ? 'Pre-heat' : (s == 1 ? 'Rotor heats' : (s == 3 ? 'Heating coil' : (s == 4 ? 'Rotor cools' : (s == 5 ? 'Cooling coil' : 'none'))));"
  ScTxt 700 672 174 'DEVICES NOT IN AUTO' '#5A6672' 9 $true | Out-Null;  ScVal 700 690 'N_MAN' '{I}' 40 | Out-Null
  $tb = ScRect 700 730 170 40 '#D63B2F'; ScFlash $tb '#F3B7B1'; ScTag 'TRIP'; HmiBind $tb Visible 'TRIP'
  $tt = ScTxt 700 739 170 'TRIP - class A' '#FFFFFF' 13 $true 'Center'; HmiBind $tt Visible 'TRIP'
  $ab = ScRect 700 730 170 40 '#E08A00'; ScFlash $ab '#F6DDB0'; ScDyn $ab Visible "return Tags('SQ_ALARM').Read() && !Tags('TRIP').Read();"
  $at = ScTxt 700 739 170 'CHAIN ALARM' '#FFFFFF' 13 $true 'Center'; ScDyn $at Visible "return Tags('SQ_ALARM').Read() && !Tags('TRIP').Read();"
  # right column
  ScRect 900 80 370 250 '#FFFFFF' '#D5DBE1' | Out-Null
  ScTxt 914 88 200 'UNIT' '#5A6672' 10 $true | Out-Null
  ScTxt 914 114 110 'Season' | Out-Null; $i = ScTxt 1024 114 120 'season' '#E0661F' 12 $true; ScDyn $i Text "return Tags('SEASON').Read() ? 'cooling' : 'heating';"
  ScSel 914 140 114 'Season auto' 'SEASON_SEL' 0 30 | Out-Null; ScSel 1028 140 114 'Heating' 'SEASON_SEL' 1 30 | Out-Null; ScSel 1142 140 114 'Cooling' 'SEASON_SEL' 2 30 | Out-Null
  ScTxt 914 184 150 'Clock (local) h : min' | Out-Null; ScVal 1090 182 'CLK_H' '{I}' 40 | Out-Null; ScVal 1134 182 'CLK_M' '{I}' 40 | Out-Null
  ScTxt 914 214 170 'Time program from - to h' | Out-Null; ScVal 1090 212 'SCH_START' '{I}' 40 $true | Out-Null; ScVal 1134 212 'SCH_STOP' '{I}' 40 $true | Out-Null
  ScLamp 1196 224 (ScBool 'SCHED_ON') | Out-Null; ScTxt 1210 214 50 'on' | Out-Null
  ScRow 914 242 176 'Pre-heat at start below' 'PH_ST' '{F1}' $true | Out-Null
  ScRow 914 272 176 'Outdoor mean (1 h)' 'OT_MEAN' | Out-Null
  ScRow 914 302 176 'Step time s, demand, pre-heat' 'SQ_T' '{F0}' | Out-Null
  ScLamp 1196 314 (ScBool 'DEMAND') | Out-Null; ScLamp 1220 314 (ScBool 'PH_NEED' '0xFFE0661F') | Out-Null
  ScRect 900 340 370 200 '#FFFFFF' '#D5DBE1' | Out-Null
  ScTxt 914 348 200 'SET VALUES' '#5A6672' 10 $true | Out-Null
  ScRow 914 372 200 'Supply air in use degC' 'ACTIVE_SP' | Out-Null
  ScRow 914 402 200 'at extract 18 / 23 degC' 'SP_Y1' '{F1}' $true 60 | Out-Null; ScVal 1180 402 'SP_Y2' '{F1}' 60 $true | Out-Null
  ScRow 914 432 200 'Coil return water min. degC' 'COIL_ST' '{F1}' $true | Out-Null
  ScRow 914 462 200 'Freeze limit degC' 'FREEZE_SP' '{F1}' $true | Out-Null
  ScRow 914 492 200 'Rotor limit in frost %' 'FROST_LIM' '{F0}' $true | Out-Null
  ScRect 900 550 370 240 '#FFFFFF' '#D5DBE1' | Out-Null
  ScTxt 914 558 200 'ZONE, OUTDOOR, SAFETY' '#5A6672' 10 $true | Out-Null
  ScRow 914 582 200 'Room mean degC' 'ROOM_AVG' | Out-Null
  ScRow 914 612 200 'Extract air TE7 degC' 'TE7' | Out-Null
  ScRow 914 642 200 'TE00 outdoor degC' 'TE00' | Out-Null
  ScTxt 914 676 144 'SB01 emergency stop' | Out-Null; ScLamp 1060 686 (ScBool 'SB01' '0xFF2E9E5B' '0xFFD63B2F') | Out-Null
  ScTxt 1090 676 100 'FA01 fire alarm' | Out-Null; ScLamp 1220 686 (ScBool 'FA01' '0xFF2E9E5B' '0xFFD63B2F') | Out-Null
  ScTxt 914 706 120 'Freeze group' | Out-Null; ScLamp 1060 716 (ScBool 'FREEZE_GRP' '0xFFD63B2F') | Out-Null
  ScTxt 1090 706 100 'Rotor frost' | Out-Null; ScLamp 1220 716 (ScBool 'FROST_ACT' '0xFFE08A00') | Out-Null
  ScBtn 914 744 170 'All steps' "HMIRuntime.UI.SysFct.ChangeScreen('Sequences', '~');" | Out-Null
  ScBtn 1090 744 170 'Alarms' "HMIRuntime.UI.SysFct.ChangeScreen('Alarms', '~');" | Out-Null
  # fans, pump and rotor turn with their actual speed
  ScTag 'NSF'; ScTag 'NEF'; ScTag 'NRO'; ScTag 'P1_FDB'
  $scr.EventHandlers.Create([Enum]::Parse((HmiType 'HmiScreenEventType'), 'Loaded')).Script.ScriptCode = @"
let a = 0, b = 0, p = 0, r = 0;
HMIRuntime.Timers.SetInterval(function(){
  let v = Tags('NSF').Read(); if(v > 1){ a = (a + 6 + v / 3) % 360; Screen.Items('fan_SF').RotationAngle = a; }
  v = Tags('NEF').Read(); if(v > 1){ b = (b + 6 + v / 3) % 360; Screen.Items('fan_EF').RotationAngle = b; }
  v = Tags('NRO').Read(); if(v > 1){ r = (r + 1 + v / 12) % 38; for(let k = 0; k < 7; k++){ Screen.Items('rot_' + k).Top = 170 + ((38 * k + r) % 266); } }
}, 100);
"@
  'Overview: items ' + $scr.ScreenItems.Count + ', findings ' + @($scr.Validate()).Count
}

function ScSequences {
  ScNew 'Sequences' | Out-Null; ScHeader 'Sequences'
  # step flow (the GRAPH block Seq_AHU): active step green, the step an alarm came in red and flashing
  ScRect 10 80 230 710 '#FFFFFF' '#D5DBE1' | Out-Null
  ScTxt 22 86 210 'STEP CHAIN (GRAPH)' '#5A6672' 10 $true | Out-Null
  $names = 'Stopped','Dampers open','Extract fan','Supply fan','Pressure up','Pre-heat','Run','Fans off','Run-on, dampers'
  for($k = 0; $k -lt 9; $k++){ $y = 110 + 62 * $k
    if($k -lt 8){ ScLine 125 ($y + 44) 125 ($y + 62) '#5A6672' 3 | Out-Null; ScLine 113 ($y + 54) 137 ($y + 54) '#5A6672' 2 | Out-Null }
    $r = ScRect 30 $y 190 44 '#E4E8EC' '#22313F'; ScDyn $r BackColor "return Tags('SQ_STEP').Read() == $k ? 0xFF2E9E5B : 0xFFE4E8EC;"
    if($k -gt 0){ $o = ScRect 30 $y 190 44 '#D63B2F' '#22313F'; ScFlash $o '#F3B7B1'; ScDyn $o Visible "return Tags('SQ_ALARM').Read() && Tags('AL_STEP').Read() == $k;" }
    ScTxt 40 ($y + 11) 176 "$k  $($names[$k])" '#22313F' 12 $true | Out-Null }
  ScTxt 22 676 120 'time in the step s' | Out-Null; ScVal 160 674 'SQ_T' '{F1}' | Out-Null
  ScTxt 22 706 130 'block fault ERR_FLT' | Out-Null; ScLamp 190 716 (ScBool 'SQ_FLT' '0xFFD63B2F') | Out-Null
  ScTxt 22 732 130 'alarm from step' | Out-Null; ScVal 160 730 'AL_STEP' '{I}' 40 | Out-Null
  ScTxt 22 760 130 'after s' | Out-Null; ScVal 160 758 'AL_T' '{F1}' | Out-Null
  # all steps: what each does, its requirements and their state now, how long it took the last time
  ScRect 250 80 1020 500 '#FFFFFF' '#D5DBE1' | Out-Null
  ScTxt 262 86 500 'ALL STEPS: what each does, its requirements now (green = met), supervision time, last duration' '#5A6672' 10 $true | Out-Null
  $all = @(
    @(1, 'Dampers open', 'opens the outdoor and exhaust air dampers', 'max 60 s', @(@('R_FZ1_OPEN','Outdoor air damper FZ01 open'), @('R_FZ2_OPEN','Exhaust air damper FZ02 open'))),
    @(2, 'Extract fan', 'starts the extract fan PF01', 'max 20 s', @(@('R_EF_RUN','Extract fan PF01 running'), @('R_PE2_MIN','Extract duct pressure PE2 at least 10 Pa'))),
    @(3, 'Supply fan', 'starts the supply fan TF01', 'max 20 s', @(@('R_SF_RUN','Supply fan TF01 running'), @('R_PE1_MIN','Supply duct pressure PE1 at least 10 Pa'))),
    @(4, 'Pressure up', 'pressure and temperature control take over', 'max 120 s', @(@('R_PE2_OK','Extract pressure within 20 % of its set value'), @('R_PE1_OK','Supply pressure within 20 % of its set value'))),
    @(5, 'Pre-heat', 'only when cold at the start: coil warms the unit', 'max 300 s', @(@('R_P1_RUN','Pump P1 running'), @('R_TE2_WARM','Supply air at set value - 2 K'))),
    @(6, 'Run', 'normal operation; alarm when one is lost for 5 s', 'holds', @(@('R_EF_OK','Extract fan PF01 running, no fault'), @('R_SF_OK','Supply fan TF01 running, no fault'), @('R_DMP_OK','Both dampers open'))),
    @(7, 'Fans off', 'stops both fans, dampers stay open', 'max 40 s', @(@('R_SF_OFF','Supply fan stopped'), @('R_EF_OFF','Extract fan stopped'))),
    @(8, 'Run-on, dampers', 'run-on time, then both dampers close', 'max 70 s', @(@('R_RUNON','Run-on time over'), @('FZ1_CLS','Outdoor air damper FZ01 closed'), @('FZ2_CLS','Exhaust air damper FZ02 closed'))))
  foreach($s in $all){ $k = $s[0]; $col = [int](($k - 1) / 4 - 0.4); $x = 262 + 505 * $col; $y = 112 + 116 * (($k - 1) % 4)
    $bx = ScRect $x $y 495 108 '#F4F6F8' '#D5DBE1'; ScDyn $bx BackColor "return Tags('SQ_STEP').Read() == $k ? 0xFFD9F0E2 : 0xFFF4F6F8;"
    $nc = HmiItem $scr HmiCircle (ScId 'c') @{ CenterX=($x + 18); CenterY=($y + 18); Radius=11; BackColor='#9AA5B1' }
    ScDyn $nc BackColor "let s = Tags('SQ_STEP').Read(); return (Tags('SQ_ALARM').Read() && Tags('AL_STEP').Read() == $k) ? 0xFFD63B2F : (s == $k ? 0xFF2E9E5B : ((s > $k && s <= 6 && $k <= 6) ? 0xFF7CC79A : 0xFF9AA5B1));"
    ScTxt ($x + 11) ($y + 8) 14 "$k" '#FFFFFF' 11 $true 'Center' | Out-Null
    ScTxt ($x + 36) ($y + 6) 200 $s[1] '#22313F' 13 $true | Out-Null
    ScTxt ($x + 36) ($y + 26) 330 $s[2] '#5A6672' 10 | Out-Null
    ScTxt ($x + 330) ($y + 8) 70 $s[3] '#5A6672' 10 $false 'Right' | Out-Null
    ScVal ($x + 408) ($y + 6) "ST_D$k" '{F1}' 56 | Out-Null; ScTxt ($x + 466) ($y + 8) 20 's' '#5A6672' 10 | Out-Null
    $j = 0; foreach($q in $s[4]){ ScLamp ($x + 46) ($y + 56 + 18 * $j) (ScBool $q[0]) 6 | Out-Null; ScTxt ($x + 60) ($y + 46 + 18 * $j) 400 $q[1] '#22313F' 10 | Out-Null; $j++ } }
  # commands and the temperature stages
  ScRect 250 590 400 200 '#FFFFFF' '#D5DBE1' | Out-Null
  ScTxt 262 596 300 'COMMANDS' '#5A6672' 10 $true | Out-Null
  ScBtn 262 620 124 'Start (Manual)' "Tags('AOM').Write(1);" 40 | Out-Null
  ScBtn 390 620 124 'Auto (clock)' "Tags('AOM').Write(2);" 40 | Out-Null
  ScBtn 518 620 124 'Stop (Off)' "Tags('AOM').Write(0);" 40 | Out-Null
  ScBtn 262 668 120 'Reset' "Tags('RESET_CMD').Write(true);" 40 | Out-Null
  ScTxt 396 668 250 'clears latches, device faults and the' '#5A6672' 9 | Out-Null; ScTxt 396 686 250 'alarm of the chain; a present cause stays' '#5A6672' 9 | Out-Null
  ScTxt 262 722 110 'Run-on time s' | Out-Null; ScVal 372 720 'RUNON_S' '{F0}' 50 $true | Out-Null
  ScTxt 440 722 110 'Demand' | Out-Null; ScLamp 500 732 (ScBool 'DEMAND') | Out-Null
  ScTxt 520 722 60 'Trip' | Out-Null; ScLamp 560 732 (ScBool 'TRIP' '0xFFD63B2F') | Out-Null
  ScTxt 262 754 380 'No Continue / Next: the chain goes on by its transitions only' '#5A6672' 9 | Out-Null
  ScRect 660 590 610 200 '#FFFFFF' '#D5DBE1' | Out-Null
  ScTxt 672 596 400 'SUPPLY TEMPERATURE SEQUENCE: stage in control' '#5A6672' 10 $true | Out-Null
  $stg = @(@(9,'Pre-heat','TV1_SEQ'), @(1,'Rotor heats','SC3_SEQ'), @(3,'Heating coil','TV1_SEQ'), @(4,'Rotor cools','SC3_SEQ'), @(5,'Cooling coil','TV2_SEQ'))
  $j = 0; foreach($g in $stg){ $x = 672 + 118 * $j
    $r = ScRect $x 620 112 40 '#E4E8EC' '#22313F'; ScDyn $r BackColor ("return Tags('TSTAGE').Read() == {0} ? 0xFFE0661F : 0xFFE4E8EC;" -f $g[0])
    ScTxt ($x + 4) 630 104 $g[1] '#22313F' 11 $true 'Center' | Out-Null; ScVal ($x + 24) 666 $g[2] '{F0}' 60 | Out-Null; $j++ }
  ScTxt 672 700 160 'stage up / down timers s' | Out-Null; ScVal 836 698 'T_UP1' '{F0}' 50 | Out-Null; ScVal 890 698 'T_DN_HC' '{F0}' 50 | Out-Null; ScVal 944 698 'T_UPC' '{F0}' 50 | Out-Null; ScVal 998 698 'T_DN_COOL' '{F0}' 50 | Out-Null
  ScTxt 1060 700 100 'rotor hold s' | Out-Null; ScVal 1150 698 'HRU_HOLD_T' '{F0}' 60 | Out-Null
  ScTxt 672 732 60 'TE2' | Out-Null; ScVal 706 730 'TE2' | Out-Null; ScTxt 776 732 30 'set' | Out-Null; ScVal 806 730 'ACTIVE_SP' | Out-Null
  ScTxt 880 732 80 'heating side' | Out-Null; ScLamp 968 742 (ScBool 'HEAT_SIDE' '0xFFE0661F') | Out-Null
  ScTxt 990 732 80 'cooling side' | Out-Null; ScLamp 1078 742 (ScBool 'COOL_SIDE' '0xFF2F6FD6') | Out-Null
  ScTxt 1100 732 110 'cooling recovery' | Out-Null; ScLamp 1216 742 (ScBool 'ROT_COOLS' '0xFF2F6FD6') | Out-Null
  ScTxt 672 760 220 'coil return water control TV1 %' | Out-Null; ScVal 880 758 'COIL_CTRL' '{F0}' 50 | Out-Null
  'Sequences: items ' + $scr.ScreenItems.Count + ', findings ' + @($scr.Validate()).Count
}

$global:ScAl = @(@('A','Freeze protection: coil return water or supply air too cold'), @('A','Fire alarm contact FA01'), @('A','Emergency stop SB01'), @('A','Pump P1 fault'),
  @('A','Heat supply pressure'), @('A','Heat supply temperature'), @('A','Supply air fire temperature'), @('A','Extract air fire temperature'),
  @('B','Supply fan TF01 fault'), @('B','Extract fan PF01 fault'), @('B','Rotor SC3 fault'), @('B','Damper FZ01 fault'), @('B','Damper FZ02 fault'), @('B','Heating valve TV1 fault'),
  @('B','Cooling valve TV2 fault'), @('B','Start / stop chain: a requirement was not met in its time'), @('B','Supply air temperature deviation'), @('B','Supply duct pressure deviation'),
  @('B','Extract duct pressure deviation'), @('B','Temperature sensor fault (TE00, TE1, TE2, TE7)'), @('B','Rotor icing'), @('C','Supply filter FLT1 dirty'), @('C','Supply filter FLT2 dirty'),
  @('C','Extract filter FLT3 dirty'), @('C','A device is not in Auto'))

function ScAlarms {
  ScNew 'Alarms' | Out-Null; ScHeader 'Alarms'
  $al = HmiItem $scr HmiAlarmControl 'alarms1' @{ Left=10; Top=80; Width=860; Height=710 }
  # three columns, the text wide enough for the longest one; its first letter is the class
  foreach($c in $al.AlarmView.Columns){ $w = @{ RaiseTime = 170; EventText = 490; StateText = 120 }[$c.AlarmBlock.ToString()]; if($w){ $c.Visible = $true; $c.Width = $w } else { $c.Visible = $false } }
  ScRect 880 80 390 710 '#FFFFFF' '#D5DBE1' | Out-Null
  ScTxt 892 86 370 'PROTECTION CHAIN (ladder block): cause now / latch' '#5A6672' 10 $true | Out-Null
  $pc = @(@('C_FRZ','FRZ_L','Freeze protection'), @('C_FIRE','FIRE_L','Fire alarm FA01'), @('C_STOP','STOP_L','Emergency stop SB01'), @('C_P1','P1_L','Pump P1 fault'),
          @('C_HNP','HNP_L','Heat supply pressure'), @('C_HNT','HNT_L','Heat supply temperature'), @('C_SFIRE','SFIRE_L','Supply air fire temperature'), @('C_EFIRE','EFIRE_L','Extract air fire temperature'))
  $j = 0; foreach($p in $pc){ $y = 116 + 30 * $j; ScLamp 906 ($y + 10) (ScBool $p[0] '0xFFE08A00') | Out-Null; ScLamp 934 ($y + 10) (ScBool $p[1] '0xFFD63B2F') | Out-Null; ScTxt 956 $y 300 $p[2] | Out-Null; $j++ }
  $tb = ScRect 892 366 366 44 '#D63B2F'; ScFlash $tb '#F3B7B1'; ScTag 'TRIP'; HmiBind $tb Visible 'TRIP'
  $tt = ScTxt 892 377 366 'TRIP: unit stopped, class A' '#FFFFFF' 13 $true 'Center'; HmiBind $tt Visible 'TRIP'
  ScBtn 892 424 180 'Reset' "Tags('RESET_CMD').Write(true);" 40 | Out-Null
  ScTxt 892 474 366 'A latch is reset only when its cause has gone.' '#5A6672' 10 | Out-Null
  ScTxt 892 510 366 'DEVICE FAULTS (latched in the modules)' '#5A6672' 10 $true | Out-Null
  $j = 0; foreach($d in $ScDevs){ $x = 906 + 180 * ($j % 2); $y = 540 + 28 * [Math]::Floor($j / 2); ScLamp $x ($y + 10) (ScBool ($d[0] + '_FLT') '0xFFD63B2F') | Out-Null; ScTxt ($x + 16) $y 160 $d[1] '#22313F' 10 | Out-Null; $j++ }
  ScTxt 892 664 366 'LIMITS' '#5A6672' 10 $true | Out-Null
  ScRow 892 688 250 'Freeze limit degC' 'FREEZE_SP' '{F1}' $true | Out-Null
  ScRow 892 718 250 'Supply air fire limit degC' 'FIRE_T_SUP' '{F0}' $true | Out-Null
  ScRow 892 748 250 'Extract air fire limit degC' 'FIRE_T_EXT' '{F0}' $true | Out-Null
  'Alarms: items ' + $scr.ScreenItems.Count + ', findings ' + @($scr.Validate()).Count
}

function ScTrend {
  ScNew 'Trend' | Out-Null; ScHeader 'Trend'
  function ScPens($tc, $pens, $lo, $hi, $mins){ $a = $tc.TrendAreas[0]; $k = 0
    foreach($p in $pens){ ScTag $p[0]; $t = if($k -eq 0){ $a.Trends[0] } else { $a.Trends.Create() }; $t.DataSourceY.Source = $p[0]; $t.LineColor = ScCol $p[1]; try { $t.LineWidth = 2 } catch { }; $k++ }
    $a.BottomTimeAxes[0].TimeRangeFactor = $mins; $y = $a.LeftValueAxes[0]; $y.AutoScaling = $false; $y.BeginValue = $lo; $y.EndValue = $hi }
  # one control: a second, lower one of 266 px had no room left for its curves (legend and buttons take about 230 px)
  ScTxt 20 76 1240 'degC:  TE2 supply (red)  set value (black)  TE3 after rotor (green)  TE4 after heating coil (orange)  TE7 extract (violet)  TE00 outdoor (blue)     %:  TV1 heating valve (brown)  TV2 cooling valve (cyan)  SC3 rotor (grey)' '#22313F' 10 | Out-Null
  $tc = HmiItem $scr HmiTrendControl 'trend_t' @{ Left=10; Top=98; Width=1260; Height=692 }
  ScPens $tc @(@('TE2','#D63B2F'), @('ACTIVE_SP','#111111'), @('TE3','#2E9E5B'), @('TE4','#E0661F'), @('TE7','#8E44AD'), @('TE00','#2F6FD6'), @('TV1_POS','#8B5A2B'), @('TV2_POS','#17A2B8'), @('RO_SPD','#7F8C8D')) -10 100 10
  'Trend: items ' + $scr.ScreenItems.Count + ', findings ' + @($scr.Validate()).Count
}

function ScTest {
  ScNew 'Test' | Out-Null; ScHeader 'Test'
  ScRect 10 80 620 710 '#FFFFFF' '#D5DBE1' | Out-Null
  ScTxt 22 86 500 'FAULT INJECTIONS (the plant is a model in the controller)' '#5A6672' 10 $true | Out-Null
  $inj = @(@('INJ_FREEZE','Freeze: return water to 3 degC','class A, freeze group'), @('INJ_FIRE','Fire alarm contact FA01 opens','class A'), @('INJ_ESTOP','Emergency stop SB01','class A'),
           @('INJ_P1','Pump P1: no running feedback','pump fault, class A'), @('HN_PRES','Heat supply pressure alarm','class A'), @('HN_TEMP','Heat supply temperature alarm','class A'),
           @('INJ_SF','Supply fan TF01: no feedback','fan fault, chain alarm, class B'), @('INJ_EF','Extract fan PF01: no feedback','fan fault, chain alarm, class B'),
           @('INJ_FZ01','Damper FZ01 stuck','damper fault, chain alarm, class B'), @('INJ_ROTOR','Rotor drive fault contact','rotor fault, class B'), @('INJ_FILTER','Supply filter dirty','service alarm after 30 s, class C'))
  $j = 0; foreach($q in $inj){ $y = 114 + 46 * $j; $t = $q[0]
    ScBtn 22 $y 270 $q[1] "let t = Tags('$t'); t.Write(!t.Read());" 38 ('inj_' + $t) | Out-Null
    ScLamp 316 ($y + 19) (ScBool $t '0xFFE08A00') 10 | Out-Null; ScTxt 340 ($y + 9) 280 $q[2] '#5A6672' 10 | Out-Null; $j++ }
  ScBtn 22 630 270 'All injections off' (($inj | % { "Tags('" + $_[0] + "').Write(false);" }) -join ' ') 38 | Out-Null
  ScBtn 22 680 270 'Reset' "Tags('RESET_CMD').Write(true);" 38 | Out-Null
  ScRect 640 80 630 330 '#FFFFFF' '#D5DBE1' | Out-Null
  ScTxt 652 86 500 'PLANT MODEL INPUTS' '#5A6672' 10 $true | Out-Null
  ScRow 652 114 300 'Outdoor temperature degC' 'TOUT' '{F1}' $true | Out-Null
  $k = 0; foreach($v in -15, -5, 0, 10, 18, 28){ ScBtn (1040 + 38 * $k) 112 36 "$v" "Tags('TOUT').Write($v);" 28 | Out-Null; $k++ }
  ScRow 652 150 300 'Room load step K' 'DT_LOAD' '{F1}' $true | Out-Null
  ScRow 652 186 300 'Fast forward of the slow thermal lags' 'FF' '{F0}' $true | Out-Null
  ScRow 652 222 300 'Supply air fire limit degC (lower it to trip)' 'FIRE_T_SUP' '{F0}' $true | Out-Null
  ScRow 652 258 300 'Extract air fire limit degC' 'FIRE_T_EXT' '{F0}' $true | Out-Null
  ScRow 652 294 300 'Filter alarm delay s' 'FILT_DLY' '{F0}' $true | Out-Null
  ScRow 652 330 300 'Deviation alarm delay s' 'DEV_DLY' '{F0}' $true | Out-Null
  ScTxt 652 370 600 'The simulated CPU can also run faster than the wall clock (tia.sh sim-speed): the tests use that.' '#5A6672' 10 | Out-Null
  ScRect 640 420 630 370 '#FFFFFF' '#D5DBE1' | Out-Null
  ScTxt 652 426 500 'MODEL STATE' '#5A6672' 10 $true | Out-Null
  $m = @(@('TE1','Return water TE1 degC','{F1}'), @('TE2','Supply air TE2 degC','{F1}'), @('TE7','Extract air TE7 degC','{F1}'), @('ROOM_AVG','Room mean degC','{F1}'), @('NSF','Supply fan speed %','{F0}'), @('NEF','Extract fan speed %','{F0}'),
         @('NRO','Rotor speed %','{F0}'), @('FZ1_POS','Damper FZ01 %','{F0}'), @('FZ2_POS','Damper FZ02 %','{F0}'), @('TV1_FB','Valve TV1 %','{F0}'), @('TV2_FB','Valve TV2 %','{F0}'), @('PDE3','Filter FLT1 Pa','{F0}'))
  $j = 0; foreach($q in $m){ ScRow (652 + 310 * ($j % 2)) (454 + 32 * [Math]::Floor($j / 2)) 200 $q[1] $q[0] $q[2] | Out-Null; $j++ }
  'Test: items ' + $scr.ScreenItems.Count + ', findings ' + @($scr.Validate()).Count
}

# pop-up of one device: mode, manual controls, state. One screen per device, drawn by one function per kind.
function ScPopScreen([string]$d, [string]$title, [string]$kind){
  $old = $hmi.Screens.Find("Pop_$d"); if($old){ $old.Delete() }
  $global:scr = $hmi.Screens.Create("Pop_$d"); $scr.Width = 380; $scr.Height = 430; $scr.BackColor = ScCol '#FFFFFF'; $global:ScN = 0
  ScRect 0 0 380 6 '#2E9E5B' | Out-Null
  $i = ScTxt 14 14 240 $title '#22313F' 15 $true; $i.Height = 26
  $st = ScTxt 250 16 116 'state' '#2E9E5B' 13 $true 'Right'
  $nm = switch($kind){ 'M' { "['Stopped','Running','FAULT','Starting','Stopping']" } 'V' { "['Closed','Open','FAULT','Moving']" } 'D' { "['Closed','Open','FAULT','Opening','Closing']" } }
  ScDyn $st Text "return $nm[Tags('${d}_ST').Read()];"; ScDyn $st ForeColor "return Tags('${d}_ST').Read() == 2 ? 0xFFD63B2F : 0xFF2E9E5B;"
  ScSel 14 52 116 'Off' "${d}_MODE" 0 | Out-Null; ScSel 132 52 116 'Manual' "${d}_MODE" 1 | Out-Null; ScSel 250 52 116 'Auto' "${d}_MODE" 2 | Out-Null
  ScRect 14 96 352 84 '#F4F6F8' '#D5DBE1' | Out-Null; ScTxt 22 100 200 'MANUAL' '#5A6672' 9 $true | Out-Null
  $y = 196
  if($kind -eq 'M'){
    ScBtn 22 124 80 'Start' "Tags('${d}_MCMD').Write(true);" 40 | Out-Null; ScBtn 106 124 80 'Stop' "Tags('${d}_MCMD').Write(false);" 40 | Out-Null
    ScLamp 204 144 (ScBool "${d}_MCMD") | Out-Null
    if($d -ne 'P1'){ ScTxt 224 118 80 'speed %' '#5A6672' 10 | Out-Null; ScVal 224 138 "${d}_MSPD" '{F0}' 60 $true | Out-Null
      ScBtn 290 124 34 '-10' "let t = Tags('${d}_MSPD'); t.Write(Math.max(0, t.Read() - 10));" 40 | Out-Null; ScBtn 326 124 34 '+10' "let t = Tags('${d}_MSPD'); t.Write(Math.min(100, t.Read() + 10));" 40 | Out-Null }
    ScTxt 22 $y 150 'Command' | Out-Null; ScLamp 190 ($y + 10) (ScBool "${d}_CMD") | Out-Null
    $fb = switch($d){ 'SF' { 'SF_FDB' } 'EF' { 'EF_FDB' } 'P1' { 'P1_FDB' } 'RO' { '' } }
    ScTxt 22 ($y + 28) 150 'Running feedback' | Out-Null
    if($fb){ ScLamp 190 ($y + 38) (ScBool $fb) | Out-Null } else { ScLamp 190 ($y + 38) "return Tags('NRO').Read() > 2 ? 0xFF2E9E5B : 0xFF9AA5B1;" | Out-Null }
    if($d -ne 'P1'){ ScTxt 220 $y 80 'speed / auto %' '#5A6672' 10 | Out-Null; ScVal 220 ($y + 22) "${d}_SPD" '{F0}' 60 | Out-Null; ScVal 290 ($y + 22) "${d}_AV" '{F0}' 60 | Out-Null }
    $y += 56 }
  elseif($kind -eq 'V'){
    ScTxt 22 124 90 'position %' '#5A6672' 10 | Out-Null; ScVal 22 144 "${d}_MPOS" '{F0}' 70 $true | Out-Null
    $k = 0; foreach($s in -10, -1, 1, 10){ ScBtn (110 + 62 * $k) 130 58 $(if($s -gt 0){ "+$s" } else { "$s" }) "let t = Tags('${d}_MPOS'); t.Write(Math.max(0, Math.min(100, t.Read() + ($s))));" 40 | Out-Null; $k++ }
    ScTxt 22 $y 150 'Position / auto value %' | Out-Null; ScVal 190 ($y - 2) "${d}_POS" '{F1}' 60 | Out-Null; ScVal 260 ($y - 2) "${d}_AV" '{F1}' 60 | Out-Null
    ScTxt 22 ($y + 28) 150 'Feedback %' | Out-Null; ScVal 190 ($y + 26) "${d}_FB" '{F1}' 60 | Out-Null
    $y += 56 }
  else {
    ScBtn 22 124 80 'Open' "Tags('${d}_MCMD').Write(true);" 40 | Out-Null; ScBtn 106 124 80 'Close' "Tags('${d}_MCMD').Write(false);" 40 | Out-Null
    ScLamp 204 144 (ScBool "${d}_MCMD") | Out-Null
    ScTxt 22 $y 150 'Open command' | Out-Null; ScLamp 190 ($y + 10) (ScBool "${d}_CMD") | Out-Null; ScTxt 220 $y 70 'position %' '#5A6672' 10 | Out-Null; ScVal 290 ($y - 2) "${d}_POS" '{F0}' 60 | Out-Null
    ScTxt 22 ($y + 28) 150 'End switch open / closed' | Out-Null; ScLamp 190 ($y + 38) (ScBool "${d}_OPN") | Out-Null; ScLamp 214 ($y + 38) (ScBool "${d}_CLS") | Out-Null
    $y += 56 }
  ScTxt 22 $y 150 'Interlock' | Out-Null; ScLamp 190 ($y + 10) (ScBool "${d}_ILK" '0xFFE08A00') | Out-Null
  ScTxt 22 ($y + 28) 150 'Fault (latched)' | Out-Null; ScLamp 190 ($y + 38) (ScBool "${d}_FLT" '0xFFD63B2F') | Out-Null
  ScBtn 250 ($y + 6) 116 'Reset' "Tags('RESET_CMD').Write(true);" 36 | Out-Null
  ScTxt 22 ($y + 62) 80 $(if($kind -eq 'M'){ 'Run hours' } else { 'Hours open' }) | Out-Null; ScVal 104 ($y + 60) "${d}_H" '{F3}' 70 | Out-Null
  ScTxt 200 ($y + 62) 80 $(if($kind -eq 'M'){ 'Starts' } else { 'Openings' }) | Out-Null; ScVal 282 ($y + 60) "${d}_N" '{I}' 70 | Out-Null
  ScTxt 22 ($y + 96) 340 'An interlock wins over Manual.' '#5A6672' 9 | Out-Null
  "Pop_${d}: items " + $scr.ScreenItems.Count + ', findings ' + @($scr.Validate()).Count
}
function ScPops { foreach($d in $ScDevs){ ScPopScreen $d[0] $d[1] $d[2] } }

function ScFinish {
  # alarms of the panel: one discrete alarm per alarm bit of the controller
  $k = 1; foreach($a in $ScAl){ $t = 'AL{0:d2}' -f $k; ScTag $t; $n = 'AHU_' + $t
    $x = $hmi.DiscreteAlarms.Find($n); if(-not $x){ $x = $hmi.DiscreteAlarms.Create($n) }
    $x.RaisedStateTag = $t; try { $x.AlarmClass = $(if($a[0] -eq 'C'){ 'Warning' } else { 'Alarm' }) } catch { $x.AlarmClass = 'Alarm' }
    $x.EventText.Items[0].Text = '<body><p>' + $a[0] + ' ' + $a[1] + '</p></body>'; $k++ }
  $hmi.RuntimeSettings.StartScreen = 'Overview'
  'tags ' + $hmi.Tags.Count + ', alarms ' + $hmi.DiscreteAlarms.Count + ', screens ' + (($hmi.Screens | % Name) -join ' ')
  TiaCompile $hdev; $proj.Save(); 'saved'
}

switch($global:ScPart){
  'overview' { ScOverview } 'sequences' { ScSequences } 'alarms' { ScAlarms } 'trend' { ScTrend } 'test' { ScTest } 'pops' { ScPops } 'finish' { ScFinish }
  'all' { ScOverview; ScSequences; ScAlarms; ScTrend; ScTest; ScPops; ScFinish }
  default { 'functions loaded' } }
$global:ScPart = $null
