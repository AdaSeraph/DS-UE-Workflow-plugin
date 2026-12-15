"""graph_digest.py <dump from graph_dump.py> <graph path | prefix*>

One or two lines per node, only what decides behaviour: assets, key node settings, pin links (<-), property-access
bindings (<=), transitions with their blend times and notifies. A setting at its default (0) is not in the dump.
"""
import re, sys

dump, graph = sys.argv[1], sys.argv[2]
blocks = open(dump, encoding='utf-8').read().split('\nNODE ')
blocks[0] = blocks[0][5:] if blocks[0].startswith('NODE ') else blocks[0]
KEYS = ('GroupName', 'GroupRole', 'Method', 'bLoopAnimation', 'bLoop', 'SlotName', 'AlphaCurveName', 'AlphaInputType', 'Alpha', 'bMeshSpaceRotationBlend',
        'bMeshSpaceAdditive', 'CurveBlendOption', 'BlendTime', 'TransitionType', 'BlendType', 'SnapshotName', 'Layer', 'CurveName', 'BoneToModify',
        'TranslationMode', 'RotationMode', 'TranslationSpace', 'RotationSpace', 'IKBone', 'EffectorLocationSpace', 'JointTargetLocationSpace',
        'EffectorTarget', 'JointTarget', 'EffectorSpaceBoneName', 'JointTargetSpaceBoneName', 'bAllowStretching', 'PlayRateBasis', 'bAdditiveNode',
        'bNormalizeAlpha', 'DesiredAlphas', 'CurveNames', 'ApplyMode', 'BlendDepth', 'NameOfCache', 'CacheName', 'bResetChildOnActivation',
        'ExplicitTime', 'bTeleportToExplicitTime', 'StartPosition', 'PlayRate', 'bRootSpaceAdditive', 'InterpSpeed', 'MaxTransitionsPerFrame')


def short(v):
    v = re.sub(r"/Script/[\w.]+'([^']*)'", lambda m: m.group(1).rsplit('.', 1)[-1], v)
    return v


last = None
for b in blocks:
    lines = b.split('\n')
    m = re.search(r'^(\S+) \| class (\S+) \| graph (.*?) \| title (.*)$', lines[0])
    if not m:
        continue
    name, cls, g, title = m.groups()
    if not (g == graph or (graph.endswith('*') and g.startswith(graph[:-1]))):
        continue
    if g != last:
        print(f'\n===== {g}')
        last = g
    props = {l[7:].partition(' = ')[0]: l[7:].partition(' = ')[2] for l in lines[1:] if l.startswith('  PROP ')}
    pins = [l[6:] for l in lines[1:] if l.startswith('  PIN ')]
    if cls == 'EdGraphNode_Comment':
        if props.get('NodeComment'):
            print('  # ' + props['NodeComment'][:300])
        continue
    cls_s = cls.replace('AnimGraphNode_', '').replace('K2Node_', 'K2:')
    if cls == 'AnimStateTransitionNode':
        note = ' '.join(f'{k}={re.search(r"NotifyName=.([^,\"]*)", props[k]).group(1)}' for k in ('TransitionStart', 'TransitionEnd', 'TransitionInterrupt')
                        if k in props and re.search(r'NotifyName="[^"]+', props[k]))
        print(f'TRANS {title} | {props.get("CrossfadeDuration", "?")[:5]} s {props.get("BlendMode", "")} {props.get("LogicType", "").replace("TLT_", "")}'
              f' prio {props.get("PriorityOrder", "?")}{" auto@" + props["AutomaticRuleTriggerTime"][:5] if props.get("bAutomaticRuleBasedOnSequencePlayerInState") == "True" else ""}'
              f'{" bidir" if props.get("Bidirectional") == "True" else ""} {note}')
        continue
    if cls in ('AnimStateNode', 'AnimStateConduitNode', 'AnimStateEntryNode'):
        note = ' '.join(f'{k}={re.search(r"NotifyName=.([^,\"]*)", props[k]).group(1)}' for k in ('StateEntered', 'StateLeft', 'StateFullyBlended')
                        if k in props and re.search(r'NotifyName="[^"]+', props[k]))
        outs = ' '.join(p.split('->', 1)[1].strip() for p in pins if p.startswith('out') and '->' in p)
        print(f'STATE {title} [{cls.replace("AnimState", "")}] {note} -> {outs}')
        continue
    node = props.get('Node') or props.get('BlendNode') or ''
    bits = []
    for k in KEYS:
        mm = re.search(r'(?<![A-Za-z])' + k + r'=(\((?:[^()]|\([^()]*\))*\)|"[^"]*"|[^,()]*)', node)
        if mm and mm.group(1) not in ('', '""', 'False', 'None', '0.000000', '-1', 'Float', 'DoNotSync', '()', 'CanBeLeader', 'Linear', 'StandardBlend'):
            bits.append(f'{k}={short(mm.group(1))[:90]}')
    for k in ('NameOfCache', 'CacheName'):
        if props.get(k):
            bits.append(f'{k}={props[k]}')
    ls = re.findall(r'BoneName="([^"]+)",BlendDepth=(-?\d+)', node)
    if ls:
        bits.append('branches=' + ','.join(f'{b_}:{d}' for b_, d in ls))
    asset = re.search(r"(Sequence|BlendSpace|Montage)=\"?/Script/[\w.]+'[^']*\.([\w]+)'", node)
    print(f'{name.replace("AnimGraphNode_", "")} [{cls_s}] "{title[:70]}"' + (f' asset={asset.group(2)}' if asset else '') + (' | ' + ' '.join(bits) if bits else ''))
    for l in lines[1:]:
        if l.startswith('  BIND '):
            found = re.findall(r'\("([\w ]+)", ?\(.*?PathAsText="([^"]*)"', l)
            for pin_, path_ in found:
                print(f'      {pin_} <= {path_}')
            if not found and 'PropertyBindings' in l:
                print('      BIND ' + l[7:300])
    for p in pins:
        p = p.replace(' = (LinkID=-1,SourceLinkID=-1)', '')
        d, _, rest = p.partition(' ')
        pname = rest.split(' ', 1)[0]
        link = p.split('->', 1)[1].strip().replace('AnimGraphNode_', '') if '->' in p else ''
        default = re.search(r' = (.*?)(?: ->|$)', p)
        default = short(default.group(1)) if default else ''
        if d == 'in' and (link or default not in ('', '0.000000', '1.000000', 'false', 'true', '0', 'None', 'False', 'True')):
            print(f'      {pname} <- {link or default[:120]}' + (f' (default {default[:40]})' if link and default and default not in ('0.000000', '1.000000') and len(default) < 30 else ''))
        elif d == 'in' and default in ('1.000000', 'true', 'True') and pname not in ('self',):
            print(f'      {pname} = {default}')
