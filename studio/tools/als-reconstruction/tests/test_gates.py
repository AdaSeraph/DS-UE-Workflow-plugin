"""Offline tests of the reconstruction gates (no editor needed): every comparison must report a planted defect.

Run: py -3 -m unittest discover -s tools/als-reconstruction/tests -v

A gate that has never been seen failing is not a gate: each test plants one defect of a kind the pipeline must catch
(changed value, missing/extra node, broken link, wrong VM constant, missing level actor, ...) into a copy of a real
recipe and asserts the semantic diff reports it, plus a control asserting the unmodified recipe compares clean.
Raw-evidence tests are skipped (and say so) when D:/ALSRecon/evidence is not present on this machine.
"""
import copy
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.normpath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(PKG, 'scripts', 'pipeline'))
import semantic_diff  # noqa: E402

RECIPES = os.path.join(PKG, 'spec', 'recipes')
# Raw reference evidence (optional): tests that need it skip with NOT ASSESSED when it is absent. A session that may
# not read the evidence (fresh-session acceptance) points these variables at a path that does not exist.
RAW = os.environ.get('ALSR_RAW_EVIDENCE', 'D:/ALSRecon/evidence/reference/raw')


def load(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def recipe(rel):
    return load(os.path.join(RECIPES, *rel.split('/')))


def diff(expected, actual):
    return semantic_diff.compare(expected, actual)


class BlueprintGate(unittest.TestCase):
    def setUp(self):
        self.r = recipe('ALS/Character/B_Als_Character.json')

    def test_control_clean(self):
        self.assertEqual(diff(self.r, copy.deepcopy(self.r)), [])

    def test_missing_node(self):
        a = copy.deepcopy(self.r)
        g = next(g for g in a['graphs'] if g['nodes'])
        g['nodes'].pop()
        self.assertTrue(any('missing' in d['what'] for d in diff(self.r, a)))

    def test_broken_link(self):
        a = copy.deepcopy(self.r)
        for g in a['graphs']:
            for n in g['nodes']:
                for p in n.get('pins') or []:
                    if p.get('links'):
                        p['links'] = []
                        self.assertTrue(any('links differ' in d['what'] for d in diff(self.r, a)))
                        return
        self.skipTest('no linked pin found')

    def test_changed_variable_default(self):
        a = copy.deepcopy(self.r)
        v = next(v for v in a['variables'] if v.get('default') not in (None, ''))
        v['default'] = v['default'] + 'X'
        self.assertTrue(any('default differs' in d['what'] for d in diff(self.r, a)))


class ComponentGate(unittest.TestCase):
    def test_inherited_override_missing(self):
        r = recipe('ALSExtras/Environment/B_Als_MovingObject.json')
        a = copy.deepcopy(r)
        a['inherited_component_overrides'] = []
        self.assertTrue(any('override' in d['what'] for d in diff(r, a)))

    def test_component_parent_changed(self):
        r = recipe('ALSExtras/Environment/B_Als_MovingObject.json')
        a = copy.deepcopy(r)
        a['components'][0]['parent_component'] = 'None'
        self.assertTrue(any('parent_component differs' in d['what'] for d in diff(r, a)))


class BehaviorTreeGate(unittest.TestCase):
    def test_child_order(self):
        r = recipe('ALSExtras/AI/BT_Als.json')
        a = copy.deepcopy(r)
        comp = next(s for s in a['subobjects'] if s['class'].endswith('BTComposite_Sequence'))
        parts = comp['props']['Children'].split('),(')
        comp['props']['Children'] = '),('.join([parts[1], parts[0]] + parts[2:])
        self.assertTrue(any('Children' in d['what'] for d in diff(r, a)))


class ExactFloatGate(unittest.TestCase):
    """Floats the 6-decimal UE text cannot carry travel as "<Key>@exact" / "curve_exact"; they compare bit-exact."""

    def setUp(self):
        self.r = recipe('ALS/Animations/Transitions/A_Als_Stop_Left.json')

    def test_recipe_carries_exact_values(self):
        self.assertIn('Notifies@exact', self.r['props'])

    def test_notify_time_one_ulp_off(self):
        a = copy.deepcopy(self.r)
        path, bits = a['props']['Notifies@exact'].split(';')[0].split('=')
        a['props']['Notifies@exact'] = a['props']['Notifies@exact'].replace(f'{path}={bits}', f'{path}={int(bits, 16) + 1:08X}', 1)
        self.assertTrue(any('exact float values differ' in d['what'] for d in diff(self.r, a)))

    def test_exact_values_missing(self):
        a = copy.deepcopy(self.r)
        del a['props']['Notifies@exact']
        self.assertTrue(any('exact float values differ' in d['what'] for d in diff(self.r, a)))

    def test_curve_exact_keys(self):
        r = recipe('ALS/Animations/Actions/Roll/AM_Als_Roll.json')
        a = copy.deepcopy(r)
        c = next(c for c in a['animation_data']['float_curves'] if c.get('curve_exact'))
        c['curve_exact'] = c['curve_exact'][:-1] + ('0' if c['curve_exact'][-1] != '0' else '1')
        self.assertTrue(any('exact keys differ' in d['what'] for d in diff(r, a)))


class DerivedGate(unittest.TestCase):
    """Values the engine derives (blend space triangulation) are not imported but compared: a derivation that did not
    run in the target is a difference (found at runtime: blend spaces without BlendSpaceData played no samples)."""

    def setUp(self):
        self.r = recipe('ALS/Animations/Grounded/WalkRun/BS_Als_WalkRun_Forward.json')
        self.a = copy.deepcopy(self.r)  # an export: derived values sit among the props
        self.a['props'].update(self.a.pop('derived')['props'])

    def test_recipe_lists_derived_values(self):
        self.assertIn('BlendSpaceData', self.r['derived']['compared'])
        self.assertNotIn('BlendSpaceData', self.r['props'])

    def test_control_clean(self):
        self.assertEqual([d for d in diff(self.r, self.a) if d['where'] == 'derived'], [])

    def test_triangulation_missing(self):
        for k in ('BlendSpaceData', 'BlendSpaceData@exact'):
            self.a['props'].pop(k, None)
        self.assertTrue(any(d['where'] == 'derived' and 'BlendSpaceData' in d['what'] for d in diff(self.r, self.a)))

    def test_triangle_changed(self):
        self.a['props']['BlendSpaceData'] = self.a['props']['BlendSpaceData'].replace('SampleIndices[0]=1', 'SampleIndices[0]=2', 1)
        self.assertTrue(any(d['where'] == 'derived' for d in diff(self.r, self.a)))


class StrictExtraGate(unittest.TestCase):
    """A reconstructed item may not hold values the reference does not (found at runtime: the target character's Camera
    held Settings=None, transitions held bAllowInertializationForSelfTransitions=True; neither was in the recipe)."""

    def setUp(self):
        self.r = recipe('ALS/Character/B_Als_Character.json')

    def test_control_clean(self):
        self.assertEqual(diff(self.r, copy.deepcopy(self.r)), [])

    def test_extra_subobject_value(self):
        a = copy.deepcopy(self.r)
        cam = next(s for s in a['class_default_subobjects'] if s['name'] == 'Camera')
        cam['props']['Settings'] = 'None'
        self.assertTrue(any('Settings not in recipe' in d['what'] for d in diff(self.r, a)))

    def test_extra_transition_value(self):
        r = recipe('ALS/Character/AnimationInstances/AB_Als_Grounded.json')
        a = copy.deepcopy(r)

        def first_transition(graphs):
            for g in graphs or []:
                for n in g.get('nodes') or []:
                    if n['class'].endswith('AnimStateTransitionNode'):
                        return n
                    found = first_transition(n.get('graphs'))
                    if found:
                        return found
            return None
        node = first_transition(a['graphs'])
        self.assertIsNotNone(node, 'no transition node in the recipe')
        node.setdefault('props', {})['bAllowInertializationForSelfTransitions'] = 'True'
        self.assertTrue(any('bAllowInertializationForSelfTransitions not in recipe' in d['what'] for d in diff(r, a)))

    def test_engine_stamp_outside_its_rule_is_reported(self):
        # D-7: PropertyIDs on a Blueprint is not a value the 5.8 struct compiler writes; it may not pass unnoticed.
        a = copy.deepcopy(self.r)
        a.setdefault('props', {})['PropertyIDs'] = '((ID=0,Name="x"))'
        self.assertTrue(any('engine-written PropertyIDs' in d['what'] for d in diff(self.r, a)))


class EngineStampGate(unittest.TestCase):
    """D-7: the engine-written values the reference does not hold must equal the engine's derivation, not be skipped."""

    def setUp(self):
        self.struct = recipe('ALSExtras/Editor/F_Als_Socket.json')
        self.mover = recipe('ALSExtras/Environment/B_Als_MovingObject.json')

    def struct_ids(self, rec):
        desc = rec['subobjects'][0]['props']['VariablesDescriptions']
        return '(' + ','.join(f'(ID={g},Name="{n}")' for n, g in semantic_diff.VAR_DESC_RE.findall(desc)) + ')'

    def spline_template(self, rec):
        return next(c['template'] for c in rec['components'] if c['class'].endswith('.SplineComponent'))

    def test_property_ids_equal_to_members_pass(self):
        a = copy.deepcopy(self.struct)
        a['props']['PropertyIDs'] = self.struct_ids(self.struct)
        self.assertEqual(diff(self.struct, a), [])

    def test_property_ids_with_a_foreign_member_fail(self):
        a = copy.deepcopy(self.struct)
        a['props']['PropertyIDs'] = self.struct_ids(self.struct).replace('ID=3', 'ID=4', 1)
        self.assertTrue(any('engine-written PropertyIDs' in d['what'] for d in diff(self.struct, a)))

    def test_property_ids_missing_a_member_fail(self):
        a = copy.deepcopy(self.struct)
        ids = self.struct_ids(self.struct)
        a['props']['PropertyIDs'] = '(' + ids[1:].split('),', 1)[1]
        self.assertTrue(any('engine-written PropertyIDs' in d['what'] for d in diff(self.struct, a)))

    def test_last_authority_save_value_passes(self):
        a = copy.deepcopy(self.mover)
        self.spline_template(a).setdefault('props', {})['LastAuthority'] = 'SplineCurves'
        self.assertEqual(diff(self.mover, a), [])

    def test_last_authority_other_value_fails(self):
        a = copy.deepcopy(self.mover)
        self.spline_template(a).setdefault('props', {})['LastAuthority'] = 'Spline'
        self.assertTrue(any('engine-written LastAuthority' in d['what'] for d in diff(self.mover, a)))

    def test_exception_is_narrow_other_asset_fails(self):
        # The same field and value on an asset the accepted exceptions do not list is a difference (2026-10-03: narrow,
        # field-specific exceptions, never a field category).
        exp = copy.deepcopy(self.mover)
        exp['asset'] = dict(exp['asset'], package='/Game/ALSR/Elsewhere/B_Other')
        a = copy.deepcopy(exp)
        self.spline_template(a).setdefault('props', {})['LastAuthority'] = 'SplineCurves'
        self.assertTrue(any('not covered by an accepted exception' in d['what'] for d in diff(exp, a)))

    def test_exception_is_narrow_other_struct_fails(self):
        exp = copy.deepcopy(self.struct)
        exp['asset'] = dict(exp['asset'], package='/Game/ALSR/ALSExtras/Editor/F_Als_NotListed')
        a = copy.deepcopy(exp)
        a['props']['PropertyIDs'] = self.struct_ids(exp)
        self.assertTrue(any('not covered by an accepted exception' in d['what'] for d in diff(exp, a)))

    def test_without_the_accepted_file_the_stamp_fails(self):
        saved = semantic_diff.ACCEPTED
        try:
            semantic_diff.ACCEPTED = {}
            a = copy.deepcopy(self.mover)
            self.spline_template(a).setdefault('props', {})['LastAuthority'] = 'SplineCurves'
            self.assertTrue(any('not covered by an accepted exception' in d['what'] for d in diff(self.mover, a)))
        finally:
            semantic_diff.ACCEPTED = saved

    def test_accepted_file_lists_exactly_the_verified_occurrences(self):
        keys = {(p.rsplit('/', 1)[1], w, f) for p, w, f in semantic_diff.ACCEPTED if f in semantic_diff.ENGINE_STAMPS}
        self.assertEqual(keys, {('B_Als_MovingObject', 'component MovementSpline', 'LastAuthority')} |
                         {(n, 'props', 'PropertyIDs') for n in ('F_Als_AnimationSlot', 'F_Als_BlendProfile', 'F_Als_BoneRetargetingEntry',
                                                                'F_Als_Socket', 'F_Als_VirtualBone')})


class NegativeZeroRule(unittest.TestCase):
    def test_rules(self):
        d = semantic_diff.Diff(False)
        d.props('x', {'R': '(Pitch=0.000000,Yaw=0.000000,Roll=-0.000000)', 'S': '(X=0.000000,Y=0.000000,Z=0.000000)',
                      'T': '(Pitch=0.000000,Yaw=5.000000,Roll=-0.000000)'}, {})
        flagged = sorted(i['what'] for i in d.items)
        self.assertEqual(flagged, ['prop S missing (actual has default)', 'prop T missing (actual has default)'])


class ControlRigGate(unittest.TestCase):
    """D-6: compiled VM compared semantically; the rule must still catch real changes."""

    def setUp(self):
        self.r = recipe('ALS/Character/CR_Als.json')

    def vm(self, rec):
        return next(s for s in rec['class_default_subobjects'] if s['name'] == 'ControlRig_VM')['props']

    def test_constant_changed(self):
        a = copy.deepcopy(self.r)
        p = self.vm(a)
        p['LiteralMemoryStorage'] = p['LiteralMemoryStorage'].replace('TraceDistanceDownward__Const=80.000000', 'TraceDistanceDownward__Const=81.000000', 1)
        self.assertTrue(any('TraceDistanceDownward' in d['what'] for d in diff(self.r, a)))

    def test_function_sequence_changed(self):
        a = copy.deepcopy(self.r)
        p = self.vm(a)
        p['FunctionNamesStorage'] = p['FunctionNamesStorage'].replace('FRigVMFunction_MathFloatAdd::Execute', 'FRigVMFunction_MathFloatSub::Execute', 1)
        self.assertTrue(any('function sequence' in d['what'] for d in diff(self.r, a)))

    def test_local_variable_default_changed(self):
        a = copy.deepcopy(self.r)
        for g in a['rigvm_model']['graphs']:
            for v in g.get('local_variables') or []:
                v['default'] = '0.500000'
        self.assertTrue(any('local variable' in d['what'] for d in diff(self.r, a)))


class LevelGate(unittest.TestCase):
    def setUp(self):
        self.r = recipe('ALSExtras/Levels/L_Als_Playground.json')

    def test_control_clean(self):
        self.assertEqual(diff(self.r, copy.deepcopy(self.r)), [])

    def test_actor_missing(self):
        a = copy.deepcopy(self.r)
        a['level']['actors'].pop(10)
        self.assertTrue(any(d['what'] == 'missing' for d in diff(self.r, a)))

    def test_instance_value_changed(self):
        a = copy.deepcopy(self.r)
        actor = next(x for x in a['level']['actors'] if 'Mesh' in x['props'])
        actor['props']['Mesh'] = "/Script/Engine.StaticMesh'/Engine/BasicShapes/Cube.Cube'"
        self.assertTrue(any('Mesh' in d['what'] for d in diff(self.r, a)))

    def test_landscape_heights_changed(self):
        a = copy.deepcopy(self.r)
        land = next(x for x in a['level']['actors'] if 'landscape' in x)
        land['landscape']['edit_layers'][0]['heights']['sha1'] = '0' * 40
        self.assertTrue(any('height' in d['what'] for d in diff(self.r, a)))

    def nav_pair(self):
        e, a = copy.deepcopy(self.r), copy.deepcopy(self.r)
        ne = next(x for x in e['level']['actors'] if x['name'] == 'RecastNavMesh-Default')
        na = next(x for x in a['level']['actors'] if x['name'] == 'RecastNavMesh-Default')
        ne.update(external=False, navmesh={'active_tiles': 12})
        na.update(external=False, navmesh={'active_tiles': 12})
        return e, a, na

    def test_navmesh_packaged_externally(self):
        """2026-10-01: the rebuilt playground stored its nav mesh as an external actor package without tiles; the AI
        characters could not path (moved 0 cm). Packaging and built navigation data are compared."""
        e, a, na = self.nav_pair()
        self.assertEqual(diff(e, a), [])
        na['external'] = True
        self.assertTrue(any('packaging' in d['what'] for d in diff(e, a)))

    def test_navmesh_not_built(self):
        e, a, na = self.nav_pair()
        na['navmesh'] = {'active_tiles': 0}
        self.assertTrue(any('navigation' in d['what'] for d in diff(e, a)))

    def test_attachment_changed(self):
        a = copy.deepcopy(self.r)
        for x in a['level']['actors']:
            for c in x['components']:
                if c['attach_parent'] != 'None':
                    c['attach_parent'] = 'None'
                    self.assertTrue(any('attach_parent' in d['what'] for d in diff(self.r, a)))
                    return
        self.skipTest('no attached component')


RAW_POSTLOAD = os.environ.get('ALSR_RAW_POSTLOAD_EVIDENCE', 'D:/ALSRecon/evidence/reference/raw_postload')


@unittest.skipUnless(os.path.isdir(RAW_POSTLOAD), f'NOT ASSESSED: post-load evidence {RAW_POSTLOAD} not present on this machine')
class LevelNormalization(unittest.TestCase):
    def test_reference_after_load_passes_its_recipe(self):
        """The reference level itself, opened in this engine (construction scripts run), normalized the way a rebuilt
        level is, must compare clean with the recipe made from it."""
        import normalize_levels
        import normalize_recipes
        scope = load(os.path.join(PKG, 'manifest', 'scope-manifest.json'))
        norm = normalize_recipes.Normalizer(scope)
        for name in ('L_Als_Playground', 'L_Als_Grid'):
            raw = load(os.path.join(RAW_POSTLOAD, f'ALS__ALSExtras__Levels__{name}.json'))
            actual, _ = normalize_levels.level(norm, raw, None)
            self.assertEqual(diff(recipe(f'ALSExtras/Levels/{name}.json'), actual), [], name)


def construction_level(overlay='(None)', mids=('MID_M_Als_Tiles_0',), extra_authored=None):
    """A minimal world export: one Blueprint actor whose SCS mesh component the construction script changed."""
    mesh_props = {'StaticMesh': "/Script/Engine.StaticMesh'/ALS/ALSExtras/Environment/Meshes/SM_Als_Wall_3x5.SM_Als_Wall_3x5'",
                  'MaterialSlotsOverlayMaterial': overlay}
    mesh_props.update(extra_authored or {})
    path = '/ALS/ALSExtras/Levels/L_Test.L_Test'
    if mids:
        mesh_props['OverrideMaterials'] = '(' + ','.join(
            f"\"/Script/Engine.MaterialInstanceDynamic'{path}:PersistentLevel.A.StaticMesh.{m}'\"" for m in mids) + ')'
    return {'asset': {'path': path, 'package': '/ALS/ALSExtras/Levels/L_Test', 'class': '/Script/Engine.World'},
            'level': {'actors': [{'name': 'A', 'class': '/ALS/ALSExtras/Environment/B_Als_StaticObject.B_Als_StaticObject_C',
                                  'label': 'A', 'folder_path': 'None', 'root_component': 'DefaultSceneRoot',
                                  'components': [{'name': 'StaticMesh', 'class': '/Script/Engine.StaticMeshComponent',
                                                  'creation': 'SimpleConstructionScript', 'attach_parent': 'DefaultSceneRoot',
                                                  'ucs_modified': ['MaterialSlotsOverlayMaterial', 'OverrideMaterials']}]}]},
            'subobjects': [{'name': 'PersistentLevel', 'subobjects': [{'name': 'A', 'props': {}, 'subobjects': [
                {'name': 'StaticMesh', 'class': '/Script/Engine.StaticMeshComponent', 'props': mesh_props,
                 'subobjects': [{'name': m, 'class': '/Script/Engine.MaterialInstanceDynamic',
                                 'props': {'Parent': "/Script/Engine.Material'/ALS/ALSExtras/Environment/Materials/M_Als_Tiles.M_Als_Tiles'",
                                           'VectorParameterValues': '((ParameterInfo=(Name="Color"),ParameterValue=(R=1,G=0,B=0,A=1)))'}}
                                for m in mids]}]}]}]}


class ConstructionOutputGate(unittest.TestCase):
    """Construction-script output is not imported but compared after load on both sides (normalize_levels)."""

    def setUp(self):
        import normalize_levels
        import normalize_recipes
        self.nl = normalize_levels
        self.norm = normalize_recipes.Normalizer(load(os.path.join(PKG, 'manifest', 'scope-manifest.json')))
        # Reference: serialized by an older engine (no overlay array, old MID name); after load in 5.8 it has both.
        serialized = construction_level(overlay=None, mids=('MaterialInstanceDynamic_0',))
        serialized['subobjects'][0]['subobjects'][0]['subobjects'][0]['props'].pop('MaterialSlotsOverlayMaterial')
        self.recipe, _ = normalize_levels.level(self.norm, serialized, None, construction_level())

    def target(self, **kw):
        actual, _ = self.nl.level(self.norm, construction_level(**kw), None)
        return actual

    def comp(self, rec):
        return rec['level']['actors'][0]['components'][0]

    def test_construction_created_materials_are_compared_after_load(self):
        c = self.comp(self.recipe)
        # the value the reference holds after load (absent from the package an older engine stored)
        self.assertEqual(c['props'].get('MaterialSlotsOverlayMaterial'), '(None)')
        self.assertIn('OverrideMaterials', c['construction_output']['props'])
        self.assertEqual([o['name'] for o in c['construction_output']['subobjects']], ['MID_M_Als_Tiles_0'])

    def test_material_parameter_set_by_construction_differs(self):
        target = construction_level()
        mid = target['subobjects'][0]['subobjects'][0]['subobjects'][0]['subobjects'][0]
        mid['props']['VectorParameterValues'] = '((ParameterInfo=(Name="Color"),ParameterValue=(R=0,G=1,B=0,A=1)))'
        actual, _ = self.nl.level(self.norm, target, None)
        self.assertTrue(any('VectorParameterValues' in d['what'] for d in diff(self.recipe, actual)))

    def test_ucs_listed_instance_data_stays_authored(self):
        """UE lists an edited spline's bSplineHasBeenEdited as UCS-modified, but it is the instance data that keeps the
        spline's points through construction; dropping it made the rebuilt spline lose its points."""
        raw = construction_level(extra_authored={'bSplineHasBeenEdited': 'True'})
        raw['level']['actors'][0]['components'][0]['ucs_modified'].append('bSplineHasBeenEdited')
        rec, _ = self.nl.level(self.norm, raw, None, raw)
        self.assertEqual(self.comp(rec)['props'].get('bSplineHasBeenEdited'), 'True')

    def test_control_clean(self):
        self.assertEqual(diff(self.recipe, self.target()), [])

    def test_construction_value_differs(self):
        self.assertTrue(any('MaterialSlotsOverlayMaterial' in d['what'] for d in diff(self.recipe, self.target(overlay='(None,None)'))))

    def test_dynamic_material_missing(self):
        self.assertTrue(any('MID_M_Als_Tiles_0' in d['what'] for d in diff(self.recipe, self.target(mids=()))))

    def test_dynamic_material_extra(self):
        found = diff(self.recipe, self.target(mids=('MID_M_Als_Tiles_0', 'MID_M_Als_Tiles_1')))
        self.assertTrue(any('MID_M_Als_Tiles_1' in d['what'] for d in found))

    def test_root_placement_stays_authored(self):
        """UE lists a Blueprint actor's root placement as UCS-modified (the spawn transform is applied before it records
        what the script changed); it must stay an imported value, or the rebuilt actor would not be placed."""
        raw = construction_level()
        actor = raw['level']['actors'][0]
        actor['components'].append({'name': 'DefaultSceneRoot', 'class': '/Script/Engine.SceneComponent',
                                    'creation': 'SimpleConstructionScript', 'attach_parent': 'None',
                                    'ucs_modified': ['RelativeLocation']})
        raw['subobjects'][0]['subobjects'][0]['subobjects'].append(
            {'name': 'DefaultSceneRoot', 'class': '/Script/Engine.SceneComponent', 'props': {'RelativeLocation': '(X=100.000000,Y=0.000000,Z=0.000000)'}})
        rec, _ = self.nl.level(self.norm, raw, None, raw)
        root = next(c for c in rec['level']['actors'][0]['components'] if c['name'] == 'DefaultSceneRoot')
        self.assertIn('RelativeLocation', root['props'])
        self.assertNotIn('construction_output', root)

    def test_value_the_reference_load_changes_is_taken_after_load(self):
        """MovementSpline.Duration: stored by an older Blueprint version's construction script, discarded when 5.8
        loads the level. The recipe must hold the post-load state, or the builder would import the stale value as an
        instance edit that the target then keeps."""
        stored = construction_level(extra_authored={'Duration': '1.250000'})
        post = construction_level()
        rec, _ = self.nl.level(self.norm, stored, None, post)
        self.assertNotIn('Duration', self.comp(rec)['props'])
        self.assertTrue(any('Duration' in d['what'] for d in diff(rec, self.target(extra_authored={'Duration': '1.250000'}))))

    def test_authored_value_outside_construction_output(self):
        found = diff(self.recipe, self.target(extra_authored={'CastShadow': 'False'}))
        self.assertTrue(any('CastShadow' in d['what'] for d in found))


class FakeMcp:
    """DeleteAssets as the bridge answers it: a class held as a default component is refused with blocked_by."""

    def __init__(self, holders):
        self.holders = dict(holders)  # component class package -> packages whose defaults hold it
        self.calls = []
        self.state_at_call = []

    def bridge(self, toolset, tool, args):
        if tool == 'GetBridgeInfo':
            # An editor started with launch_editor.py --build-cache (BuildCacheGate); not recorded as an asset call.
            return {'Status': 'PASS', 'Data': {'ddc_root': 'D:/ALSRecon/DDC/build-session'}}
        self.calls.append((tool, list(args.get('assetPaths') or [])))
        if tool != 'DeleteAssets':
            return {'Status': 'PASS'}
        target = args['assetPaths'][0]
        blocked = [p for p in self.holders.get(target, []) if p in self.alive]
        if blocked:
            return {'Status': 'FAIL', 'Issues': ['held'], 'Data': {'blocked_by': blocked, 'blocking_components': []}}
        self.alive.discard(target)
        self.state_at_call.append((target, self.pipeline and dict((k, v.get('status')) for k, v in self.pipeline.state['items'].items())))
        return {'Status': 'PASS'}


class DeleteOrderGate(unittest.TestCase):
    CAMERA = '/Game/ALSR/ALSCamera/B_Als_CameraComponent'
    CHARACTER = '/Game/ALSR/ALS/Character/B_Als_Character'
    AI = '/Game/ALSR/ALSExtras/AI/B_Als_AICharacter'

    def setUp(self):
        import tempfile
        import pipeline
        self.tmp = tempfile.TemporaryDirectory()
        self.p = pipeline.Pipeline(self.tmp.name, None)
        self.plan = load(os.path.join(PKG, 'spec', 'build-plan.json'))
        for src, tgt in (('/ALS/ALS/Character/B_Als_Character', self.CHARACTER), ('/ALS/ALSExtras/AI/B_Als_AICharacter', self.AI),
                         ('/ALS/ALSExtras/Core/B_Als_GameMode', '/Game/ALSR/ALSExtras/Core/B_Als_GameMode')):
            self.p.state['items'][src] = {'status': 'PASS', 'recipe_sha': 'x', 'target': tgt}
        self.mcp = FakeMcp({self.CAMERA: [self.CHARACTER, self.AI]})
        self.mcp.alive = {self.CAMERA, self.CHARACTER, self.AI}
        self.mcp.pipeline = self.p
        self.p.mcp = self.mcp

    def tearDown(self):
        self.tmp.cleanup()

    def test_dependents_deleted_first_children_before_parents(self):
        r = self.p.delete_target(self.plan, self.CAMERA, reason='/ALS/ALSCamera/B_Als_CameraComponent')
        self.assertEqual(r['Status'], 'PASS')
        self.assertEqual([t for t, _ in self.mcp.state_at_call], [self.AI, self.CHARACTER, self.CAMERA])

    def test_checkpointed_stale_before_delete(self):
        self.p.delete_target(self.plan, self.CAMERA, reason='camera')
        statuses = dict(self.mcp.state_at_call)
        self.assertEqual(statuses[self.AI]['/ALS/ALSExtras/AI/B_Als_AICharacter'], 'STALE')
        self.assertEqual(statuses[self.CHARACTER]['/ALS/ALS/Character/B_Als_Character'], 'STALE')
        # everything built against a deleted owner is stale too (GameMode's default pawn is the character)
        self.assertEqual(self.p.state['items']['/ALS/ALSExtras/Core/B_Als_GameMode']['status'], 'STALE')

    def test_owner_without_pipeline_record_is_not_deleted(self):
        del self.p.state['items']['/ALS/ALSExtras/AI/B_Als_AICharacter']['recipe_sha']
        r = self.p.delete_target(self.plan, self.CAMERA, reason='camera')
        self.assertEqual(r['Status'], 'FAIL')
        self.assertEqual(self.mcp.state_at_call, [])


class CyclePartnerGate(unittest.TestCase):
    def test_rebuild_does_not_stale_its_cycle_partner(self):
        """B_Als_PlayerController <-> W_Als_Hud: rebuilding one must not mark the other stale (it rebuilt the pair
        against each other on every run); dependents outside the cycle are still marked."""
        import tempfile
        import pipeline
        with tempfile.TemporaryDirectory() as tmp:
            p = pipeline.Pipeline(tmp, None)
            plan = load(os.path.join(PKG, 'spec', 'build-plan.json'))
            for src in ('/ALS/ALSExtras/UI/W_Als_Hud', '/ALS/ALSExtras/Core/B_Als_GameMode'):
                p.state['items'][src] = {'status': 'PASS'}
            p.mark_dependents_stale(plan, '/ALS/ALSExtras/Core/B_Als_PlayerController')
            self.assertEqual(p.state['items']['/ALS/ALSExtras/UI/W_Als_Hud']['status'], 'PASS')
            self.assertEqual(p.state['items']['/ALS/ALSExtras/Core/B_Als_GameMode']['status'], 'STALE')


class BuildInputGate(unittest.TestCase):
    """A recipe change confined to evidence keys (not read by the bridge) re-verifies the existing target; a change to
    the construction input deletes and rebuilds it."""
    SOURCE = '/ALS/ALSCamera/B_Als_CameraComponent'

    def run_build(self, prev_build_sha):
        import tempfile
        import pipeline
        with tempfile.TemporaryDirectory() as tmp:
            asset = os.path.join(tmp, 'Content', 'ALSR', 'ALSCamera')
            os.makedirs(asset)
            with open(os.path.join(asset, 'B_Als_CameraComponent.uasset'), 'wb') as f:
                f.write(b'x')
            p = pipeline.Pipeline(tmp, None)
            plan = load(os.path.join(PKG, 'spec', 'build-plan.json'))
            it = next(i for s in plan['stages'] for i in s['items'] if i['source'] == self.SOURCE)
            recipe_path = os.path.join(PKG, *it['recipe'].split('/'))
            bh = pipeline.build_sha(recipe_path) if prev_build_sha == 'current' else prev_build_sha
            p.state['items'][self.SOURCE] = {'status': 'PASS', 'recipe_sha': 'an-older-recipe', 'build_sha': bh,
                                             'target': it['target'], 'construct': 'PASS'}
            p.mcp = FakeMcp({})
            p.mcp.alive, p.mcp.pipeline = {it['target']}, p
            p.build(['S13'], only='=' + self.SOURCE)
            return [tool for tool, _ in p.mcp.calls]

    def test_evidence_only_change_is_reverified(self):
        calls = self.run_build('current')
        self.assertNotIn('DeleteAssets', calls)
        self.assertNotIn('BuildFromRecipe', calls)
        self.assertIn('ExportAssets', calls)

    def test_construction_change_rebuilds(self):
        calls = self.run_build('another-construction-input')
        self.assertIn('DeleteAssets', calls)
        self.assertIn('BuildFromRecipe', calls)

    def test_evidence_keys_do_not_reach_the_bridge(self):
        src = os.path.join(PKG, 'ALSAgentBridge', 'Source')
        import pipeline
        for root, _, files in os.walk(src):
            for fn in files:
                with open(os.path.join(root, fn), encoding='utf-8', errors='replace') as f:
                    text = f.read()
                for key in pipeline.EVIDENCE_KEYS:
                    self.assertNotIn(f'"{key}"', text, f'{fn} reads {key}; it is not evidence-only')


def runtime_record(root='/ALS'):
    """One player observation as the play-session bridge records it (reference paths /ALS, target /Game/ALSR)."""
    cam = f"/Script/ALSCamera.AlsCameraSettings'{root}/ALSCamera/Data/CS_Als_Default.CS_Als_Default'"
    transition = ('Idle -> Moving (PreviousState=0,NextState=1,CrossfadeDuration=0.200000,BlendMode=HermiteCubic,'
                  f"BlendProfile=\"/Script/Engine.BlendProfile'{root}/ALS/Character/SK_Als.SK_Als:Bp'\","
                  'LogicType=TLT_StandardBlend,bAllowInertializationForSelfTransitions=False)')
    return {'label': 'run', 'world': 0, 'actor': 'B_Als_Character_C_0', 'class': 'B_Als_Character_C',
            'local_role': 'ROLE_Authority', 'remote_role': 'ROLE_SimulatedProxy', 'locally_controlled': True,
            'location': [0.0, 0.0, 92.0], 'velocity': [375.0, 0.0, 0.0], 'rotation': [0.0, 0.0, 0.0],
            'props': {'Gait': '"Als.Gait.Running"'}, 'simulating_physics': False,
            'anim': {'class': 'AB_Als_C', 'curves': {'PoseGait': 2.0, 'FootPlanted': 1.0},
                     'blend_spaces': [{'instance': 'AB_Als_Standing_C', 'node': 'AnimGraphNode_BlendSpacePlayer_3',
                                       'blend_space': 'BS_Als_WalkRun_Forward', 'position': [1.0, 0.6], 'weight': 1.0,
                                       'time': 0.5, 'samples': [{'index': 1, 'animation': 'A_Als_Run', 'weight': 0.6},
                                                                {'index': 2, 'animation': 'A_Als_Walk', 'weight': 0.4}]}],
                     'blend_space_sweep': {'BS_Als_WalkRun_Forward': [[0.5, 0.5, [[0, 0.5], [2, 0.5]]], [1.0, 1.0, [[1, 1.0]]]]},
                     'baked_transitions': {'AB_Als_Standing_C': [{'machine': 'Main', 'states': ['Idle', 'Moving reset_on_entry'],
                                                                   'transitions': [transition]}]}},
            'components': {'Camera': {'class': 'B_Als_CameraComponent_C', 'anim_class': 'AB_Als_Camera_C',
                                      'props': {'Settings': cam, 'CameraLocation': '(X=-300.000000,Y=50.000000,Z=150.000000)'},
                                      'curves': {'CameraOffsetX': 1.0}}},
            'view': {'location': [-300.0, 50.0, 150.0], 'rotation': [0.0, 0.0, 0.0], 'fov': 90.0},
            'bones': {'root': [0, 0, 0, 0, 0, 0, 1], 'pelvis': [0, 0, 95, 0, 0, 0, 1]}}


class RuntimeCompareGate(unittest.TestCase):
    """The runtime comparison must report each defect class found on 2026-10-01 (a gate never seen failing is not one)."""

    def setUp(self):
        import runtime_tests
        self.rt = runtime_tests
        self.scen = {'require_blend_spaces': ['BS_Als_WalkRun_Forward'], 'require_sweep': ['BS_Als_WalkRun_Forward'],
                     'require_roles': [[0, 'ROLE_Authority', True]]}

    def diff(self, mutate):
        ref, tgt = runtime_record('/ALS'), runtime_record('/Game/ALSR')
        mutate(tgt)
        return [d['what'] for d in self.rt.compare({'records': [ref]}, {'records': [tgt]}, self.scen)['differences']]

    def test_control_clean_across_paths(self):
        self.assertEqual(self.diff(lambda t: None), [])

    def test_blend_space_triangulation_missing(self):
        def broken(t):  # no triangulation: the weights at an input are not the reference's
            t['anim']['blend_space_sweep']['BS_Als_WalkRun_Forward'][0][2] = [[0, 1.0]]
            t['anim']['blend_spaces'][0]['samples'] = [{'index': 1, 'animation': 'A_Als_Run', 'weight': 1.0}]
        found = self.diff(broken)
        self.assertTrue(any('sweep' in w for w in found))
        self.assertTrue(any('samples differ' in w for w in found))

    def test_pose_gait_curve_missing(self):
        self.assertTrue(any('PoseGait' in w for w in self.diff(lambda t: t['anim']['curves'].update(PoseGait=0.0))))

    def test_camera_settings_none(self):
        found = self.diff(lambda t: t['components']['Camera']['props'].update(Settings='None'))
        self.assertTrue(any('Settings' in w for w in found))

    def test_self_transition_flag(self):
        def flip(t):
            m = t['anim']['baked_transitions']['AB_Als_Standing_C'][0]
            m['transitions'][0] = m['transitions'][0].replace('SelfTransitions=False', 'SelfTransitions=True')
        self.assertIn('compiled state machine transitions differ', self.diff(flip))

    def test_dynamic_montage_names(self):
        """ALS plays some animations as montages it creates at runtime (AnimMontage_<n>, numbered per editor session):
        compared by their sequences. A different montage asset or sequence is still a difference."""
        def dyn(n):
            return lambda t: t['anim'].update(montage=f'AnimMontage_{n}', montage_sequences=['DefaultSlot:A_Als_Roll'])
        ref, tgt = runtime_record('/ALS'), runtime_record('/Game/ALSR')
        dyn(48)(ref)
        dyn(54)(tgt)
        self.assertEqual(self.rt.compare({'records': [ref]}, {'records': [tgt]}, self.scen)['differences'], [])
        tgt['anim']['montage_sequences'] = ['DefaultSlot:A_Als_GetUp_Front']
        self.assertTrue(any('montage_sequences' in d['what'] for d in self.rt.compare({'records': [ref]}, {'records': [tgt]}, self.scen)['differences']))

    def test_repeated_runs_match_outcomes(self):
        """A project may take one of two discrete paths per run; each target run must equal one reference run."""
        def outcome(shift):
            def f(t):
                t['bones']['pelvis'][2] += shift
            return f
        a_ref, b_ref = runtime_record('/ALS'), runtime_record('/ALS')
        outcome(0.27)(b_ref)
        b_tgt, c_tgt = runtime_record('/Game/ALSR'), runtime_record('/Game/ALSR')
        outcome(0.27)(b_tgt)
        outcome(0.9)(c_tgt)
        refs = [{'records': [a_ref]}, {'records': [b_ref]}]
        _, best, worst = self.rt.best_matches(refs, [{'records': [b_tgt]}], self.scen)
        self.assertEqual((best[0][1], worst[2]['differences']), (1, []))
        self.assertEqual(self.rt.outcome_classes(refs, self.scen), [[0], [1]])
        _, _, worst = self.rt.best_matches(refs, [{'records': [b_tgt]}, {'records': [c_tgt]}], self.scen)
        self.assertTrue(worst[2]['differences'])

    def test_envelope_of_reference_variation(self):
        """Nondeterministic scenarios (physics, network timing): a target difference passes only when the reference shows
        the same kind of difference, at the same observation, at least as large between two of its own runs."""
        def run(shift, gait='"Als.Gait.Running"'):
            r = runtime_record('/ALS')
            r['bones']['pelvis'][2] += shift
            r['props']['Gait'] = gait
            return {'records': [r]}
        refs = [run(0.0), run(1.0)]
        self.assertEqual(self.rt.envelope(refs, [run(0.8)], self.scen)['status'], 'PASS')
        self.assertEqual(self.rt.envelope(refs, [run(3.0)], self.scen)['status'], 'FAIL')
        self.assertEqual(self.rt.envelope(refs, [run(0.0, '"Als.Gait.Walking"')], self.scen)['status'], 'FAIL')

    def test_motionless_platform_fails_even_when_both_sides_agree(self):
        """2026-10-02: the platforms were observed through their actors, which never move; equal values on both sides
        hid that nothing was tested. A platform must move between the two labels on each side."""
        def rec(label, loc):
            return {'label': label, 'actor': 'BP_SimpleMovingObject', 'class': 'B_Als_MovingObject_C',
                    'components': {'StaticMesh': {'class': 'StaticMeshComponent',
                                                  'props': {'RelativeLocation': f'(X={loc},Y=0.000000,Z=0.000000)'}}}}
        spec = {'expect': [{'kind': 'component_changed', 'actor': 'BP_SimpleMovingObject', 'prop': 'RelativeLocation',
                            'from': 'platform_005', 'to': 'platform_120', 'min': 1.0}]}
        still = [rec('platform_005', '0.000000'), rec('platform_120', '0.000000')]
        moving = [rec('platform_005', '0.000000'), rec('platform_120', '275.000000')]
        self.assertTrue(self.rt.expectations('reference', still, spec))
        self.assertEqual(self.rt.expectations('reference', moving, spec), [])

    def test_unexercised_blend_space_and_role(self):
        def idle(t):
            t['anim']['blend_spaces'] = []
            t['local_role'] = 'ROLE_SimulatedProxy'
        found = self.diff(idle)
        self.assertTrue(any('never exercised' in w for w in found))
        self.assertTrue(any('network role never observed' in w for w in found))


class EmptyFilterGuard(unittest.TestCase):
    def test_export_filter_matching_nothing_is_not_assessed(self):
        """2026-10-01: Git Bash rewrote an --only /ALS/... filter into a Windows path; the export matched 0 assets and
        reported success, and a conclusion was drawn from it. A filter that selects nothing must stop."""
        import export_reference
        saved = sys.argv
        sys.argv = ['export_reference.py', '8011', os.path.join(HERE, '_never_written'), '--only', 'C:/Program Files/Git/ALS/x']
        try:
            with self.assertRaises(SystemExit) as stop:
                export_reference.main()
            self.assertIn('NOT ASSESSED', str(stop.exception))
        finally:
            sys.argv = saved
            if os.path.isdir(os.path.join(HERE, '_never_written')):
                os.rmdir(os.path.join(HERE, '_never_written'))


class CrashRepeatGuard(unittest.TestCase):
    def test_same_recipe_and_bridge_not_retried(self):
        import tempfile
        import pipeline
        with tempfile.TemporaryDirectory() as tmp:
            dll = os.path.join(tmp, 'Plugins', 'ALSAgentBridge', 'Binaries', 'Win64')
            os.makedirs(dll)
            with open(os.path.join(dll, 'UnrealEditor-ALSAgentBridge.dll'), 'wb') as f:
                f.write(b'x')
            p = pipeline.Pipeline(tmp, None)
            plan = load(os.path.join(PKG, 'spec', 'build-plan.json'))
            it = next(i for s in plan['stages'] for i in s['items'] if i['source'] == '/ALS/ALSCamera/B_Als_CameraComponent')
            h = pipeline.sha(os.path.join(PKG, *it['recipe'].split('/')))
            p.state['items'][it['source']] = {'status': 'FAIL', 'crashed': {'recipe_sha': h, 'bridge': p.bridge_build()}}
            p.mcp = FakeMcp({})
            p.mcp.alive, p.mcp.pipeline = set(), p
            p.build(['S13'], only='=' + it['source'])
            self.assertEqual(p.mcp.calls, [])


class RuntimeHarnessGate(unittest.TestCase):
    """Harness 2 (2026-10-03, core FAIL diagnosis: random camera-shake phase, skipped world ticks): a scenario marked
    harness >= 2 runs with world-tick frames and per-frame reseeded engine random generators; an unmarked scenario,
    and every scenario of the frozen D-12 v1 protocol, keeps harness 1."""

    def setUp(self):
        sys.path.insert(0, os.path.join(PKG, 'scripts', 'acceptance'))
        import runtime_tests
        self.rt = runtime_tests

    def test_harness_2_scenario_counts_world_ticks_and_reseeds(self):
        tl = self.rt.timeline_for(dict(self.rt.SCENARIOS['core'](), harness=self.rt.HARNESS_VERSION))
        self.assertIs(tl.get('count_world_ticks'), True)
        self.assertEqual(tl.get('rng_seed'), self.rt.DEFAULT_RNG_SEED)

    def test_harness_3_marks_characters_rendered(self):
        tl = self.rt.timeline_for(dict(self.rt.SCENARIOS['locomotion'](), harness=self.rt.HARNESS_VERSION))
        self.assertGreaterEqual(self.rt.HARNESS_VERSION, 3)
        self.assertIs(tl.get('render_ready'), True)
        self.assertNotIn('render_ready', self.rt.timeline_for(dict(self.rt.SCENARIOS['locomotion'](), harness=2)))

    def test_d12_scenarios_not_render_ready(self):
        import d12_protocol
        for name, make in d12_protocol.SCENARIOS.items():
            self.assertNotIn('render_ready', self.rt.timeline_for(dict(make(), pace_hz=60)), name)

    def test_bridge_stamps_at_start_and_after_respawn(self):
        src = open(os.path.join(PKG, 'ALSAgentBridge', 'Source', 'ALSAgentBridge', 'Private', 'ALSBridgePlaySession.cpp'), encoding='utf-8').read()
        respawn = src[src.index('Op == TEXT("respawn_players")'):]
        respawn = respawn[:respawn.index('Op == TEXT("track")')]
        self.assertIn('StampRendered(World);', respawn)
        start = src[src.index('GRun.Frame = 0;'):]
        self.assertIn('StampRendered(World);', start[:start.index('PaceHz')])
        stamp = src[src.index('void StampRendered('):]
        self.assertIn('SetLastRenderTime(Now)', stamp[:stamp.index('bool Tick(')])

    def test_core_protocol_v3_evaluates_end_to_end(self):
        # The evaluation itself, not only its parts (the set at d781b2f crashed in evaluate: RecursionError).
        import core_protocol_v3
        proto = dict(load(os.path.join(PKG, 'procedures', 'core-protocol-v3.json')), tracked_frames=12)
        proto['sample'] = dict(proto['sample'], min_valid_runs_per_side=2)
        runs = {f'{side}.s00.{i}': dict(core_v2_run(), render_ready=True) for side in ('reference', 'target') for i in (1, 2)}
        with mock.patch.object(self.rt, 'compare', lambda a, b, scen: {'differences': []}):
            self.assertEqual(core_protocol_v3.evaluate_results(runs, proto)['verdict'], 'PASS')
            runs['target.s00.2'] = core_v2_run()
            out = core_protocol_v3.evaluate_results(runs, proto)
        self.assertIn('target.s00.2', out['invalid'])
        self.assertEqual(out['verdict'], 'INCONCLUSIVE')

    def test_core_protocol_v3_requires_render_ready(self):
        import core_protocol_v3
        proto = dict(load(os.path.join(PKG, 'procedures', 'core-protocol-v3.json')), tracked_frames=12)
        self.assertIs(self.rt.timeline_for(core_protocol_v3.scenario()).get('render_ready'), True)
        r = core_v2_run()
        self.assertTrue(core_protocol_v3.validity(r, proto, 'target'))
        r['render_ready'] = True
        self.assertEqual(core_protocol_v3.validity(r, proto, 'target'), [])

    def test_harness_4_evaluates_animation_on_the_game_thread(self):
        self.assertGreaterEqual(self.rt.HARNESS_VERSION, 4)
        tl = self.rt.timeline_for(dict(self.rt.SCENARIOS['core'](), harness=self.rt.HARNESS_VERSION))
        self.assertIs(tl.get('game_thread_anim'), True)
        self.assertNotIn('game_thread_anim', self.rt.timeline_for(dict(self.rt.SCENARIOS['core'](), harness=3)))
        import d12_protocol
        for name, make in d12_protocol.SCENARIOS.items():
            self.assertNotIn('game_thread_anim', self.rt.timeline_for(dict(make(), pace_hz=60)), name)

    def test_bridge_sets_and_restores_parallel_evaluation(self):
        src = open(os.path.join(PKG, 'ALSAgentBridge', 'Source', 'ALSAgentBridge', 'Private', 'ALSBridgePlaySession.cpp'), encoding='utf-8').read()
        self.assertIn('Var->Set(0, ECVF_SetByConsole);', src)
        finish = src[src.index('	void Finish()'):]
        self.assertIn('RestoreParallelAnimEvaluation();', finish[:400])

    def test_core_protocol_v4_requires_game_thread_anim(self):
        import core_protocol_v4
        proto = dict(load(os.path.join(PKG, 'procedures', 'core-protocol-v4.json')), tracked_frames=12)
        self.assertIs(self.rt.timeline_for(core_protocol_v4.scenario()).get('game_thread_anim'), True)
        r = dict(core_v2_run(), render_ready=True)
        self.assertTrue(core_protocol_v4.validity(r, proto, 'target'))
        r['game_thread_anim'] = True
        self.assertEqual(core_protocol_v4.validity(r, proto, 'target'), [])
        proto['sample'] = dict(proto['sample'], min_valid_runs_per_side=2)
        runs = {f'{side}.s00.{i}': dict(r) for side in ('reference', 'target') for i in (1, 2)}
        with mock.patch.object(self.rt, 'compare', lambda a, b, scen: {'differences': []}):
            self.assertEqual(core_protocol_v4.evaluate_results(runs, proto)['verdict'], 'PASS')

    def test_unmarked_scenario_keeps_harness_1(self):
        tl = self.rt.timeline_for(self.rt.SCENARIOS['core']())
        self.assertNotIn('count_world_ticks', tl)
        self.assertNotIn('rng_seed', tl)

    def test_d12_v1_scenarios_keep_harness_1(self):
        import d12_protocol
        for name, make in d12_protocol.SCENARIOS.items():
            tl = self.rt.timeline_for(make())
            self.assertNotIn('count_world_ticks', tl, name)
            self.assertNotIn('rng_seed', tl, name)

    def test_core_protocol_scenario_is_harness_2_with_bodies(self):
        import core_protocol
        scen = core_protocol.scenario()
        tl = self.rt.timeline_for(scen)
        self.assertIs(tl.get('count_world_ticks'), True)
        track = [s for s in scen['steps'] if s.get('op') == 'track']
        self.assertTrue(track and track[0].get('exact') and track[0].get('bodies'), track[:1])


class CoreProtocolMetric(unittest.TestCase):
    """Core protocol v1 (procedures/core-protocol-v1.json): a target run passes only when it is identical, on every
    compared field of every frame, to a reference run. The absolute world time is not compared (its base differs per
    session); the frame delta is."""

    def setUp(self):
        sys.path.insert(0, os.path.join(PKG, 'scripts', 'acceptance'))
        import core_protocol
        self.cp = core_protocol
        self.proto = load(os.path.join(PKG, 'procedures', 'core-protocol-v1.json'))

    def rows(self, n=3, **change):
        out = {f: {'f': f, 'w': 0, 'local': True, 'wt': f'{100 + f:x} 3f91111111111111', 'xb': 'a', 'ph': 'b', 'cs': 'c',
                   'ch': 'd', 'bh': 'e', 'bodies': {'pelvis': '1'}, 'p': {'Gait': 'Walking'}, 'mm': 1, 'crouched': False,
                   'sim': False} for f in range(1, n + 1)}
        for f, (k, v) in change.items():
            out[int(f[1:])][k] = v
        return out

    def test_protocol_fields(self):
        self.assertIn('bodies', self.proto['compared_fields'])
        self.assertIn('wt.dt', self.proto['compared_fields'])
        self.assertNotIn('wt', self.proto['compared_fields'])

    def test_identical_runs(self):
        self.assertEqual(self.cp.first_difference(self.rows(), self.rows(), self.proto['compared_fields']), (None, []))

    def test_world_time_base_not_compared(self):
        b = self.rows(f2=('wt', '999 3f91111111111111'))
        self.assertEqual(self.cp.first_difference(self.rows(), b, self.proto['compared_fields']), (None, []))

    def test_frame_delta_difference_reported(self):
        b = self.rows(f2=('wt', '102 3f92222222222222'))
        self.assertEqual(self.cp.first_difference(self.rows(), b, self.proto['compared_fields']), (2, ['wt.dt']))

    def test_one_body_difference_reported(self):
        b = self.rows(f3=('bodies', {'pelvis': '2'}))
        self.assertEqual(self.cp.first_difference(self.rows(), b, self.proto['compared_fields']), (3, ['bodies']))

    def test_frame_on_one_side_only_reported(self):
        a, b = self.rows(3), self.rows(2)
        self.assertEqual(self.cp.first_difference(a, b, self.proto['compared_fields']), (3, ['frame present on one side only']))


class D12V2Analysis(unittest.TestCase):
    """D-12 protocol v2 (2026-10-04): outcome classes with frequencies, session-paired equivalence, lag stratification,
    rare events by a Newcombe interval, counterbalanced run order."""

    def setUp(self):
        sys.path.insert(0, os.path.join(PKG, 'scripts', 'acceptance'))
        import d12_protocol_v2
        self.v2 = d12_protocol_v2
        self.proto = load(os.path.join(PKG, 'procedures', 'd12-protocol-v2.json'))

    def rows(self, ref, tgt, cond='B60', pair='simulated_proxy', metric='phase_late', lags=None):
        """ref / tgt: {session: [values]}; lags: optional {session: ([ref lags], [tgt lags])}."""
        out = []
        for side, data in (('reference', ref), ('target', tgt)):
            for sess, values in data.items():
                for i, v in enumerate(values):
                    lag = (lags[sess][0 if side == 'reference' else 1][i]) if lags else 3
                    out.append((side, sess, cond, {pair: {'valid': True, metric: v, 'lag_frames': lag}}))
        return out

    def verdict(self, rows, metric='phase_late', cond='B60', pair='simulated_proxy'):
        eps = [dict(e, conditions=[cond]) for e in self.proto['endpoints'] if e['metric'] == metric and e['pair'] == pair]
        res, _ = self.v2.evaluate_rows(rows, dict(self.proto, endpoints=eps))
        return res[cond + '/' + pair + '/' + metric]

    def test_equal_frequencies_pass(self):
        sessions = {'s%d' % i: [0, 1, 0, 0, 1, 0, 0, 1] for i in range(16)}
        self.assertEqual(self.verdict(self.rows(sessions, sessions))['verdict'], 'PASS')

    def test_frequency_shift_beyond_margin_fails(self):
        ref = {'s%d' % i: [0, 0, 0, 0, 0, 0, 1, 0] for i in range(16)}
        tgt = {'s%d' % i: [1, 1, 1, 1, 1, 1, 1, 0] for i in range(16)}
        self.assertEqual(self.verdict(self.rows(ref, tgt))['verdict'], 'FAIL')

    def test_too_few_sessions_inconclusive(self):
        sessions = {'s%d' % i: [0, 1, 0, 0, 1, 0, 0, 1] for i in range(5)}
        self.assertEqual(self.verdict(self.rows(sessions, sessions))['verdict'], 'INCONCLUSIVE')

    def test_no_detected_difference_with_wide_interval_is_not_pass(self):
        # Mean difference 0 but the sessions disagree widely: the interval exceeds the margin, so no PASS.
        ref = {'s%d' % i: ([1] * 8 if i % 2 else [0] * 8) for i in range(16)}
        tgt = {'s%d' % i: ([0] * 8 if i % 2 else [1] * 8) for i in range(16)}
        r = self.verdict(self.rows(ref, tgt))
        self.assertAlmostEqual(r['D'], 0.0)
        self.assertEqual(r['verdict'], 'INCONCLUSIVE')

    def test_stratification_compares_within_lag_class(self):
        # Within each lag class the projects agree; the target ran more lag-4 runs (higher error there).
        ref, tgt, lags = {}, {}, {}
        for i in range(16):
            ref['s%d' % i] = [2.0] * 6 + [3.0] * 2
            tgt['s%d' % i] = [2.0] * 2 + [3.0] * 6
            lags['s%d' % i] = ([3] * 6 + [4] * 2, [3] * 2 + [4] * 6)
        r = self.verdict(self.rows(ref, tgt, metric='err_pos_aligned_p95_cm', lags=lags), metric='err_pos_aligned_p95_cm')
        self.assertTrue(r['stratified_by_lag'])
        self.assertEqual(r['verdict'], 'PASS')
        self.assertAlmostEqual(r['D'], 0.0)

    def test_rare_event_more_frequent_in_target_fails(self):
        ref = {'s%d' % i: [0] * 8 for i in range(16)}
        tgt = {'s%d' % i: [1, 1, 1, 0, 0, 0, 0, 0] for i in range(16)}
        r = self.verdict(self.rows(ref, tgt, metric='phase_worst'), metric='phase_worst')
        self.assertEqual(r['method'], 'newcombe')
        self.assertEqual(r['verdict'], 'FAIL')

    def test_rare_event_uniform_in_every_session_is_not_certain(self):
        # One event in every session's 8 target runs, none in the reference: every session difference is 0.125, so a
        # t interval over sessions has zero width and would claim PASS (upper bound 0.125 < 0.15); 16 events in 128
        # runs do not establish that, and the Newcombe interval is INCONCLUSIVE.
        ref = {'s%d' % i: [0] * 8 for i in range(16)}
        tgt = {'s%d' % i: [1, 0, 0, 0, 0, 0, 0, 0] for i in range(16)}
        r = self.verdict(self.rows(ref, tgt, metric='phase_worst'), metric='phase_worst')
        self.assertEqual(r['verdict'], 'INCONCLUSIVE', r)

    def test_rare_event_absent_on_both_sides_passes(self):
        sessions = {'s%d' % i: [0] * 8 for i in range(16)}
        self.assertEqual(self.verdict(self.rows(sessions, sessions, metric='phase_worst'), metric='phase_worst')['verdict'], 'PASS')

    def test_session_order_counterbalanced(self):
        m = self.proto['sample']['runs_per_side_per_condition']
        for index in (0, 1):
            steps = self.v2.session_order(self.proto, index)
            for cond in ('B0', 'B60'):
                self.assertEqual(sum(1 for c, s in steps if c == cond and s == 'reference'), m)
                self.assertEqual(sum(1 for c, s in steps if c == cond and s == 'target'), m)
            self.assertEqual([s for c, s in steps if c == 'A'], ['reference', 'target'] if index == 0 else ['target', 'reference'])
        first = [next(s for c, s in self.v2.session_order(self.proto, i) if c != 'A') for i in (0, 1)]
        self.assertNotEqual(first[0], first[1])

    def test_phase_classification(self):
        # The server moves (x += 2 cm per frame) from 101 to 300 and turns from frame 298; the proxy shows the server's
        # position L frames late and turns 22 + L frames after the server: phase 0.
        L = 3
        track = []
        for f in range(90, 470):
            sx = 2.0 * max(0, min(f, 300) - 100)
            cx = 2.0 * max(0, min(f - L, 300) - 100)
            syaw = -90.0 + min(max(f - 297, 0), 30) * 3.0
            cyaw = -90.0 + min(max(f - 297 - 22 - L, 0), 30) * 3.0
            track.append({'f': f, 'w': 0, 'role': 'ROLE_Authority', 'local': True, 'ml': [sx, 0, 0], 'mr': [0, syaw, 0], 'rr': True, 'vt': 0})
            track.append({'f': f, 'w': 1, 'role': 'ROLE_SimulatedProxy', 'local': False, 'ml': [cx, 0, 0], 'mr': [0, cyaw, 0], 'rr': True, 'vt': 0})
        m = self.v2.run_metrics({'track': track, 'issues': []}, self.proto)['simulated_proxy']
        self.assertTrue(m['valid'], m.get('invalid_reason'))
        self.assertEqual(m['lag_frames'], L)
        self.assertEqual(m['turn_delay_frames'], 22 + L)
        self.assertEqual(m['phase'], 0)
        self.assertEqual(m['phase_late'], 0.0)


class InputIsolationGate(unittest.TestCase):
    """Play sessions ignore operating-system input while a timeline runs (core batch C1, 2026-10-04: real mouse input over
    an exposed editor window changed the control rotation); a run whose control rotation changes without a step that
    explains it is flagged; the isolation check needs its negative control to change the rotation."""

    def setUp(self):
        sys.path.insert(0, os.path.join(PKG, 'scripts', 'acceptance'))
        import runtime_tests
        self.rt = runtime_tests

    @staticmethod
    def track(changes, frames=12, world=0):
        """Local player rows with control rotation bits 'a' until a frame in changes switches to the next value."""
        rows, value = [], 0
        for f in range(1, frames + 1):
            if f in changes:
                value += 1
            rows.append({'f': f, 'w': world, 'a': 'Player', 'local': True, 'cr': 'cr%d' % value})
        return {'track': rows}

    def test_unexplained_change_flagged(self):
        issues = self.rt.external_input_issues(self.track({6}), {'steps': []})
        self.assertTrue(issues and 'frame 6' in issues[0], issues)

    def test_change_at_control_rotation_step_allowed(self):
        scen = {'steps': [{'frame': 6, 'op': 'control_rotation', 'pitch': 0, 'yaw': 90}]}
        self.assertEqual(self.rt.external_input_issues(self.track({6}), scen), [])

    def test_change_in_another_world_not_explained(self):
        scen = {'steps': [{'frame': 6, 'world': 1, 'op': 'control_rotation', 'pitch': 0, 'yaw': 90}]}
        self.assertTrue(self.rt.external_input_issues(self.track({6}), scen))

    def test_change_while_look_action_held_allowed(self):
        scen = {'steps': [{'frame': 4, 'op': 'press', 'action': '/ALS/Input/IA_Als_Look', 'frames': 5}]}
        self.assertEqual(self.rt.external_input_issues(self.track({6, 8}), scen), [])

    def test_isolation_verdict(self):
        const, moved = self.track(set()), self.track({5})
        self.assertEqual(self.rt.isolation_verdict(const, moved)[0], 'PASS')
        self.assertEqual(self.rt.isolation_verdict(moved, moved)[0], 'FAIL')
        self.assertEqual(self.rt.isolation_verdict(const, const)[0], 'NOT ASSESSED')
        self.assertEqual(self.rt.isolation_verdict({'track': []}, moved)[0], 'NOT ASSESSED')

    def test_timelines_isolate_by_default(self):
        import d12_protocol
        scenarios = dict(self.rt.SCENARIOS)
        scenarios.update({'d12.' + k: v for k, v in d12_protocol.SCENARIOS.items()})
        for name, make in scenarios.items():
            tl = self.rt.timeline_for(make())
            self.assertEqual(tl.get('allow_viewport_input', False), name == 'input_isolation_control', name)


def core_v2_run(n=12, transition=8):
    """A synthetic core_trace_steps result: bodies pelvis and hand_r, simulating (and mesh collision QueryAndPhysics)
    from frame `transition`; one physics step per frame."""
    rows = []
    for f in range(1, n + 1):
        sim = f >= transition
        body = lambda k: ' '.join('%016x' % (f * 100 + k * 20 + i) for i in range(13))
        rows.append({'f': f, 'w': 0, 'local': True, 'a': 'Player', 'xb': 'x%d' % f, 'wt': '%x 3f91111120000000' % f,
                     'ph': 'p%d' % f, 'cs': 'c%d' % f, 'ch': 'h', 'p': {'Gait': 'Running'}, 'mm': 1, 'crouched': False,
                     'rm': '- | 0 0 0 0 0', 'mce': 3 if sim else 1, 'bsim': 'pelvis,hand_r,' if sim else '', 'sim': sim,
                     'pk': '%d 0 %d' % (f + 1, 100 + f), 'wc': 16.7 * f, 'cr': 'c0',
                     'bodies': {'pelvis': body(0), 'hand_r': body(1)}})
    steps = ['%d %d %d 3f91111120000000 aa%d bb%d %d' % (f, 100 + f, f + 1, f, f, 2 if f >= transition else 0) for f in range(1, n)]
    return {'track': rows, 'phys_steps': steps, 'issues': [], 'count_world_ticks': True, 'rng_seed': 1, 'viewport_input_ignored': True}


def set_velocity(run, f, body, value='ffffffffffffffff'):
    for t in run['track']:
        if t['f'] == f:
            v = t['bodies'][body].split()
            v[7] = value
            t['bodies'][body] = ' '.join(v)


class CoreProtocolV2Gate(unittest.TestCase):
    """Core protocol v2 (2026-10-04): what the reconstruction controls is compared bit for bit — pose, curves, state,
    transforms, root motion, frame and step timing, the kinematic targets sent to physics, simulating bodies; a
    non-simulating body's reported velocity is excluded only outside physics contacts and transition windows, and every
    difference there is listed as an anomaly. Covers the defect classes found earlier (Control Rig precision, ragdoll,
    external input)."""

    def setUp(self):
        sys.path.insert(0, os.path.join(PKG, 'scripts', 'acceptance'))
        import core_protocol_v2
        self.c = core_protocol_v2
        self.proto = load(os.path.join(PKG, 'procedures', 'core-protocol-v2.json'))

    def diff(self, a, b):
        return self.c.compare_runs(a, b)

    def frame_set(self, run, f, key, value):
        for t in run['track']:
            if t['f'] == f:
                t[key] = value

    def test_identical(self):
        self.assertEqual(self.diff(core_v2_run(), core_v2_run()), (None, []))

    def test_last_bit_pose_difference_fails(self):
        # Control Rig precision defect class: the evaluated pose differs at the last bit.
        b = core_v2_run()
        self.frame_set(b, 3, 'ph', 'p3x')
        d, _ = self.diff(core_v2_run(), b)
        self.assertEqual((d['frame'], d['fields']), (3, ['ph']))

    def test_simulating_body_velocity_difference_fails(self):
        # Ragdoll defect class: a simulating body's state differs.
        b = core_v2_run()
        set_velocity(b, 10, 'pelvis')
        d, _ = self.diff(core_v2_run(), b)
        self.assertEqual(d['frame'], 10)
        self.assertIn('body pelvis velocity', d['fields'])
        # Compared because the body simulates, whatever the mesh collision state.
        a, b = core_v2_run(), core_v2_run()
        for run in (a, b):
            self.frame_set(run, 10, 'mce', 1)
        set_velocity(b, 10, 'pelvis')
        self.assertEqual(self.diff(a, b)[0]['frame'], 10)

    def test_kinematic_velocity_outside_window_is_anomaly_only(self):
        b = core_v2_run()
        set_velocity(b, 3, 'pelvis')
        d, an = self.diff(core_v2_run(), b)
        self.assertIsNone(d)
        self.assertEqual(an, [{'frames': [3], 'bodies': ['pelvis']}])

    def test_kinematic_velocity_in_transition_window_fails(self):
        # Frames S-2 .. S of a transition to simulating (S = 8): the velocity ALS reads at the ragdoll start.
        for f in (6, 7):
            b = core_v2_run()
            set_velocity(b, f, 'hand_r')
            d, _ = self.diff(core_v2_run(), b)
            self.assertEqual(d['frame'], f, f)

    def test_kinematic_velocity_with_physics_contacts_fails(self):
        a, b = core_v2_run(), core_v2_run()
        for run in (a, b):
            self.frame_set(run, 3, 'mce', 3)
        set_velocity(b, 3, 'pelvis')
        d, _ = self.diff(a, b)
        self.assertEqual(d['frame'], 3)

    def test_kinematic_body_transform_difference_fails(self):
        b = core_v2_run()
        for t in b['track']:
            if t['f'] == 3:
                v = t['bodies']['pelvis'].split()
                v[0] = 'ffffffffffffffff'
                t['bodies']['pelvis'] = ' '.join(v)
        d, _ = self.diff(core_v2_run(), b)
        self.assertIn('body pelvis transform', d['fields'])

    def test_kinematic_target_difference_at_a_step_fails(self):
        b = core_v2_run()
        b['phys_steps'][4] = b['phys_steps'][4].replace('aa5', 'aa5x')
        d, _ = self.diff(core_v2_run(), b)
        self.assertEqual((d['step'], d['fields']), (4, ['targets']))

    def test_solver_steps_per_frame_difference_fails(self):
        b = core_v2_run()
        self.frame_set(b, 5, 'pk', '7 0 105')
        d, _ = self.diff(core_v2_run(), b)
        self.assertEqual(d['frame'], 5)
        self.assertIn('pk.steps', d['fields'])

    def test_control_rotation_difference_fails(self):
        # Input-isolation defect class: the player's control rotation changed by input from outside the timeline.
        b = core_v2_run()
        self.frame_set(b, 5, 'cr', 'c1')
        self.assertEqual(self.diff(core_v2_run(), b)[0]['fields'], ['cr'])

    def test_root_motion_difference_fails(self):
        b = core_v2_run()
        self.frame_set(b, 4, 'rm', 'dynamic:A_Als_Roll 3f99999 | 0 0 0 0 0')
        self.assertEqual(self.diff(core_v2_run(), b)[0]['fields'], ['rm'])

    def test_simulation_delta_compared_wall_clock_and_time_base_not(self):
        b = core_v2_run()
        for t in b['track']:
            t['wc'] = t['wc'] * 2
            t['wt'] = 'ffff ' + t['wt'].split()[1]
        self.assertEqual(self.diff(core_v2_run(), b), (None, []))
        self.frame_set(b, 6, 'wt', 'ffff 3f92222220000000')
        self.assertEqual(self.diff(core_v2_run(), b)[0]['fields'], ['wt.dt'])

    def test_run_with_external_input_is_invalid(self):
        proto = dict(self.proto, tracked_frames=12)
        r = core_v2_run()
        self.assertEqual(self.c.validity(r, proto), [])
        r['issues'] = ['control rotation of the local player in world 0 changed at frame 5 without a timeline step that explains it']
        for side in ('reference', 'target'):
            self.assertTrue(self.c.validity(r, proto, side))
        r2 = core_v2_run()
        r2['viewport_input_ignored'] = False
        self.assertTrue(self.c.validity(r2, proto, 'target'))
        r3 = core_v2_run()
        del r3['track'][3]['bsim']
        self.assertTrue(self.c.validity(r3, proto, 'target'))
        r4 = core_v2_run()
        r4['phys_steps'] = []
        self.assertTrue(self.c.validity(r4, proto, 'target'))

    def evaluate(self, refs, tgts, min_runs=2):
        proto = dict(self.proto, tracked_frames=12, sample=dict(self.proto['sample'], min_valid_runs_per_side=min_runs))
        results = {f'reference.s00.{i + 1}': r for i, r in enumerate(refs)}
        results.update({f'target.s00.{i + 1}': r for i, r in enumerate(tgts)})
        with mock.patch.object(self.c.rt, 'compare', lambda a, b, scen: {'differences': []}):
            return self.c.evaluate_results(results, proto)

    def test_target_only_timeline_issue_fails_not_invalid(self):
        # A scenario step the target cannot execute (e.g. a function missing from a reconstructed Blueprint) is a
        # difference, not a run that could not be assessed.
        t = core_v2_run()
        t['issues'] = ['frame 40: call: GetAllowedGait not found on B_Als_Character_C_0']
        out = self.evaluate([core_v2_run(), core_v2_run()], [t, core_v2_run()])
        self.assertEqual(out['invalid'], {})
        self.assertEqual(out['verdict'], 'FAIL')
        r = core_v2_run()
        r['issues'] = list(t['issues'])
        self.assertIn('reference.s00.1', self.evaluate([r, core_v2_run()], [core_v2_run()])['invalid'])

    def test_target_frame_or_step_count_difference_fails(self):
        t = core_v2_run()
        t['track'] = t['track'][:-1]
        self.assertEqual(self.evaluate([core_v2_run(), core_v2_run()], [t, core_v2_run()])['verdict'], 'FAIL')
        t = core_v2_run()
        t['phys_steps'] = t['phys_steps'] + [t['phys_steps'][-1]]
        self.assertEqual(self.evaluate([core_v2_run(), core_v2_run()], [t, core_v2_run()])['verdict'], 'FAIL')

    def test_known_failure_outranks_too_few_runs(self):
        t = core_v2_run()
        self.frame_set(t, 3, 'ph', 'p3x')
        self.assertEqual(self.evaluate([core_v2_run()], [t], min_runs=12)['verdict'], 'FAIL')
        self.assertEqual(self.evaluate([core_v2_run()], [core_v2_run()], min_runs=12)['verdict'], 'INCONCLUSIVE')
        self.assertEqual(self.evaluate([core_v2_run(), core_v2_run()], [core_v2_run(), core_v2_run()])['verdict'], 'PASS')

    def test_anomalies_listed_for_every_compared_pair(self):
        r2, t = core_v2_run(), core_v2_run()
        set_velocity(r2, 3, 'pelvis')
        set_velocity(t, 4, 'hand_r')
        out = self.evaluate([core_v2_run(), r2], [t], min_runs=1)
        self.assertEqual(out['verdict'], 'PASS')
        self.assertEqual(out['anomaly_runs'], ['reference.s00.1', 'reference.s00.2', 'target.s00.1'])
        self.assertIn({'frames': [3], 'bodies': ['pelvis'], 'a': 'reference.s00.1', 'b': 'reference.s00.2'}, out['anomalies'])


class D12V3Conditions(unittest.TestCase):
    """D-12 protocol v3 (2026-10-04): a run is valid only when its network conditions in effect are the declared ones —
    configured and effective packet simulation, real-time pacing so that the latency is the same in simulation frames."""

    def setUp(self):
        sys.path.insert(0, os.path.join(PKG, 'scripts', 'acceptance'))
        import d12_protocol_v3
        self.v3 = d12_protocol_v3
        self.proto = load(os.path.join(PKG, 'procedures', 'd12-protocol-v3.json'))

    def result(self, latency=60, ms=16.7, packet=None):
        packet = packet if packet is not None else ('(PktLagMin=%d,PktLagMax=%d)' % (latency, latency) if latency else '()')
        return {'net_emulation': {'enabled': bool(latency), 'min_latency_ms': latency, 'max_latency_ms': latency, 'loss_percent': 0, 'target': 'Any'},
                'net_effective': [{'world': 0, 'net_driver': True, 'packet_simulation': packet}, {'world': 1, 'net_driver': True, 'packet_simulation': packet}],
                'pace_hz': 60, 'frame_wall_ms': [ms] * 600}

    def test_declared_conditions_verified(self):
        self.assertEqual(self.v3.condition_problems(self.result(), 'B60', self.proto), [])
        self.assertEqual(self.v3.condition_problems(self.result(latency=0), 'B0', self.proto), [])

    def test_effective_latency_mismatch(self):
        self.assertTrue(self.v3.condition_problems(self.result(packet='(PktLagMin=40,PktLagMax=40)'), 'B60', self.proto))

    def test_pacing_mismatch(self):
        self.assertTrue(self.v3.condition_problems(self.result(ms=14.4), 'B60', self.proto))
        r = self.result()
        r['frame_wall_ms'][200] = 45.0
        self.assertTrue(self.v3.condition_problems(r, 'B60', self.proto))

    def test_early_turn_frequency_is_an_endpoint(self):
        # v2 counted an early turn (phase -1) as 'not late' only; v3 tests its frequency.
        early = lambda ph: {'simulated_proxy': {'valid': True, 'phase': ph, 'lag_frames': 3}, 'owning_client': {'valid': True, 'lag_frames': -6}}
        self.assertEqual(self.v3.add_outcomes(early(-1))['simulated_proxy']['phase_early'], 1.0)
        self.assertEqual(self.v3.add_outcomes(early(0))['simulated_proxy']['phase_early'], 0.0)
        eps = [e for e in self.proto['endpoints'] if e['metric'] == 'phase_early']
        self.assertEqual([(e['kind'], e.get('method'), e['conditions']) for e in eps], [('equivalence', 'newcombe', ['B0', 'B60'])])
        rows = []
        for i in range(16):
            for k in range(8):
                rows.append(('reference', f's{i}', 'B60', self.v3.add_outcomes(early(0 if k % 2 else 1))))
                rows.append(('target', f's{i}', 'B60', self.v3.add_outcomes(early(-1 if k % 2 == 0 else 1))))
        res, _ = self.v3.v2.evaluate_rows(rows, self.proto)
        self.assertEqual(res['B60/simulated_proxy/phase_early']['verdict'], 'FAIL')
        self.assertEqual(len(self.v3.unexpected_outcomes(rows, self.proto)), 64)

    def test_lag_other_than_development_lag_listed(self):
        m = {'simulated_proxy': {'valid': True, 'phase': 0, 'phase_early': 0.0, 'lag_frames': 2}, 'owning_client': {'valid': True, 'lag_frames': -6}}
        self.assertEqual(self.v3.unexpected_outcomes([('target', 's06', 'B60', m)], self.proto),
                         ['B60 target.s06 simulated_proxy lag 2 (development 3) phase 0'])

    def test_unverified_run_is_invalid(self):
        valid = lambda result, proto: {'simulated_proxy': {'valid': True}, 'owning_client': {'valid': True}}
        with mock.patch.object(self.v3.v2, 'run_metrics', valid):
            m = self.v3.run_metrics(self.result(), 'B60', self.proto)
            self.assertTrue(all(pm['valid'] for pm in m.values()))
            m = self.v3.run_metrics(self.result(ms=14.4), 'B60', self.proto)
            self.assertTrue(all(pm['valid'] is False and 'conditions' in pm['invalid_reason'] for pm in m.values()))


class RenderRaceGate(unittest.TestCase):
    """Diagnostic batches F1/F2 (2026-10-04): a respawned character's first rendered frame is a thread race (respawn + 3 or
    + 4 in both projects), and ALS's visibility-gated animation values start on it. No scenario may observe a character
    in the window where some runs have rendered it and others not; the scenario set is derived (every registered
    scenario and the D-12 protocol's), with diagnostic-only scenarios exempted by name and reason."""

    EXEMPT = {
        'curves': 'diagnostic curve trace (frame 5); never part of an acceptance comparison',
        'diverge': 'diagnostic first-divergence trace (frame 7); never part of an acceptance comparison',
        'pose_exact': 'diagnostic exact-pose trace (frame 5); never part of an acceptance comparison',
    }

    def setUp(self):
        import runtime_tests
        self.rt = runtime_tests

    def scenarios(self):
        sys.path.insert(0, os.path.join(PKG, 'scripts', 'acceptance'))
        import d12_protocol
        out = dict(self.rt.SCENARIOS)
        out.update({'d12.' + k: f for k, f in d12_protocol.SCENARIOS.items()})
        return out

    def test_no_character_observation_in_the_first_render_window(self):
        lo, hi = self.rt.RENDER_RACE_WINDOW
        bad = {}
        for name, fn in self.scenarios().items():
            if name in self.EXEMPT:
                continue
            s = fn()
            respawns = [st['frame'] for st in s['steps'] if st['op'] == 'respawn_players']
            hits = [(st['frame'], st.get('label')) for st in s['steps'] if st['op'] == 'observe'
                    and st.get('target', 'player') in ('player', 'characters')
                    and any(r + lo <= st['frame'] <= r + hi for r in respawns)]
            if hits:
                bad[name] = hits
        self.assertEqual(bad, {})

    def test_window_covers_the_observed_first_renders(self):
        # F1/F2 (160 traced runs, both sides): first render at respawn + 3 or + 4, never at + 1 or + 2.
        observed = (3, 4)
        lo, hi = self.rt.RENDER_RACE_WINDOW
        self.assertLessEqual(lo, observed[0])
        self.assertGreaterEqual(hi, observed[1] + 3)

    def test_exemptions_are_real_scenarios(self):
        self.assertTrue(set(self.EXEMPT) <= set(self.rt.SCENARIOS))

    def test_footsteps_spawn_observed_after_the_window(self):
        s = self.rt.scenario_footsteps()
        spawn = [st['frame'] for st in s['steps'] if st['op'] == 'observe' and st['label'] == 'spawn']
        self.assertEqual(spawn, [9])


class AsyncBuildGuardGate(unittest.TestCase):
    """H attempt-2 and the cold-cache rehearsal (2026-10-04): with a fresh derived-data cache, animation compression
    builds (worker threads reading the live sequence) ran while the bridge changed what they read — a skeleton's bones,
    then a sequence's additive type — and crashed the editor. Every skeleton change (derived: every `Skeleton->Modify()`),
    every direct write to an animation sequence after a build may have started, and SaveAssets must finish all
    asynchronous builds first."""

    SRC = os.path.join(PKG, 'ALSAgentBridge', 'Source', 'ALSAgentBridge', 'Private')

    def sources(self):
        out = {}
        for name in os.listdir(self.SRC):
            if name.endswith('.cpp'):
                out[name] = open(os.path.join(self.SRC, name), encoding='utf-8').read().splitlines()
        return out

    def test_every_skeleton_change_waits_for_async_builds(self):
        sites, bad = 0, []
        for name, lines in self.sources().items():
            for i, line in enumerate(lines):
                if 'Skeleton->Modify()' in line:
                    sites += 1
                    before = chr(10).join(lines[max(0, i - 3):i])
                    if 'FinishAsyncBuilds()' not in before and 'FinishAllCompilation()' not in before:
                        bad.append(f'{name}:{i + 1}')
        self.assertGreaterEqual(sites, 2)
        self.assertEqual(bad, [])

    def test_guard_finishes_all_compilation(self):
        text = chr(10).join(self.sources()['ALSBridgeAssetBuilder.cpp'])
        body = text[text.index('void FinishAsyncBuilds()'):]
        body = body[:body.index('}')]
        self.assertIn('FAssetCompilingManager::Get().FinishAllCompilation();', body)

    def body(self, signature):
        text = chr(10).join(self.sources()['ALSBridgeAssetBuilder.cpp'])
        start = text.index(signature)
        return text[start:text.index(chr(10) + chr(9) + '}', start)]

    def test_sanitize_animation_waits_before_and_after_the_curve_bracket(self):
        body = self.body('void SanitizeAnimation(')
        self.assertLess(body.index('FinishAsyncBuilds();'), body.index('Animation->Modify();'))
        bracket = body.index('RemoveAllCurvesOfType')
        after = body[bracket:]
        self.assertIn('FinishAsyncBuilds();', after[:after.index('Sequence->AdditiveAnimType')])

    def test_builder_waits_before_direct_writes_to_a_sequence(self):
        text = chr(10).join(self.sources()['ALSBridgeAssetBuilder.cpp'])
        for call in ('ApplyObjectRecipe(Result, Asset, Generic', 'ApplyModifiers(Result, Animation, ModifierUserData', 'ReconcileModifierOutput(Result, Animation,'):
            segment = text[:text.index(call)]
            end = segment.rfind(';')
            statement = segment[segment.rfind(';', 0, end) + 1:end + 1].strip()
            self.assertTrue(statement.endswith('FinishAsyncBuilds();'), (call, statement[-80:]))

    def test_save_assets_waits_before_saving(self):
        text = chr(10).join(self.sources()['ALSBridgeAssetToolset.cpp'])
        body = text[text.index('FALSBridgeResult UALSBridgeAssetToolset::SaveAssets('):]
        save = body.index('UEditorLoadingAndSavingUtils::SavePackages(')
        self.assertIn('FAssetCompilingManager::Get().FinishAllCompilation();', body[:save])


class BuildCacheGate(unittest.TestCase):
    """Bundle rehearsal 2026-10-05 and the R14/R15 rehearsals of 2026-10-06. An editor that builds stored derived data
    computed from assets that were still being changed: an animation sequence compressed from its in-memory state was
    stored under the key of its finished state. The cache keeps the first value written for a key ("Cache put found
    non-deterministic value"), and a later session with that cache played stale compressed curves. a.SkipDDC (R14, R15)
    only stops the read; the write happens anyway.

    Rule since R16:
    - pipeline.py sanitize, and build before it builds anything, refuse unless the editor's derived-data cache root
      (GetBridgeInfo ddc_root) is the throwaway <ALSR_DDC>/build-session of launch_editor.py --build-cache;
    - run_resilient.py relaunches a crashed editor with --build-cache;
    - the next session, without --build-cache, caches derived data from the saved, finished assets."""

    class Fake:
        def __init__(self, root, stop_on=None):
            self.root, self.stop_on, self.calls = root, stop_on, []

        def bridge(self, toolset, tool, args):
            self.calls.append(tool)
            if tool == 'GetBridgeInfo':
                return {'Status': 'PASS', 'Data': {'ddc_root': self.root}}
            if tool == self.stop_on:
                raise RuntimeError('reached ' + tool)
            return {'Status': 'PASS'}

    def pipeline_with(self, fake):
        import pipeline
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        p = pipeline.Pipeline(tmp, None)
        p.mcp = fake
        return p

    def assert_refused(self, call, fake, forbidden):
        """call must stop with the build-cache refusal before the bridge reaches forbidden. Reaching it is an assertion
        failure, not an error escaping the fake (R17: the mutation check must see these rules fail, not crash)."""
        try:
            call()
        except SystemExit as e:
            self.assertIn('build-cache', str(e), fake.root)
        except RuntimeError as e:
            self.fail(f'{e} with cache root {fake.root!r}: no build-cache refusal')
        else:
            self.fail(f'no build-cache refusal with cache root {fake.root!r}')
        self.assertNotIn(forbidden, fake.calls, fake.root)
        self.assertIn('GetBridgeInfo', fake.calls, fake.root)

    def test_launch_editor_build_cache_root(self):
        import launch_editor
        import pipeline
        self.assertTrue(launch_editor.ddc_root(True).endswith('/' + pipeline.BUILD_CACHE_DIR))
        self.assertEqual(launch_editor.ddc_root(True), launch_editor.DDC.rstrip('/' + chr(92)) + '/build-session')
        self.assertEqual(launch_editor.ddc_root(False), launch_editor.DDC)

    def test_sanitize_refuses_an_editor_on_the_real_cache(self):
        for root in ('D:/ALSRecon/DDC', '', 'D:/x/build-session-old'):
            fake = self.Fake(root, stop_on='SanitizeInputs')
            self.assert_refused(self.pipeline_with(fake).sanitize, fake, 'SanitizeInputs')

    def test_sanitize_proceeds_on_the_build_cache(self):
        for root in ('D:/ALSRecon/DDC-new/build-session', 'D:' + chr(92) + 'x' + chr(92) + 'build-session' + chr(92)):
            fake = self.Fake(root, stop_on='SanitizeInputs')
            with self.assertRaisesRegex(RuntimeError, 'reached SanitizeInputs'):
                self.pipeline_with(fake).sanitize()

    def test_build_checks_only_before_building_an_item(self):
        src = open(os.path.join(PKG, 'scripts', 'pipeline', 'pipeline.py'), encoding='utf-8').read()
        body = src[src.index('    def build(self, stages'):]
        body = body[:body.index(chr(10) + '    def ', 10)]
        self.assertIn('self.require_build_cache()', body)
        check = body.index('self.require_build_cache()')
        self.assertGreater(check, body.index("print(f\"skip ({prev.get('status')}, unchanged):\", key)"))
        self.assertLess(check, body.index("'BuildFromRecipe'"))
        self.assertLess(check, body.index('self.delete_target('))

    def test_build_refuses_before_building(self):
        import pipeline
        fake = self.Fake('D:/ALSRecon/DDC', stop_on='BuildFromRecipe')
        p = self.pipeline_with(fake)
        self.assert_refused(lambda: p.build(['S5'], only='=/ALS/ALS/Animations/Transitions/A_Als_Stop_Left'), fake,
                            'BuildFromRecipe')

    def test_run_resilient_relaunches_with_the_build_cache(self):
        with open(os.path.join(PKG, 'scripts', 'pipeline', 'run_resilient.py'), encoding='utf-8') as f:
            src = f.read()
        launches = [l for l in src.splitlines() if "'launch_editor.py')" in l]
        self.assertTrue(launches)
        for line in launches:
            self.assertIn("'--build-cache'", line)

    def test_bridge_reports_its_cache_root(self):
        text = open(os.path.join(AsyncBuildGuardGate.SRC, 'ALSBridgeAssetToolset.cpp'), encoding='utf-8').read()
        body = text[text.index('FALSBridgeResult UALSBridgeAssetToolset::GetBridgeInfo()'):]
        body = body[:body.index(chr(10) + '}' + chr(10))]
        self.assertIn('TEXT("ddc_root"), FPlatformMisc::GetEnvironmentVariable(TEXT("UE-LocalDataCachePath"))', body)


class HeadlessRequestGate(unittest.TestCase):
    """H attempt-4 (2026-10-06): the headless session started the package smoke test as a background task and ended its
    turn; the CLI ended the session and killed the task. The request tells the session to run every command in the
    foreground."""

    def test_request_requires_foreground_commands(self):
        sys.path.insert(0, os.path.join(PKG, 'scripts', 'acceptance'))
        import prepare_h_workspace
        text = ' '.join(prepare_h_workspace.request_text('D:/A', 'D:/T/T', 8013, 'D:/A/bundle', 'D:/A/package').split())
        self.assertIn('Run every command in the foreground', text)
        self.assertIn('never start a background task and wait for it', text)


class DerivedDataCheckGate(unittest.TestCase):
    """scripts/acceptance/derived_data_check.py: the compiled curve values of every sequence must be identical between a
    verify taken with the build's cache and one taken with a new cache. Any difference FAILs; a set without sequences, or
    sets with different sequences, is NOT ASSESSED."""

    def setUp(self):
        sys.path.insert(0, os.path.join(PKG, 'scripts', 'acceptance'))
        import derived_data_check
        self.ddc = derived_data_check
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def export_set(self, label, values, valid=True):
        root = os.path.join(self.tmp, label)
        os.makedirs(os.path.join(root, 'verify'))
        for name, curves in values.items():
            data = {'animation_data': {'evaluated_curves': {'compressed_curves_valid': valid, 'values': curves}}}
            with open(os.path.join(root, 'verify', name + '.json'), 'w', encoding='utf-8') as f:
                json.dump(data, f)
        with open(os.path.join(root, 'verify', 'not_a_sequence.json'), 'w', encoding='utf-8') as f:
            json.dump({'props': {}}, f)
        return root

    def test_identical_sets_pass(self):
        v = {'A_Stop': {'AllowTransitions': [-1, -1, 0]}, 'A_Land': {'FootstepSoundBlock': [1, 0.99]}}
        self.assertEqual(self.ddc.check(self.export_set('a', v), self.export_set('b', v))['verdict'], 'PASS')

    def test_a_stale_sample_fails_naming_the_sequence(self):
        a = self.export_set('a', {'A_Stop': {'AllowTransitions': [0, -1, 0]}, 'A_Land': {'FootstepSoundBlock': [1]}})
        b = self.export_set('b', {'A_Stop': {'AllowTransitions': [-1, -1, 0]}, 'A_Land': {'FootstepSoundBlock': [1]}})
        r = self.ddc.check(a, b)
        self.assertEqual(r['verdict'], 'FAIL')
        self.assertEqual(list(r['differences']), ['A_Stop.json'])
        self.assertEqual(r['differences']['A_Stop.json']['first_sample'], 0)

    def test_a_missing_curve_or_validity_change_fails(self):
        a = self.export_set('a', {'A_Stop': {'AllowTransitions': [-1]}})
        b = self.export_set('b', {'A_Stop': {'AllowTransitions': [-1], 'Extra': [0]}})
        self.assertEqual(self.ddc.check(a, b)['verdict'], 'FAIL')
        c = self.export_set('c', {'A_Stop': {'AllowTransitions': [-1]}}, valid=False)
        self.assertEqual(self.ddc.check(a, c)['verdict'], 'FAIL')

    def test_no_sequences_or_different_sets_not_assessed(self):
        self.assertEqual(self.ddc.check(self.export_set('a', {}), self.export_set('b', {}))['verdict'], 'NOT ASSESSED')
        a = self.export_set('c', {'A_Stop': {'X': [1]}})
        b = self.export_set('d', {'A_Go': {'X': [1]}})
        self.assertEqual(self.ddc.check(a, b)['verdict'], 'NOT ASSESSED')


class CycleSecondPassGate(unittest.TestCase):
    """Cold-cache rehearsal (2026-10-04): in one fresh pass the first-built member of a dependency cycle fails (its partner
    does not exist yet); run_resilient builds it once more when all its partners are built."""

    def setUp(self):
        import run_resilient
        self.rr = run_resilient
        self.plan = {'stages': [{'stage': 'S15', 'items': [
            {'source': '/H', 'depends_on': ['/PC']}, {'source': '/X', 'depends_on': []},
            {'source': '/PC', 'depends_on': ['/H', '/X']}, {'source': '/GM', 'depends_on': ['/PC']}]}]}
        self.items = self.plan['stages'][0]['items']

    def retries(self, statuses, crashed=()):
        state = {'items': {k: dict({'status': v}, **({'crashed': {'bridge': 'b'}} if k in crashed else {})) for k, v in statuses.items()}}
        return [it['source'] for it in self.rr.cycle_retries(self.plan, self.items, state)]

    def test_failed_member_retried_when_partner_built(self):
        self.assertEqual(self.retries({'/H': 'FAIL', '/PC': 'PASS', '/X': 'PASS', '/GM': 'PASS'}), ['/H'])

    def test_not_retried_when_partner_failed_or_crashed_or_not_in_a_cycle(self):
        self.assertEqual(self.retries({'/H': 'FAIL', '/PC': 'FAIL', '/X': 'PASS', '/GM': 'PASS'}), [])
        self.assertEqual(self.retries({'/H': 'FAIL', '/PC': 'PASS', '/X': 'PASS', '/GM': 'PASS'}, crashed=('/H',)), [])
        self.assertEqual(self.retries({'/H': 'PASS', '/PC': 'PASS', '/X': 'FAIL', '/GM': 'FAIL'}), [])

    def test_partners_reloaded_from_disk_not_saved(self):
        # Saving a partner after its counterpart was deleted and recreated stored a null reference (rehearsal at R8).
        text = open(os.path.join(PKG, 'scripts', 'pipeline', 'pipeline.py'), encoding='utf-8').read()
        block = text[text.index('partners = cycle_partner_targets(plan, it['):]
        block = block[:block.index('self.save_state()')]
        self.assertIn("'DiscardAndReloadAssets'", block)
        self.assertNotIn("'SaveAssets'", block)

    def test_built_partners_listed_after_a_cycle_rebuild(self):
        import pipeline
        plan = {'stages': [{'stage': 'S15', 'items': [
            {'source': '/H', 'target': '/Game/H', 'depends_on': ['/PC']}, {'source': '/PC', 'target': '/Game/PC', 'depends_on': ['/H']},
            {'source': '/GM', 'target': '/Game/GM', 'depends_on': ['/PC']}]}]}
        self.assertEqual(pipeline.cycle_partner_targets(plan, '/H', {'items': {'/PC': {'status': 'PASS'}}}), ['/Game/PC'])
        self.assertEqual(pipeline.cycle_partner_targets(plan, '/H', {'items': {'/PC': {'status': 'FAIL'}}}), [])
        self.assertEqual(pipeline.cycle_partner_targets(plan, '/GM', {'items': {'/PC': {'status': 'PASS'}}}), [])

    def test_real_plan_cycle(self):
        plan = load(os.path.join(PKG, 'spec', 'build-plan.json'))
        items = [it for s in plan['stages'] for it in s['items']]
        state = {'items': {it['source']: {'status': 'PASS'} for it in items}}
        state['items']['/ALS/ALSExtras/UI/W_Als_Hud'] = {'status': 'FAIL'}
        self.assertEqual([it['source'] for it in self.rr.cycle_retries(plan, items, state)], ['/ALS/ALSExtras/UI/W_Als_Hud'])


class IdempotenceActionsGate(unittest.TestCase):
    """The idempotence check counts every repeat-run line that reports something done; the empty summaries (no crash, an
    empty dependency-cycle second pass) do not count, a cycle member built again does (rehearsal at R9, 2026-10-04: the
    empty second-pass summary was reported as an action although every item was skipped)."""

    def setUp(self):
        import acceptance_checks
        self.ac = acceptance_checks

    def test_skips_and_empty_summaries_are_not_actions(self):
        lines = ['skip (PASS, unchanged): /ALS/X', 'skip (OPEN DEVIATION, unchanged): /ALS/Y', 'cycle second pass: []', 'crashed on: []']
        self.assertEqual(self.ac.repeat_run_actions(lines), [])

    def test_builds_and_a_cycle_member_built_again_are_actions(self):
        lines = ['build /ALS/X: PASS []', "cycle second pass: ['/ALS/ALSExtras/UI/W_Als_Hud']", "crashed on: ['/ALS/Z']"]
        self.assertEqual(self.ac.repeat_run_actions(lines), lines)


if __name__ == '__main__':
    unittest.main()


@unittest.skipUnless(os.path.isdir(RAW), f'NOT ASSESSED: reference evidence {RAW} not present (MetaSound gate)')
class MetaSoundGate(unittest.TestCase):
    """MetaSound graphs (user decision 2026-10-02: reconstructed, not inputs). The reference's own export passes its
    recipe; a changed edge, literal or interface is reported; variable init node names follow the D-11 rule."""

    def setUp(self):
        self.r = recipe('ALS/Audio/Footsteps/MS_Als_Footstep.json')
        raw = load(os.path.join(RAW, 'ALS__ALS__Audio__Footsteps__MS_Als_Footstep.json'))
        import normalize_recipes
        norm = normalize_recipes.Normalizer(load(os.path.join(PKG, 'manifest', 'scope-manifest.json')))
        self.actual = norm.walk(raw)  # the reference export in target paths, as a rebuilt asset exports
        self.key = 'RootMetasoundDocument'

    def mutated(self, old, new):
        a = copy.deepcopy(self.actual)
        self.assertIn(old, a['props'][self.key])
        a['props'][self.key] = a['props'][self.key].replace(old, new, 1)
        return a

    def metasound_diffs(self, actual):
        return [d for d in diff(self.r, actual) if d['where'].startswith('metasound')]

    def test_reference_export_passes_its_recipe(self):
        self.assertEqual(self.metasound_diffs(self.actual), [])

    def test_literal_change_reported(self):
        found = self.metasound_diffs(self.mutated('AsFloat=(-4.000000)', 'AsFloat=(-3.000000)'))
        self.assertTrue(any(d['where'].startswith('metasound/nodes') for d in found))

    def test_edge_removed_reported(self):
        doc = self.actual['props'][self.key]
        start = doc.index('Edges=(') + len('Edges=(')
        end = doc.index(')', start) + 1  # the first edge "(FromNodeID=...,ToVertexID=...)"
        a = copy.deepcopy(self.actual)
        a['props'][self.key] = doc[:start] + doc[end + 1:]
        self.assertTrue(any(d['where'] == 'metasound/edges' for d in self.metasound_diffs(a)))

    def test_interface_changed_reported(self):
        found = self.metasound_diffs(self.mutated('Name="UE.Source.OneShot"', 'Name="UE.Source.Looping"'))
        self.assertTrue(any(d['where'] == 'metasound/interfaces' for d in found))

    def test_variable_node_name_rule(self):
        """D-11: an init node named by the 5.8 builder rule (Namespace.Name) passes; any other name is reported."""
        good = self.mutated('Name="WaveAsset:Array",Interface=', 'Name="InitVariable.WaveAsset:Array",Interface=')
        self.assertEqual(self.metasound_diffs(good), [])
        bad = self.mutated('Name="WaveAsset:Array",Interface=', 'Name="SomethingElse",Interface=')
        self.assertTrue(any(d['where'].startswith('metasound/nodes/variable:') for d in self.metasound_diffs(bad)))

    def unverified_step_waves(self):
        """Builder-style init node names, and StepWaves' initial value changed (first wave Step_02): its mapping fails."""
        a = copy.deepcopy(self.actual)
        doc = a['props'][self.key].replace('Name="WaveAsset:Array",Interface=', 'Name="InitVariable.WaveAsset:Array",Interface=')
        old = 'Literal=(Type=UObjectArray,AsUObject=("/Script/Engine.SoundWave\'/ALS/ALS/Audio/Footsteps/S_Als_Footstep_Concrete_Step_01.S_Als_Footstep_Concrete_Step_01\''
        self.assertIn(old, doc)
        a['props'][self.key] = doc.replace(old, old.replace('Step_01', 'Step_02'), 1)
        return self.metasound_diffs(a)

    def test_unverified_mapping_reported(self):
        found = self.unverified_step_waves()
        self.assertTrue(any(d['where'] == 'metasound/variables/StepWaves' and 'mapping not verified' in d['what'] for d in found), found)

    def test_builder_name_not_accepted_without_verified_mapping(self):
        # D-11 accepted the name only together with a verified mapping: here the name is the builder's, the mapping fails.
        found = self.unverified_step_waves()
        self.assertTrue(any(d['where'] == 'metasound/nodes/variable:StepWaves' for d in found), found)
        # The other two variables keep verified mappings: their builder names stay accepted.
        self.assertFalse(any(d['where'] in ('metasound/nodes/variable:WalkWaves', 'metasound/nodes/variable:LandWaves') for d in found), found)


def heightmap_side(normals_bytes, w=4, h=4):
    import base64
    import hashlib
    return {'size': [w, h], 'format': 'TSF_BGRA8', 'num_mips': 1, 'heights_sha1': 'h',
            'normals_sha1': hashlib.sha1(normals_bytes).hexdigest(), 'normals_b64': base64.b64encode(normals_bytes).decode()}


class RigHierarchyGate(unittest.TestCase):
    """Control Rig hierarchy transforms compared bit-exact (found 2026-10-02: the RigVM command list rounds them; the
    rebuilt rig's foot IK then differed in the last digits and the ragdoll amplified it)."""

    def setUp(self):
        self.r = recipe('ALS/Character/CR_Als.json')
        self.actual = copy.deepcopy(self.r)  # a rebuilt rig exports the same hierarchy_exact shape

    def rig_diffs(self, actual, expected=None):
        return [d for d in diff(expected or self.r, actual) if d['where'].startswith('rig_hierarchy')]

    def test_control_clean(self):
        self.assertEqual(self.rig_diffs(self.actual), [])

    @unittest.skipUnless(os.path.isdir(RAW), f'NOT ASSESSED: reference evidence {RAW} not present (rig hierarchy)')
    def test_reference_export_passes_its_recipe(self):
        import normalize_recipes
        norm = normalize_recipes.Normalizer(load(os.path.join(PKG, 'manifest', 'scope-manifest.json')))
        actual = norm.walk(load(os.path.join(RAW, 'ALS__ALS__Character__CR_Als.json')))
        self.assertEqual(self.rig_diffs(actual), [])

    def test_last_bit_of_a_bone_reported(self):
        a = copy.deepcopy(self.actual)
        bits = a['hierarchy_exact']['Bone:calf_l']['initial_local'].split()
        bits[3] = '%016x' % (int(bits[3], 16) ^ 1)
        a['hierarchy_exact']['Bone:calf_l']['initial_local'] = ' '.join(bits)
        self.assertTrue(any('Bone:calf_l initial_local' in d['what'] for d in self.rig_diffs(a)))

    def test_missing_element_reported(self):
        a = copy.deepcopy(self.actual)
        del a['hierarchy_exact']['Bone:foot_r']
        self.assertTrue(any('Bone:foot_r missing' in d['what'] for d in self.rig_diffs(a)))

    def test_recipe_without_exact_hierarchy_reported(self):
        r = copy.deepcopy(self.r)
        r.pop('hierarchy_exact')
        self.assertTrue(self.rig_diffs(self.actual, r))


class LandscapeNormalsGate(unittest.TestCase):
    """Mip 0 heightmap normals compared per texel, strictly (user decision 2026-10-03: D-10 rejected; the reconstruction
    reproduces the pinned level's persisted normals, stale ones included). Every difference is a FAIL."""

    def run_diff(self, change):
        base = bytearray(b'\x80\x80' * 16)
        tgt = bytearray(base)
        for i, value in change:
            tgt[2 * i] = value
        d = semantic_diff.Diff(True)
        semantic_diff.normals_diff(d, 'x', heightmap_side(bytes(base)), heightmap_side(bytes(tgt)))
        return d.items

    def test_identical_clean(self):
        self.assertEqual(self.run_diff([]), [])

    def test_edge_texel_difference_fails(self):
        found = self.run_diff([(1, 0x95)])  # texel (1, 0), outer edge
        self.assertTrue(found and all(i.get('deviation') is None for i in found), found)

    def test_interior_one_step_difference_fails(self):
        found = self.run_diff([(5, 0x81)])  # texel (1, 1), one 8-bit step
        self.assertTrue(found and all(i.get('deviation') is None for i in found), found)


def mip_side(heights, normals, w=2, h=2, mip=1):
    import base64
    import hashlib
    hb = bytes(b for v in heights for b in (v >> 8, v & 0xFF))
    nb = bytes(b for n in normals for b in n)
    return {'mip': mip, 'size': [w, h], 'heights_sha1': hashlib.sha1(hb).hexdigest(), 'normals_sha1': hashlib.sha1(nb).hexdigest(),
            'heights_b64': base64.b64encode(hb).decode(), 'normals_b64': base64.b64encode(nb).decode()}


class LandscapeMipsGate(unittest.TestCase):
    """Lower heightmap mips (LOD n renders mip n), compared per texel, strictly (added 2026-10-03: the gate compared
    mip 0 only; D-10 rejected: mips past the last LOD are compared too)."""

    FLAT = [32768] * 4
    N = [(128, 128)] * 4

    def run_diff(self, exp_mips, act_mips):
        d = semantic_diff.Diff(True)
        semantic_diff.heightmap_mips_diff(d, 'x', {'mips': exp_mips}, {'mips': act_mips})
        return d.items

    def test_identical_clean(self):
        self.assertEqual(self.run_diff([mip_side(self.FLAT, self.N)], [mip_side(self.FLAT, self.N)]), [])

    def test_mips_missing_on_one_side_reported(self):
        d = semantic_diff.Diff(True)
        semantic_diff.heightmap_mips_diff(d, 'x', {}, {'mips': [mip_side(self.FLAT, self.N)]})
        self.assertTrue(d.items and d.items[0].get('deviation') is None)

    def test_one_unit_height_difference_fails(self):
        # Reported as a height difference at that texel, normals not named (heights and normals are reported apart).
        found = self.run_diff([mip_side(self.FLAT, self.N)], [mip_side([32768, 32768, 32769, 32768], self.N)])
        self.assertTrue(found and all(i.get('deviation') is None for i in found), found)
        self.assertIn('heights differ on 1 texels', found[0]['what'])
        self.assertIn('[0, 1, 32768, 32769]', found[0]['what'])
        self.assertNotIn('normals', found[0]['what'])

    def test_edge_normal_difference_fails(self):
        found = self.run_diff([mip_side(self.FLAT, self.N)], [mip_side(self.FLAT, [(140, 128)] + [(128, 128)] * 3)])
        self.assertTrue(found and all(i.get('deviation') is None for i in found), found)

    def test_unrendered_mip_difference_fails(self):
        exp = [mip_side(self.FLAT, self.N), mip_side([32768], [(128, 128)], 1, 1, mip=7)]
        act = [mip_side(self.FLAT, self.N), mip_side([0], [(10, 10)], 1, 1, mip=7)]
        found = self.run_diff(exp, act)
        self.assertTrue(found and all('mip 7' in i['where'] and i.get('deviation') is None for i in found), found)


class LandscapeHeightmapEndToEnd(unittest.TestCase):
    """The heightmap comparison as the level comparison applies it (real Playground recipe): any texel difference in
    any mip of any role is a FAIL; there is no D-10 exception (accepted or proposed) any more."""

    def setUp(self):
        self.r = recipe('ALSExtras/Levels/L_Als_Playground.json')
        self.a = copy.deepcopy(self.r)
        self.final = next(x for x in self.a['level']['actors'] if 'landscape' in x)['landscape']['heightmap_textures']['final']

    def test_control_clean(self):
        self.assertEqual(diff(self.r, self.a), [])

    def test_edge_normal_difference_fails(self):
        import base64
        import hashlib
        n = bytearray(base64.b64decode(self.final['normals_b64']))
        n[2] = (n[2] + 7) % 256  # texel (1, 0): outer edge
        self.final['normals_b64'] = base64.b64encode(bytes(n)).decode()
        self.final['normals_sha1'] = hashlib.sha1(bytes(n)).hexdigest()
        found = diff(self.r, self.a)
        self.assertTrue(found and all(d.get('deviation') is None for d in found), found)

    def test_lower_mip_difference_reported(self):
        import base64
        import hashlib
        mip = next(m for m in self.final['mips'] if m['mip'] == 3)
        h = bytearray(base64.b64decode(mip['heights_b64']))
        h[1] = (h[1] + 1) % 256  # mip 3 texel (0, 0)
        mip['heights_b64'] = base64.b64encode(bytes(h)).decode()
        mip['heights_sha1'] = hashlib.sha1(bytes(h)).hexdigest()
        found = diff(self.r, self.a)
        self.assertTrue(any('mip 3' in d['where'] and d.get('deviation') is None for d in found), found)

    def test_no_d10_exception_or_proposal_in_the_spec(self):
        data = json.load(open(semantic_diff.ACCEPTED_FILE, encoding='utf-8'))
        self.assertNotIn('proposed', data)
        self.assertFalse([e for e in data['exceptions'] if e.get('deviation') == 'D-10'])


class LandscapeActorValuesGate(unittest.TestCase):
    """The landscape's recorded actor values, components (by section) and edit layer GUID are compared."""

    def setUp(self):
        self.r = recipe('ALSExtras/Levels/L_Als_Playground.json')
        self.a = copy.deepcopy(self.r)
        self.land = next(x for x in self.a['level']['actors'] if 'landscape' in x)['landscape']

    def test_control_clean(self):
        self.assertEqual(diff(self.r, self.a), [])

    def test_grid_size_flag_written_by_spawn_reported(self):
        self.land['actor_values']['bIncludeGridSizeInNameForLandscapeActors'] = 'True'
        self.assertTrue(any('actor_values' in d['where'] for d in diff(self.r, self.a)))

    def test_component_value_reported(self):
        next(iter(self.land['components'].values()))['CastShadow'] = 'False'
        self.assertTrue(any('/landscape/components/' in d['where'] for d in diff(self.r, self.a)))

    def test_edit_layer_name_reported(self):
        self.land['edit_layers'][0]['name'] = 'Layer2'
        self.assertTrue(any('edit layers' in d['what'] for d in diff(self.r, self.a)))

    def test_edit_layer_weightmap_allocations_reported(self):
        self.land['edit_layers'][0]['weightmap_allocations'] = 4
        self.assertTrue(any('edit layers' in d['what'] for d in diff(self.r, self.a)))

    def test_texture_settings_difference_is_a_fail_not_d10(self):
        # The builder sets the recorded settings (avoidable, user decision 2026-10-03): untagged, so the item FAILs.
        for role, key in (('final', 'OodleTextureSdkVersion'), ('final', 'CompressionQuality'), ('edit_layer', 'OodleTextureSdkVersion')):
            a = copy.deepcopy(self.a)
            land = next(x for x in a['level']['actors'] if 'landscape' in x)['landscape']
            land['heightmap_texture_settings'][role][key] = '9.9.9'
            found = diff(self.r, a)
            self.assertTrue(found and all(d.get('deviation') is None for d in found), (role, key, found))

    def test_edit_layer_guid_not_compared(self):
        self.land['edit_layers'][0]['guid'] = '0' * 32
        self.assertEqual(diff(self.r, self.a), [])


class OpenDeviationStatus(unittest.TestCase):
    """An item whose only differences carry a documented deviation is OPEN DEVIATION (built, compared, not PASS)."""

    def test_status(self):
        import pipeline
        tagged = {'what': 'x', 'deviation': 'D-10'}
        self.assertEqual(pipeline.item_status(True, []), 'PASS')
        self.assertEqual(pipeline.item_status(True, [tagged]), pipeline.OPEN_DEVIATION)
        self.assertEqual(pipeline.item_status(True, [tagged, {'what': 'y'}]), 'FAIL')
        self.assertEqual(pipeline.item_status(False, [tagged]), 'FAIL')
        self.assertTrue(pipeline.is_built(pipeline.OPEN_DEVIATION))
        self.assertFalse(pipeline.is_built('FAIL'))


def audio_entry(root, frame, footstep_type=0, playing=True):
    return {'frame': frame, 'world': 0, 'owner': 'WorldSettings',
            'sound': f'{root}/ALS/Audio/Footsteps/MS_Als_Footstep.MS_Als_Footstep', 'playing': playing,
            'playing_after_frames': playing, 'location': '(X=10.000000,Y=0.000000,Z=0.000000)',
            'volume_multiplier': 1.0, 'pitch_multiplier': 1.0, 'attach': 'None',
            'params': [f'(ParamName="FootstepType",ParamType=Integer,IntParam={footstep_type})']}


class AudioCompareGate(unittest.TestCase):
    """Footstep MetaSound playback compared between the projects (bridge audio log)."""

    def setUp(self):
        import runtime_tests
        self.rt = runtime_tests
        self.scen = {'require_sounds': [{'sound': 'MS_Als_Footstep', 'min': 2}]}

    def run_compare(self, ref_audio, tgt_audio):
        out = self.rt.compare({'records': [], 'audio': ref_audio}, {'records': [], 'audio': tgt_audio}, self.scen)
        return [d['what'] for d in out['differences']]

    def test_control_clean_across_paths(self):
        self.assertEqual(self.run_compare([audio_entry('/ALS', 10), audio_entry('/ALS', 30)],
                                          [audio_entry('/Game/ALSR', 10), audio_entry('/Game/ALSR', 30)]), [])

    def test_parameter_difference_reported(self):
        found = self.run_compare([audio_entry('/ALS', 10), audio_entry('/ALS', 30)],
                                 [audio_entry('/Game/ALSR', 10), audio_entry('/Game/ALSR', 30, footstep_type=1)])
        self.assertIn('audio event differs', found)

    def test_missing_sound_reported(self):
        found = self.run_compare([audio_entry('/ALS', 10), audio_entry('/ALS', 30)], [audio_entry('/Game/ALSR', 10)])
        self.assertTrue(any('one side only' in w for w in found))
        self.assertTrue(any('target: MS_Als_Footstep played 1 times' in w for w in found))

    def test_sound_that_stops_at_once_does_not_count(self):
        found = self.run_compare([audio_entry('/ALS', 10, playing=False), audio_entry('/ALS', 30, playing=False)],
                                 [audio_entry('/Game/ALSR', 10, playing=False), audio_entry('/Game/ALSR', 30, playing=False)])
        self.assertTrue(any('reference: MS_Als_Footstep played 0 times' in w for w in found))


def decal_entry(root, frame, x=10.0):
    return {'frame': frame, 'world': 0, 'owner': 'WorldSettings',
            'material': f"{root}/ALS/MaterialLibrary/Footprint/M_Als_Footprint_Decal.M_Als_Footprint_Decal",
            'location': f'(X={x:.6f},Y=0.000000,Z=-1.000000)'}


class DecalCompareGate(unittest.TestCase):
    """Footstep decals (FES_Als_Default decal settings) compared between the projects."""

    def setUp(self):
        import runtime_tests
        self.rt = runtime_tests
        self.scen = {'require_decals': 2}

    def run_compare(self, ref, tgt):
        out = self.rt.compare({'records': [], 'decals': ref}, {'records': [], 'decals': tgt}, self.scen)
        return [d['what'] for d in out['differences']]

    def test_control_clean_across_paths(self):
        self.assertEqual(self.run_compare([decal_entry('/ALS', 10), decal_entry('/ALS', 30)],
                                          [decal_entry('/Game/ALSR', 10), decal_entry('/Game/ALSR', 30)]), [])

    def test_frame_and_location_reported(self):
        found = self.run_compare([decal_entry('/ALS', 10), decal_entry('/ALS', 30)],
                                 [decal_entry('/Game/ALSR', 11), decal_entry('/Game/ALSR', 30, x=16.25)])
        self.assertIn('decal differs', found)
        self.assertTrue(any('decal location differs' in w for w in found))

    def test_missing_decals_reported(self):
        found = self.run_compare([decal_entry('/ALS', 10)], [decal_entry('/Game/ALSR', 10)])
        self.assertTrue(any('target: 1 footstep decals' in w for w in found))


class AiMovedExpectation(unittest.TestCase):
    """Playground AI wandering: "moved" = the largest distance from the start over the observations (an AI that walked
    away and came back has moved; one that never moved has not, which is what the missing-navmesh defect looked like)."""

    def setUp(self):
        import runtime_tests
        self.rt = runtime_tests
        self.spec = {'expect': [{'kind': 'moved', 'from': 'ai_start', 'to': 'ai_later', 'via': ['ai_150', 'ai_300'],
                                 'class_contains': 'AICharacter', 'min_cm': 50.0}]}

    def records(self, path):
        labels = ['ai_start', 'ai_150', 'ai_300', 'ai_later']
        return [{'label': l, 'actor': 'AI_1', 'class': 'B_Als_AICharacter_C', 'location': list(p)} for l, p in zip(labels, path)]

    def test_went_and_came_back_passes(self):
        path = [(0, 0, 92), (300, 0, 92), (120, 0, 92), (20, 0, 92)]
        self.assertEqual(self.rt.expectations('target', self.records(path), self.spec), [])

    def test_never_moved_fails(self):
        path = [(0, 0, 92), (5, 0, 92), (10, 0, 92), (20, 0, 92)]
        self.assertTrue(self.rt.expectations('target', self.records(path), self.spec))
