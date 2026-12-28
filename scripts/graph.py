#!/usr/bin/env python3
"""graph.py <sequence.graph> [out.xml] - a GRAPH sequence (S7-GRAPH function block) from a short text, as block XML.

TIA Portal has no text form for GRAPH; this writes the block's XML from the pattern of an empty GRAPH block
(graph_pattern.xml, exported from TIA Portal V21). Put the .graph file beside the other sources: `tia.sh build`
and `tia.sh sources` run this and import the result. Text form, one item per line, '//' starts a comment ('#' is the mark of a local variable):

    GRAPH "Seq_Pump" 100           block name, optional block number (default 100: give each sequence its own)
    IN  Start : Bool
    IN  Fb : Bool
    OUT Motor : Bool
    STEP Idle                      the first step is the initial step
    STEP Starting 10s              optional: supervision time of the step (maximum time; a warning at 70 %)
      N #Motor                     action: qualifier and operand (N while active, S set, R reset, ...)
    STEP Running
      N #Motor
      SUP NOT #Fb OR #Trip         supervision of the step: when true, the block reports a fault (ERR_FLT) and
                                   the sequence stays in this step until the fault is acknowledged (ACK_EF)
    T Idle -> Starting : #Start AND NOT #Fault        transition: contacts in series; NOT = normally closed
    T Starting -> Running : #Fb
    T Starting -> Idle : NOT #Start                   a second transition from one step: alternative branch

    T Opening -> Starting : #Opening.T > T#3s          a compare: > < >= <= = <> (time in the step, a value)

Operands: #name = the block's own IN / OUT / VAR, "Block".member = global. A condition is an AND of operands
and compares; alternatives are joined with OR (#A AND #B OR #C).
Names the block keeps for itself cannot be used for IN / OUT / VAR (FAULT, ERROR,
INIT, AUTO, MAN, HALT, ACK, REG, OFF, LOCK, SUP ... in any case of letters: the import says "reserved for internal
purposes"). The block's own state is in its data block: <DB>.S_NO (number of the active step),
<DB>.<Step>.X (step active), <DB>.<Step>.T (time in the step), <DB>.ERR_FLT (supervision fault).
"""
import os, re, sys
ACTFORM = '<Action Qualifier="%s"><Token Text="%s&#10;" /></Action>'      # an action line that is not the last ends with a line break

def parse(text):
    q = {'name': None, 'vars': [], 'steps': [], 'trans': []}
    for raw in text.splitlines():
        line = raw.split('//')[0].rstrip()
        if not line.strip() or line.strip().startswith('#!'): continue
        w = line.split()
        k = w[0].upper()
        if k == 'GRAPH':
            m = re.match(r'\s*GRAPH\s+"?([^"\s]+)"?\s*(\d+)?', line); q['name'] = m.group(1); q['number'] = int(m.group(2) or 100)
        elif k in ('IN', 'OUT', 'VAR'):
            n, t = [x.strip() for x in line.split(None, 1)[1].split(':')]
            q['vars'].append((k, n, t.rstrip(';')))
        elif k == 'STEP':
            q['steps'].append({'name': w[1], 'max': w[2] if len(w) > 2 else None, 'actions': []})
        elif k == 'T':
            m = re.match(r'\s*T\s+(\w+)\s*->\s*(\w+)\s*:\s*(.*)$', line)
            if not m: sys.exit('graph.py: cannot read transition: ' + line)
            q['trans'].append({'from': m.group(1), 'to': m.group(2), 'cond': m.group(3).strip()})
        elif raw[:1] in ' \t' and q['steps'] and k in ('SUP', 'LOCK'):
            q['steps'][-1][k.lower()] = line.split(None, 1)[1].strip()
        elif raw[:1] in ' \t' and q['steps']:
            q['steps'][-1]['actions'].append((w[0], line.split(None, 1)[1].strip()))
        else: sys.exit('graph.py: cannot read line: ' + line)
    if not q['name'] or not q['steps']: sys.exit('graph.py: GRAPH "<name>" and at least one STEP are needed')
    return q

def access(op, uid):
    op = op.strip()
    if op.startswith('#'):
        comps = ''.join('<Component Name="%s" />' % c for c in op[1:].split('.'))
        return '<Access Scope="LocalVariable" UId="%d"><Symbol>%s</Symbol></Access>' % (uid, comps)
    comps = ''.join('<Component Name="%s" />' % c.strip('"') for c in re.findall(r'"[^"]+"|[^.]+', op))
    return '<Access Scope="GlobalVariable" UId="%d"><Symbol>%s</Symbol></Access>' % (uid, comps)

def flgnet(cond, coil):
    """alternatives joined by OR, each a series of contacts and compares, then the coil of the transition / supervision / interlock"""
    alts = [a.strip() for a in re.split(r'\s+OR\s+', cond, flags=re.I) if a.strip()] if cond and cond.upper() != 'TRUE' else []
    parts, wires, st = [], [], {'uid': 21}
    ends = [series(a, parts, wires, st) for a in alts]
    ends = [e for e in ends if e is not None]
    k = st['uid']; st['uid'] += 1
    parts.append('<Part Name="%s" UId="%d" />' % (coil, k))
    if len(ends) > 1:
        o = st['uid']; st['uid'] += 1
        parts.append('<Part Name="O" UId="%d"><TemplateValue Name="Card" Type="Cardinality">%d</TemplateValue></Part>' % (o, len(ends)))
        for n, e in enumerate(ends): wires.append(('<NameCon UId="%d" Name="out" />' % e, '<NameCon UId="%d" Name="in%d" />' % (o, n + 1)))
        wires.append(('<NameCon UId="%d" Name="out" />' % o, '<NameCon UId="%d" Name="in" />' % k))
    else:
        wires.append(('<Powerrail />' if not ends else '<NameCon UId="%d" Name="out" />' % ends[0], '<NameCon UId="%d" Name="in" />' % k))
    # one wire from the power rail feeds every element that starts at it
    rail = [b for a, b in wires if a == '<Powerrail />']; rest = [(a, b) for a, b in wires if a != '<Powerrail />']
    u = st['uid']
    w = ('<Wire UId="%d"><Powerrail />%s</Wire>' % (u, ''.join(rail)) if rail else '') + ''.join('<Wire UId="%d">%s%s</Wire>' % (u + 1 + n, a, b) for n, (a, b) in enumerate(rest))
    return '<FlgNet><Parts>%s</Parts><Wires>%s</Wires></FlgNet>' % (''.join(parts), w)

def series(cond, parts, wires, st):
    """contacts and compares in series from the power rail; returns the UId of the last element"""
    terms = [t.strip() for t in re.split(r'\s+AND\s+', cond, flags=re.I) if t.strip()]
    prev = None
    CMP = {'>=': 'Ge', '<=': 'Le', '<>': 'Ne', '>': 'Gt', '<': 'Lt', '=': 'Eq'}
    def operand(op, u):
        op = op.strip()
        if op.startswith('#') or op.startswith('"'): return access(op, u), None
        if op.upper().startswith('T#'): return '<Access Scope="TypedConstant" UId="%d"><Constant><ConstantValue>%s</ConstantValue></Constant></Access>' % (u, op), 'Time'
        ty = 'Real' if '.' in op else 'Int'
        return '<Access Scope="LiteralConstant" UId="%d"><Constant><ConstantType>%s</ConstantType><ConstantValue>%s</ConstantValue></Constant></Access>' % (u, ty, op), ty
    for t in terms:
        src = '<Powerrail />' if prev is None else '<NameCon UId="%d" Name="out" />' % prev
        m = re.match(r'(.+?)\s*(>=|<=|<>|>|<|=)\s*(.+)$', t)
        if m:                                   # compare box: the type comes from the literal (T#.. Time, 1.0 Real, 1 Int)
            a, b, c = st['uid'], st['uid'] + 1, st['uid'] + 2; st['uid'] += 3
            x1, t1 = operand(m.group(1), a); x2, t2 = operand(m.group(3), b)
            parts += [x1, x2, '<Part Name="%s" UId="%d"><TemplateValue Name="SrcType" Type="Type">%s</TemplateValue></Part>' % (CMP[m.group(2)], c, t2 or t1 or 'Int')]
            wires += [(src, '<NameCon UId="%d" Name="pre" />' % c), ('<IdentCon UId="%d" />' % a, '<NameCon UId="%d" Name="in1" />' % c),
                      ('<IdentCon UId="%d" />' % b, '<NameCon UId="%d" Name="in2" />' % c)]
            prev = c; continue
        neg = bool(re.match(r'NOT\s+', t, flags=re.I)); op = re.sub(r'^NOT\s+', '', t, flags=re.I)
        a, c = st['uid'], st['uid'] + 1; st['uid'] += 2
        parts.append(access(op, a))
        parts.append('<Part Name="Contact" UId="%d">%s</Part>' % (c, '<Negated Name="operand" />' if neg else ''))
        wires.append((src, '<NameCon UId="%d" Name="in" />' % c))
        wires.append(('<IdentCon UId="%d" />' % a, '<NameCon UId="%d" Name="operand" />' % c))
        prev = c
    return prev

def tia_time(t):
    return t.upper() if t.upper().startswith('T#') else 'T#' + t.upper()

def build(q, pattern):
    s = pattern
    def block(nm):
        i = s.index('<Member Name="%s" Datatype="G7_' % nm); j = s.index('</Member>', s.index('</Sections>', i)) + 9
        return i, j
    ti, tj = block('Trans1'); si, sj = block('Step1')
    T, Sx = s[ti:tj], s[si:sj]
    one = '<StartValue Informative="true">1</StartValue>'
    names = [x['name'] for x in q['steps']]
    for t in q['trans']:
        for e in (t['from'], t['to']):
            if e not in names: sys.exit('graph.py: transition names an unknown step: ' + e)
    tn = ['T%d_%s_%s' % (k + 1, t['from'], t['to']) for k, t in enumerate(q['trans'])]
    tm = '\n'.join(T.replace('Name="Trans1"', 'Name="%s"' % n).replace(one, one.replace('>1<', '>%d<' % (k + 1))) for k, n in enumerate(tn))
    sm = '\n'.join(Sx.replace('Name="Step1"', 'Name="%s"' % n).replace(one, one.replace('>1<', '>%d<' % (k + 1))) for k, n in enumerate(names))
    out = s[:ti] + tm + '\n' + sm + s[sj:]
    mem = lambda k: ''.join('<Member Name="%s" Datatype="%s"><AttributeList><BooleanAttribute Name="ExternalWritable" SystemDefined="true">false</BooleanAttribute></AttributeList></Member>\n' % (n, t) for kk, n, t in q['vars'] if kk == k)
    out = out.replace('<Member Name="OFF_SQ" Datatype="Bool"', mem('IN') + '<Member Name="OFF_SQ" Datatype="Bool"', 1)
    out = out.replace('<Member Name="S_NO" Datatype="Int"', mem('OUT') + '<Member Name="S_NO" Datatype="Int"', 1)
    out = out.replace('<Member Name="RT_DATA" Datatype="G7_RTDataPlus_V6"', mem('VAR') + '<Member Name="RT_DATA" Datatype="G7_RTDataPlus_V6"', 1)
    st = ''
    for k, x in enumerate(q['steps']):
        n = len(x['actions'])       # every action line but the last ends with a line break
        acts = ''.join((ACTFORM % (a.upper(), o.replace('"', '&quot;'))) if i < n - 1 else '<Action Qualifier="%s"><Token Text="%s" /></Action>' % (a.upper(), o.replace('"', '&quot;'))
                       for i, (a, o) in enumerate(x['actions'])) or '<Action />'
        mx = tia_time(x['max']) if x['max'] else 'T#10S'
        m = re.match(r'T#(\d+)(MS|S|M|H)$', mx)
        warn = 'T#%d%s' % (max(1, int(m.group(1)) * 7 // 10), m.group(2)) if m else 'T#7S'
        sv = flgnet(x.get('sup', ''), 'SvCoil')
        st += ('<Step Number="%d"%s Name="%s" MaximumStepTime="%s" WarningTime="%s"><Actions>%s</Actions>'
               '<Supervisions><Supervision ProgrammingLanguage="LAD">%s</Supervision></Supervisions>'
               '<Interlocks><Interlock ProgrammingLanguage="LAD">%s</Interlock></Interlocks></Step>') % (
               k + 1, ' Init="true"' if k == 0 else '', x['name'], mx, warn, acts, sv, flgnet(x.get('lock', ''), 'IlCoil'))
    tr = ''.join('<Transition IsMissing="false" Name="%s" Number="%d" ProgrammingLanguage="LAD">%s</Transition>' % (
        tn[k], k + 1, flgnet(t['cond'], 'TrCoil')) for k, t in enumerate(q['trans']))
    # connections: a step with several transitions gets an alternative branch; one transition per step leads to
    # it directly (chosen below), every other one is a jump
    conn = lambda a, b, kind: '<Connection><NodeFrom>%s</NodeFrom><NodeTo>%s</NodeTo><LinkType>%s</LinkType></Connection>' % (a, b, kind)
    sref = lambda n: '<StepRef Number="%d" />' % (names.index(n) + 1)
    tref = lambda k: '<TransitionRef Number="%d" />' % (k + 1)
    br, cn, direct = '', '', {}
    # every step but the first needs ONE transition that leads to it directly (the others jump): the one from
    # the step before it in the list if there is one, else the first from any step earlier in the list
    for i, to in enumerate(names[1:], 1):
        cands = [k for k, t in enumerate(q['trans']) if t['to'] == to and names.index(t['from']) < i]
        if not cands: sys.exit('graph.py: step %s needs a transition from a step written before it' % to)
        direct[to] = ([k for k in cands if q['trans'][k]['from'] == names[i - 1]] or cands)[0]
    for n in names:
        ks = [k for k, t in enumerate(q['trans']) if t['from'] == n]
        if not ks: sys.exit('graph.py: step %s has no transition leaving it' % n)
        if len(ks) == 1: cn += conn(sref(n), tref(ks[0]), 'Direct')
        else:
            b = br.count('<Branch ') + 1
            br += '<Branch Number="%d" Type="AltBegin" Cardinality="%d" />' % (b, len(ks))
            cn += conn(sref(n), '<BranchRef Number="%d" In="0" />' % b, 'Direct')
            for i, k in enumerate(ks): cn += conn('<BranchRef Number="%d" Out="%d" />' % (b, i), tref(k), 'Direct')
        for i, k in enumerate(ks):
            to = q['trans'][k]['to']
            cn += conn(tref(k), sref(to), 'Direct' if direct.get(to) == k else 'Jump')
    out = re.sub(r'<Steps>.*?</Steps>', lambda m: '<Steps>' + st + '</Steps>', out, flags=re.S)
    out = re.sub(r'<Transitions>.*?</Transitions>', lambda m: '<Transitions>' + tr + '</Transitions>', out, flags=re.S)
    out = out.replace('<Branches />', '<Branches>' + br + '</Branches>' if br else '<Branches />')
    out = re.sub(r'<Connections>.*?</Connections>', lambda m: '<Connections>' + cn + '</Connections>', out, flags=re.S)
    out = out.replace('<Name>GSeq</Name>', '<Name>%s</Name>' % q['name'])
    out = re.sub(r'<Number>\d+</Number>', '<Number>%d</Number>' % q['number'], out, count=1).replace('<AutoNumber>false</AutoNumber>', '<AutoNumber>true</AutoNumber>')
    return out

if __name__ == '__main__':
    if len(sys.argv) < 2: sys.exit(__doc__)
    src = sys.argv[1]
    q = parse(open(src, encoding='utf-8').read())
    pattern = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'graph_pattern.xml'), encoding='utf-8').read()
    dst = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(src), q['name'] + '.xml')
    open(dst, 'w', encoding='utf-8').write(build(q, pattern))
    print('%s: %d steps, %d transitions -> %s' % (q['name'], len(q['steps']), len(q['trans']), dst))
