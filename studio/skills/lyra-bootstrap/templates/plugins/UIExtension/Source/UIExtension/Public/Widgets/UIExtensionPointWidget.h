// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Components/DynamicEntryBoxBase.h"
#include "UIExtensionSystem.h"

#include "UIExtensionPointWidget.generated.h"

class APlayerState;
class UCommonLocalPlayer;

/**
 * A slot in a HUD: registers an extension point for its tag and creates one entry widget per
 * matching extension. Registers three times — unscoped, for the owning local player, and for the
 * player's current player state — so extensions can target any of those.
 *
 * Minimal-template note: entries are appended in arrival order; Lyra sorts by Priority.
 */
UCLASS(MinimalAPI)
class UUIExtensionPointWidget : public UDynamicEntryBoxBase
{
	GENERATED_BODY()

public:
	DECLARE_DYNAMIC_DELEGATE_RetVal_OneParam(TSubclassOf<UUserWidget>, FOnGetWidgetClassForData, UObject*, DataItem);
	DECLARE_DYNAMIC_DELEGATE_TwoParams(FOnConfigureWidgetForData, UUserWidget*, Widget, UObject*, DataItem);

	UIEXTENSION_API UUIExtensionPointWidget(const FObjectInitializer& ObjectInitializer);

	//~ Begin UWidget interface
	UIEXTENSION_API virtual void ReleaseSlateResources(bool bReleaseChildren) override;
	//~ End UWidget interface

protected:
	//~ Begin UWidget interface
	UIEXTENSION_API virtual TSharedRef<SWidget> RebuildWidget() override;
	//~ End UWidget interface

	/** The point's tag. */
	UPROPERTY(EditAnywhere, Category = "UI Extension")
	FGameplayTag ExtensionPointTag;

	UPROPERTY(EditAnywhere, Category = "UI Extension")
	EUIExtensionPointMatch ExtensionPointTagMatch = EUIExtensionPointMatch::ExactMatch;

	/** Data (non-widget) extension classes this point accepts; widget extensions are always accepted. */
	UPROPERTY(EditAnywhere, Category = "UI Extension")
	TArray<TObjectPtr<UClass>> DataClasses;

	/** Picks the entry widget class for a data extension. */
	UPROPERTY(EditAnywhere, Category = "UI Extension", meta = (IsBindableEvent = "True"))
	FOnGetWidgetClassForData GetWidgetClassForData;

	/** Fills a data extension's entry widget. */
	UPROPERTY(EditAnywhere, Category = "UI Extension", meta = (IsBindableEvent = "True"))
	FOnConfigureWidgetForData ConfigureWidgetForData;

	UPROPERTY(Transient)
	TMap<FUIExtensionHandle, TObjectPtr<UUserWidget>> ExtensionMapping;

private:
	void ResetExtensionPoint();
	void RegisterExtensionPoint();
	void RegisterExtensionPointForPlayerState(UCommonLocalPlayer* LocalPlayer, APlayerState* PlayerState);
	void OnAddOrRemoveExtension(EUIExtensionAction Action, const FUIExtensionRequest& Request);
	TArray<UClass*> GetAllowedDataClasses() const;

	TArray<FUIExtensionPointHandle> ExtensionPointHandles;
	FUIExtensionPointHandle PlayerStatePointHandle;
	FDelegateHandle PlayerStateSetHandle;
	TWeakObjectPtr<UCommonLocalPlayer> BoundLocalPlayer;
};
