// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "GameFramework/Pawn.h"

#include "ModularPawn.generated.h"

/**
 * A Pawn that GameFeature plugins can extend.
 * Registers itself as a GameFrameworkComponentManager receiver so GameFeature actions
 * (AddComponents, extension handlers) can extend it at runtime.
 */
UCLASS(MinimalAPI, Blueprintable)
class AModularPawn : public APawn
{
	GENERATED_BODY()

public:
	MODULARGAMEPLAYACTORS_API AModularPawn(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

	//~ Begin AActor interface
	MODULARGAMEPLAYACTORS_API virtual void PreInitializeComponents() override;
	MODULARGAMEPLAYACTORS_API virtual void BeginPlay() override;
	MODULARGAMEPLAYACTORS_API virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	//~ End AActor interface
};
