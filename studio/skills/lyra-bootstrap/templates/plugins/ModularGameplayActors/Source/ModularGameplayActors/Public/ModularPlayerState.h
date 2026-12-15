// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "GameFramework/PlayerState.h"

#include "ModularPlayerState.generated.h"

/** PlayerState that GameFeature plugins can extend; forwards Reset/CopyProperties to its UPlayerStateComponents. */
UCLASS(MinimalAPI, Blueprintable)
class AModularPlayerState : public APlayerState
{
	GENERATED_BODY()

public:
	MODULARGAMEPLAYACTORS_API AModularPlayerState(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

	//~ Begin AActor interface
	MODULARGAMEPLAYACTORS_API virtual void PreInitializeComponents() override;
	MODULARGAMEPLAYACTORS_API virtual void BeginPlay() override;
	MODULARGAMEPLAYACTORS_API virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	MODULARGAMEPLAYACTORS_API virtual void Reset() override;
	//~ End AActor interface

protected:
	//~ Begin APlayerState interface
	MODULARGAMEPLAYACTORS_API virtual void CopyProperties(APlayerState* PlayerState) override;
	//~ End APlayerState interface
};
