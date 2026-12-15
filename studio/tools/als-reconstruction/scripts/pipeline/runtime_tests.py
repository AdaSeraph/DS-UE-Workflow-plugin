"""Runtime behaviour comparison: the same Play In Editor timeline in the Reference editor (pinned ALS content) and in the
Target editor (reconstruction), compared observation by observation.

Usage: py -3 runtime_tests.py <scenario> [<scenario> ...] [--ref-port 8011] [--tgt-port 8012] [--only-target]
Scenarios: core (L_Als_Grid, standalone), playground (L_Als_Playground, standalone), multiplayer (L_Als_Grid, listen
server + 1 client). Output: D:/ALSRecon/evidence/runtime/<timestamp>/<scenario>/{timeline.<side>.json, result.<side>.json,
compare.json}. Exit code 0 only when every compared scenario has no difference beyond tolerance and no issue.

Inputs are driven through Enhanced Input injection of the project's own input actions (so the input assets and the
Blueprint/C++ bindings are exercised), with a fixed 1/60 s time step so both editors replay the same frames.
Comparison: discrete state (gameplay tags, montage, linked layers, physics state, anim class, net roles) must be equal;
locations and velocities within LOCATION_TOLERANCE; poses (component-space bone transforms) within POSE_TOLERANCE_CM /
POSE_TOLERANCE_DEG; curves within CURVE_TOLERANCE; blend space players (blend space, input position, the samples the
blend space's own triangulation weights there) within BLEND_TOLERANCE; the compiled state machine transitions
(baked_transitions: crossfade, blend mode, logic type, bAllowInertializationForSelfTransitions, ...) exactly; the ALS camera
component (settings asset, pivot/camera location and rotation, field of view, its AB_Als_Camera curves) and the player's
view within the location/pose tolerances. Where a value is nondeterministic by design (AI random destinations), the
scenario states a behavioural expectation instead (e.g. "moved more than 100 cm") and both sides must meet it.

Tolerances (not raised to make a run pass; the actual maxima are recorded in compare.json "metrics"): both editors replay
the same frames with a fixed 1/60 s step and respawn the players at frame 1 (animation start aligned), and a project
compared with itself (--control) differs by 0.000 cm. Values are recorded rounded (curves and weights to 1e-4, positions
as doubles), so CURVE_TOLERANCE / BLEND_TOLERANCE (1e-3) only absorb that rounding; the pose tolerance (0.1 cm, 0.1 deg)
is three orders of magnitude below a visible pose difference (the blend-space defect fixed on 2026-10-01 moved bones by
up to 62 cm / 179 deg). Coverage requirements (require_blend_spaces, require_roles) make a run that did not exercise a
blend space or a network role fail instead of passing vacuously.
"""
import itertools
import json
import math
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from mcp_client import Mcp  # noqa: E402
from export_reference import tree_hash, REFERENCE_CONTENT, PIN_CONTENT  # noqa: E402

PKG = os.path.normpath(os.path.join(HERE, '..', '..'))
RT = 'ALSAgentBridge.ALSBridgeRuntimeToolset'
LOCATION_TOLERANCE = 1.0      # cm
POSE_TOLERANCE_CM = 0.1       # cm per bone
POSE_TOLERANCE_DEG = 0.1      # degrees per bone
CURVE_TOLERANCE = 1e-3        # curve value (recorded to 1e-4)
BLEND_TOLERANCE = 1e-3        # blend space input position and sample weights (recorded to 1e-4)
BLEND_SPACES = ['BS_Als_WalkRun_Forward', 'BS_Als_WalkRun_Backward', 'BS_Als_WalkRun_Left_Forward',
                'BS_Als_WalkRun_Left_Backward', 'BS_Als_WalkRun_Right_Forward', 'BS_Als_WalkRun_Right_Backward',
                'BS_Als_Lean', 'BS_Als_Air_Lean', 'BS_Als_Look']
CAMERA = [{'class_contains': 'AlsCameraComponent',
           'props': ['Settings', 'PivotTargetLocation', 'PivotLocation', 'CameraLocation', 'CameraRotation',
                     'CameraFieldOfView', 'TraceDistanceRatio', 'PostProcessWeight']}]
STATE_PROPS = ['LocomotionMode', 'LocomotionAction', 'Gait', 'Stance', 'RotationMode', 'OverlayMode', 'ViewMode',
               'DesiredGait', 'DesiredStance', 'DesiredRotationMode']
CURVES = ['FootPlanted', 'PoseGait', 'PoseMoving', 'PoseStanding', 'PoseCrouching', 'PoseInAir', 'PoseGrounded', 'FootLeftIk',
          'FootRightIk', 'FootLeftLock', 'FootRightLock', 'LayerArmLeft', 'LayerArmRight', 'LayerSpine', 'LayerHead',
          'LayerLegs', 'HandLeftIk', 'HandRightIk', 'ViewBlockLeft', 'ViewBlockRight', 'AllowTransitions']
IA = '/ALS/ALS/Data/Input/'
IAX = '/ALS/ALSExtras/Data/Input/'


def observe(frame, label, world=0, target='player', bones=True, extra=None):
    """Every character observation also records the active blend space players, the ALS camera component and the
    player's view (cheap, and it makes every scenario evidence for those systems)."""
    step = {'frame': frame, 'world': world, 'op': 'observe', 'label': label, 'target': target, 'props': STATE_PROPS,
            'curves': CURVES}
    if target in ('player', 'characters'):
        step.update({'blend_spaces': True, 'components': CAMERA, 'view': True})
    if bones:
        step['bones'] = ['all']
    step.update(extra or {})
    return step


DIRECTIONS = [('fwd', [0.0, 1.0]), ('fwd_right', [0.7071, 0.7071]), ('right', [1.0, 0.0]), ('back_right', [0.7071, -0.7071]),
              ('back', [0.0, -1.0]), ('back_left', [-0.7071, -0.7071]), ('left', [-1.0, 0.0]), ('fwd_left', [-0.7071, 0.7071])]


def scenario_locomotion():
    """L_Als_Grid, standalone: every reconstructed blend space through its sample regions.
    View-direction rotation mode (ALS default) keeps the character facing the camera, so moving in the 8 directions
    runs the 6 directional WalkRun blend spaces (run, then walk) and BS_Als_Lean while accelerating; crouched movement
    and in-air movement (BS_Als_Air_Lean); turning the view while idle (BS_Als_Look in AB_Als_Head); velocity-direction
    mode last. Observed every 10 frames while moving (poses, PoseGait / FootPlanted and the other curves, blend space
    inputs and sample weights, camera)."""
    steps = [{'frame': 1, 'op': 'respawn_players'},
             observe(2, 'spawn', extra={'baked_transitions': True, 'blend_space_sweep': True}),
             {'frame': 3, 'op': 'control_rotation', 'pitch': 0, 'yaw': 0}]
    f = 60

    def move_block(prefix, dirs, hold, every):
        nonlocal f
        for name, vec in dirs:
            steps.append(press(f + 1, IA + 'IA_Als_Move', frames=hold, value=vec))
            for k in range(every, hold, every):
                steps.append(observe(f + 1 + k, f'{prefix}_{name}_{k:03d}'))
            steps.append(observe(f + hold + 20, f'{prefix}_{name}_stop'))
            f += hold + 60
    move_block('run', DIRECTIONS, 100, 10)
    steps.append(press(f + 1, IA + 'IA_Als_Walk'))
    f += 10
    move_block('walk', DIRECTIONS[::2], 80, 20)
    steps.append(press(f + 1, IA + 'IA_Als_Walk'))
    steps.append(press(f + 2, IA + 'IA_Als_Crouch'))
    f += 40
    move_block('crouch', DIRECTIONS[::2], 80, 20)
    steps.append(press(f + 1, IA + 'IA_Als_Crouch'))
    f += 60
    for name, vec in (('fwd', [0.0, 1.0]), ('right', [1.0, 0.0])):
        steps.append(press(f + 1, IA + 'IA_Als_Move', frames=60, value=vec))
        steps.append(press(f + 20, IA + 'IA_Als_Jump', frames=5, value=[1.0]))
        for k in (26, 32, 38, 44):
            steps.append(observe(f + k, f'air_{name}_{k:03d}'))
        steps.append(observe(f + 100, f'air_{name}_landed'))
        f += 140
    for yaw in (60, -60, 0):
        steps.append({'frame': f + 1, 'op': 'control_rotation', 'pitch': 0, 'yaw': yaw})
        for k in (5, 15, 30, 60):
            steps.append(observe(f + 1 + k, f'look_{yaw:+d}_{k:03d}'))
        f += 90
    steps.append(press(f + 1, IA + 'IA_Als_RotationMode'))
    f += 10
    move_block('velocity', [DIRECTIONS[0], DIRECTIONS[2]], 80, 20)
    steps.append(press(f + 1, IA + 'IA_Als_RotationMode'))
    f += 30
    return {'map': '/ALS/ALSExtras/Levels/L_Als_Grid', 'net_mode': 'Standalone', 'clients': 1, 'end_frame': f + 1,
            # every blend space must contribute to a pose during the run and be swept over its whole input domain
            'steps': steps, 'require_blend_spaces': BLEND_SPACES, 'require_sweep': BLEND_SPACES}
            # (no footsteps here: the grid floor ignores ALS's Visibility footstep trace; see scenario_footsteps)


def scenario_transitions():
    """L_Als_Grid, standalone: state machine transitions re-entered faster than their blend times (stance, gait,
    start/stop, aim, rotation mode), where a wrong bAllowInertializationForSelfTransitions changes the blend (5.8
    AnimNode_StateMachine: a transition into a state that still has weight inertializes instead of cross-fading).
    Observed every 3 frames; the compiled transitions are compared at the first observation."""
    steps = [{'frame': 1, 'op': 'respawn_players'},
             observe(2, 'spawn', extra={'baked_transitions': True}),
             {'frame': 3, 'op': 'control_rotation', 'pitch': 0, 'yaw': 0}]
    f = 60

    def watch(prefix, length):
        for k in range(0, length, 3):
            steps.append(observe(f + k, f'{prefix}_{k:03d}'))
    for i in range(6):
        steps.append(press(f + 1 + 6 * i, IA + 'IA_Als_Crouch'))
    watch('stance', 60)
    f += 90
    steps.append(press(f + 1, IA + 'IA_Als_Move', frames=80, value=[0.0, 1.0]))
    for i in range(6):
        steps.append(press(f + 20 + 8 * i, IA + 'IA_Als_Walk'))
    watch('gait', 80)
    f += 120
    for i in range(5):
        steps.append(press(f + 1 + 20 * i, IA + 'IA_Als_Move', frames=10, value=[0.0, 1.0]))
    watch('startstop', 110)
    f += 140
    for i in range(4):
        steps.append(press(f + 1 + 16 * i, IA + 'IA_Als_Aim', frames=8, value=[1.0]))
    watch('aim', 70)
    f += 100
    steps.append(press(f + 1, IA + 'IA_Als_Move', frames=60, value=[1.0, 0.0]))
    for i in range(4):
        steps.append(press(f + 5 + 10 * i, IA + 'IA_Als_RotationMode'))
    watch('rotationmode', 60)
    f += 90
    return {'map': '/ALS/ALSExtras/Levels/L_Als_Grid', 'net_mode': 'Standalone', 'clients': 1, 'end_frame': f + 1,
            'steps': steps}


def press(frame, action, frames=1, value=None, world=0):
    s = {'frame': frame, 'world': world, 'op': 'input', 'action': action, 'frames': frames}
    if value is not None:
        s['value'] = value
    return s


def scenario_core():
    """L_Als_Grid, standalone: idle poses, stance, every overlay, aiming, gaits, jump, roll, mantle, ragdoll + get up."""
    steps, f = [], 0
    steps.append({'frame': 1, 'op': 'respawn_players'})
    steps.append(observe(2, 'spawn', bones=False))
    f = 120
    steps.append(observe(f, 'idle_standing'))
    steps.append(press(f + 1, IA + 'IA_Als_Crouch'))
    f += 120
    steps.append(observe(f, 'idle_crouched'))
    steps.append(press(f + 1, IA + 'IA_Als_Crouch'))
    f += 120
    steps.append(observe(f, 'idle_standing_again'))
    # Overlay switching the way a player does it: hold the overlay menu (Q), step to the next mode, release to apply
    # (B_Als_PlayerController + W_Als_OverlayModeMenu + the character's overlay layers).
    for i in range(1, 14):
        steps.append(press(f + 1, IAX + 'IA_Als_OverlayModeMenu', frames=30, value=[1.0]))
        steps.append(press(f + 10, IAX + 'IA_Als_NextOverlayMode'))
        f += 120
        steps.append(observe(f, f'overlay_next_{i}'))
    steps.append(press(f + 1, IA + 'IA_Als_Aim', frames=120, value=[1.0]))
    f += 120
    steps.append(observe(f, 'aiming'))
    f += 60
    steps.append(observe(f, 'aim_released'))
    # Running forward, then walking, then sprinting (move input held, control rotation fixed).
    steps.append({'frame': f + 1, 'op': 'control_rotation', 'pitch': 0, 'yaw': 0})
    steps.append(press(f + 1, IA + 'IA_Als_Move', frames=180, value=[0.0, 1.0]))
    steps.append(observe(f + 90, 'running'))
    steps.append(press(f + 91, IA + 'IA_Als_Walk'))
    steps.append(observe(f + 170, 'walking'))
    steps.append(press(f + 171, IA + 'IA_Als_Walk'))
    f += 240
    steps.append(observe(f, 'stopped'))
    steps.append(press(f + 1, IA + 'IA_Als_Move', frames=150, value=[0.0, 1.0]))
    steps.append(press(f + 1, IA + 'IA_Als_Sprint', frames=150, value=[1.0]))
    steps.append(observe(f + 120, 'sprinting'))
    f += 240
    # Jump: in air, then grounded.
    steps.append(press(f + 1, IA + 'IA_Als_Jump', frames=5, value=[1.0]))
    steps.append(observe(f + 15, 'jump_in_air'))
    f += 120
    steps.append(observe(f, 'jump_landed'))
    # Roll.
    steps.append(press(f + 1, IA + 'IA_Als_Roll'))
    steps.append(observe(f + 15, 'rolling'))
    f += 120
    steps.append(observe(f, 'roll_done'))
    # Mantle: a 100 cm box 150 cm in front of the character; move into it and jump.
    steps.append({'frame': f + 1, 'op': 'teleport', 'location': [0.0, 0.0, 92.0], 'yaw': 0})
    steps.append({'frame': f + 1, 'op': 'spawn_box', 'name': 'ALSR_MantleBox', 'location': [200.0, 0.0, 50.0], 'size': [100.0, 400.0, 100.0]})
    steps.append({'frame': f + 2, 'op': 'control_rotation', 'pitch': 0, 'yaw': 0})
    steps.append(press(f + 10, IA + 'IA_Als_Move', frames=60, value=[0.0, 1.0]))
    steps.append(press(f + 30, IA + 'IA_Als_Jump', frames=5, value=[1.0]))
    steps.append(observe(f + 40, 'mantling'))
    f += 240
    steps.append(observe(f, 'mantle_done'))
    # Ragdoll and get up.
    steps.append({'frame': f + 1, 'op': 'teleport', 'location': [-300.0, 0.0, 92.0], 'yaw': 0})
    steps.append(press(f + 30, IA + 'IA_Als_Ragdoll'))
    steps.append(observe(f + 60, 'ragdolling'))
    steps.append(press(f + 180, IA + 'IA_Als_Ragdoll'))
    steps.append(observe(f + 195, 'getting_up'))
    f += 420
    steps.append(observe(f, 'got_up'))
    return {'map': '/ALS/ALSExtras/Levels/L_Als_Grid', 'net_mode': 'Standalone', 'clients': 1, 'end_frame': f + 1, 'steps': steps,
            # Ragdoll is Chaos physics, which is not deterministic between two runs of the same project: the control run
            # (--control, 2026-10-01, D:/ALSRecon/evidence/runtime/20261001T234441/core.control) gave 6.2 cm (reference
            # vs reference) and 10.3 cm (target vs target) at getting_up. Their poses are not compared; state, montage
            # sequences, physics simulation flag, locations and curves still are.
            # The player's view follows the ragdoll, so it is not compared at these labels either.
            'pose_not_compared': {'labels': ['ragdolling', 'getting_up', 'got_up'],
                                  'reason': 'Chaos physics is not deterministic between runs of the same project (control run); pose and view not compared'}}


def scenario_core_trace():
    """Diagnostic (no pass/fail): the core scenario unchanged, plus every character tracked every frame from frame 1
    with exact values (bit patterns of the actor / mesh transforms and velocity, world time and delta; 64-bit hashes of
    the bone-space and component-space pose, the animation curves and the rigid bodies) and the ALS state properties,
    to locate the first frame two runs differ (core FAIL of 2026-10-03)."""
    scen = scenario_core()
    scen['steps'] = [{'frame': 1, 'op': 'track', 'until': scen['end_frame'], 'props': STATE_PROPS, 'exact': True}] + scen['steps']
    return scen


def scenario_core_trace_bodies():
    """Diagnostic: core_trace plus every rigid body's transform and velocities per frame (which body differs when only the
    bodies hash differs)."""
    scen = scenario_core_trace()
    scen['steps'][0] = dict(scen['steps'][0], bodies=True)
    return scen


def scenario_input_isolation():
    """Harness check (2026-10-04): mouse-axis events pushed through the play world's viewport client (the path real
    mouse input takes) must not change the player's control rotation while a timeline runs."""
    steps = [{'frame': 1, 'op': 'track', 'until': 120, 'props': []}]
    for f in range(30, 60):
        steps.append({'frame': f, 'world': 0, 'op': 'viewport_axis', 'key': 'MouseX', 'delta': 5.0})
    return {'map': '/ALS/ALSExtras/Levels/L_Als_Playground', 'net_mode': 'Standalone', 'clients': 1,
            'end_frame': 120, 'steps': steps}


def scenario_input_isolation_control():
    """Negative control of the isolation check: the same events with viewport input allowed must change the control
    rotation (otherwise the check could not detect a missing isolation)."""
    return dict(scenario_input_isolation(), allow_viewport_input=True)


def isolation_verdict(isolated, control):
    """PASS when the control rotation stayed constant with isolation and changed in the negative control."""
    def changed(result):
        crs = [t['cr'] for t in result.get('track') or [] if t.get('local') and t['w'] == 0 and 'cr' in t]
        return len(crs) > 1 and len(set(crs)) > 1, len(crs)
    iso_changed, n_iso = changed(isolated)
    ctl_changed, n_ctl = changed(control)
    if n_iso < 2 or n_ctl < 2:
        return 'NOT ASSESSED', 'no control rotation recorded'
    if ctl_changed and not iso_changed:
        return 'PASS', 'control rotation unchanged with isolation; changed in the negative control'
    if not ctl_changed:
        return 'NOT ASSESSED', 'the negative control did not change the control rotation: the check cannot detect missing isolation'
    return 'FAIL', 'control rotation changed with isolation on'


def scenario_core_trace_steps():
    """Core protocol v2: core_trace_bodies plus the per-physics-step record of the kinematic targets sent to physics and
    the pose at each step (bridge track option "steps")."""
    scen = scenario_core_trace_bodies()
    scen['steps'][0] = dict(scen['steps'][0], steps=True)
    return scen


def scenario_core_trace_seeded():
    """Diagnostic: core_trace with the engine's random generators reseeded every frame (timeline rng_seed): tests whether
    the sprint camera shake's random initial phase (FWaveOscillator, FMath::FRand) is the first divergence."""
    return dict(scenario_core_trace(), rng_seed=20261003)


PLATFORM_MESH = [{'class_contains': 'StaticMeshComponent', 'props': ['RelativeLocation', 'RelativeRotation']}]
PLATFORMS = ['BP_SimpleMovingObject', 'BP_SimpleMovingObject2', 'BP_SimpleRotatingObject_2']


def scenario_playground():
    """L_Als_Playground, standalone: foot IK on the landscape slope, moving/rotating platforms, AI characters wandering.
    The platforms move their mesh component (B_Als_MovingObject: SetWorldLocation along its spline; B_Als_RotatingObject:
    SetRelativeRotation), not the actor, so the mesh components are observed; the scenario also requires that they
    actually move on both sides (2026-10-02: observing the actors had compared two motionless values)."""
    steps = [{'frame': 1, 'op': 'respawn_players'},
             observe(0, 'ai_start', target='characters', bones=False),
             {'frame': 10, 'op': 'teleport', 'location': [0.0, 2000.0, 300.0], 'yaw': 90},
             {'frame': 11, 'op': 'control_rotation', 'pitch': 0, 'yaw': 90},
             observe(240, 'landscape_idle'),
             {'frame': 250, 'op': 'teleport', 'location': [-600.0, 2600.0, 300.0], 'yaw': 0},
             observe(420, 'landscape_idle_2'),
             observe(900, 'ai_later', target='characters', bones=False)]
    # AI positions every 150 frames: an AI walks to a random point, waits 4 s (BT_Als) and walks on, so its net
    # displacement between two observations can be near zero by chance; "moved" is the largest distance from its
    # start position over these observations.
    steps += [observe(f, f'ai_{f:03d}', target='characters', bones=False) for f in (150, 300, 450, 600, 750)]
    for f in (5, 60, 120, 240, 480):
        for actor in PLATFORMS:
            steps.append(observe(f, f'platform_{f:03d}', target=f'actor:{actor}', bones=False, extra={'components': PLATFORM_MESH}))
    return {'map': '/ALS/ALSExtras/Levels/L_Als_Playground', 'net_mode': 'Standalone', 'clients': 1, 'end_frame': 901,
            'steps': steps,
            # The level's ambient sound (reconstructed MS_Als_Background) is compared; footsteps here include the AI
            # characters', whose timing follows their random destinations, so footsteps are compared in locomotion,
            # transitions, core and multiplayer instead.
            'audio_sounds': ['MS_Als_Background'],
            'require_sounds': [{'sound': 'MS_Als_Background', 'min': 1}],
            # AI destinations are random (BTT_Als_GetRandomLocationInRadius): compared by behaviour, not by position.
            'behavioural': {'labels': ['ai_start', 'ai_later', 'ai_150', 'ai_300', 'ai_450', 'ai_600', 'ai_750'],
                            'expect': [{'kind': 'moved', 'from': 'ai_start', 'to': 'ai_later', 'via': ['ai_150', 'ai_300', 'ai_450', 'ai_600', 'ai_750'],
                                        'class_contains': 'AICharacter', 'min_cm': 50.0}] +
                                      [{'kind': 'component_changed', 'actor': a, 'prop': prop, 'from': 'platform_005', 'to': 'platform_120', 'min': 1.0}
                                       for a, prop in (('BP_SimpleMovingObject', 'RelativeLocation'), ('BP_SimpleMovingObject2', 'RelativeLocation'),
                                                       ('BP_SimpleRotatingObject_2', 'RelativeRotation'))]}}


def scenario_multiplayer():
    """L_Als_Grid, listen server + 1 client: actions by one player are seen by the other (state replication)."""
    steps = [{'frame': 1, 'world': 0, 'op': 'respawn_players'},
             observe(0, 'mp_spawn_server', world=0, target='characters', bones=False),
             observe(0, 'mp_spawn_client', world=1, target='characters', bones=False),
             press(30, IAX + 'IA_Als_OverlayModeMenu', frames=40, value=[1.0], world=0),
             press(40, IAX + 'IA_Als_NextOverlayMode', world=0),
             press(50, IAX + 'IA_Als_NextOverlayMode', world=0),
             observe(150, 'mp_server_overlay_on_client', world=1, target='characters', bones=False),
             press(160, IA + 'IA_Als_Crouch', world=1),
             observe(280, 'mp_client_stance_on_server', world=0, target='characters', bones=False),
             press(281, IA + 'IA_Als_Crouch', world=1),
             press(400, IA + 'IA_Als_Roll', world=1),
             observe(415, 'mp_client_roll_on_server', world=0, target='characters', bones=False),
             observe(415, 'mp_client_roll_on_client', world=1, target='characters', bones=False),
             press(600, IA + 'IA_Als_Ragdoll', world=0),
             observe(640, 'mp_server_ragdoll_on_client', world=1, target='characters', bones=False),
             press(800, IA + 'IA_Als_Ragdoll', world=0),
             observe(815, 'mp_server_getup_on_client', world=1, target='characters', bones=False),
             observe(1100, 'mp_end_server', world=0, target='characters', bones=False),
             observe(1100, 'mp_end_client', world=1, target='characters', bones=False),
             # Movement seen through each network role: the listen server's character moves (simulated proxy on the
             # client), then the client's character moves (autonomous proxy on the client, server-authoritative copy on
             # the server); poses, curves and blend space players are compared on every role.
             {'frame': 1110, 'world': 0, 'op': 'control_rotation', 'pitch': 0, 'yaw': 0},
             press(1111, IA + 'IA_Als_Move', frames=120, value=[0.0, 1.0], world=0),
             observe(1200, 'mp_server_moving_on_server', world=0, target='characters'),
             observe(1200, 'mp_server_moving_on_client', world=1, target='characters'),
             {'frame': 1300, 'world': 1, 'op': 'control_rotation', 'pitch': 0, 'yaw': 90},
             press(1301, IA + 'IA_Als_Move', frames=120, value=[0.0, 1.0], world=1),
             observe(1390, 'mp_client_moving_on_client', world=1, target='characters'),
             observe(1390, 'mp_client_moving_on_server', world=0, target='characters')]
    return {'map': '/ALS/ALSExtras/Levels/L_Als_Grid', 'net_mode': 'ListenServer', 'clients': 2, 'end_frame': 1501, 'steps': steps,
            # Physics (ragdoll) positions on the client follow network smoothing; states are compared exactly, locations loosely.
            'location_tolerance': 25.0,
            # world 0 = listen server, world 1 = client: every role must have been observed on both sides.
            'require_roles': [[0, 'ROLE_Authority', True], [0, 'ROLE_Authority', False],
                              [1, 'ROLE_AutonomousProxy', True], [1, 'ROLE_SimulatedProxy', False]]}


ANIM_STATE = ['Settings', 'LocomotionMode', 'Gait', 'Stance', 'OverlayMode', 'GroundedEntryMode', 'LayeringState', 'PoseState',
              'ViewState', 'SpineState', 'HeadState', 'LocomotionState', 'LeanState', 'GroundedState', 'StandingState',
              'CrouchingState', 'FeetState', 'TransitionsState', 'DynamicTransitionsState', 'RotateInPlaceState',
              'TurnInPlaceState']


def scenario_diverge():
    """Diagnostic: idle after a respawn, every 5 frames, full pose + every ALS animation state struct, to find the first
    frame and the first value at which two projects diverge."""
    steps = [{'frame': 1, 'op': 'respawn_players'}]
    for f in range(2, 152, 5):
        steps.append(observe(f, f'diverge_{f:03d}', extra={'anim_props': ANIM_STATE}))
    return {'map': '/ALS/ALSExtras/Levels/L_Als_Grid', 'net_mode': 'Standalone', 'clients': 1, 'end_frame': 152, 'steps': steps}


def scenario_curves():
    """Diagnostic: run forward and dump every curve of every anim instance (main + linked layers), to find where in the
    layer chain a curve stops being produced."""
    steps = [{'frame': 1, 'op': 'respawn_players'}, press(10, IA + 'IA_Als_Move', frames=150, value=[0.0, 1.0])]
    for f in (5, 100, 150):
        steps.append(observe(f, f'curves_{f:03d}', extra={'all_curves': True}))
    return {'map': '/ALS/ALSExtras/Levels/L_Als_Grid', 'net_mode': 'Standalone', 'clients': 1, 'end_frame': 152, 'steps': steps}


def scenario_mp_diag():
    """Diagnostic (no pass/fail of its own): the multiplayer timeline, observing the client's character on the listen
    server every 5 frames from the start of its movement, with the mesh's animation tick settings."""
    base = scenario_multiplayer()
    steps = [s for s in base['steps'] if not (s.get('op') == 'observe')]
    mesh = [{'class_contains': 'SkeletalMeshComponent', 'props': ['VisibilityBasedAnimTickOption', 'bOnlyAllowAutonomousTickPose',
             'bEnableUpdateRateOptimizations', 'bNoSkeletonUpdate', 'bPauseAnims', 'GlobalAnimRateScale']}]
    for f in range(1295, 1400, 5):
        steps.append(observe(f, f'diag_{f}', world=0, target='characters', extra={'components': mesh + CAMERA}))
    for f in (1100, 1200, 1295):
        steps.append(observe(f, f'diag_client_{f}', world=1, target='characters'))
    return dict(base, steps=steps, end_frame=1401, require_roles=[])


def scenario_mp_ragdoll_diag():
    """Diagnostic (no pass/fail of its own): the multiplayer timeline up to the end observation, observing every
    character on the listen server every 5 frames from the ragdoll input (600) to frame 1100, with the ALS animation
    state structs, to find the first frame at which the host's post-ragdoll outcome differs between the projects."""
    base = scenario_multiplayer()
    steps = [s for s in base['steps'] if s.get('op') != 'observe' and s.get('frame', 0) < 1100]
    for f in range(595, 1101, 5):
        steps.append(observe(f, f'rd_{f:04d}', world=0, target='characters', bones=False, extra={'anim_props': ANIM_STATE}))
    return dict(base, steps=steps, end_frame=1101, require_roles=[])


def scenario_ragdoll_contact(on_box, every_frame=False, console=None, deterministic=False, mesh_props=None):
    """Diagnostic: standalone ragdoll straight after a respawn, full poses every 5 frames, on the L_Als_Grid floor or on
    an engine box placed over it (bisects a ragdoll divergence into floor contact vs. character/physics setup)."""
    steps = [{'frame': 1, 'op': 'respawn_players'}]
    if on_box:
        steps.append({'frame': 5, 'op': 'spawn_box', 'name': 'ALSR_RagdollBox', 'location': [0.0, 0.0, 50.0],
                      'size': [600.0, 600.0, 100.0]})
        steps.append({'frame': 6, 'op': 'teleport', 'location': [0.0, 0.0, 192.0], 'yaw': 0})
    steps.append({'frame': 7, 'op': 'control_rotation', 'pitch': 0, 'yaw': 0})
    steps.append(press(60, IA + 'IA_Als_Ragdoll'))
    if every_frame:
        steps += [{'frame': 59, 'op': 'physics_inventory', 'label': 'inventory_059'},
                  {'frame': 72, 'op': 'physics_inventory', 'label': 'inventory_072'}]
    if console:
        steps.append({'frame': 61, 'op': 'console', 'command': console})
    if mesh_props:
        steps.append({'frame': 61, 'op': 'set_mesh_props', 'target': 'player', 'props': mesh_props})
    frames = range(58, 81) if every_frame else range(55, 201, 5)
    if deterministic:
        # Chaos's deterministic mode for this run only; restored at the last frame (the cvar is process-wide).
        steps.append({'frame': 1, 'op': 'console', 'command': 'p.Chaos.Solver.Deterministic 1'})
        steps.append({'frame': frames[-1], 'op': 'console', 'command': 'p.Chaos.Solver.Deterministic 0'})
        steps.append({'frame': frames[-1], 'op': 'console', 'command': 'p.Chaos.Solver.Deterministic -1'})
    for f in frames:
        steps.append(observe(f, f'rc_{f:03d}', extra=dict({'anim_props': ANIM_STATE}, **({'bodies_exact': True, 'pose_exact': True} if every_frame else {}))))
    return {'map': '/ALS/ALSExtras/Levels/L_Als_Grid', 'net_mode': 'Standalone', 'clients': 1, 'end_frame': frames[-1] + 1,
            'steps': steps}


def scenario_cube_drop():
    """Diagnostic: two engine cubes dropped onto the L_Als_Grid floor, the second onto the edge of the first (box-box and
    box-floor contacts, no ALS content in the bodies); full-precision body states every frame."""
    steps = [{'frame': 1, 'op': 'respawn_players'},
             {'frame': 2, 'op': 'spawn_box', 'name': 'ALSR_DropA', 'location': [500.0, 500.0, 200.0], 'size': [50.0, 50.0, 50.0], 'simulate': True},
             {'frame': 2, 'op': 'spawn_box', 'name': 'ALSR_DropB', 'location': [530.0, 515.0, 320.0], 'size': [50.0, 50.0, 50.0], 'simulate': True}]
    for f in range(3, 121):
        for name in ('ALSR_DropA', 'ALSR_DropB'):
            steps.append({'frame': f, 'world': 0, 'op': 'observe', 'label': f'cube_{f:03d}', 'target': 'actor:' + name, 'bodies_exact': True})
    return {'map': '/ALS/ALSExtras/Levels/L_Als_Grid', 'net_mode': 'Standalone', 'clients': 1, 'end_frame': 121, 'steps': steps}


def scenario_pose_exact():
    """Diagnostic: the animation output pose at full precision while idle and walking on L_Als_Grid (foot IK active, no
    physics in the loop), to find bit-level pose differences the 1e-6-rounded pose comparison cannot show."""
    steps = [{'frame': 1, 'op': 'respawn_players'}, {'frame': 2, 'op': 'control_rotation', 'pitch': 0, 'yaw': 0},
             press(61, IA + 'IA_Als_Move', frames=60, value=[0.0, 1.0])]
    for f in list(range(5, 61, 5)) + list(range(65, 121, 5)):
        steps.append(observe(f, f'px_{f:03d}', extra={'pose_exact': True, 'anim_props': ANIM_STATE}))
    return {'map': '/ALS/ALSExtras/Levels/L_Als_Grid', 'net_mode': 'Standalone', 'clients': 1, 'end_frame': 121, 'steps': steps}


def scenario_mp_ragdoll_bones():
    """Diagnostic: the multiplayer timeline up to the host's ragdoll, with full poses of both characters on the server
    just before and during the first frames of the ragdoll, to tell an animated start-pose difference from a physics
    divergence."""
    base = scenario_multiplayer()
    steps = [s for s in base['steps'] if s.get('op') != 'observe' and s.get('frame', 0) < 641]
    for f in (560, 590, 599, 600, 601, 602, 603, 605, 610, 615, 620, 630, 640):
        steps.append(observe(f, f'rb_{f:04d}', world=0, target='characters', extra={'anim_props': ANIM_STATE}))
    return dict(base, steps=steps, end_frame=641, require_roles=[])


# First render of a respawned character (diagnostic batches F1, F2, 2026-10-04): ALS's layering curves (and every
# visibility-gated animation value) start on the frame on which the new mesh is first rendered, and that frame is the
# outcome of a game-thread / render-thread race that harness 2 does not control: frame respawn + 3 or respawn + 4 in
# every one of 160 traced runs, in both projects (frames up to respawn + 2 never rendered). A character observation
# between respawn + 3 and respawn + 7 (the observed range with a margin) would read the race, not the reconstruction;
# `RenderRaceGate` keeps every scenario out of it.
RENDER_RACE_WINDOW = (3, 7)


def scenario_footsteps():
    """L_Als_Grid, standalone: the footstep effects (sound = reconstructed MetaSound MS_Als_Footstep with its FootstepType
    parameter, decal) of run, walk and crouch walk. The pinned grid floor ignores the Visibility channel, so ALS's
    footstep trace (Visibility) finds no surface there and no footstep is spawned in either project; a plate that blocks
    Visibility is spawned 1 cm below the floor surface (the character still stands on the floor, the trace hits the
    plate). The AI-free level makes every footstep the player's, so events are compared one by one. The spawned state
    is observed at frame 9, after the first-render race window (RENDER_RACE_WINDOW; frame 4 until revision R5)."""
    steps = [{'frame': 1, 'op': 'respawn_players'},
             {'frame': 2, 'op': 'spawn_box', 'name': 'ALSR_FootstepPlate', 'location': [0.0, 0.0, -6.0],
              'size': [6000.0, 6000.0, 10.0]},
             {'frame': 3, 'op': 'control_rotation', 'pitch': 0, 'yaw': 0},
             observe(9, 'spawn', bones=False)]
    f = 10
    steps.append(press(f, IA + 'IA_Als_Move', frames=150, value=[0.0, 1.0]))  # run forward
    steps.append(observe(f + 150, 'run_end', bones=False))
    f += 180
    steps.append(press(f, IA + 'IA_Als_Walk'))                                 # walk toggle
    steps.append(press(f + 5, IA + 'IA_Als_Move', frames=150, value=[1.0, 0.0]))
    steps.append(observe(f + 155, 'walk_end', bones=False))
    f += 185
    steps.append(press(f, IA + 'IA_Als_Walk'))
    steps.append(press(f + 5, IA + 'IA_Als_Crouch'))                           # crouch walk
    steps.append(press(f + 30, IA + 'IA_Als_Move', frames=150, value=[0.0, -1.0]))
    steps.append(observe(f + 180, 'crouch_end', bones=False))
    f += 210
    return {'map': '/ALS/ALSExtras/Levels/L_Als_Grid', 'net_mode': 'Standalone', 'clients': 1, 'end_frame': f + 1,
            'steps': steps, 'require_sounds': [{'sound': 'MS_Als_Footstep', 'min': 10}], 'require_decals': 10}


SCENARIOS = {'input_isolation': scenario_input_isolation, 'input_isolation_control': scenario_input_isolation_control, 'core_trace': scenario_core_trace, 'core_trace_bodies': scenario_core_trace_bodies, 'core_trace_steps': scenario_core_trace_steps, 'core_trace_seeded': scenario_core_trace_seeded, 'diverge': scenario_diverge, 'footsteps': scenario_footsteps, 'curves': scenario_curves, 'core': scenario_core, 'locomotion': scenario_locomotion,
             'transitions': scenario_transitions, 'playground': scenario_playground, 'multiplayer': scenario_multiplayer,
             'mp_diag': scenario_mp_diag, 'mp_ragdoll_diag': scenario_mp_ragdoll_diag,
             'mp_ragdoll_bones': scenario_mp_ragdoll_bones,
             'ragdoll_floor': lambda: scenario_ragdoll_contact(False),
             'ragdoll_box': lambda: scenario_ragdoll_contact(True),
             'ragdoll_frames': lambda: scenario_ragdoll_contact(False, every_frame=True),
             'ragdoll_frames_det': lambda: scenario_ragdoll_contact(False, every_frame=True, deterministic=True),
             'cube_drop': scenario_cube_drop,
             'pose_exact': scenario_pose_exact,
             'ragdoll_det': lambda: scenario_ragdoll_contact(False, deterministic=True),
             'ragdoll_frozen_targets': lambda: scenario_ragdoll_contact(False, every_frame=True, mesh_props={'bUpdateJointsFromAnimation': 'False'}),
             'ragdoll_frozen_long': lambda: scenario_ragdoll_contact(False, mesh_props={'bUpdateJointsFromAnimation': 'False'})}


def timeline_for(scen, path=lambda p: p):
    """The bridge timeline (RunTimeline) of a scenario; path maps reference content paths to the side's (Side.path)."""
    # Rendering cost only (the simulation does not depend on resolution); keeps fixed-step runs fast.
    render = [{'frame': 0, 'world': w, 'op': 'console', 'command': 'r.ScreenPercentage 25'} for w in range(scen['clients'])]
    timeline = {'end_frame': scen['end_frame'],
                'steps': render + [dict(s, **{k: path(s[k]) for k in ('action', 'class') if k in s}) for s in scen['steps']]}
    if scen.get('harness', 1) >= 2:
        # Harness 2 (2026-10-03, core FAIL diagnosis): frames are world ticks (an engine iteration in which the play
        # world did not tick is skipped and counted), and the engine's random generators are reseeded every frame,
        # identically for both projects (the sprint camera shake's FWaveOscillator draws its initial phase with
        # FMath::FRand). Scenarios without a harness marker (the frozen D-12 v1 protocol) keep harness 1.
        timeline['count_world_ticks'] = True
        timeline['rng_seed'] = scen.get('rng_seed', DEFAULT_RNG_SEED)
    elif 'rng_seed' in scen:
        timeline['rng_seed'] = scen['rng_seed']
    if scen.get('harness', 1) >= 3:
        # Harness 3: characters count as rendered from the first frame and from a respawn (bridge "render_ready").
        timeline['render_ready'] = True
    if scen.get('harness', 1) >= 4:
        # Harness 4: animation evaluated on the game thread while the timeline runs (bridge "game_thread_anim").
        timeline['game_thread_anim'] = True
    if scen.get('allow_viewport_input'):
        timeline['allow_viewport_input'] = True   # the input-isolation check's negative control only
    if scen.get('pace_hz'):
        timeline['pace_hz'] = scen['pace_hz']     # real-time pacing (D-12 protocol v3)
    return timeline


def external_input_issues(result, scen):
    """Issues for a run whose local player's control rotation changed without a timeline step that explains it (core
    batch C1, 2026-10-04: real mouse input over an exposed editor window turned the view). Uses the bridge's per-frame
    `cr` (control rotation bit patterns). Explaining steps, per world (default 0): `control_rotation` and
    `respawn_players` at frames F-3..F, and look actions held over F (their frames plus 3)."""
    allowed = {}
    for st in scen.get('steps') or []:
        w = st.get('world', 0)
        if st.get('op') in ('control_rotation', 'respawn_players'):
            allowed.setdefault(w, []).append((st['frame'], st['frame'] + 3))
        elif 'Look' in str(st.get('action', '')):
            allowed.setdefault(w, []).append((st['frame'], st['frame'] + st.get('frames', 1) + 3))
    last = {}
    for t in sorted((t for t in result.get('track') or [] if t.get('local') and 'cr' in t), key=lambda t: t['f']):
        key = (t['w'], t.get('a'))
        if key in last and t['cr'] != last[key] and \
                not any(lo <= t['f'] <= hi for lo, hi in allowed.get(t['w'], [])):
            return [f"control rotation of the local player in world {t['w']} changed at frame {t['f']} without a "
                    f"timeline step that explains it (input from outside the timeline)"]
        last[key] = t['cr']
    return []


class Side:
    def __init__(self, name, port, mapping, out_dir):
        self.name, self.port, self.mapping, self.out = name, port, mapping, out_dir
        self.mcp = Mcp(port=port, log_dir=os.path.join(out_dir, f'mcp.{name}'))

    def path(self, p):
        if not isinstance(p, str):
            return p
        return self.mapping.get(p.split('.')[0], p.split('.')[0]) if p.startswith('/ALS/') else p

    def run(self, scen):
        timeline = timeline_for(scen, self.path)
        tl = os.path.join(self.out, f'timeline.{self.name}.json')
        res = os.path.join(self.out, f'result.{self.name}.json')
        json.dump(timeline, open(tl, 'w', encoding='utf-8'), indent=1)
        # Network emulation (deviation D-12 protocol): set for this session only, always reset afterwards.
        emu = scen.get('net_emulation') or {}
        r = self.mcp.bridge(RT, 'SetNetworkEmulation', {'bEnabled': bool(emu), 'minLatencyMs': int(emu.get('min_latency_ms', 0)),
                                                        'maxLatencyMs': int(emu.get('max_latency_ms', 0)),
                                                        'packetLossPercent': int(emu.get('loss_percent', 0)),
                                                        'target': emu.get('target', 'Any')})
        if emu and r.get('Status') != 'PASS':
            return {'issues': [f'SetNetworkEmulation: {r.get("Issues")}'], 'records': []}
        r = self.mcp.bridge(RT, 'StartPlaySession', {'mapPath': self.path(scen['map']), 'netMode': scen['net_mode'],
                                                     'numClients': scen['clients'], 'bFixedTimeStep': True})
        if r.get('Status') != 'PASS':
            return {'issues': [f'StartPlaySession: {r.get("Issues")}'], 'records': []}
        r = self.mcp.bridge(RT, 'RunTimeline', {'timelineFile': tl.replace(os.sep, '/'), 'outputFile': res.replace(os.sep, '/')})
        if r.get('Status') != 'PASS':
            self.mcp.bridge(RT, 'StopPlaySession', {})
            return {'issues': [f'RunTimeline: {r.get("Issues")}'], 'records': []}
        deadline = time.time() + 1800
        while time.time() < deadline:
            st = self.mcp.bridge(RT, 'GetTimelineStatus', {}).get('Data') or {}
            if st.get('done'):
                break
            time.sleep(2)
        self.mcp.bridge(RT, 'StopPlaySession', {})
        if emu:
            self.mcp.bridge(RT, 'SetNetworkEmulation', {'bEnabled': False, 'minLatencyMs': 0, 'maxLatencyMs': 0, 'packetLossPercent': 0, 'target': 'Any'})
        time.sleep(3)
        if not os.path.exists(res):
            return {'issues': ['timeline did not finish within 30 minutes'], 'records': []}
        result = json.load(open(res, encoding='utf-8'))
        if not scen.get('allow_viewport_input'):
            if result.get('viewport_input_ignored') is not True:
                result.setdefault('issues', []).append('play session did not ignore viewport input (bridge without input isolation)')
            result.setdefault('issues', []).extend(external_input_issues(result, scen))
        return result


def angle_between(q1, q2):
    """Angle between two rotations given as (possibly rounded) quaternions; normalized first, so rounding of two equal
    rotations does not read as an angle."""
    n1 = math.sqrt(sum(a * a for a in q1)) or 1.0
    n2 = math.sqrt(sum(b * b for b in q2)) or 1.0
    d = abs(sum(a * b for a, b in zip(q1, q2))) / (n1 * n2)
    return math.degrees(2 * math.acos(min(1.0, d)))


DYNAMIC_MONTAGE = re.compile(r'^AnimMontage_\d+$')
PATH_RE = re.compile(r"/(?:ALS|Game/ALSR)/[A-Za-z0-9_/]*/([A-Za-z0-9_]+)\.\1(_C)?")


def unpath(text):
    """Asset references compared by asset name: the reference's /ALS/... and the target's /Game/ALSR/... paths."""
    return PATH_RE.sub(lambda m: m.group(1) + (m.group(2) or ''), text) if isinstance(text, str) else text


NUM_RE = re.compile(r'-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?')


def numbers_in(text):
    return [float(x) for x in NUM_RE.findall(text or '')]


def blend_key(p):
    return (p['instance'], p['node'])


def coverage(records):
    """Blend spaces that contributed to any observed pose, with the sample indices they weighted (> 0.01)."""
    out = {}
    for r in records:
        for p in (r.get('anim') or {}).get('blend_spaces') or []:
            entry = out.setdefault(p['blend_space'], set())
            entry.update(s['index'] for s in p['samples'] if s['weight'] > 0.01)
    return {k: sorted(v) for k, v in sorted(out.items())}


def roles(records):
    return sorted({(r['world'], r.get('local_role'), r.get('locally_controlled')) for r in records if r.get('local_role')})


def expectations(side, records, spec):
    """Behavioural expectations a side must meet on its own (used where exact equality is not defined)."""
    failures = []
    for e in spec.get('expect', []):
        if e['kind'] == 'component_changed':
            def value(label):
                rec = next((r for r in records if r['label'] == label and r['actor'] == e['actor']), None)
                comps = (rec or {}).get('components') or {}
                for c in comps.values():
                    if e['prop'] in (c.get('props') or {}):
                        return numbers_in(c['props'][e['prop']])
                return None
            a, b = value(e['from']), value(e['to'])
            change = max((abs(x - y) for x, y in zip(a, b)), default=None) if a and b else None
            if change is None or change < e['min']:
                failures.append(f"{side}: {e['actor']} {e['prop']} changed by {change} between {e['from']} and {e['to']} (expected >= {e['min']})")
        if e['kind'] == 'moved':
            start = {r['actor']: r for r in records if r['label'] == e['from'] and e['class_contains'] in r['class']}
            labels = list(e.get('via', [])) + [e['to']]
            if not start:
                failures.append(f"{side}: no {e['class_contains']} observed at {e['from']}")
            for actor, a in start.items():
                later = [r for r in records if r['label'] in labels and r['actor'] == actor]
                # the largest distance from the start position over the later observations (an AI that walked away
                # and came back has moved)
                moved = max((math.dist(a['location'], b['location']) for b in later), default=None)
                if moved is None or moved < e['min_cm']:
                    failures.append(f"{side}: {actor} moved at most {moved} cm from its position at {e['from']} up to "
                                    f"{e['to']} (expected >= {e['min_cm']})")
    return failures


def audio_events(result):
    """The bridge's audio log (every audio component a play world spawned, on its first frame): one comparable key per
    event, in spawn order per world, and its location."""
    events = []
    for e in result.get('audio') or []:
        params = sorted(unpath(p) for p in e.get('params') or [])
        key = (e.get('world'), e.get('frame'), unpath(e.get('sound', '')), e.get('owner'), e.get('attach'), tuple(params),
               e.get('playing'), e.get('playing_after_frames'), round(float(e.get('volume_multiplier', 0)), 4),
               round(float(e.get('pitch_multiplier', 0)), 4))
        events.append({'key': key, 'sound': unpath(e.get('sound', '')), 'location': numbers_in(e.get('location', '')),
                       'playing': e.get('playing'), 'playing_after': e.get('playing_after_frames')})
    events.sort(key=lambda x: (x['key'][0], x['key'][1]))
    return events


def compare_audio(out, ref, tgt, scen, tolerance):
    """Same sounds, in the same order per world, at the same frames, with the same parameters (FootstepType),
    multipliers, attachment and play state (when spawned and AudioRecheckFrames later); location within the location
    tolerance. Each side must also play the sounds the scenario requires (a vacuous log is not a pass)."""
    ra, ta = audio_events(ref), audio_events(tgt)
    only = scen.get('audio_sounds')  # scenario restriction, with its reason in the scenario
    if only:
        ra = [e for e in ra if any(s in e['sound'] for s in only)]
        ta = [e for e in ta if any(s in e['sound'] for s in only)]
    out['audio'] = {'reference': len(ra), 'target': len(ta), 'compared_sounds': only or 'all'}
    for i in range(max(len(ra), len(ta))):
        a = ra[i] if i < len(ra) else None
        b = ta[i] if i < len(ta) else None
        at = ('audio', i)
        if a is None or b is None:
            out['differences'].append({'at': at, 'what': 'audio event on one side only',
                                       'reference': a and list(a['key']), 'target': b and list(b['key'])})
            continue
        if a['key'] != b['key']:
            out['differences'].append({'at': at, 'what': 'audio event differs', 'reference': list(a['key']), 'target': list(b['key'])})
        if a['location'] and b['location']:
            moved = math.dist(a['location'][:3], b['location'][:3])
            if moved > tolerance:
                out['differences'].append({'at': at, 'what': f'audio location differs by {moved:.4f} cm'})
    # Footstep decals (FES_Als_Default's decal settings): same material at the same frames, location within tolerance.
    rd, td = sorted(ref.get('decals') or [], key=lambda x: (x.get('world'), x.get('frame'))), \
        sorted(tgt.get('decals') or [], key=lambda x: (x.get('world'), x.get('frame')))
    out['decals'] = {'reference': len(rd), 'target': len(td)}
    if scen.get('require_decals') is not None or scen.get('audio_sounds') is None:
        for i in range(max(len(rd), len(td))):
            a = rd[i] if i < len(rd) else None
            b = td[i] if i < len(td) else None
            at = ('decal', i)
            if a is None or b is None:
                out['differences'].append({'at': at, 'what': 'decal on one side only'})
                continue
            ka = (a.get('world'), a.get('frame'), unpath(a.get('material', '')))
            kb = (b.get('world'), b.get('frame'), unpath(b.get('material', '')))
            if ka != kb:
                out['differences'].append({'at': at, 'what': 'decal differs', 'reference': list(ka), 'target': list(kb)})
            la, lb = numbers_in(a.get('location', '')), numbers_in(b.get('location', ''))
            if la and lb and math.dist(la[:3], lb[:3]) > tolerance:
                out['differences'].append({'at': at, 'what': f'decal location differs by {math.dist(la[:3], lb[:3]):.4f} cm'})
    for side, decals in (('reference', rd), ('target', td)):
        if scen.get('require_decals') and len(decals) < scen['require_decals']:
            out['differences'].append({'at': 'coverage', 'what': f"{side}: {len(decals)} footstep decals (expected >= {scen['require_decals']})"})
    for side, events in (('reference', ra), ('target', ta)):
        for want in scen.get('require_sounds', []):
            played = sum(1 for e in events if want['sound'] in e['sound'] and e['playing'] and e['playing_after'] is not False)
            if played < want.get('min', 1):
                out['differences'].append({'at': 'coverage', 'what': f"{side}: {want['sound']} played {played} times "
                                                                     f"(expected >= {want.get('min', 1)}, still playing "
                                                                     f"{AUDIO_RECHECK} frames after it started)"})


AUDIO_RECHECK = 5  # ALSBridgePlaySession.cpp AudioRecheckFrames


def compare(ref, tgt, scen=None):
    """Observation-by-observation comparison keyed by (label, world, actor)."""
    scen = scen or {}
    # World-level diagnostic records (physics_inventory) are evidence only, not observations of an actor.
    ref = dict(ref, records=[r for r in ref['records'] if r.get('actor') != '<world>'])
    tgt = dict(tgt, records=[r for r in tgt['records'] if r.get('actor') != '<world>'])
    tolerance = scen.get('location_tolerance', LOCATION_TOLERANCE)
    behavioural = scen.get('behavioural') or {}
    out = {'differences': [], 'pose': {}, 'issues': {'reference': ref.get('issues', []), 'target': tgt.get('issues', [])}}
    metrics = {'observations': 0, 'pose_max_cm': 0.0, 'pose_max_deg': 0.0, 'curve_max_abs': 0.0, 'curve_max_by_name': {},
               'location_max_cm': 0.0, 'blend_position_max': 0.0, 'blend_weight_max': 0.0, 'camera_max': 0.0,
               'view_location_max_cm': 0.0, 'view_rotation_max_deg': 0.0}
    out['metrics'] = metrics
    out['blend_space_coverage'] = {'reference': coverage(ref['records']), 'target': coverage(tgt['records'])}
    for side in ('reference', 'target'):
        missing = [b for b in scen.get('require_blend_spaces', []) if b not in out['blend_space_coverage'][side]]
        if missing:
            out['differences'].append({'at': 'coverage', 'what': f'{side}: blend spaces never exercised: {missing}'})
    out['roles'] = {'reference': roles(ref['records']), 'target': roles(tgt['records'])}
    for want in scen.get('require_roles', []):
        for side in ('reference', 'target'):
            if tuple(want) not in out['roles'][side]:
                out['differences'].append({'at': 'coverage', 'what': f'{side}: network role never observed: {want}'})
    if behavioural:
        out['behaviour'] = {'reference': expectations('reference', ref['records'], behavioural),
                            'target': expectations('target', tgt['records'], behavioural)}
        for side in ('reference', 'target'):
            for failure in out['behaviour'][side]:
                out['differences'].append({'at': 'behaviour', 'what': failure})
        skip = set(behavioural.get('labels', []))
        ref = dict(ref, records=[r for r in ref['records'] if r['label'] not in skip])
        tgt = dict(tgt, records=[r for r in tgt['records'] if r['label'] not in skip])
    rmap = {(r['label'], r['world'], r['actor']): r for r in ref['records']}
    tmap = {(r['label'], r['world'], r['actor']): r for r in tgt['records']}
    for k in sorted(rmap.keys() | tmap.keys()):
        a, b = rmap.get(k), tmap.get(k)
        if a is None or b is None:
            out['differences'].append({'at': k, 'what': 'observation only on one side', 'reference': bool(a), 'target': bool(b)})
            continue
        for p in STATE_PROPS:
            if p in a['props'] and a['props'].get(p) != b['props'].get(p):
                out['differences'].append({'at': k, 'what': f'state {p}', 'reference': a['props'].get(p), 'target': b['props'].get(p)})
        for f in ('montage', 'montage_sequences'):
            va, vb = a.get('anim', {}).get(f), b.get('anim', {}).get(f)
            if f == 'montage' and isinstance(va, str) and isinstance(vb, str) and DYNAMIC_MONTAGE.match(va) and DYNAMIC_MONTAGE.match(vb):
                continue  # montages ALS creates at runtime are numbered per session; their sequences are compared
            if va != vb:
                out['differences'].append({'at': k, 'what': f'anim {f}', 'reference': a.get('anim', {}).get(f), 'target': b.get('anim', {}).get(f)})
        for f in ('linked_layers',):
            if a.get('anim', {}).get(f) != b.get('anim', {}).get(f):
                out['differences'].append({'at': k, 'what': f'anim {f}', 'reference': a.get('anim', {}).get(f), 'target': b.get('anim', {}).get(f)})
        metrics['observations'] += 1
        for f in ('local_role', 'remote_role', 'locally_controlled'):
            if f in a and a.get(f) != b.get(f):
                out['differences'].append({'at': k, 'what': f'net {f}', 'reference': a.get(f), 'target': b.get(f)})
        sw_a, sw_b = (a.get('anim') or {}).get('blend_space_sweep'), (b.get('anim') or {}).get('blend_space_sweep')
        if sw_a is not None or sw_b is not None:
            sw_a, sw_b = sw_a or {}, sw_b or {}
            out['blend_space_sweep'] = {'reference': sorted(sw_a), 'target': sorted(sw_b),
                                        'points': {n: len(v) for n, v in sorted(sw_a.items())}}
            for name in sorted(sw_a.keys() | sw_b.keys()):
                pa, pb = sw_a.get(name), sw_b.get(name)
                if pa is None or pb is None or len(pa) != len(pb):
                    out['differences'].append({'at': k, 'what': f'blend space sweep {name}: grid differs or missing on one side'})
                    continue
                for (xa, ya, wa), (xb, yb, wb) in zip(pa, pb):
                    da, db = {int(i): w for i, w in wa}, {int(i): w for i, w in wb}
                    if abs(xa - xb) > BLEND_TOLERANCE or abs(ya - yb) > BLEND_TOLERANCE or da.keys() != db.keys():
                        out['differences'].append({'at': k, 'what': f'blend space sweep {name} at ({xa}, {ya}): samples differ',
                                                   'reference': wa, 'target': wb})
                        continue
                    dw = max([abs(da[i] - db[i]) for i in da] or [0.0])
                    metrics['sweep_weight_max'] = max(metrics.get('sweep_weight_max', 0.0), dw)
                    metrics['sweep_points'] = metrics.get('sweep_points', 0) + 1
                    if dw > BLEND_TOLERANCE:
                        out['differences'].append({'at': k, 'what': f'blend space sweep {name} at ({xa}, {ya}): weights differ by {dw:.4f}',
                                                   'reference': wa, 'target': wb})
        bt_a, bt_b = (a.get('anim') or {}).get('baked_transitions'), (b.get('anim') or {}).get('baked_transitions')
        if bt_a is not None or bt_b is not None:
            if json.loads(unpath(json.dumps(bt_a))) != json.loads(unpath(json.dumps(bt_b))):
                out['differences'].append({'at': k, 'what': 'compiled state machine transitions differ'})
        ba = {blend_key(p): p for p in (a.get('anim') or {}).get('blend_spaces') or []}
        bb = {blend_key(p): p for p in (b.get('anim') or {}).get('blend_spaces') or []}
        for bk in sorted(ba.keys() | bb.keys()):
            pa, pb = ba.get(bk), bb.get(bk)
            if pa is None or pb is None:
                out['differences'].append({'at': k, 'what': f'blend space player {bk} active on one side only',
                                           'reference': pa and pa['blend_space'], 'target': pb and pb['blend_space']})
                continue
            dpos = max(abs(x - y) for x, y in zip(pa['position'], pb['position']))
            dw = abs(pa['weight'] - pb['weight'])
            sa = {s['index']: s for s in pa['samples']}
            sb = {s['index']: s for s in pb['samples']}
            if pa['blend_space'] != pb['blend_space'] or sa.keys() != sb.keys() \
                    or any(sa[i]['animation'] != sb[i]['animation'] for i in sa.keys() & sb.keys()):
                out['differences'].append({'at': k, 'what': f'blend space {bk} samples differ',
                                           'reference': [pa['blend_space'], pa['samples']], 'target': [pb['blend_space'], pb['samples']]})
            dsw = max([abs(sa[i]['weight'] - sb[i]['weight']) for i in sa.keys() & sb.keys()] or [0.0])
            metrics['blend_position_max'] = max(metrics['blend_position_max'], dpos)
            metrics['blend_weight_max'] = max(metrics['blend_weight_max'], dw, dsw)
            if dpos > BLEND_TOLERANCE or dw > BLEND_TOLERANCE or dsw > BLEND_TOLERANCE:
                out['differences'].append({'at': k, 'what': f'blend space {pa["blend_space"]} differs (position {dpos:.4f}, weight {dw:.4f}, sample weight {dsw:.4f})',
                                           'reference': [pa['position'], pa['samples']], 'target': [pb['position'], pb['samples']]})
        ca, cb = a.get('components') or {}, b.get('components') or {}
        for cn in sorted(ca.keys() | cb.keys()):
            xa, xb = ca.get(cn), cb.get(cn)
            if xa is None or xb is None:
                out['differences'].append({'at': k, 'what': f'component {cn} on one side only'})
                continue
            if xa.get('anim_class') != xb.get('anim_class'):
                out['differences'].append({'at': k, 'what': f'component {cn} anim class', 'reference': xa.get('anim_class'), 'target': xb.get('anim_class')})
            for pn, va in (xa.get('props') or {}).items():
                vb = (xb.get('props') or {}).get(pn)
                na, nb = numbers_in(unpath(va)), numbers_in(unpath(vb))
                if unpath(va) != unpath(vb) and (len(na) != len(nb) or not na or NUM_RE.sub('#', unpath(va)) != NUM_RE.sub('#', unpath(vb or ''))):
                    out['differences'].append({'at': k, 'what': f'component {cn}.{pn}', 'reference': va, 'target': vb})
                    continue
                d = max([abs(x - y) for x, y in zip(na, nb)] or [0.0])
                metrics['camera_max'] = max(metrics['camera_max'], d)
                if d > (POSE_TOLERANCE_DEG if 'Rotation' in pn else tolerance if 'Location' in pn else CURVE_TOLERANCE):
                    out['differences'].append({'at': k, 'what': f'component {cn}.{pn} differs by {d:.4f}', 'reference': va, 'target': vb})
            for cv, va in (xa.get('curves') or {}).items():
                vb = (xb.get('curves') or {}).get(cv)
                if vb is None or abs(va - vb) > CURVE_TOLERANCE:
                    out['differences'].append({'at': k, 'what': f'component {cn} curve {cv}', 'reference': va, 'target': vb})
        physics_driven = k[0] in (scen.get('pose_not_compared') or {}).get('labels', [])
        if (a.get('view') or b.get('view')) and not physics_driven:
            va, vb = a.get('view') or {}, b.get('view') or {}
            if not va or not vb:
                out['differences'].append({'at': k, 'what': 'player view on one side only'})
            else:
                dl = math.dist(va['location'], vb['location'])
                dr = max(abs((x - y + 180.0) % 360.0 - 180.0) for x, y in zip(va['rotation'], vb['rotation']))
                metrics['view_location_max_cm'] = max(metrics['view_location_max_cm'], dl)
                metrics['view_rotation_max_deg'] = max(metrics['view_rotation_max_deg'], dr)
                if dl > tolerance or dr > POSE_TOLERANCE_DEG or abs(va['fov'] - vb['fov']) > CURVE_TOLERANCE:
                    out['differences'].append({'at': k, 'what': f'player view differs (location {dl:.4f} cm, rotation {dr:.4f} deg)',
                                               'reference': va, 'target': vb})
        if a.get('simulating_physics') != b.get('simulating_physics'):
            out['differences'].append({'at': k, 'what': 'simulating physics', 'reference': a.get('simulating_physics'), 'target': b.get('simulating_physics')})
        if a.get('rotation') and b.get('rotation'):
            # Actor rotation (pitch, yaw, roll in degrees, wrapped): a rotating platform's state is its rotation.
            dr = max(abs((x - y + 180.0) % 360.0 - 180.0) for x, y in zip(a['rotation'], b['rotation']))
            metrics['rotation_max_deg'] = max(metrics.get('rotation_max_deg', 0.0), dr)
            if dr > POSE_TOLERANCE_DEG:
                out['differences'].append({'at': k, 'what': f'actor rotation differs by {dr:.4f} deg', 'reference': a['rotation'], 'target': b['rotation']})
        for f in ('location', 'velocity'):
            d = max(abs(x - y) for x, y in zip(a[f], b[f]))
            if f == 'location':
                metrics['location_max_cm'] = max(metrics['location_max_cm'], d)
            if d > tolerance:
                out['differences'].append({'at': k, 'what': f'{f} differs by {d:.3f}', 'reference': a[f], 'target': b[f]})
        for c, v in (a.get('anim', {}).get('curves') or {}).items():
            w = (b.get('anim', {}).get('curves') or {}).get(c)
            if w is not None:
                metrics['curve_max_abs'] = max(metrics['curve_max_abs'], abs(v - w))
                metrics['curve_max_by_name'][c] = max(metrics['curve_max_by_name'].get(c, 0.0), abs(v - w))
            if w is None or abs(v - w) > CURVE_TOLERANCE:
                out['differences'].append({'at': k, 'what': f'curve {c}', 'reference': v, 'target': w})
        if a.get('bones') and k[0] in (scen.get('pose_not_compared') or {}).get('labels', []):
            out.setdefault('pose_not_compared', []).append(k[0])
        elif a.get('bones'):
            worst_cm, worst_deg, worst_bone = 0.0, 0.0, None
            for bone, va in a['bones'].items():
                vb = (b.get('bones') or {}).get(bone)
                if vb is None:
                    out['differences'].append({'at': k, 'what': f'bone {bone} missing on target'})
                    continue
                cm = math.dist(va[:3], vb[:3])
                deg = angle_between(va[3:], vb[3:])
                if cm > worst_cm or deg > worst_deg:
                    worst_bone = bone
                worst_cm, worst_deg = max(worst_cm, cm), max(worst_deg, deg)
            out['pose'][k[0]] = {'bones': len(a['bones']), 'max_cm': round(worst_cm, 4), 'max_deg': round(worst_deg, 4), 'worst_bone': worst_bone}
            metrics['pose_max_cm'] = max(metrics['pose_max_cm'], worst_cm)
            metrics['pose_max_deg'] = max(metrics['pose_max_deg'], worst_deg)
            if worst_cm > POSE_TOLERANCE_CM or worst_deg > POSE_TOLERANCE_DEG:
                out['differences'].append({'at': k, 'what': f'pose differs (max {worst_cm:.3f} cm, {worst_deg:.3f} deg at {worst_bone})'})
    for side, swept in (('reference', (out.get('blend_space_sweep') or {}).get('reference', [])),
                        ('target', (out.get('blend_space_sweep') or {}).get('target', []))):
        missing = [b for b in scen.get('require_sweep', []) if b not in swept]
        if missing:
            out['differences'].append({'at': 'coverage', 'what': f'{side}: blend spaces not swept: {missing}'})
    compare_audio(out, ref, tgt, scen, tolerance)
    return out


def best_matches(refs, tgts, scen):
    """Each target run against every reference run; per target run the closest reference run (fewest differences, then
    smallest pose error); the worst of those pairs is the scenario's result (PASS only when every target run matches)."""
    matrix = [[compare(r, tg, scen) for r in refs] for tg in tgts]
    best = []
    for ti, row in enumerate(matrix):
        ri = min(range(len(row)), key=lambda i: (len(row[i]['differences']), row[i]['metrics']['pose_max_cm']))
        best.append((ti, ri, row[ri]))
    worst = max(best, key=lambda x: (len(x[2]['differences']), x[2]['metrics']['pose_max_cm']))
    return matrix, best, worst


NUMBER = re.compile(r'-?\d+(?:\.\d+)?')


def diff_kind(d):
    """(observation key, kind): the kind is the difference text without its numbers and without the worst bone's name
    (which bone differs most is itself part of the variation)."""
    at = tuple(d['at']) if isinstance(d['at'], (list, tuple)) else (d['at'],)
    return at, re.sub(r' at [^)]*\)$', ')', NUMBER.sub('#', str(d['what'])))


def diff_magnitude(d):
    """The size of a difference: the largest number in its text (cm, deg, weight), or |reference - target| for a value
    pair; 0 for a purely discrete difference."""
    nums = [abs(float(x)) for x in NUMBER.findall(str(d['what']))]
    if isinstance(d.get('reference'), (int, float)) and isinstance(d.get('target'), (int, float)):
        nums.append(abs(d['reference'] - d['target']))
    return max(nums) if nums else 0.0


def envelope(ref_runs, tgt_runs, scen):
    """For scenarios a project does not reproduce exactly from run to run (Chaos physics, network timing): the
    reference's own run-to-run variation, per observation and kind of difference, is the envelope. Each target run is
    matched to its closest reference run; every difference left must be of a kind the reference shows at the same
    observation between two of its own runs, and no larger. Discrete differences (state, montage, a blend player active
    on one side only) are accepted only where the reference itself shows them."""
    env = {}
    pairs = 0
    for a, b in itertools.combinations(ref_runs, 2):
        pairs += 1
        for d in compare(a, b, scen)['differences']:
            key = diff_kind(d)
            env[key] = max(env.get(key, 0.0), diff_magnitude(d))
    report = {'reference_runs': len(ref_runs), 'reference_pairs': pairs, 'target_runs': []}

    def excess(diffs):
        out = []
        for d in diffs:
            key = diff_kind(d)
            mag = diff_magnitude(d)
            if key not in env:
                out.append({'at': list(key[0]), 'what': d['what'], 'reason': 'the reference never differs from itself here'})
            elif mag > env[key] + 1e-9:
                out.append({'at': list(key[0]), 'what': d['what'], 'reason': f'exceeds the reference envelope {env[key]:.4f}',
                            'ratio': round(mag / env[key], 3) if env[key] else None})
        return out
    for ti, tgt in enumerate(tgt_runs):
        cands = [compare(r, tgt, scen) for r in ref_runs]
        # Per observation: the outcomes are discrete and independent per character and role (2026-10-02: the client's
        # character on the server took one of two phases, the server's character on the client another, in different
        # combinations from run to run), so each observation is matched against the reference runs separately.
        by_obs = {}
        for ri, c in enumerate(cands):
            for d in c['differences']:
                by_obs.setdefault(diff_kind(d)[0], {}).setdefault(ri, []).append(d)
        outside, chosen = [], {}
        for obs in sorted(by_obs, key=str):
            per_ref = [by_obs[obs].get(ri, []) for ri in range(len(cands))]
            best = min(range(len(cands)), key=lambda ri: (len(excess(per_ref[ri])), len(per_ref[ri])))
            chosen[str(obs)] = best + 1
            outside += excess(per_ref[best])
        report['target_runs'].append({'target_run': ti + 1, 'reference_run_per_observation': chosen, 'outside_envelope': outside})
    report['status'] = 'PASS' if all(not r['outside_envelope'] for r in report['target_runs']) else 'FAIL'
    report['envelope'] = [{'at': list(k[0]), 'kind': k[1], 'max': round(v, 4)} for k, v in sorted(env.items(), key=lambda x: str(x[0]))]
    return report


def outcome_classes(runs, scen):
    """Runs of one side grouped by equality (compare without differences)."""
    classes = []
    for i, r in enumerate(runs):
        for cls in classes:
            if not compare(runs[cls[0]], r, scen)['differences']:
                cls.append(i)
                break
        else:
            classes.append([i])
    return classes


def envelope_main():
    """py -3 runtime_tests.py --envelope <scenario> <run dir> [<run dir> ...]: pool the result.<side><n>.json files of a
    scenario from several runs (editor sessions) and evaluate the target against the reference's own variation."""
    i = sys.argv.index('--envelope')
    name, dirs = sys.argv[i + 1], sys.argv[i + 2:]
    scen = SCENARIOS[name]()
    refs, tgts, sources = [], [], {'reference': [], 'target': []}
    for d in dirs:
        for side, bucket in (('reference', refs), ('target', tgts)):
            for f in sorted(os.listdir(os.path.join(d, name))):
                if re.fullmatch(rf'result\.{side}\d*\.json', f):
                    bucket.append(json.load(open(os.path.join(d, name, f), encoding='utf-8')))
                    sources[side].append(os.path.join(d, name, f))
    report = envelope(refs, tgts, scen)
    report['sources'] = sources
    out = os.path.join(dirs[-1], name, 'envelope.json')
    json.dump(report, open(out, 'w', encoding='utf-8'), indent=1)
    print(name, 'envelope', report['status'], 'reference runs', report['reference_runs'], 'target runs', len(tgts),
          'outside:', sum(len(r['outside_envelope']) for r in report['target_runs']), out)
    for r in report['target_runs']:
        for o in r['outside_envelope'][:6]:
            print('  target run', r['target_run'], o)
    sys.exit(0 if report['status'] == 'PASS' else 1)


def pool_main():
    """py -3 runtime_tests.py --pool <scenario> <run dir> [<run dir> ...]: for scenarios a project reproduces exactly
    but lands, per editor session, on one of a few discrete outcomes (one-frame phase offsets, the head-pose outcome):
    pool the reference runs of several editor sessions; every target run (from every session) must equal, with no
    difference at all, at least one pooled reference run. Stricter than --envelope: no variation is accepted, only the
    choice of an outcome the reference itself produces."""
    i = sys.argv.index('--pool')
    name, dirs = sys.argv[i + 1], sys.argv[i + 2:]
    scen = SCENARIOS[name]()
    runs = {'reference': [], 'target': []}
    for d in dirs:
        for side in runs:
            for f in sorted(os.listdir(os.path.join(d, name))):
                if re.fullmatch(rf'result\.{side}\d*\.json', f):
                    runs[side].append((os.path.join(d, name, f), json.load(open(os.path.join(d, name, f), encoding='utf-8'))))
    report = {'scenario': name, 'sessions': dirs, 'reference_runs': [p for p, _ in runs['reference']], 'target_runs': []}
    for tp, tr in runs['target']:
        scores = []
        for rp, rr in runs['reference']:
            c = compare(rr, tr, scen)
            scores.append((len(c['differences']), c['metrics']['pose_max_cm'], rp))
        best = min(scores)
        report['target_runs'].append({'target_run': tp, 'best_reference_run': best[2], 'differences': best[0],
                                      'pose_max_cm': best[1], 'all': [s[:2] for s in scores]})
    report['status'] = 'PASS' if runs['target'] and runs['reference'] and all(r['differences'] == 0 for r in report['target_runs']) else 'FAIL'
    out = os.path.join(dirs[-1], name, 'pool.json')
    json.dump(report, open(out, 'w', encoding='utf-8'), indent=1)
    print(name, 'pool', report['status'], 'reference runs', len(runs['reference']), 'target runs', len(runs['target']),
          'worst', max((r['differences'] for r in report['target_runs']), default=None), out)
    sys.exit(0 if report['status'] == 'PASS' else 1)


# Harness 3 (2026-10-04, diagnostic batches F1-F4): harness 2 plus "render_ready" — every character counts as rendered
# from the timeline's first frame and from its respawn, so the render thread's first-render latency (frame 4 or 5 after a
# respawn, in either project) no longer decides when visibility-gated animation starts.
# Harness 4 (2026-10-05, diagnostic batch F5): harness 3 plus "game_thread_anim" — animation evaluated on the game thread
# while a timeline runs, so the kinematic targets a physics step receives no longer depend on when parallel animation
# evaluation finishes relative to the physics start.
HARNESS_VERSION = 4
DEFAULT_RNG_SEED = 20261003


def scenario_warmup():
    """Not compared. The first play session of an editor process draws the player one frame later than every later
    session (diagnostic 2026-10-03, D:/ALSRecon/evidence/runtime/diag_first_run_20261003: the mesh is first rendered
    on frame 5 instead of 4 on both sides); ALS evaluates the player's pose only once it has been rendered
    (VisibilityBasedAnimTickOption OnlyTickPoseWhenRendered), so that first session lands one frame out of phase. One
    discarded session per editor before the measured runs."""
    return {'map': '/ALS/ALSExtras/Levels/L_Als_Grid', 'net_mode': 'Standalone', 'clients': 1, 'end_frame': 30,
            'steps': [{'frame': 1, 'op': 'respawn_players'}]}


def warmup(root, ref_port, tgt_port, mapping, only_target, only_reference=False):
    """One discarded play session per editor (scenario_warmup); FAIL (and so a failed run) if either session had issues."""
    out = os.path.join(root, 'warmup')
    os.makedirs(out, exist_ok=True)
    scen = dict(scenario_warmup(), harness=HARNESS_VERSION)
    ref = {'issues': ['not run (--only-target)']} if only_target else Side('reference', ref_port, {}, out).run(scen)
    tgt = {'issues': ['not run (--only-reference)']} if only_reference else Side('target', tgt_port, mapping, out).run(scen)
    res = {'reference': ref.get('issues', []), 'target': tgt.get('issues', [])}
    res = {'status': 'PASS' if not any(i for k, v in res.items() for i in v if not (only_target and k == 'reference') and not (only_reference and k == 'target')) else 'FAIL', 'issues': res}
    print('warm-up session per editor (not compared):', res)
    return res


def isolation_main():
    """--isolation: the input-isolation check and its negative control on both editors; PASS per side only when the
    control rotation stayed constant with isolation and changed without it."""
    ref_port = int(sys.argv[sys.argv.index('--ref-port') + 1]) if '--ref-port' in sys.argv else 8011
    tgt_port = int(sys.argv[sys.argv.index('--tgt-port') + 1]) if '--tgt-port' in sys.argv else 8012
    mapping = {m['source']: m['target'] for m in json.load(open(os.path.join(PKG, 'spec', 'mapping.json'), encoding='utf-8'))['items']}
    root = next((a.split('=', 1)[1] for a in sys.argv if a.startswith('--root=')), None) or         os.path.join('D:/ALSRecon/evidence/runtime', time.strftime('%Y%m%dT%H%M%S'))
    out = os.path.join(root, 'input_isolation')
    os.makedirs(out, exist_ok=True)
    summary = {}
    for side, port, side_mapping in (('reference', ref_port, {}), ('target', tgt_port, mapping)):
        iso = Side(f'{side}.isolated', port, side_mapping, out).run(SCENARIOS['input_isolation']())
        ctl = Side(f'{side}.control', port, side_mapping, out).run(SCENARIOS['input_isolation_control']())
        verdict, why = isolation_verdict(iso, ctl)
        summary[side] = {'verdict': verdict, 'why': why, 'isolated_issues': iso.get('issues'), 'control_issues': ctl.get('issues')}
        print(side, verdict, why)
    json.dump(summary, open(os.path.join(out, 'isolation.json'), 'w', encoding='utf-8'), indent=1)
    print('input isolation:', 'PASS' if all(v['verdict'] == 'PASS' for v in summary.values()) else
          ('FAIL' if any(v['verdict'] == 'FAIL' for v in summary.values()) else 'NOT ASSESSED'), out)


def main():
    if '--isolation' in sys.argv:
        return isolation_main()
    if '--envelope' in sys.argv:
        return envelope_main()
    if '--pool' in sys.argv:
        return pool_main()
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    names = [a for a in args if a in SCENARIOS] or [n for n in SCENARIOS if n not in ('diverge', 'curves', 'mp_diag', 'core_trace', 'core_trace_bodies', 'core_trace_steps', 'core_trace_seeded', 'input_isolation', 'input_isolation_control')]
    ref_port = int(sys.argv[sys.argv.index('--ref-port') + 1]) if '--ref-port' in sys.argv else 8011
    tgt_port = int(sys.argv[sys.argv.index('--tgt-port') + 1]) if '--tgt-port' in sys.argv else 8012
    only_target = '--only-target' in sys.argv
    # --only-reference: diagnostic, the reference editor alone (e.g. to rule out effects of the two editors running at once).
    only_reference = '--only-reference' in sys.argv
    # --control: run each side twice and compare it with itself (determinism baseline: what differs between two runs of
    # the same project is not evidence about the reconstruction).
    control = '--control' in sys.argv
    mapping = {m['source']: m['target'] for m in json.load(open(os.path.join(PKG, 'spec', 'mapping.json'), encoding='utf-8'))['items']}
    # --root=<dir>: write this run somewhere else than the acceptance runtime evidence (diagnostic batches; two processes
    # started in the same second would otherwise share a directory).
    root = next((a.split('=', 1)[1] for a in sys.argv if a.startswith('--root=')), None) or \
        os.path.join('D:/ALSRecon/evidence/runtime', time.strftime('%Y%m%dT%H%M%S'))
    summary = {'warmup': warmup(root, ref_port, tgt_port, mapping, only_target, '--only-reference' in sys.argv)}
    if control:
        for name in names:
            scen = dict(SCENARIOS[name](), harness=HARNESS_VERSION)
            out = os.path.join(root, name + '.control')
            os.makedirs(out, exist_ok=True)

            def twice(side_name, port, side_mapping):
                first = Side(side_name + '1', port, side_mapping, out).run(scen)
                second = Side(side_name + '2', port, side_mapping, out).run(scen)
                return compare(first, second, scen)
            # One side after the other (harness 2; see the repeat path below).
            results = {'reference': twice('reference', ref_port, {}), 'target': twice('target', tgt_port, mapping)}
            json.dump(results, open(os.path.join(out, 'control.json'), 'w', encoding='utf-8'), indent=1)
            for side, res in results.items():
                worst = max(res['pose'].values(), key=lambda v: (v['max_cm'], v['max_deg'])) if res['pose'] else None
                summary[f'{name}.control.{side}'] = {'differences': len(res['differences']), 'worst_pose': worst}
                print(name, 'control', side, 'differences:', len(res['differences']), 'worst pose:', worst)
        json.dump(summary, open(os.path.join(root, 'summary.json'), 'w', encoding='utf-8'), indent=1)
        return
    # --repeat N: N runs per side. A project can take one of several discrete paths from run to run (2026-10-01:
    # locomotion produced two outcomes 0.27 cm apart in BOTH projects, and each target outcome equalled a reference
    # outcome to 3e-5 cm), so a target run passes when it matches one of the reference runs; the outcome classes of each
    # side and which reference outcomes the target reproduced are recorded.
    repeat = int(sys.argv[sys.argv.index('--repeat') + 1]) if '--repeat' in sys.argv else 1
    for name in names:
        scen = dict(SCENARIOS[name](), harness=HARNESS_VERSION)
        out = os.path.join(root, name)
        os.makedirs(out, exist_ok=True)
        before = tree_hash(REFERENCE_CONTENT)

        def runs(side_name, port, side_mapping):
            # The two editors are separate processes; with fixed time steps their results do not depend on load, so
            # both sides run at the same time (each side's runs one after the other).
            return [Side(side_name if repeat == 1 else f'{side_name}{i + 1}', port, side_mapping, out).run(scen) for i in range(repeat)]
        # Harness 2 runs the two sides one after the other: with both editors playing at once the target's physics
        # occasionally merged two frames of kinematic body motion into one step (velocity doubled, then zero) and play
        # worlds skipped ticks (core trace 2026-10-03, D:/ALSRecon/evidence/runtime/20261003T084543 vs the single-editor
        # runs 20261003T084855 / 20261003T085113, which are bit-identical including every rigid body).
        refs = [{'records': [], 'issues': ['not run (--only-target)']}] if only_target else runs('reference', ref_port, {})
        tgts = [{'records': [], 'issues': ['not run (--only-reference)']}] if only_reference else runs('target', tgt_port, mapping)
        after = tree_hash(REFERENCE_CONTENT)
        matrix, best, (worst_t, worst_r, result) = best_matches(refs, tgts, scen)
        result = dict(result)
        result['issues'] = {'reference': [i for r in refs for i in r.get('issues', [])],
                            'target': [i for tg in tgts for i in tg.get('issues', [])]}
        result['reference_content_unchanged'] = before == after
        result['reference_equals_pin'] = after == tree_hash(PIN_CONTENT)
        ref_classes, tgt_classes = outcome_classes(refs, scen), outcome_classes(tgts, scen)
        reproduced = sorted({next(n for n, cls in enumerate(ref_classes) if ri in cls) for _, ri, c in best if not c['differences']})
        result['runs'] = {'repeat': repeat, 'reported_pair': {'target_run': worst_t + 1, 'reference_run': worst_r + 1},
                          'best_reference_run_for_target_run': [ri + 1 for _, ri, _ in best],
                          'matrix_target_x_reference': [[{'differences': len(c['differences']), 'pose_max_cm': round(c['metrics']['pose_max_cm'], 5)}
                                                         for c in row] for row in matrix],
                          'outcome_classes': {'reference': [[i + 1 for i in c] for c in ref_classes],
                                              'target': [[i + 1 for i in c] for c in tgt_classes]},
                          'reference_outcomes_reproduced': [n + 1 for n in reproduced],
                          'reference_outcomes_not_seen_in_target_runs': [n + 1 for n in range(len(ref_classes)) if n not in reproduced]}
        json.dump(result, open(os.path.join(out, 'compare.json'), 'w', encoding='utf-8'), indent=1)
        status = 'PASS' if not result['differences'] and not result['issues']['reference'] and not result['issues']['target'] else 'FAIL'
        if only_target:
            status = 'NOT ASSESSED'
        summary[name] = {'status': status, 'differences': len(result['differences']), 'issues': result['issues'],
                         'metrics': result['metrics'], 'blend_space_coverage': result['blend_space_coverage'],
                         'roles': result['roles'], 'runs': result['runs'], 'out': out}
        print(name, status, 'differences:', len(result['differences']), 'issues:',
              len(result['issues']['reference']), '/', len(result['issues']['target']),
              f"(runs: {repeat}; outcome classes ref {result['runs']['outcome_classes']['reference']} tgt {result['runs']['outcome_classes']['target']})")
    json.dump(summary, open(os.path.join(root, 'summary.json'), 'w', encoding='utf-8'), indent=1)
    sys.exit(0 if all(s['status'] == 'PASS' for s in summary.values()) else 1)


if __name__ == '__main__':
    main()
