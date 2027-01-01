// Editor module for AnimLoco / tools/anim-build: C++ reflection, Chooser, PoseSearch, AnimGraph, Guard & Adapters.
using UnrealBuildTool;

public class AnimBuildEditor : ModuleRules
{
	public AnimBuildEditor(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.NoPCHs;
		bUseUnity = false;
		PublicDependencyModuleNames.AddRange(new string[] {
			"Core", "CoreUObject", "Engine", "PoseSearch", "Chooser", "StructUtils", "GameplayTags"
		});
		PrivateDependencyModuleNames.AddRange(new string[] {
			"UnrealEd", "InputCore", "AssetRegistry", "AssetTools", "AnimGraph", "AnimGraphRuntime",
			"AnimationBlueprintLibrary", "BlueprintGraph", "Kismet", "KismetCompiler", "Json", "JsonUtilities",
			"AnimBuildRuntime", "ControlRig", "RigVMDeveloper", "ControlRigDeveloper", "ControlRigEditor",
			"SkeletalMeshUtilitiesCommon", "MeshDescription", "StaticMeshDescription", "SkeletalMeshDescription",
			"AnimationCore", "IKRig", "IKRigEditor", "Slate", "SlateCore", "ApplicationCore",
			"PhysicsUtilities", "PhysicsCore"
		});
	}
}
