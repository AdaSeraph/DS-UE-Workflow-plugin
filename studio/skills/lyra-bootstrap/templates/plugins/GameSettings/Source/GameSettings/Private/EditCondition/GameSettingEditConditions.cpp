// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "EditCondition/WhenPlatformHasTrait.h"
#include "EditCondition/WhenPlayingAsPrimaryPlayer.h"

#include "CommonUISettings.h"
#include "Engine/GameInstance.h"
#include "Engine/LocalPlayer.h"
#include "ICommonUIModule.h"

#define LOCTEXT_NAMESPACE "GameSettings"

TSharedRef<FWhenPlayingAsPrimaryPlayer> FWhenPlayingAsPrimaryPlayer::Get()
{
	static TSharedRef<FWhenPlayingAsPrimaryPlayer> Instance = MakeShared<FWhenPlayingAsPrimaryPlayer>();
	return Instance;
}

void FWhenPlayingAsPrimaryPlayer::GatherEditState(const ULocalPlayer* InLocalPlayer, FGameSettingEditableState& InOutEditState) const
{
	const UGameInstance* GameInstance = InLocalPlayer ? InLocalPlayer->GetGameInstance() : nullptr;
	if (GameInstance && GameInstance->GetFirstGamePlayer() != InLocalPlayer)
	{
		InOutEditState.Disable(LOCTEXT("OnlyPrimaryPlayer", "Only the primary player can change this setting."));
	}
}

TSharedRef<FWhenPlatformHasTrait> FWhenPlatformHasTrait::KillIfMissing(FGameplayTag InTag, const FString& InKillReason)
{
	TSharedRef<FWhenPlatformHasTrait> Result = MakeShared<FWhenPlatformHasTrait>();
	Result->Tag = InTag;
	Result->bTagDesired = true;
	Result->KillReason = InKillReason;
	return Result;
}

TSharedRef<FWhenPlatformHasTrait> FWhenPlatformHasTrait::DisableIfMissing(FGameplayTag InTag, const FText& InDisableReason)
{
	TSharedRef<FWhenPlatformHasTrait> Result = MakeShared<FWhenPlatformHasTrait>();
	Result->Tag = InTag;
	Result->bTagDesired = true;
	Result->DisableReason = InDisableReason;
	return Result;
}

TSharedRef<FWhenPlatformHasTrait> FWhenPlatformHasTrait::KillIfPresent(FGameplayTag InTag, const FString& InKillReason)
{
	TSharedRef<FWhenPlatformHasTrait> Result = MakeShared<FWhenPlatformHasTrait>();
	Result->Tag = InTag;
	Result->bTagDesired = false;
	Result->KillReason = InKillReason;
	return Result;
}

TSharedRef<FWhenPlatformHasTrait> FWhenPlatformHasTrait::DisableIfPresent(FGameplayTag InTag, const FText& InDisableReason)
{
	TSharedRef<FWhenPlatformHasTrait> Result = MakeShared<FWhenPlatformHasTrait>();
	Result->Tag = InTag;
	Result->bTagDesired = false;
	Result->DisableReason = InDisableReason;
	return Result;
}

void FWhenPlatformHasTrait::GatherEditState(const ULocalPlayer* InLocalPlayer, FGameSettingEditableState& InOutEditState) const
{
	const bool bHasTrait = ICommonUIModule::GetSettings().GetPlatformTraits().HasTag(Tag);
	if (bHasTrait == bTagDesired)
	{
		return;
	}

	if (!KillReason.IsEmpty())
	{
		InOutEditState.Kill(KillReason);
	}
	else
	{
		InOutEditState.Disable(DisableReason);
	}
}

#undef LOCTEXT_NAMESPACE
