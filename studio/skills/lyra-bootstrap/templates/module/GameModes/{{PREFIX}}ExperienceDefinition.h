// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Engine/DataAsset.h"

#include "{{PREFIX}}ExperienceDefinition.generated.h"

class UGameFeatureAction;
class U{{PREFIX}}ExperienceActionSet;
class U{{PREFIX}}PawnData;

/**
 * What a play session is: the GameFeature plugins to activate, the default PawnData and the
 * actions to run (add abilities, input, widgets, components). A map names one through its
 * world settings; the URL option ?Experience= and the -Experience= switch override it.
 *
 * Create experiences as Blueprint subclasses (data-only) or as data asset instances under a
 * directory the asset manager scans for this type.
 */
UCLASS(BlueprintType, Const)
class {{MODULE_API}} U{{PREFIX}}ExperienceDefinition : public UPrimaryDataAsset
{
	GENERATED_BODY()

public:
	U{{PREFIX}}ExperienceDefinition();

#if WITH_EDITORONLY_DATA
	virtual void UpdateAssetBundleData() override;
#endif

	/** GameFeature plugins (by name) this experience activates. */
	UPROPERTY(EditDefaultsOnly, Category = Gameplay)
	TArray<FString> GameFeaturesToEnable;

	/** The pawn players get unless something more specific overrides it. */
	UPROPERTY(EditDefaultsOnly, Category = Gameplay)
	TObjectPtr<const U{{PREFIX}}PawnData> DefaultPawnData;

	/** Actions run when this experience loads. */
	UPROPERTY(EditDefaultsOnly, Instanced, Category = "Actions")
	TArray<TObjectPtr<UGameFeatureAction>> Actions;

	/** Shared action bundles, composed instead of Blueprint-inheriting experiences. */
	UPROPERTY(EditDefaultsOnly, Category = Gameplay)
	TArray<TObjectPtr<U{{PREFIX}}ExperienceActionSet>> ActionSets;
};
