// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "NativeGameplayTags.h"

/** Native gameplay tags the Lyra core relies on. Gameplay tags for game content live in config / GameFeature plugins. */
namespace {{PREFIX}}GameplayTags
{
	{{MODULE_API}} FGameplayTag FindTagByString(const FString& TagString, bool bMatchPartialString = false);

	// Init-state chain, registered in this order by the game instance.
	{{MODULE_API}} UE_DECLARE_GAMEPLAY_TAG_EXTERN(InitState_Spawned);
	{{MODULE_API}} UE_DECLARE_GAMEPLAY_TAG_EXTERN(InitState_DataAvailable);
	{{MODULE_API}} UE_DECLARE_GAMEPLAY_TAG_EXTERN(InitState_DataInitialized);
	{{MODULE_API}} UE_DECLARE_GAMEPLAY_TAG_EXTERN(InitState_GameplayReady);

	// Native (non-ability) input.
	{{MODULE_API}} UE_DECLARE_GAMEPLAY_TAG_EXTERN(InputTag_Move);
	{{MODULE_API}} UE_DECLARE_GAMEPLAY_TAG_EXTERN(InputTag_Look_Mouse);
	{{MODULE_API}} UE_DECLARE_GAMEPLAY_TAG_EXTERN(InputTag_Look_Stick);

	// Ability activation failures.
	{{MODULE_API}} UE_DECLARE_GAMEPLAY_TAG_EXTERN(Ability_ActivateFail_ActivationGroup);

	// UI layers registered by the primary game layout.
	{{MODULE_API}} UE_DECLARE_GAMEPLAY_TAG_EXTERN(UI_Layer_Game);
	{{MODULE_API}} UE_DECLARE_GAMEPLAY_TAG_EXTERN(UI_Layer_GameMenu);
	{{MODULE_API}} UE_DECLARE_GAMEPLAY_TAG_EXTERN(UI_Layer_Menu);
	{{MODULE_API}} UE_DECLARE_GAMEPLAY_TAG_EXTERN(UI_Layer_Modal);
}
