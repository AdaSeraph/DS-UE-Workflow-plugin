// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "CommonLocalPlayer.h"

#include "Engine/GameInstance.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/PlayerState.h"
#include "GameUIManagerSubsystem.h"
#include "GameUIPolicy.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(CommonLocalPlayer)

UCommonLocalPlayer::UCommonLocalPlayer()
{
}

FDelegateHandle UCommonLocalPlayer::CallAndRegister_OnPlayerControllerSet(FPlayerControllerSetDelegate::FDelegate Delegate)
{
	if (APlayerController* PC = GetPlayerController(GetWorld()))
	{
		Delegate.Execute(this, PC);
	}
	return OnPlayerControllerSet.Add(Delegate);
}

FDelegateHandle UCommonLocalPlayer::CallAndRegister_OnPlayerStateSet(FPlayerStateSetDelegate::FDelegate Delegate)
{
	APlayerController* PC = GetPlayerController(GetWorld());
	if (APlayerState* PlayerState = PC ? PC->PlayerState.Get() : nullptr)
	{
		Delegate.Execute(this, PlayerState);
	}
	return OnPlayerStateSet.Add(Delegate);
}

FDelegateHandle UCommonLocalPlayer::CallAndRegister_OnPlayerPawnSet(FPlayerPawnSetDelegate::FDelegate Delegate)
{
	APlayerController* PC = GetPlayerController(GetWorld());
	if (APawn* Pawn = PC ? PC->GetPawn() : nullptr)
	{
		Delegate.Execute(this, Pawn);
	}
	return OnPlayerPawnSet.Add(Delegate);
}

UPrimaryGameLayout* UCommonLocalPlayer::GetRootUILayout() const
{
	if (const UGameInstance* GameInstance = GetGameInstance())
	{
		if (const UGameUIManagerSubsystem* UIManager = GameInstance->GetSubsystem<UGameUIManagerSubsystem>())
		{
			if (const UGameUIPolicy* Policy = UIManager->GetCurrentUIPolicy())
			{
				return Policy->GetRootLayout(this);
			}
		}
	}
	return nullptr;
}
