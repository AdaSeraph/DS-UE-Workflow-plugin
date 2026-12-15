"""MetaSound sources and patches: recipe section for the builder, and the canonical form both sides are compared in.

The document (RootMetasoundDocument / RootMetaSoundDocument, UE text) is parsed into its graph:
- interfaces, graph inputs and outputs (recorded class vertex text: name, type, access, defaults, sort order),
- variables (name, type, literal) with their init / accessor / mutator nodes,
- nodes by class name and version (External, Template) with their input literals and editor location,
- edges by node and vertex name.

Recipe ("metasound" section): what ALSBridgeMetaSound.cpp builds from. Recorded struct values are kept as their UE text
(imported with ImportText); nothing of the source document is copied as a whole.

Canonical form (compare): node identity does not depend on IDs the builder cannot choose. Graph input/output nodes are
created by the interface or member call and are identified by member name, a variable's init node by its variable; other
nodes keep their recorded IDs. Not compared, each with its reason (NOT_COMPARED): editor layout (node locations), the
editor's member-default UI objects (MemberMetadata and their subobjects; their values mirror the graph input defaults,
which are compared), and IDs the builder assigns (variable IDs, vertex IDs of member nodes).
"""
import ue_text

DOC_PROPS = ('RootMetasoundDocument', 'RootMetaSoundDocument')
NOT_COMPARED = {
    'node locations': 'editor layout (graph positions); never compared for any graph',
    'MemberMetadata': "the MetaSound editor's member-default UI objects; their values mirror the graph input defaults, "
                      'which are compared',
    'subobjects': 'MetasoundEditorGraphMemberDefault* objects referenced by MemberMetadata (editor UI)',
    'IDs': 'variable IDs and member-node vertex IDs are assigned by the builder; members are identified by name',
}


def document(props):
    for k in DOC_PROPS:
        if k in (props or {}):
            return k, ue_text.parse(props[k])
    return None, None


def _version(meta):
    v = (meta or {}).get('Version') or {}
    return int(v.get('Major', 1)), int(v.get('Minor', 0))


def _deps(doc):
    return {d['ID']: d for d in doc.get('Dependencies') or []}


def _vertices(node, side):
    return {v['VertexID']: v['Name'] for v in (node.get('Interface') or {}).get(side) or []}


def _page(doc):
    pages = doc['RootGraph'].get('PagedGraphs') or []
    if len(pages) != 1:
        raise ValueError(f'{len(pages)} graph pages; this version handles exactly one')
    return pages[0]


def _location(node):
    locs = (((node.get('Style') or {}).get('Display') or {}).get('Locations')) or []
    if not locs:
        return None
    pair = locs[0]
    xy = ue_text.parse(pair[1]) if isinstance(pair[1], str) else pair[1]
    return [float(xy.get('X', 0)), float(xy.get('Y', 0))]


def _kind(dep):
    return ((dep or {}).get('Metadata') or {}).get('Type', 'External')


def recipe_section(doc):
    deps = _deps(doc)
    page = _page(doc)
    graph_iface = doc['RootGraph'].get('Interface') or {}
    out = {
        'class_name': doc['RootGraph']['Metadata']['ClassName'].raw,
        'interfaces': [i.raw for i in doc.get('Interfaces') or []],
        'inputs': [{'name': str(i['Name']), 'type': str(i.get('TypeName', '')), 'text': i.raw} for i in graph_iface.get('Inputs') or []],
        'outputs': [{'name': str(o['Name']), 'type': str(o.get('TypeName', '')), 'text': o.raw} for o in graph_iface.get('Outputs') or []],
        'variables': [],
        'nodes': [],
        'edges': [],
    }
    for v in page.get('Variables') or []:
        out['variables'].append({
            'name': str(v['Name']), 'type': str(v.get('TypeName', '')), 'literal': (v.get('Literal') or ue_text.Dict()).raw or '()',
            'variable_node': str(v.get('VariableNodeID', '')), 'mutator': str(v.get('MutatorNodeID', '')),
            'accessors': [str(x) for x in v.get('AccessorNodeIDs') or []],
            'deferred_accessors': [str(x) for x in v.get('DeferredAccessorNodeIDs') or []]})
    nodes = {n['ID']: n for n in page.get('Nodes') or []}
    for n in page.get('Nodes') or []:
        dep = deps.get(n['ClassID']) or {}
        meta = dep.get('Metadata') or {}
        major, minor = _version(meta)
        ins = _vertices(n, 'Inputs')
        rec = {'id': str(n['ID']), 'kind': _kind(dep), 'name': str(n.get('Name', '')),
               'class': meta['ClassName'].raw if 'ClassName' in meta else '', 'major': major, 'minor': minor,
               'literals': [{'vertex': ins.get(l['VertexID'], '?'), 'literal': l['Value'].raw} for l in n.get('InputLiterals') or []]}
        if rec['kind'] == 'Template':
            rec['template_inputs'] = [str(v.get('TypeName', '')) for v in (n.get('Interface') or {}).get('Inputs') or []]
            rec['template_outputs'] = [str(v.get('TypeName', '')) for v in (n.get('Interface') or {}).get('Outputs') or []]
        loc = _location(n)
        if loc:
            rec['location'] = loc
        extra = sorted(k for k in n if k not in ('ID', 'ClassID', 'Name', 'Interface', 'Style', 'InputLiterals'))
        if extra:
            rec['unhandled_fields'] = extra  # surfaced: the builder does not set these
        out['nodes'].append(rec)
    for e in page.get('Edges') or []:
        f, t = nodes.get(e['FromNodeID']), nodes.get(e['ToNodeID'])
        out['edges'].append({'from': str(e['FromNodeID']), 'out': _vertices(f or {}, 'Outputs').get(e['FromVertexID'], '?'),
                             'to': str(e['ToNodeID']), 'in': _vertices(t or {}, 'Inputs').get(e['ToVertexID'], '?')})
    return out


def canonical(doc):
    """Comparable form of a parsed document (see module docstring for identity and what is not compared)."""
    deps = _deps(doc)
    page = _page(doc)
    graph_iface = doc['RootGraph'].get('Interface') or {}
    var_by_node = {}
    for v in page.get('Variables') or []:
        var_by_node[v.get('VariableNodeID')] = str(v['Name'])
    key_of = {}
    for n in page.get('Nodes') or []:
        kind = _kind(deps.get(n['ClassID']))
        if kind == 'Input':
            key_of[n['ID']] = 'input:' + str(n['Name'])
        elif kind == 'Output':
            key_of[n['ID']] = 'output:' + str(n['Name'])
        elif kind == 'Variable':
            key_of[n['ID']] = 'variable:' + var_by_node.get(n['ID'], '?')
        else:
            key_of[n['ID']] = str(n['ID']).upper()

    def vertex(v):
        return {k: (x.raw if hasattr(x, 'raw') and x.raw else str(x)) for k, x in v.items() if k not in ('NodeID', 'VertexID')}

    c = {
        'class_name': {k: str(v) for k, v in doc['RootGraph']['Metadata']['ClassName'].items()},
        'document_version': ((doc.get('Metadata') or {}).get('Version') or ue_text.Dict()).raw,
        'interfaces': sorted(f"{i['Name']}@{_version({'Version': i.get('Number') or {}})}" for i in doc.get('Interfaces') or []),
        'inputs': {str(i['Name']): vertex(i) for i in graph_iface.get('Inputs') or []},
        'outputs': {str(o['Name']): vertex(o) for o in graph_iface.get('Outputs') or []},
        'variables': {str(v['Name']): {'type': str(v.get('TypeName', '')), 'literal': (v.get('Literal') or ue_text.Dict()).raw}
                      for v in page.get('Variables') or []},
        'nodes': {},
        'edges': [],
    }
    for n in page.get('Nodes') or []:
        dep = deps.get(n['ClassID']) or {}
        meta = dep.get('Metadata') or {}
        cn = meta.get('ClassName') or {}
        ins = _vertices(n, 'Inputs')
        c['nodes'][key_of[n['ID']]] = {
            'kind': _kind(dep), 'name': str(n.get('Name', '')),
            'class': f"{cn.get('Namespace', '')}::{cn.get('Name', '')}::{cn.get('Variant', '')}",
            'version': list(_version(meta)) if 'Version' in meta else None,
            'inputs': sorted(f"{v['Name']}:{v.get('TypeName', '')}" for v in (n.get('Interface') or {}).get('Inputs') or []),
            'outputs': sorted(f"{v['Name']}:{v.get('TypeName', '')}" for v in (n.get('Interface') or {}).get('Outputs') or []),
            'literals': {ins.get(l['VertexID'], '?'): l['Value'].raw for l in n.get('InputLiterals') or []},
        }
    nodes = {n['ID']: n for n in page.get('Nodes') or []}
    for e in page.get('Edges') or []:
        f, t = nodes.get(e['FromNodeID']) or {}, nodes.get(e['ToNodeID']) or {}
        c['edges'].append(f"{key_of.get(e['FromNodeID'], '?')}.{_vertices(f, 'Outputs').get(e['FromVertexID'], '?')} -> "
                          f"{key_of.get(e['ToNodeID'], '?')}.{_vertices(t, 'Inputs').get(e['ToVertexID'], '?')}")
    c['edges'].sort()
    return c


def variable_mapping(rec, doc):
    """Verified semantic mapping of each graph variable to its init node (deviation D-11, user decision 2026-10-03).

    rec: the recipe's builder section (the reference document's links: variable_node, accessors, mutator,
    deferred_accessors, nodes, edges). doc: the parsed target document. The target variable is matched by name; its init
    node is the node its own VariableNodeID link names (not a node found by name). The mapping is verified when the type
    and literal (variable initialization, wave references) are equal, the init node link resolves to a Variable node of
    the reference init node's class and version with the same input literals, the accessor / mutator / deferred accessor
    links name the same nodes, and the init node's edges go to the same nodes and vertices. Returns
    {variable: {"verified", "failures", "reference_init", "target_init", "edges"}}."""
    deps = _deps(doc)
    page = _page(doc)
    tnodes = {str(n['ID']): n for n in page.get('Nodes') or []}
    rnodes = {n['id']: n for n in rec.get('nodes') or []}
    tvars = {str(v['Name']): v for v in page.get('Variables') or []}
    out = {}
    seen_init = {}
    for rv in rec.get('variables') or []:
        name = rv['name']
        failures = []
        tv = tvars.get(name)
        if tv is None:
            out[name] = {'verified': False, 'failures': ['variable missing in the target document']}
            continue
        if str(tv.get('TypeName', '')) != rv['type']:
            failures.append('variable type differs')
        if ((tv.get('Literal') or ue_text.Dict()).raw or '()') != rv['literal']:
            failures.append('variable literal (initial value) differs')
        rinit, tinit = rv['variable_node'], str(tv.get('VariableNodeID', ''))
        if tinit in seen_init:
            failures.append(f'init node {tinit} also claimed by variable {seen_init[tinit]}')
        seen_init[tinit] = name
        tn, rn = tnodes.get(tinit), rnodes.get(rinit)
        if tn is None:
            failures.append('target VariableNodeID does not resolve to a node')
        elif rn is None:
            failures.append('reference variable_node does not resolve to a recorded node')
        else:
            dep = deps.get(tn['ClassID']) or {}
            meta = dep.get('Metadata') or {}
            if _kind(dep) != 'Variable' or rn['kind'] != 'Variable':
                failures.append('init node is not a Variable node')
            if 'ClassName' not in meta or meta['ClassName'].raw != rn['class']:
                failures.append('init node class differs')
            if list(_version(meta)) != [rn['major'], rn['minor']]:
                failures.append('init node class version differs')
            ins = _vertices(tn, 'Inputs')
            tl = sorted((ins.get(l['VertexID'], '?'), l['Value'].raw) for l in tn.get('InputLiterals') or [])
            if tl != sorted((l['vertex'], l['literal']) for l in rn.get('literals') or []):
                failures.append('init node input literals differ')
        for field, key, many in (('accessors', 'AccessorNodeIDs', True), ('deferred_accessors', 'DeferredAccessorNodeIDs', True),
                                 ('mutator', 'MutatorNodeID', False)):
            got = sorted(str(x) for x in tv.get(key) or []) if many else str(tv.get(key, '') or '')
            want = sorted(rv[field]) if many else rv[field]
            if got != want:
                failures.append(f'{field} links differ')
        r_edges = [(e['out'], e['to'], e['in']) for e in rec.get('edges') or [] if e['from'] == rinit]
        r_edges += [('<in>', e['from'], e['in']) for e in rec.get('edges') or [] if e['to'] == rinit]
        t_edges = []
        for e in page.get('Edges') or []:
            f, t = tnodes.get(str(e['FromNodeID'])) or {}, tnodes.get(str(e['ToNodeID'])) or {}
            if str(e['FromNodeID']) == tinit:
                t_edges.append((_vertices(f, 'Outputs').get(e['FromVertexID'], '?'), str(e['ToNodeID']), _vertices(t, 'Inputs').get(e['ToVertexID'], '?')))
            if str(e['ToNodeID']) == tinit:
                t_edges.append(('<in>', str(e['FromNodeID']), _vertices(t, 'Inputs').get(e['ToVertexID'], '?')))
        if sorted(t_edges) != sorted(r_edges):
            failures.append('init node edges differ')
        out[name] = {'verified': not failures, 'failures': failures, 'reference_init': rinit, 'target_init': tinit,
                     'edges': sorted(t_edges)}
    for name in sorted(set(tvars) - {v['name'] for v in rec.get('variables') or []}):
        out[name] = {'verified': False, 'failures': ['variable not in the recipe']}
    return out
