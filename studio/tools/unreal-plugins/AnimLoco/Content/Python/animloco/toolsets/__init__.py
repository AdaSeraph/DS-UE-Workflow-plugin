"""Registration of AnimLoco Python UToolsetDefinitions and AgentSkills with UE 5.8 ToolsetRegistry."""
from toolset_registry.registration import Registration

from animloco.toolsets.project_toolset import AnimLocoProjectTools
from animloco.toolsets.skeleton_assets_toolset import AnimLocoSkeletonAssetTools
from animloco.toolsets.movement_toolset import AnimLocoMovementTools
from animloco.toolsets.chooser_posesearch_toolset import AnimLocoChooserTools, AnimLocoPoseSearchTools
from animloco.toolsets.animgraph_toolset import AnimLocoAnimGraphTools
from animloco.toolsets.layering_toolset import AnimLocoLayeringTools
from animloco.toolsets.actions_toolset import AnimLocoActionTools
from animloco.toolsets.verify_toolset import AnimLocoVerifyTools
from animloco.toolsets.combat_combo_toolset import AnimLocoCombatComboTools
from animloco.toolsets.gasp_core_toolset import AnimLocoBlueprintK2Tools, AnimLocoControlRigTools
AnimLocoGaspCoreTools = AnimLocoBlueprintK2Tools
from animloco.toolsets.traversal_toolset import AnimLocoTraversalMontageTools
from animloco.toolsets.als_statemachine_toolset import AnimLocoALSStateMachineTools
from animloco.toolsets.linked_layer_toolset import AnimLocoLinkedLayerTools
from animloco.toolsets.hybrid_overlay_toolset import AnimLocoHybridOverlayTools
from animloco.toolsets.mover_gas_toolset import AnimLocoMoverGasTools
from animloco.toolsets.clean_room_toolset import AnimLocoCleanRoomTools
from animloco import agent_skills  # noqa: F401 - registers @agent_skill classes

_registration = Registration([
    AnimLocoProjectTools,
    AnimLocoSkeletonAssetTools,
    AnimLocoMovementTools,
    AnimLocoChooserTools,
    AnimLocoPoseSearchTools,
    AnimLocoAnimGraphTools,
    AnimLocoLayeringTools,
    AnimLocoActionTools,
    AnimLocoVerifyTools,
    AnimLocoCombatComboTools,
    AnimLocoBlueprintK2Tools,
    AnimLocoControlRigTools,
    AnimLocoTraversalMontageTools,
    AnimLocoALSStateMachineTools,
    AnimLocoLinkedLayerTools,
    AnimLocoHybridOverlayTools,
    AnimLocoMoverGasTools,
    AnimLocoCleanRoomTools,
])

__all__ = [
    "_registration",
    "AnimLocoProjectTools",
    "AnimLocoSkeletonAssetTools",
    "AnimLocoMovementTools",
    "AnimLocoChooserTools",
    "AnimLocoPoseSearchTools",
    "AnimLocoAnimGraphTools",
    "AnimLocoLayeringTools",
    "AnimLocoActionTools",
    "AnimLocoVerifyTools",
    "AnimLocoCombatComboTools",
    "AnimLocoBlueprintK2Tools",
    "AnimLocoGaspCoreTools",
    "AnimLocoControlRigTools",
    "AnimLocoTraversalMontageTools",
    "AnimLocoALSStateMachineTools",
    "AnimLocoLinkedLayerTools",
    "AnimLocoHybridOverlayTools",
    "AnimLocoMoverGasTools",
    "AnimLocoCleanRoomTools",
]
