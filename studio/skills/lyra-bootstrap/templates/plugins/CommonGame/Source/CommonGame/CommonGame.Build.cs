// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

using UnrealBuildTool;

public class CommonGame : ModuleRules
{
	public CommonGame(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		PublicDependencyModuleNames.AddRange(new string[]
		{
			"Core", "CoreUObject", "Engine", "InputCore", "GameplayTags",
			"UMG", "Slate", "SlateCore",
			"CommonUI", "CommonInput", "CommonUser", "ModularGameplayActors"
		});
	}
}
