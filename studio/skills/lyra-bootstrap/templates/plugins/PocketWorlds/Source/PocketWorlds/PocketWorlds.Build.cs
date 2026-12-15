// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

using UnrealBuildTool;

public class PocketWorlds : ModuleRules
{
	public PocketWorlds(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine" });
	}
}
