# The CPU's clock settings for the floor: time zone with EU daylight saving, switch hours of that zone.
# tia.sh run - < cpu_time.ps1   (after build, before load; idempotent). Zone 33 = UTC+2 with EU daylight saving;
# TIA keeps the central European switch hours (2 / 3 local) for it, the EU switch is at 01:00 UTC = 3 / 4 local.
$t = $cpu.GetAttribute('TimeOfDayLocalTimeZone').GetType()
$cpu.SetAttribute('TimeOfDayLocalTimeZone', [Convert]::ChangeType(33, $t))
$cpu.SetAttribute('TimeOfDayActivateDaylightSavingTime', $true)
$cpu.SetAttribute('TimeOfDayDaylightSavingTimeStartHour', [Convert]::ChangeType(3, $t))
$cpu.SetAttribute('TimeOfDayStandardTimeStartHour', [Convert]::ChangeType(4, $t))
$proj.Save()
'zone ' + $cpu.GetAttribute('TimeOfDayLocalTimeZone') + ', daylight saving from ' + $cpu.GetAttribute('TimeOfDayDaylightSavingTimeStartHour') + ':00 to ' + $cpu.GetAttribute('TimeOfDayStandardTimeStartHour') + ':00 local'
