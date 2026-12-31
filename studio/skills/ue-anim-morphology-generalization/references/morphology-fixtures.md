# Morphology fixtures

Use fixtures with neutral names and known geometry. Include a two-chain biped, four ground-contact chains on a body axis, and a spine-tail swimmer with no ground contacts. The fixture record stores semantic slots, not source package paths.

- **Quadruped (`SK_CleanDog` — `RootNode`, `PelvisCore`, `LimbFL/FR/BL/BR_*`)**:
  - Fast gait loops (`Walk_F/B/L/R`, `Trot_F/B/L/R`, `Gallop_F`) MUST be upsampled at `240 FPS` via two-bone analytical IK to remove `30 FPS` SLERP chord sagitta (`-0.48 cm` / `29 cm/s` Z-dip).
  - Include root-motion `Stop`, ballistic `Fall` (`air_time > 0.2s`), `Turn_L/R90`, `Turn_L/R180`, `Vault_Low`, and `Mantle_1m`; verify `<= 14.0 cm/frame` paw delta at `>= 50 Hz`, `<= 4.0 cm/s` stance skate, 4-paw slope adaptation (`PawTarget_0..3`), and cross-architecture A/B/C parity.
- **Aquatic Limbless (`SK_CleanFish` — `RootNode`, `BodyCore`, `SpineMid`, `CaudalTail`, anterior `Head`/`Fin`)**:
  - Author `BS_Fish_Swim3D` `(Speed3D, PitchDeg)` over `SlowSwim`, `FastSwim`, `PitchUpSwim`, `PitchDownSwim`, and `Hover <-> Swimming` state transitions.
  - Keep `0` ground foot-lock IK nodes and constrain overlays strictly to anterior head/fin branches so caudal swimming waves stay uncorrupted.
