#!/usr/bin/env python3
"""Writes src/: the DH-ex2 controller three times (SCL, FBD, ladder) with one common interface.
Run: python3 gen.py   (then tia.sh build / sources)"""
import os
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'src'); os.makedirs(D, exist_ok=True)

INP = [  # name, type, default, comment
 ('TOUT_FALLBACK','Real','0.0','outdoor value used while TE2B is faulty'),
 ('TOUT_FILT_T','Real','900.0','outdoor filter time constant, s'),
 ('DHW_ENABLE','Bool','TRUE','domestic hot water in use'),
 ('DHW_SP','Real','58.0','hot water set value'),
 ('DHW_PID_P','Real','60.0','TC1 proportional band, degC'),
 ('DHW_PID_I','Real','15.0','TC1 integral time, s'),
 ('DHW_HI_LIM','Real','65.0',''), ('DHW_LO_LIM','Real','50.0',''), ('DHW_ALM_DLY','Real','300.0','s'),
 ('SUM_START','Real','16.0','heating resumes below'), ('SUM_STOP','Real','18.0','summer stop above'),
 ('SUM_DLY','Real','3600.0','s'),
 ('HEAT_ENABLE','Bool','TRUE','heating in use'),
 ('CRV_N20','Real','58.0',''), ('CRV_0','Real','41.0',''), ('CRV_P20','Real','20.0',''),
 ('TS_MIN','Real','18.0',''), ('TS_MAX','Real','70.0',''),
 ('HEAT_PID_P','Real','40.0','TC2 proportional band, degC'), ('HEAT_PID_I','Real','60.0','TC2 integral time, s'),
 ('HEAT_HI_LIM','Real','80.0',''), ('HEAT_LO_LIM','Real','8.0',''), ('HEAT_ALM_DLY','Real','600.0','s'),
 ('P1_TRIP','Bool','FALSE','motor protection of P1 tripped'),
 ('P2_TRIP','Bool','FALSE','motor protection of P2 tripped'),
 ('SIM_TOUT','Real','-5.0','plant model: outdoor temperature'),
 ('SIM_TAP','Real','0.1','plant model: hot water tapping, l/s'),
]
OUT = [(n,'Real') for n in ('TE2B','TE2B_F','TE1','TE2A','HEAT_SP','TV1','TV2')] + \
      [(n,'Bool') for n in ('P1_RUN','P2_RUN','SUMMER','TE2B_FAULT','TE1_FAULT','TE2A_FAULT','DHW_TEMP_ALM',
                            'HEAT_TEMP_ALM','P1_FAULT','P2_FAULT','ALARM_SUM')]
STAT = [('plant','"FB_Plant"'),('filt','"FB_Filter"'),('pi1','"FB_PI"'),('pi2','"FB_PI"'),
        ('dlyDhw','"FB_Delay"'),('dlyHeat','"FB_Delay"'),('dlySum','"FB_Delay"'),
        ('toutUse','Real'),('en1','Bool'),('en2','Bool'),('dhwDev','Bool'),('heatDev','Bool'),
        ('sumHi','Bool'),('sumHold','Bool'),('sumSet','Bool')]
ALARMS = ['TE2B_FAULT','TE1_FAULT','DHW_TEMP_ALM','TE2A_FAULT','HEAT_TEMP_ALM','P1_FAULT','P2_FAULT']

def decl(ind, extra=(), scl=False):
    s = ind + 'VAR_INPUT\n'
    for n, t, d, c in INP: s += f'{ind}   {n} : {t} := {d};' + (f'   // {c}' if (c and scl) else '') + '\n'
    s += ind + 'END_VAR\n' + ind + 'VAR_OUTPUT\n'
    for n, t in OUT: s += f'{ind}   {n} : {t};\n'
    s += ind + 'END_VAR\n' + ind + 'VAR\n'
    for n, t in list(STAT) + list(extra): s += f'{ind}   {n} : {t};\n'
    return s + ind + 'END_VAR\n'

PLANT = '#plant( TV1 := #TV1, TV2 := #TV2, P1 := #P1_RUN, P2 := #P2_RUN, Tout := #SIM_TOUT, Tap := #SIM_TAP, TE1 => #TE1, TE2A => #TE2A, TE2B => #TE2B )'
FILT  = '#filt( Xin := #toutUse, Tc := #TOUT_FILT_T, Yout => #TE2B_F )'
PI1   = '#pi1( Enable := #en1, SP := #DHW_SP, PV := #TE1, Pband := #DHW_PID_P, Tint := #DHW_PID_I, OUT => #TV1 )'
PI2   = '#pi2( Enable := #en2, SP := #HEAT_SP, PV := #TE2A, Pband := #HEAT_PID_P, Tint := #HEAT_PID_I, OUT => #TV2 )'
CURVE = '"FC_Curve"( Xin := #TE2B_F, Yn20 := #CRV_N20, Y0 := #CRV_0, Yp20 := #CRV_P20, Ymin := #TS_MIN, Ymax := #TS_MAX, Ret_Val => #HEAT_SP )'
DDHW  = '#dlyDhw( Sig := #dhwDev, Secs := #DHW_ALM_DLY, Outp => #DHW_TEMP_ALM )'
DHEAT = '#dlyHeat( Sig := #heatDev, Secs := #HEAT_ALM_DLY, Outp => #HEAT_TEMP_ALM )'
DSUM  = '#dlySum( Sig := #sumHi, Secs := #SUM_DLY, Outp => #sumSet )'
TR = '{ S7_Templates := "SrcType := Real" }'

# ---------------------------------------------------------------- shared blocks, SCL
open(D + '/10_blocks.scl', 'w').write('''// Blocks used by all three controllers (DH_ST, DH_FBD, DH_LD). Each measures its own call interval.
FUNCTION_BLOCK "FB_Filter"                    // first-order low-pass; starts at its input
{ S7_Optimized_Access := 'TRUE' }
   VAR_INPUT
      Xin : Real;
      Tc : Real;                              // time constant, s
   END_VAR
   VAR_OUTPUT
      Yout : Real;
   END_VAR
   VAR
      state : LReal; mem : LReal; TS : Real; started : Bool;
   END_VAR
BEGIN
   #TS := LIMIT(MN := 0.0, IN := LREAL_TO_REAL(RUNTIME(#mem)), MX := 1.0);
   IF NOT #started THEN
      #state := #Xin; #started := TRUE;
   END_IF;
   #state := #state + (#Xin - #state) * LIMIT(MN := 0.0, IN := #TS / MAX(IN1 := #Tc, IN2 := 0.1), MX := 1.0);
   #Yout := LREAL_TO_REAL(#state);
END_FUNCTION_BLOCK

FUNCTION_BLOCK "FB_PI"                        // PI controller, heating direction, output 0...100 %
{ S7_Optimized_Access := 'TRUE' }
   VAR_INPUT
      Enable : Bool;                          // FALSE: output 0 %, integral cleared
      SP : Real;
      PV : Real;
      Pband : Real;                           // proportional band, degC for 100 %
      Tint : Real;                            // integral time, s
      Dband : Real := 0.5;                    // dead band, whole width: no action within SP +/- Dband/2
   END_VAR
   VAR_OUTPUT
      OUT : Real;
   END_VAR
   VAR
      integ : LReal; mem : LReal; TS : Real; dev : Real; gain : Real;
   END_VAR
BEGIN
   #TS := LIMIT(MN := 0.0, IN := LREAL_TO_REAL(RUNTIME(#mem)), MX := 1.0);
   IF NOT #Enable THEN
      #integ := 0.0; #OUT := 0.0;
   ELSE
      #dev := #SP - #PV;
      IF #dev > #Dband / 2.0 THEN
         #dev := #dev - #Dband / 2.0;
      ELSIF #dev < -#Dband / 2.0 THEN
         #dev := #dev + #Dband / 2.0;
      ELSE
         #dev := 0.0;
      END_IF;
      #gain := 100.0 / MAX(IN1 := #Pband, IN2 := 0.1);
      #integ := LIMIT(MN := 0.0, IN := #integ + #gain * #dev * #TS / MAX(IN1 := #Tint, IN2 := 0.1), MX := 100.0);
      #OUT := LIMIT(MN := 0.0, IN := #gain * #dev + LREAL_TO_REAL(#integ), MX := 100.0);
   END_IF;
END_FUNCTION_BLOCK

FUNCTION_BLOCK "FB_Delay"                     // on-delay with the time in seconds as a value
{ S7_Optimized_Access := 'TRUE' }
   VAR_INPUT
      Sig : Bool;
      Secs : Real;
   END_VAR
   VAR_OUTPUT
      Outp : Bool;
   END_VAR
   VAR
      acc : LReal; mem : LReal; TS : Real;
   END_VAR
BEGIN
   #TS := LIMIT(MN := 0.0, IN := LREAL_TO_REAL(RUNTIME(#mem)), MX := 1.0);
   IF #Sig THEN
      #acc := #acc + #TS;
   ELSE
      #acc := 0.0;
   END_IF;
   #Outp := #Sig AND #acc >= #Secs;
END_FUNCTION_BLOCK

FUNCTION "FC_Curve" : Real                    // three-point heating curve at -20 / 0 / +20 degC, flat outside, cut by Ymin / Ymax
{ S7_Optimized_Access := 'TRUE' }
   VAR_INPUT
      Xin : Real;
      Yn20 : Real;
      Y0 : Real;
      Yp20 : Real;
      Ymin : Real;
      Ymax : Real;
   END_VAR
   VAR_TEMP
      yv : Real;
   END_VAR
BEGIN
   IF #Xin <= -20.0 THEN
      #yv := #Yn20;
   ELSIF #Xin < 0.0 THEN
      #yv := #Yn20 + (#Y0 - #Yn20) * (#Xin + 20.0) / 20.0;
   ELSIF #Xin < 20.0 THEN
      #yv := #Y0 + (#Yp20 - #Y0) * #Xin / 20.0;
   ELSE
      #yv := #Yp20;
   END_IF;
   #FC_Curve := LIMIT(MN := #Ymin, IN := #yv, MX := #Ymax);
END_FUNCTION

FUNCTION_BLOCK "FB_Plant"                     // plant model of the substation: there is no I/O
{ S7_Optimized_Access := 'TRUE' }
   VAR_INPUT
      TV1 : Real;                             // hot water valve, %
      TV2 : Real;                             // heating valve, %
      P1 : Bool;                              // hot water pump (no effect: tapping drives the flow through the exchanger)
      P2 : Bool;                              // heating network pump
      Tout : Real;                            // outdoor temperature, degC
      Tap : Real;                             // hot water tapping, l/s (0...0.3)
      Tdh : Real := 90.0;                     // district heating supply, degC
   END_VAR
   VAR_OUTPUT
      TE1 : Real;
      TE2A : Real;
      TE2B : Real;
   END_VAR
   VAR
      s1 : LReal; s2 : LReal; mem : LReal; TS : Real; started : Bool;
      vPos : Real; tgt : Real; oat : Real; tRet : Real; tapL : Real;
   END_VAR
BEGIN
   #TS := LIMIT(MN := 0.0, IN := LREAL_TO_REAL(RUNTIME(#mem)), MX := 1.0);
   IF NOT #started THEN
      #s1 := 50.0; #s2 := 35.0; #started := TRUE;
   END_IF;
   // hot water: mix of primary heat (valve), cold water 10 degC (tapping) and a small loss to the room; lag 8 s
   #vPos := LIMIT(MN := 0.0, IN := #TV1 / 100.0, MX := 1.0);
   #tapL := LIMIT(MN := 0.0, IN := #Tap, MX := 1.0);
   #tgt := (#Tdh * #vPos + 10.0 * 2.0 * #tapL + 20.0 * 0.02) / (#vPos + 2.0 * #tapL + 0.02);
   #s1 := #s1 + (#tgt - #s1) * #TS / 8.0;
   // heating: return temperature falls with a warmer outdoor; the exchanger lifts it towards the primary; lag 20 s
   #oat := LIMIT(MN := -40.0, IN := #Tout, MX := 40.0);
   #tRet := 25.0 - 0.5 * #oat;
   IF #P2 THEN
      #vPos := LIMIT(MN := 0.0, IN := #TV2 / 100.0, MX := 1.0);
      #tgt := #tRet + (#Tdh - #tRet) * #vPos / (#vPos + 0.6);
   ELSE
      #tgt := 20.0;                           // no circulation: the sensor cools to room temperature
   END_IF;
   #s2 := #s2 + (#tgt - #s2) * #TS / 20.0;
   #TE1 := LREAL_TO_REAL(#s1);
   #TE2A := LREAL_TO_REAL(#s2);
   #TE2B := #Tout;                            // the sensor reads what is given, also out of range
END_FUNCTION_BLOCK
''')

# ---------------------------------------------------------------- DH_ST, SCL
open(D + '/20_DH_ST.scl', 'w').write('''// DH-ex2 district heating substation, controller in SCL
FUNCTION_BLOCK "DH_ST"
{ S7_Optimized_Access := 'TRUE' }
''' + decl('   ', scl=True) + '''BEGIN
   // plant model (this controller's own plant)
   ''' + PLANT + ''';
   // OUTDOOR: range check, fallback, filter
   #TE2B_FAULT := #TE2B < -45.0 OR #TE2B > 50.0;
   #toutUse := #TE2B;
   IF #TE2B_FAULT THEN
      #toutUse := #TOUT_FALLBACK;
   END_IF;
   ''' + FILT + ''';
   // TC1 domestic hot water
   #TE1_FAULT := #TE1 < -20.0 OR #TE1 > 120.0;
   #P1_FAULT := #P1_TRIP;
   #P1_RUN := #DHW_ENABLE AND NOT #P1_FAULT;
   #en1 := #DHW_ENABLE AND NOT #TE1_FAULT;                 // a P1 fault does not stop the controller
   ''' + PI1 + ''';
   #dhwDev := (#TE1 > #DHW_HI_LIM OR #TE1 < #DHW_LO_LIM) AND #en1;
   ''' + DDHW + ''';
   // TC2 heating: summer stop (reset dominant), pump, curve, controller
   #sumHi := #TE2B_F > #SUM_STOP;
   ''' + DSUM + ''';
   #sumHold := #TE2B_F >= #SUM_START;
   #SUMMER := (#sumSet OR #SUMMER) AND #sumHold;
   #P2_FAULT := #P2_TRIP;
   #P2_RUN := #HEAT_ENABLE AND NOT #SUMMER AND NOT #P2_FAULT;
   #TE2A_FAULT := #TE2A < -20.0 OR #TE2A > 120.0;
   #HEAT_SP := "FC_Curve"(Xin := #TE2B_F, Yn20 := #CRV_N20, Y0 := #CRV_0, Yp20 := #CRV_P20, Ymin := #TS_MIN, Ymax := #TS_MAX);
   #en2 := #P2_RUN AND NOT #TE2A_FAULT;                    // P2 stopped or tripped: TV2 closes
   ''' + PI2 + ''';
   #heatDev := #TE2A > #HEAT_HI_LIM OR #TE2A < #HEAT_LO_LIM;
   ''' + DHEAT + ''';
   // common alarm
   #ALARM_SUM := ''' + ' OR '.join('#' + a for a in ALARMS) + ''';
END_FUNCTION_BLOCK
''')

# ---------------------------------------------------------------- DH_FBD
def net(lang, *rungs): return '    { S7_Language := "%s" }\n    NETWORK\n%s    END_NETWORK\n' % (lang, ''.join(rungs))
def fr(*lines, start=''):   # FBD rung
    return '        RUNG' + (' ' + start if start else '') + '\n' + ''.join('            ' + l + '\n' for l in lines) + '        END_RUNG\n'
def F(*lines, start=''): return net('FBD', fr(*lines, start=start))
def cmpf(op, a, b): return [TR, f'{op}( in1 := {a}, in2 := {b} )']
fbd = [
 F(PLANT),
 F(*cmpf('GT', '#TE2B', '50.0'), 'Coil( #hi2B )'),
 F(*cmpf('LT', '#TE2B', '-45.0'), 'O( in2 := #hi2B )', 'Coil( #TE2B_FAULT )'),
 F('MOVE( in := #TE2B, out1 => #toutUse )'),
 F('MOVE( in := #TOUT_FALLBACK, out1 => #toutUse )', start='#TE2B_FAULT'),
 F(FILT),
 F(*cmpf('GT', '#TE1', '120.0'), 'Coil( #hi1 )'),
 F(*cmpf('LT', '#TE1', '-20.0'), 'O( in2 := #hi1 )', 'Coil( #TE1_FAULT )'),
 F('Coil( #P1_FAULT )', start='#P1_TRIP'),
 F('A( in2 := NOT #P1_FAULT )', 'Coil( #P1_RUN )', start='#DHW_ENABLE'),
 F('A( in2 := NOT #TE1_FAULT )', 'Coil( #en1 )', start='#DHW_ENABLE'),
 F(PI1),
 F(*cmpf('LT', '#TE1', '#DHW_LO_LIM'), 'Coil( #dhwLo )'),
 F(*cmpf('GT', '#TE1', '#DHW_HI_LIM'), 'O( in2 := #dhwLo )', 'A( in2 := #en1 )', 'Coil( #dhwDev )'),
 F(DDHW),
 F(*cmpf('GT', '#TE2B_F', '#SUM_STOP'), 'Coil( #sumHi )'),
 F(DSUM),
 F(*cmpf('GE', '#TE2B_F', '#SUM_START'), 'Coil( #sumHold )'),
 F('O( in2 := #SUMMER )', 'A( in2 := #sumHold )', 'Coil( #SUMMER )', start='#sumSet'),
 F('Coil( #P2_FAULT )', start='#P2_TRIP'),
 F('A( in2 := NOT #SUMMER )', 'A( in2 := NOT #P2_FAULT )', 'Coil( #P2_RUN )', start='#HEAT_ENABLE'),
 F(*cmpf('GT', '#TE2A', '120.0'), 'Coil( #hi2A )'),
 F(*cmpf('LT', '#TE2A', '-20.0'), 'O( in2 := #hi2A )', 'Coil( #TE2A_FAULT )'),
 F(CURVE),
 F('A( in2 := NOT #TE2A_FAULT )', 'Coil( #en2 )', start='#P2_RUN'),
 F(PI2),
 F(*cmpf('LT', '#TE2A', '#HEAT_LO_LIM'), 'Coil( #heatLo )'),
 F(*cmpf('GT', '#TE2A', '#HEAT_HI_LIM'), 'O( in2 := #heatLo )', 'Coil( #heatDev )'),
 F(DHEAT),
 F(*[f'O( in2 := #{a} )' for a in ALARMS[1:]], 'Coil( #ALARM_SUM )', start='#' + ALARMS[0]),
]
def doc(name, lang, extra, nets):
    return '{\n    S7_Optimized := "TRUE";\n    S7_PreferredLanguage := "%s";\n    S7_Version := "0.1"\n}\nFUNCTION_BLOCK "%s"\n' % (lang, name) + \
           decl('    ', extra) + '\n' + ''.join(nets) + 'END_FUNCTION_BLOCK\n'
open(D + '/30_DH_FBD.s7dcl', 'w').write(doc('DH_FBD', 'FBD',
     [(n, 'Bool') for n in ('hi2B', 'hi1', 'hi2A', 'dhwLo', 'heatLo')], fbd))

# ---------------------------------------------------------------- DH_LD
wn = [0]
def lr(*lines, join=''):    # ladder rung
    return '        RUNG wire#powerrail\n' + ''.join('            ' + l + '\n' for l in lines) + '        END_RUNG' + (' ' + join if join else '') + '\n'
def L(*lines): return net('LAD', lr(*lines))
def LP(first, rest, *others):
    """parallel branches: 'first' and each of 'others' (lists of lines) joined, then 'rest' in series"""
    wn[0] += 1; w = 'wire#w%d' % wn[0]
    return net('LAD', lr(*first, w, *rest), *[lr(*o, join=w) for o in others])
def cmpc(op, a, b): return [TR, f'{op}_Contact( in1 := {a}, in2 := {b} )']
def C(x): return f'Contact( #{x} )'
def NC(x): return f'I_Contact( #{x} )'
lad = [
 L(PLANT),
 LP(cmpc('LT', '#TE2B', '-45.0'), ['Coil( #TE2B_FAULT )'], cmpc('GT', '#TE2B', '50.0')),
 L('MOVE( in := #TE2B, out1 => #toutUse )'),
 L(C('TE2B_FAULT'), 'MOVE( in := #TOUT_FALLBACK, out1 => #toutUse )'),
 L(FILT),
 LP(cmpc('LT', '#TE1', '-20.0'), ['Coil( #TE1_FAULT )'], cmpc('GT', '#TE1', '120.0')),
 L(C('P1_TRIP'), 'Coil( #P1_FAULT )'),
 L(C('DHW_ENABLE'), NC('P1_FAULT'), 'Coil( #P1_RUN )'),
 L(C('DHW_ENABLE'), NC('TE1_FAULT'), 'Coil( #en1 )'),
 L(PI1),
 LP(cmpc('GT', '#TE1', '#DHW_HI_LIM'), [C('en1'), 'Coil( #dhwDev )'], cmpc('LT', '#TE1', '#DHW_LO_LIM')),
 L(DDHW),
 L(*cmpc('GT', '#TE2B_F', '#SUM_STOP'), 'Coil( #sumHi )'),
 L(DSUM),
 L(*cmpc('GE', '#TE2B_F', '#SUM_START'), 'Coil( #sumHold )'),
 LP([C('sumSet')], [C('sumHold'), 'Coil( #SUMMER )'], [C('SUMMER')]),
 L(C('P2_TRIP'), 'Coil( #P2_FAULT )'),
 L(C('HEAT_ENABLE'), NC('SUMMER'), NC('P2_FAULT'), 'Coil( #P2_RUN )'),
 LP(cmpc('LT', '#TE2A', '-20.0'), ['Coil( #TE2A_FAULT )'], cmpc('GT', '#TE2A', '120.0')),
 L(CURVE),
 L(C('P2_RUN'), NC('TE2A_FAULT'), 'Coil( #en2 )'),
 L(PI2),
 LP(cmpc('GT', '#TE2A', '#HEAT_HI_LIM'), ['Coil( #heatDev )'], cmpc('LT', '#TE2A', '#HEAT_LO_LIM')),
 L(DHEAT),
 LP([C(ALARMS[0])], ['Coil( #ALARM_SUM )'], *[[C(a)] for a in ALARMS[1:]]),
]
open(D + '/40_DH_LD.s7dcl', 'w').write(doc('DH_LD', 'LAD', [], lad))

# ---------------------------------------------------------------- data blocks and Main
s = '// One instance data block per controller; all three run in every cycle\n'
for b in ('DH_ST', 'DH_FBD', 'DH_LD'):
    s += f'DATA_BLOCK "{b}_DB"\n{{ S7_Optimized_Access := \'TRUE\' }}\n"{b}"\nBEGIN\nEND_DATA_BLOCK\n\n'
s += '''ORGANIZATION_BLOCK "Main"
{ S7_Optimized_Access := 'TRUE' }
BEGIN
   "DH_ST_DB"();
   "DH_FBD_DB"();
   "DH_LD_DB"();
END_ORGANIZATION_BLOCK
'''
open(D + '/50_main.scl', 'w').write(s)
print('\n'.join(sorted(os.listdir(D))))
