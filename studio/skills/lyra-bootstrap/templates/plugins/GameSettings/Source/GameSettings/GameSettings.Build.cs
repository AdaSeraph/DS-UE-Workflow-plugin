// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

using UnrealBuildTool;

public class GameSettings : ModuleRules
{
	public GameSettings(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "GameplayTags", "UMG", "CommonUI", "PropertyPath" });
		PrivateDependencyModuleNames.AddRange(new string[] { "Slate", "SlateCore", "CommonInput", "InputCore" });
	}
}
