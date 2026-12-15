# Combat combo reference

Combat is an extension layer over locomotion. Do not place one-shot attacks in Motion Matching databases.

## Slot policy

- `FullBodyCombatSlot` is for attacks that own the complete pose or root motion.
- `UpperBodyCombatSlot` is for attacks that preserve locomotion below `spine_01`.
- Keep the two slots in distinct groups and return to the locomotion pose through the existing blend/inertialization path.
- Place the slots after root-offset handling and before foot/leg IK. Use `Disable_FootIK` for airborne or authored full-body actions.

## Notify policy

`ANS_ComboInputWindow` accepts buffered light/heavy input, `ANS_EarlyMoveCancel` opens the movement interruption window, and `ANS_HitTraceWindow` defines the gameplay hit window. The gameplay or GAS owner consumes these events and owns damage, authority, and replication.

## Combo data

Each combo entry names its next light and heavy branches, input-buffer window, movement-cancel window, hit window, slot policy, and root-motion scale. Invalid references fail validation before asset writes.

## Acceptance

Test one attack from idle, locomotion, crouch, and traversal boundaries. Test a light-to-heavy branch, a buffered multi-hit sequence, and an early movement cancel. Verify that the next locomotion pose is selected without a stale montage or PoseHistory discontinuity.
