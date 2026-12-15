// Runtime module for tools/anim-build: classes a built AnimBlueprint derives from.
using UnrealBuildTool;

public class AnimBuildRuntime : ModuleRules
{
	public AnimBuildRuntime(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "InputCore", "PoseSearch", "Chooser", "AnimationWarpingRuntime", "AnimationCore", "BlendStack", "AnimGraphRuntime", "EnhancedInput", "AIModule", "NavigationSystem", "GameplayTasks", "PhysicsCore" });
	}
}
