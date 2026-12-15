// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "AIController.h"

#include "ModularAIController.generated.h"

/**
 * An AI controller that GameFeature plugins can extend.
 * Registers itself as a GameFrameworkComponentManager receiver so GameFeature actions
 * (AddComponents, extension handlers) can extend it at runtime.
 */
UCLASS(MinimalAPI, Blueprintable)
class AModularAIController : public AAIController
{
	GENERATED_BODY()

public:
	MODULARGAMEPLAYACTORS_API AModularAIController(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

	//~ Begin AActor interface
	MODULARGAMEPLAYACTORS_API virtual void PreInitializeComponents() override;
	MODULARGAMEPLAYACTORS_API virtual void BeginPlay() override;
	MODULARGAMEPLAYACTORS_API virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	//~ End AActor interface
};
