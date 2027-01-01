# Layer boundary

The base exports a pose and semantic inputs (`ALI_OverlayBase` / `ALI_OverlayPose`). The overlay consumes those inputs and returns a pose. Keep interface names stable and keep package dependencies one-way from overlay to shared engine interfaces.

- Enforce `Layering_Legs = 0.0` and `Layering_Pelvis = 0.0` across `LayeredBoneBlend` (`spine_01`, `Mesh Space Rotation Blend = true`) so upper-body weapon poses and aim sweeps never bleed into stance/locomotion leg kinematics (`< 1.0°` drift).
- When Ragdoll->GetUp (`OverridePoseHistoryFromOwningMesh` + `CHT_GetUpMontages`) or Traversal (`DefaultSlot` / `MotionWarping`) runs, ensure `ABP_LayerBlending` / `DefaultSlot` evaluates cleanly without masking `PoseSnapshot` blend-in or locking the base graph in Idle.
- Attach held weapon/prop meshes to explicit sockets with matching relative transforms and verify `TwoBoneIK` (`HandIK_Left <= 1.5 cm`) per two-handed overlay.
