# Operator screen of the pump sequence. Run after `tia.sh hmi`: tia.sh run - < screen.ps1
function Col([string]$h){ [Drawing.ColorTranslator]::FromHtml($h) }
$tags = 'CMD','SPEED_SP','ROOM_TEMP','TEMP_MAX','SIM_TRIP','SIM_ESTOP','SIM_NO_FB','SIM_LOCAL','SQ_STEP','SQ_ALARM','AL_STEP','RUN_REQ','RUN_CMD',
        'SPEED','RPM','DRV_READY','DRV_RUNNING','DRV_FAULT','IL_SIS','IL_DRVF','IL_RDY','IL_REM','IL_TEMP','FS_OK','PERM_OK','START_CNT'
foreach($t in $tags){ HmiTag $hmi $t ('"Pump".' + $t) | Out-Null }
foreach($n in 'Main'){ $old = $hmi.Screens.Find($n); if($old){ $old.Delete() } }
$s = $hmi.Screens.Create('Main'); $s.Width = 1280; $s.Height = 800
function Txt($n, $x, $y, $w, $t, $size = 0){ $i = HmiItem $s HmiText $n @{ Left=$x; Top=$y; Width=$w; Height=26; Text=$t; ForeColor='#202020'; HorizontalTextAlignment='Left' }; $i }
function Val($n, $x, $y, $tag, $in = $false){ $i = HmiItem $s HmiIOField $n @{ Left=$x; Top=$y; Width=90; Height=30; IOFieldType=$(if($in){ 'InputOutput' } else { 'Output' }) }; HmiBind $i ProcessValue $tag; $i }
function Lamp($n, $x, $y, $tag, $on, $off){ $c = HmiItem $s HmiCircle $n @{ CenterX=$x; CenterY=$y; Radius=10; BackColor='#808080' }
  HmiScript $c BackColor ("return Tags('$tag').Read() ? $on : $off;") @($tag); $c }
function Btn($n, $x, $y, $w, $t, $code){ $b = HmiItem $s HmiButton $n @{ Left=$x; Top=$y; Width=$w; Height=40; Text=$t }; HmiEvent $b Tapped $code; $b }

Txt 'title' 20 10 700 'Pump start sequence  -  GRAPH sequence, ladder interlocks, SCL drive simulator' | Out-Null

# step flow: five boxes, the active one green, the alarm step red and flashing
Txt 'hsteps' 20 50 200 'Sequence' | Out-Null
$steps = 'IDLE','PRECHECK','START DRIVE','RUNNING','STOPPING'
for($k = 0; $k -lt 5; $k++){
  $y = 85 + 62 * $k; $n = $k + 1
  $r = HmiItem $s HmiRectangle "st$n" @{ Left=20; Top=$y; Width=200; Height=44; BackColor='#D8D8D8' }
  HmiScript $r BackColor "let a = Tags('SQ_STEP').Read() == $n; return a ? (Tags('SQ_ALARM').Read() ? 0xFFD02020 : 0xFF30B040) : 0xFFD8D8D8;" @('SQ_STEP','SQ_ALARM')
  HmiItem $s HmiText "stt$n" @{ Left=30; Top=($y + 9); Width=180; Height=26; Text="$n  $($steps[$k])"; ForeColor='#101010'; HorizontalTextAlignment='Left' } | Out-Null
  if($k -lt 4){ HmiItem $s HmiLine "stl$n" @{ X1=120; Y1=($y + 44); X2=120; Y2=($y + 62); LineColor='#404040'; LineWidth=3 } | Out-Null } }
Txt 'tstep' 20 400 110 'active step' | Out-Null;  Val 'vstep' 130 396 'SQ_STEP' | Out-Null
Txt 'tcnt' 20 436 110 'starts' | Out-Null;        Val 'vcnt' 130 432 'START_CNT' | Out-Null
$al = HmiItem $s HmiRectangle 'alarmbox' @{ Left=20; Top=475; Width=200; Height=40; BackColor='#D02020' }
$f = HmiGen $al.Dynamizations (HmiType 'FlashingDynamization') @('BackColor'); $f.AlternateColor = Col '#F0D0D0'; $f.FlashingRate = 'Medium'; $f.FlashingCondition = 'Always'
HmiBind $al Visible 'SQ_ALARM'
$at = HmiItem $s HmiText 'alarmtxt' @{ Left=30; Top=482; Width=180; Height=26; Text='SEQUENCE ALARM'; ForeColor='#FFFFFF'; HorizontalTextAlignment='Left' }; HmiBind $at Visible 'SQ_ALARM'

# commands
Btn 'bstart' 20 540 95 'Start' "Tags('CMD').Write(1);" | Out-Null
Btn 'bstop' 125 540 95 'Stop' "Tags('CMD').Write(2);" | Out-Null
Btn 'breset' 20 590 200 'Reset' "Tags('CMD').Write(6);" | Out-Null

# interlocks
Txt 'hil' 260 50 300 'Interlocks (closed = green)' | Out-Null
$rows = @(@('IL_SIS','Safety chain closed'), @('IL_DRVF','No drive fault'), @('FS_OK','= forced stop interlocks'), @('IL_RDY','Drive ready'),
          @('IL_REM','Drive not in Local'), @('IL_TEMP','Room below limit'), @('PERM_OK','= start permissive'))
for($k = 0; $k -lt $rows.Count; $k++){ $y = 95 + 34 * $k
  Lamp ("il$k") 275 $y $rows[$k][0] '0xFF30B040' '0xFFD02020' | Out-Null
  Txt ("ilt$k") 295 ($y - 13) 260 ($rows[$k][0] + '  ' + $rows[$k][1]) | Out-Null }
Txt 'ttemp' 260 345 110 'room C' | Out-Null;  Val 'vtemp' 370 341 'ROOM_TEMP' $true | Out-Null
Txt 'tmax' 260 381 110 'limit C' | Out-Null;  Val 'vmax' 370 377 'TEMP_MAX' $true | Out-Null

# drive
Txt 'hdrv' 600 50 200 'Drive' | Out-Null
$p = HmiItem $s HmiCircle 'pump' @{ CenterX=660; CenterY=140; Radius=44; BackColor='#808080' }
HmiScript $p BackColor "return Tags('DRV_FAULT').Read() ? 0xFFD02020 : (Tags('DRV_RUNNING').Read() ? 0xFF30B040 : 0xFF909090);" @('DRV_FAULT','DRV_RUNNING')
HmiItem $s HmiRectangle 'blade' @{ Left=622; Top=135; Width=76; Height=10; BackColor='#202020' } | Out-Null
$s.EventHandlers.Create([Enum]::Parse((HmiType 'HmiScreenEventType'), 'Loaded')).Script.ScriptCode = "let a = 0; HMIRuntime.Timers.SetInterval(function(){ let v = Tags('SPEED').Read(); if(v > 1){ a = (a + v / 20) % 360; Screen.Items('blade').RotationAngle = a; } }, 100);"
$g = HmiItem $s HmiGauge 'grpm' @{ Left=730; Top=60; Width=190; Height=190 }; HmiBind $g ProcessValue 'RPM'
try { $g.CurvedScale.BeginValue = 0; $g.CurvedScale.EndValue = 1500 } catch { 'gauge scale: ' + $_.Exception.Message }
Txt 'trpm' 600 265 60 'rpm' | Out-Null;           Val 'vrpm' 660 261 'RPM' | Out-Null
Txt 'tsp' 770 265 90 'set per mille' | Out-Null;  Val 'vsp' 860 261 'SPEED_SP' $true | Out-Null
Lamp 'lrun' 615 320 'RUN_CMD' '0xFF30B040' '0xFF909090' | Out-Null;      Txt 'lrunt' 635 307 150 'run command' | Out-Null
Lamp 'lrdy' 615 350 'DRV_READY' '0xFF30B040' '0xFF909090' | Out-Null;    Txt 'lrdyt' 635 337 150 'ready' | Out-Null
Lamp 'lfb' 615 380 'DRV_RUNNING' '0xFF30B040' '0xFF909090' | Out-Null;   Txt 'lfbt' 635 367 150 'running feedback' | Out-Null
Lamp 'lflt' 615 410 'DRV_FAULT' '0xFFD02020' '0xFF909090' | Out-Null;    Txt 'lfltt' 635 397 150 'fault' | Out-Null

# test switches (the drive is simulated)
Txt 'hsim' 960 50 300 'Test switches (simulated drive)' | Out-Null
$sw = @(@('SIM_TRIP','Drive fault'), @('SIM_ESTOP','Safety chain open'), @('SIM_NO_FB','No running feedback'), @('SIM_LOCAL','Local switch'))
for($k = 0; $k -lt $sw.Count; $k++){ $y = 85 + 50 * $k; $t = $sw[$k][0]
  Btn ("sw$k") 960 $y 200 $sw[$k][1] "let t = Tags('$t'); t.Write(!t.Read());" | Out-Null
  Lamp ("swl$k") 1185 ($y + 20) $t '0xFFE0A000' '0xFF909090' | Out-Null }

# trend and alarm list
$tc = HmiItem $s HmiTrendControl 'trend1' @{ Left=260; Top=440; Width=500; Height=340 }
$a = $tc.TrendAreas[0]; $a.Trends[0].DataSourceY.Source = 'RPM'; $a.Trends[0].LineColor = Col '#285AC8'; $a.Trends[0].LineWidth = 2
$a.BottomTimeAxes[0].TimeRangeFactor = 2
$y = $a.LeftValueAxes[0]; $y.AutoScaling = $false; $y.BeginValue = 0; $y.EndValue = 1000
HmiItem $s HmiAlarmControl 'alarms1' @{ Left=780; Top=440; Width=480; Height=340 } | Out-Null
function Alarm($n, $tag, $text){ $x = $hmi.DiscreteAlarms.Find($n); if(-not $x){ $x = $hmi.DiscreteAlarms.Create($n) }; $x.RaisedStateTag = $tag; $x.AlarmClass = 'Alarm'; $x.EventText.Items[0].Text = "<body><p>$text</p></body>" }
Alarm 'Seq_alarm' 'SQ_ALARM' 'Pump sequence: supervision time or forced stop'
Alarm 'Drv_fault' 'DRV_FAULT' 'Pump drive fault'
Alarm 'Sis_open' 'SIM_ESTOP' 'Safety chain open'

$hmi.RuntimeSettings.StartScreen = 'Main'
"items " + $s.ScreenItems.Count + ", findings " + @($s.Validate()).Count
TiaCompile $hdev; $proj.Save()
