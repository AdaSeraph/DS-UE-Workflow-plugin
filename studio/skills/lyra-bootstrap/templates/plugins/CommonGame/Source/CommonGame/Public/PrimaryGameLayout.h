// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "CommonActivatableWidget.h"
#include "CommonUIExtensions.h"
#include "CommonUserWidget.h"
#include "Engine/AssetManager.h"
#include "Engine/StreamableManager.h"
#include "GameplayTagContainer.h"
#include "Widgets/CommonActivatableWidgetContainer.h"

#include "PrimaryGameLayout.generated.h"

class APlayerController;
class ULocalPlayer;

/** Progress of an async push. */
enum class EAsyncWidgetLayerState : uint8
{
	Canceled,
	Initialize,
	AfterPush
};

/**
 * The root widget of one local player's UI: a set of named layers (UI.Layer.Game, .GameMenu,
 * .Menu, .Modal), each a CommonUI activatable-widget stack. Create a Blueprint subclass, place the
 * stacks, and call RegisterLayer for each one in its construction.
 */
UCLASS(MinimalAPI, Abstract, meta = (DisableNativeTick))
class UPrimaryGameLayout : public UCommonUserWidget
{
	GENERATED_BODY()

public:
	static COMMONGAME_API UPrimaryGameLayout* GetPrimaryGameLayoutForPrimaryPlayer(const UObject* WorldContextObject);
	static COMMONGAME_API UPrimaryGameLayout* GetPrimaryGameLayout(APlayerController* PlayerController);
	static COMMONGAME_API UPrimaryGameLayout* GetPrimaryGameLayout(ULocalPlayer* LocalPlayer);

	COMMONGAME_API UPrimaryGameLayout(const FObjectInitializer& ObjectInitializer);

	/** A dormant layout is kept but hidden and ignores input (e.g. an inactive split-screen player). */
	COMMONGAME_API void SetIsDormant(bool bInDormant);
	bool IsDormant() const { return bIsDormant; }

	/** Pushes ActivatableWidgetClass onto LayerName. Returns the instance, or null if the layer is not registered. */
	template <typename ActivatableWidgetT = UCommonActivatableWidget>
	ActivatableWidgetT* PushWidgetToLayerStack(FGameplayTag LayerName, UClass* ActivatableWidgetClass)
	{
		return PushWidgetToLayerStack<ActivatableWidgetT>(LayerName, ActivatableWidgetClass, [](ActivatableWidgetT&) {});
	}

	/** As above; InitInstanceFunc runs on the new instance before it is added. */
	template <typename ActivatableWidgetT = UCommonActivatableWidget>
	ActivatableWidgetT* PushWidgetToLayerStack(FGameplayTag LayerName, UClass* ActivatableWidgetClass, TFunctionRef<void(ActivatableWidgetT&)> InitInstanceFunc)
	{
		static_assert(TIsDerivedFrom<ActivatableWidgetT, UCommonActivatableWidget>::IsDerived, "Only activatable widgets can be pushed to a layer.");

		if (UCommonActivatableWidgetContainerBase* Layer = GetLayerWidget(LayerName))
		{
			return Layer->AddWidget<ActivatableWidgetT>(ActivatableWidgetClass, InitInstanceFunc);
		}
		return nullptr;
	}

	/** Streams the class in, then pushes it. StateFunc reports Initialize, AfterPush or Canceled. */
	template <typename ActivatableWidgetT = UCommonActivatableWidget>
	TSharedPtr<FStreamableHandle> PushWidgetToLayerStackAsync(FGameplayTag LayerName, bool bSuspendInputUntilComplete, TSoftClassPtr<UCommonActivatableWidget> ActivatableWidgetClass)
	{
		return PushWidgetToLayerStackAsync<ActivatableWidgetT>(LayerName, bSuspendInputUntilComplete, ActivatableWidgetClass, [](EAsyncWidgetLayerState, ActivatableWidgetT*) {});
	}

	template <typename ActivatableWidgetT = UCommonActivatableWidget>
	TSharedPtr<FStreamableHandle> PushWidgetToLayerStackAsync(FGameplayTag LayerName, bool bSuspendInputUntilComplete, TSoftClassPtr<UCommonActivatableWidget> ActivatableWidgetClass, TFunction<void(EAsyncWidgetLayerState, ActivatableWidgetT*)> StateFunc)
	{
		static_assert(TIsDerivedFrom<ActivatableWidgetT, UCommonActivatableWidget>::IsDerived, "Only activatable widgets can be pushed to a layer.");

		static const FName NAME_PushingWidgetToLayer(TEXT("PushingWidgetToLayer"));
		const FName SuspendToken = bSuspendInputUntilComplete ? UCommonUIExtensions::SuspendInputForPlayer(GetOwningPlayer(), NAME_PushingWidgetToLayer) : NAME_None;

		TSharedPtr<FStreamableHandle> Handle = UAssetManager::GetStreamableManager().RequestAsyncLoad(
			ActivatableWidgetClass.ToSoftObjectPath(),
			FStreamableDelegate::CreateWeakLambda(this, [this, LayerName, ActivatableWidgetClass, StateFunc, SuspendToken]()
			{
				UCommonUIExtensions::ResumeInputForPlayer(GetOwningPlayer(), SuspendToken);

				ActivatableWidgetT* Widget = PushWidgetToLayerStack<ActivatableWidgetT>(LayerName, ActivatableWidgetClass.Get(), [&StateFunc](ActivatableWidgetT& NewWidget)
				{
					StateFunc(EAsyncWidgetLayerState::Initialize, &NewWidget);
				});
				StateFunc(EAsyncWidgetLayerState::AfterPush, Widget);
			}));

		if (Handle.IsValid())
		{
			Handle->BindCancelDelegate(FStreamableDelegate::CreateWeakLambda(this, [this, StateFunc, SuspendToken]()
			{
				UCommonUIExtensions::ResumeInputForPlayer(GetOwningPlayer(), SuspendToken);
				StateFunc(EAsyncWidgetLayerState::Canceled, nullptr);
			}));
		}
		else
		{
			UCommonUIExtensions::ResumeInputForPlayer(GetOwningPlayer(), SuspendToken);
			StateFunc(EAsyncWidgetLayerState::Canceled, nullptr);
		}
		return Handle;
	}

	/** Removes ActivatableWidget from whichever layer holds it. */
	COMMONGAME_API void FindAndRemoveWidgetFromLayer(UCommonActivatableWidget* ActivatableWidget);

	/** The container registered for LayerName, or null. */
	COMMONGAME_API UCommonActivatableWidgetContainerBase* GetLayerWidget(FGameplayTag LayerName);

protected:
	/** Registers a container as a named layer. Call from the layout Blueprint. */
	UFUNCTION(BlueprintCallable, Category = "Layer")
	COMMONGAME_API void RegisterLayer(UPARAM(meta = (Categories = "UI.Layer")) FGameplayTag LayerTag, UCommonActivatableWidgetContainerBase* LayerWidget);

	COMMONGAME_API virtual void OnIsDormantChanged();

private:
	bool bIsDormant = false;

	UPROPERTY(Transient, meta = (Categories = "UI.Layer"))
	TMap<FGameplayTag, TObjectPtr<UCommonActivatableWidgetContainerBase>> Layers;
};
