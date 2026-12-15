# Locomotion construction reference

Build each architecture in the same dependency order so failures remain attributable.

1. Profile the skeleton and classify source sequences.
2. Record the movement authority and state contract. Include gait, stance, movement mode, rotation mode, direction, velocity, acceleration, and trajectory.
3. Build the data-selection layer. GASP uses PoseSearch schemas and databases plus a Chooser. ALS uses BlendSpaces and native state machines. ALS-GASP keeps GASP selection and adds linked overlay layers.
4. Build the AnimGraph from the selected pose through blending, root/warping, combat slots, foot placement, and leg IK. Keep PoseHistory before any node that should not affect search input.
5. Add traversal as trace → context struct → Chooser → Motion Warping montage. Context fields are matched by authored names so Blueprint structs remain usable.
6. Create the character, GameMode, map, and input route only after the AnimBP compiles.
7. Compile, inspect graph node classes, run PIE, and save evidence before moving to the next architecture.

The minimum handoff includes the generated asset root, source asset root, movement authority, map names, compile summary, and PIE report path.
