// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "GameFramework/Character.h"

#include "ModularCharacter.generated.h"

/**
 * A Character that GameFeature plugins can extend.
 * Registers itself as a GameFrameworkComponentManager receiver so GameFeature actions
 * (AddComponents, extension handlers) can extend it at runtime.
 */
UCLASS(MinimalAPI, Blueprintable)
class AModularCharacter : public ACharacter
{
	GENERATED_BODY()

public:
	MODULARGAMEPLAYACTORS_API AModularCharacter(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

	//~ Begin AActor interface
	MODULARGAMEPLAYACTORS_API virtual void PreInitializeComponents() override;
	MODULARGAMEPLAYACTORS_API virtual void BeginPlay() override;
	MODULARGAMEPLAYACTORS_API virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	//~ End AActor interface
};
