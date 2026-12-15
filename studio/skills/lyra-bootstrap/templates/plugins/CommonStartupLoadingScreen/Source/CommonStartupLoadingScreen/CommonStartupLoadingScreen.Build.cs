// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

using UnrealBuildTool;

public class CommonStartupLoadingScreen : ModuleRules
{
	public CommonStartupLoadingScreen(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		PrivateDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "Slate", "SlateCore", "PreLoadScreen" });
	}
}
