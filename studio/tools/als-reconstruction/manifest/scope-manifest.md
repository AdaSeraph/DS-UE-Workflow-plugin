# Scope manifest (generated — do not edit)

Source `b754d6f0f2bb03741d301f8fb88077ebfe561e17` (ALS 4.18), 722 items. Regenerate with `py -3 <STUDIO>/tools/als-reconstruction/scripts/manifest/build_scope_manifest.py`.

| Disposition | Category | Count |
|---|---|---|
| ALLOWED_INPUT | anim_sequence | 128 |
| ALLOWED_INPUT | material | 7 |
| ALLOWED_INPUT | material_instance | 13 |
| ALLOWED_INPUT | physics_asset | 5 |
| ALLOWED_INPUT | skeletal_mesh | 5 |
| ALLOWED_INPUT | skeleton | 5 |
| ALLOWED_INPUT | sound_wave | 12 |
| ALLOWED_INPUT | static_mesh | 28 |
| ALLOWED_INPUT | texture | 4 |
| RECONSTRUCT | anim_blueprint | 26 |
| RECONSTRUCT | anim_montage | 9 |
| RECONSTRUCT | behavior_tree | 1 |
| RECONSTRUCT | blackboard | 1 |
| RECONSTRUCT | blend_space | 9 |
| RECONSTRUCT | blueprint | 13 |
| RECONSTRUCT | config | 3 |
| RECONSTRUCT | control_rig | 1 |
| RECONSTRUCT | cpp | 150 |
| RECONSTRUCT | curve | 19 |
| RECONSTRUCT | data_asset | 14 |
| RECONSTRUCT | editor_utility_blueprint | 1 |
| RECONSTRUCT | input_action | 18 |
| RECONSTRUCT | input_mapping_context | 2 |
| RECONSTRUCT | level | 2 |
| RECONSTRUCT | level_external_package | 229 |
| RECONSTRUCT | metasound | 3 |
| RECONSTRUCT | plugin_descriptor | 2 |
| RECONSTRUCT | project_config | 1 |
| RECONSTRUCT | redirector | 1 |
| RECONSTRUCT | sound_attenuation | 1 |
| RECONSTRUCT | user_defined_enum | 1 |
| RECONSTRUCT | user_defined_struct | 5 |
| RECONSTRUCT | widget_blueprint | 3 |

## Proposed exclusions (need user approval)


## Items needing a user decision


## No static referencer — kept in scope because of dynamic use

- `/ALS/ALSExtras/Core/AB_Als_PostProcessing` (RECONSTRUCT): Post-process AnimBlueprint; used when assigned as a skeletal mesh PostProcessAnimBlueprint (graph comment says it is an editor/post-process tool).
- `/ALS/ALSExtras/Editor/B_Als_SkeletonAssetActions` (RECONSTRUCT): AssetActionUtility invoked from the Content Browser context menu on a Skeleton; the ALS skeleton setup procedure.
- `/ALS/ALSExtras/Environment/Meshes/SM_Als_Floor_2x2` (ALLOWED_INPUT): Level-building art input.
- `/ALS/ALSExtras/Environment/Meshes/SM_Als_Fountain_02` (ALLOWED_INPUT): Level-building art input.
- `/ALS/ALS/Animations/Overlays/Rifle/A_Als_Rifle_Run` (ALLOWED_INPUT): Animation input; available for rifle overlay variants.
- `/ALS/ALS/Animations/Overlays/Rifle/A_Als_Rifle_Sprint` (ALLOWED_INPUT): Animation input; available for rifle overlay variants.
- `/ALS/ALS/Animations/Overlays/Rifle/A_Als_Rifle_Sprint_Impulse` (ALLOWED_INPUT): Animation input; available for rifle overlay variants.
- `/ALS/ALS/Character/AB_Als_Monolithic` (RECONSTRUCT): Alternative main AnimClass (implements ALI_Overlay, all layers in one asset); selectable on the character mesh at design time.
- `/ALS/ALS/Character/AnimationInstances/AB_Als_View` (RECONSTRUCT): ROOT or unreferenced: see notes
- `/ALS/ALS/Data/Character/Movement/MS_Als_Responsive` (RECONSTRUCT): Alternative UAlsMovementSettings; selected by assigning AAlsCharacter::MovementSettings (runtime/design-time selection).
- `/ALS/ALS/Data/Character/Movement/MS_Als_Sluggish` (RECONSTRUCT): Alternative UAlsMovementSettings; selected by assigning AAlsCharacter::MovementSettings.
