# Editing Blueprint logic over MCP — graphs, members, AnimBPs, proving it ran

How to add or change behaviour inside an existing Blueprint without leaving a mess: decide the
members first, write whole graphs, read back in the engine's vocabulary, change shared members
safely, and prove the logic actually ran. Tool mechanics for Epic's `BlueprintTools` (53 tools,
`write_graph_dsl`, the null-on-success trap, normalised read-back) are measured in
`ue-toolset-authoring` §2 / §2b — this file is the engine-side rulebook on top of them.

> **Provenance.** Ported from `ueboxai/uebox` `resources/skills/ue-blueprint-graph-editing`
> (+ `writing-graphs.md`, `node-types-and-traps.md`, `members-and-events.md`,
> `anim-blueprints.md`), Apache-2.0, commit `dc7d643`, merged 2026-10-21. Upstream drove the
> editor through its own declarative graph tool; its workflow is rewritten here for
> `BlueprintTools` and its engine findings kept. Not re-verified here.

## Two rules that decide whether this goes well

1. **Never build a graph one node at a time.** Decide the whole shape, then write it in one go —
   `BlueprintTools.write_graph_dsl` for K2 graphs (EventGraph, functions), or one
   `ProgrammaticToolset.execute_tool_script` batch of `create_node` / `connect_pins` /
   `set_pin_value`. Node-at-a-time costs a round trip per node and loses track of what's there.
   `write_graph_dsl` **fills** the graph — back up the current graph with `read_graph_dsl` before
   running it on a graph with content. Removing is the exception: `delete_node` / `break_pins` do
   one thing each. Lay the result out (`arrange_nodes`) when a graph was built across several calls.
2. **Never guess a function or pin name.** `find_node_types` / `get_node_type_pins` return exact
   names, types and directions without creating anything — look everything up before writing.
   Pure nodes (no exec pins) are wired by data only.

**Search range blind spot:** node discovery covers function libraries and the Blueprint's own parent
chain, not member functions of *other* classes. `TextBlock.SetText`, `ProgressBar.SetPercent`,
`StaticMeshComponent.SetStaticMesh` may come back as zero matches yet resolve when named by class.
"Don't invent names" doesn't mean "only use what search returned". And when search offers
`KismetSystemLibrary.SetXxxPropertyByName` instead, **don't take it** — those write the field by
reflection without notifying Slate: the value changes and the screen never repaints (the property
reads back correctly while the user stares at the old number).

Literals go into pin values — never create a variable to hold a constant. Variables used by get/set
nodes must exist first.

## Decide the members before writing the graph

| The ask sounds like | It needs |
|---|---|
| "让策划能调这个速度" | the variable made **instance editable** (`set_variable_instance_editable`) — new variables are not |
| "走进触发区就开门"、"点一下就捡起来"、"受击掉血" | a **component bound event** (`add_component_bound_event`; list the component's events first — `OnComponentBeginOverlap`, not `OnBeginOverlap`) — **never a distance check on Tick** |
| "门开了通知别的东西" | an **event dispatcher** (`add_event_dispatcher`); the sender broadcasts — never make the listener poll |
| "这个函数再加个参数" | `add_function_param` on the function graph; call sites keep the old pins until rewired |
| "这个 BP 应该继承 Character" | `set_parent`, then compile and fix what broke |
| replicate a variable | `set_variable_replication` (Replicated / RepNotify) |
| "按 E 交互" with the key unbound | bind the key first (in a Lyra project, through the input config and tags — `ue-lyra-input`), then the input event |

The first three change the graph's shape — settle them first.

- **Binding a component event twice** gives two bound events that both run.
- **Dispatchers:** broadcast = call-delegate node, subscribe = add-delegate (bind) node, unsubscribe =
  remove / clear-delegate. The editor titles them "Call On Door Opened" / "Bind Event to On Door
  Opened" — strings built from the property name, not functions in any table. The bind node's red
  **`Delegate`** pin takes a custom event's `OutputDelegate` with a matching signature (copy types and
  order from the dispatcher). A dispatcher on another class needs that actor wired into `Target`.
- **Python cannot subscribe to a Blueprint-declared dispatcher:** `bind_callable` fails with "Delegate
  wrapper proxy class is null" — the engine only generates Python proxies for C++-declared delegate
  signatures. To see a broadcast value, print it from inside the graph, wired **after** the producing
  node (wired before, it prints the previous run's value).
- **RepNotify** needs a function named exactly `OnRep_<Variable>`; create it or compilation fails.
  Leave replication off in single-player projects.
- **RPCs** are custom events with replication (Server / owning Client / Multicast, reliable only when
  replicated). A client's Server call is delivered only on an actor that client **owns** (its pawn,
  PlayerController, or something it owns) — not on a level actor.
- **Removing a variable or function** orphans every node that referenced it and can't be undone from
  script — compile afterwards and tell the user what broke.

## You write one vocabulary, read back another

Friendly names go in; engine class names come back, and node **titles are localised** to the editor's
language. Match on class, never on title, and never search for the friendly type name you wrote:

| Concept | Reads back as |
|---|---|
| Branch | `K2Node_IfThenElse` |
| Sequence | `K2Node_ExecutionSequence` |
| (legacy) InputAction | `K2Node_InputAction` |
| Event / CustomEvent | `K2Node_Event` / `K2Node_CustomEvent` |
| Variable get / set | `K2Node_VariableGet` / `K2Node_VariableSet` |
| Function call | `K2Node_CallFunction` |
| Cast | `K2Node_DynamicCast` |
| Call / bind / unbind / unbind-all dispatcher | `K2Node_CallDelegate` / `K2Node_AddDelegate` / `K2Node_RemoveDelegate` / `K2Node_ClearDelegate` |
| Comment box | `EdGraphNode_Comment` |

Common pins: Branch `execute` / `then` / `else`, data `Condition`; events expose `then`. UE5 Blueprint
float pins are **double** underneath — compiled math lands on `*_DoubleDouble`, not `*_FloatFloat`.

**A wildcard pin takes its type only once the wire is really made.** A batch that validates all
connections before making any of them can't see type propagation inside the batch: a ForEach's
`Array Element` feeding a Cast fails in one batch ("wildcard Output → wildcard Input") and works in
two — first everything else, then a second call with only those wires. Wildcard on **both** ends is
this trap, not your mistake; don't rewrite node types over it.

**Graphs must exist before you write them** — create a function graph (`add_function_graph`) or an
extra event-graph page first. Events, Delay and Timeline only live in event graphs.

**Read the warnings the engine adds:** wiring to an already-connected input silently replaces the old
link; an inserted conversion node adds a node your plan doesn't cover; a promoted pin type changes the
graph. Ignore them and the next read-back won't match what you think you wrote.

**Comment boxes** are the only grouping device: create them around the nodes they frame (the enclosed
list decides what moves when a user drags the box). They don't compile.

**Don't undo to remove one node** — undo replays a whole transaction and takes the rest of that call
with it.

## Changing what others already use

Renaming or retyping a variable, changing a function's parameters, removing a member and reparenting
all break whatever uses this Blueprint — and compiling this one Blueprint checks only this one.

1. List referencers (asset dependency graph) — that's per asset.
2. To find which of them use *this* member (and callers of a C++ member, which isn't an asset), search
   every graph by name — the editor's **Find in Blueprints** index (no loading). It matches names, so
   check each hit's context; if the index is incomplete, say the unindexed Blueprints weren't searched.
3. Tell the user the list before changing anything.
4. Afterwards compile **every** Blueprint on the list, not just the one you edited. A level on the list
   holds placed instances or level-Blueprint logic no compile checks — the playtest below covers it.
5. A rename whose old value is stored in assets also needs a `[CoreRedirects]` entry
   (`ue-module-build-system`, common-build-errors reference).

## Done means it ran

A clean compile proves the graph is well-formed, not that it does anything. Put a `PrintString` with a
distinctive string at the end of the new logic **in the same write**, run PIE, and look for that line;
zero errors and no line means the logic never ran. Remove the probes afterwards (re-write the graph
without them — not undo) and say you added and removed them if the Blueprint is the user's.

| Triggered by | Check with |
|---|---|
| BeginPlay, Tick, timers, physics | a PIE run (`EditorAppToolset` start/stop PIE, then `LogsToolset`) |
| a key press, walking somewhere, a menu click | the user presses Play, or an automated input path if one exists |
| server and clients | PIE as Listen Server with 2 players (Play → Multiplayer Options); each print carries `Server:` / `Client 1:` — only `Server:` lines mean the client path never ran |

### Compiled, but nothing happens — find the failing hop before changing logic

1. **Probe every hop in one run:** distinct prints at the event entry, on each Branch outcome, and just
   before the action. One run shows how far execution got.
2. **Entry never prints → the event never fired:**
   - Overlap: **both** components need Generate Overlap Events, and neither collision preset may
     Ignore the other's object type — read both sides; one side right is not enough.
   - Hit on a simulating body needs Simulation Generates Hit Events
     (`BodyInstance.bNotifyRigidBodyCollision`).
   - Input on an actor that is neither the possessed pawn nor the PlayerController receives nothing
     until `EnableInput` runs with the player controller.
   - Enhanced Input fires only while its Input Mapping Context is added to the local player at runtime.
   - The actor isn't in the level, or the placed one is another class.
3. **Entry prints, a later probe doesn't** → the Branch went the other way; print its inputs. A failed
   Cast (the overlapping actor isn't the expected class) is the common one.
4. **"Accessed None"** → a reference was empty at runtime, typically an instance-editable reference never
   set on the placed actor.

## Animation Blueprints

An AnimBP is a book of nested pages: `AnimGraph` (the pose pipeline ending in Output Pose), each state
machine, the inside of each state, each transition rule, custom transition blends, and the EventGraph
(an ordinary K2 graph that updates Speed / IsInAir from the pawn). `list_graphs` returns them all. **On
5.8, `read_graph_dsl` / `write_graph_dsl` return empty for every AnimGraph-family page** — build those
with the per-node API (`create_node`, `connect_pins`, `set_pin_value`); `get_node_infos` reads them in
full (`ue-toolset-authoring` §2). Engine rules that hold however you write them:

- **Create the asset with its skeleton**; every animation in it must be for that skeleton.
- **Pose pages:** a node's pose output is `Pose`; the page's own output node (already present — reuse
  it, never create one) takes `Result`. Asset players (`SequencePlayer`, `BlendSpacePlayer`,
  `AimOffset` …) take their animation asset; `StateMachine` takes its name; cached poses take the cache
  name; `BlendPosesByEnum` adds one input per enum entry. Other anim nodes are their class without
  `AnimGraphNode_` (`TwoBoneIK`, `ModifyBone`, `LinkedAnimLayer`). `SaveCachedPose` only in the
  top-level AnimGraph. Hidden pins appear when used (wiring `PlayRate`, or `BlendPose_3` on a two-input
  BlendPosesByInt, exposes / adds them).
- **State machine pages:** states are nodes, a connection is a transition, nothing else goes on the page.
  `State`, `Conduit`, `StateAlias` (aliased states, or global). Transition settings: `CrossfadeDuration`,
  `BlendMode`, `PriorityOrder`, `LogicType`, `bAutomaticRuleBasedOnSequencePlayerInState` (leave when the
  animation ends — no rule needed). Montages need a **Slot** node in the AnimGraph.
- **Transition rules** are K2 graphs ending in a bool wired to the result's `bCanEnterTransition`; a
  rule with nothing wired compiles with "will never be taken". Transition getters read the state being
  left: `TimeRemaining`, `TimeRemainingRatio`, `CurrentTime`, `CurrentTimeRatio`, `Length` (name the
  player when the state has several), plus `ElapsedStateTime`, `StateWeight`, `TransitionDuration`.
