// Editor-only MCP bridge for reconstructing the ALS-Refactored asset architecture.

using UnrealBuildTool;

public class ALSAgentBridge : ModuleRules
{
	public ALSAgentBridge(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		PublicDependencyModuleNames.AddRange(new[]
		{
			"Core",
			"CoreUObject",
			"Engine",
			"ToolsetRegistry",
		});

		PrivateDependencyModuleNames.AddRange(new[]
		{
			"UnrealEd",
			"Chaos",
			"PhysicsCore",
			"ApplicationCore",   // IPlatformInputDeviceMapper (viewport_axis: the input-isolation check)
			"RenderCore",
			"EditorSubsystem",
			"AssetTools",
			"AssetRegistry",
			"BlueprintGraph",
			"Kismet",
			"KismetCompiler",
			"AnimGraph",
			"AnimGraphRuntime",
			"AnimationBlueprintLibrary",
			"AnimationModifiers",
			"Json",
			"JsonUtilities",
			"Slate",
			"SlateCore",
			"ALS",
			"ALSEditor",
			"ControlRig",
			"ControlRigDeveloper",
			"RigVM",
			"RigVMDeveloper",
			"PythonScriptPlugin",
			"UMG",
			"UMGEditor",
			"AIModule",
			"AIGraph",
			"BehaviorTreeEditor",
			"Landscape",
			"Foliage",
			"NavigationSystem",
			"EnhancedInput",
			"InputCore",
			"AudioExtensions",
			"MetasoundEngine",
			"MetasoundFrontend",
			"MetasoundGraphCore",
			"MetasoundEditor",
		});
	}
}
