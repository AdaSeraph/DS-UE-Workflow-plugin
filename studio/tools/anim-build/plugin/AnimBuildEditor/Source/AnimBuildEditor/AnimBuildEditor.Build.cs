// Editor-only module for tools/anim-build.
using UnrealBuildTool;

public class AnimBuildEditor : ModuleRules
{
	public AnimBuildEditor(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "PoseSearch", "Chooser" });
		PrivateDependencyModuleNames.AddRange(new string[] { "UnrealEd", "InputCore", "AssetRegistry", "AnimGraph", "BlueprintGraph", "Kismet", "AnimBuildRuntime" });
	}
}
