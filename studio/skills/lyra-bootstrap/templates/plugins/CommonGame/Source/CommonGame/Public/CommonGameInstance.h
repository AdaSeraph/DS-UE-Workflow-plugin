// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "CommonUserTypes.h"
#include "Engine/GameInstance.h"
#include "GameplayTagContainer.h"

#include "CommonGameInstance.generated.h"

class UCommonUserInfo;
class ULocalPlayer;

/**
 * Game instance that wires local players to the UI manager and shows CommonUser system
 * messages as error dialogs. The project's game instance derives from this.
 */
UCLASS(MinimalAPI, Abstract, Config = Game)
class UCommonGameInstance : public UGameInstance
{
	GENERATED_BODY()

public:
	COMMONGAME_API UCommonGameInstance(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

	//~ Begin UGameInstance interface
	COMMONGAME_API virtual void Init() override;
	COMMONGAME_API virtual int32 AddLocalPlayer(ULocalPlayer* NewPlayer, FPlatformUserId UserId) override;
	COMMONGAME_API virtual bool RemoveLocalPlayer(ULocalPlayer* ExistingPlayer) override;
	//~ End UGameInstance interface

	/** Shows a CommonUser system message as an error dialog on the primary player. */
	UFUNCTION()
	COMMONGAME_API virtual void HandleSystemMessage(FGameplayTag MessageType, FText Title, FText Message);

	/** Reacts to a finished user initialization; the base only logs failures. */
	UFUNCTION()
	COMMONGAME_API virtual void HandleUserInitialized(const UCommonUserInfo* UserInfo, bool bSuccess, FText Error, ECommonUserPrivilege RequestedPrivilege, ECommonUserOnlineContext OnlineContext);

	ULocalPlayer* GetPrimaryPlayer() const { return PrimaryPlayer.Get(); }

private:
	TWeakObjectPtr<ULocalPlayer> PrimaryPlayer;
};
