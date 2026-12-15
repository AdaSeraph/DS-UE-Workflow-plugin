// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Engine/DataAsset.h"
#include "GameplayTagContainer.h"

#include "{{PREFIX}}InputConfig.generated.h"

class UInputAction;
class UInputMappingContext;

/** An input mapping context and its priority, as added for a local player. */
USTRUCT(BlueprintType)
struct F{{PREFIX}}InputMappingContextAndPriority
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, Category = Input, meta = (AssetBundles = "Client,Server"))
	TSoftObjectPtr<UInputMappingContext> InputMapping;

	/** Higher priority contexts win key conflicts. */
	UPROPERTY(EditAnywhere, Category = Input)
	int32 Priority = 0;
};

/** An input action and the gameplay tag it is routed by. */
USTRUCT(BlueprintType)
struct F{{PREFIX}}InputAction
{
	GENERATED_BODY()

	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = Input)
	TObjectPtr<const UInputAction> InputAction = nullptr;

	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = Input, Meta = (Categories = "InputTag"))
	FGameplayTag InputTag;
};

/**
 * Maps Enhanced Input actions to InputTags. Native actions (move, look) bind to C++ handlers on
 * the hero component; ability actions send their tag to the ASC, which activates whatever
 * ability set granted that tag. No ability is ever bound to a key directly.
 */
UCLASS(BlueprintType, Const)
class {{MODULE_API}} U{{PREFIX}}InputConfig : public UDataAsset
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintCallable, Category = Input)
	const UInputAction* FindNativeInputActionForTag(const FGameplayTag& InputTag, bool bLogNotFound = true) const;

	UFUNCTION(BlueprintCallable, Category = Input)
	const UInputAction* FindAbilityInputActionForTag(const FGameplayTag& InputTag, bool bLogNotFound = true) const;

	/** Actions handled in C++ by the hero component. */
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = Input, Meta = (TitleProperty = "InputAction"))
	TArray<F{{PREFIX}}InputAction> NativeInputActions;

	/** Actions routed to the ASC by tag. */
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = Input, Meta = (TitleProperty = "InputAction"))
	TArray<F{{PREFIX}}InputAction> AbilityInputActions;
};
