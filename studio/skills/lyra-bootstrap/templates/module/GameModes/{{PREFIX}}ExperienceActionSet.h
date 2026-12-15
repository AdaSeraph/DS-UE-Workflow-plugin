// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Engine/DataAsset.h"

#include "{{PREFIX}}ExperienceActionSet.generated.h"

class UGameFeatureAction;

/** A reusable bundle of GameFeature actions and plugin dependencies. Experiences compose these. */
UCLASS(BlueprintType, NotBlueprintable)
class {{MODULE_API}} U{{PREFIX}}ExperienceActionSet : public UPrimaryDataAsset
{
	GENERATED_BODY()

public:
#if WITH_EDITORONLY_DATA
	virtual void UpdateAssetBundleData() override;
#endif

	/** Actions run when an experience using this set loads. */
	UPROPERTY(EditAnywhere, Instanced, Category = "Actions to Perform")
	TArray<TObjectPtr<UGameFeatureAction>> Actions;

	/** GameFeature plugins (by name) to activate. */
	UPROPERTY(EditAnywhere, Category = "Feature Dependencies")
	TArray<FString> GameFeaturesToEnable;
};
