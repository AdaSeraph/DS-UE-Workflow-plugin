// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

using UnrealBuildTool;

public class AsyncMixin : ModuleRules
{
	public AsyncMixin(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine" });
	}
}
