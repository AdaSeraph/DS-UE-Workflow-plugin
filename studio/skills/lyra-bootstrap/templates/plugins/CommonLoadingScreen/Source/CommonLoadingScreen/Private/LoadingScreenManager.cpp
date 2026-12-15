// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "LoadingScreenManager.h"

#include "Blueprint/UserWidget.h"
#include "CommonLoadingScreenSettings.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/GameViewportClient.h"
#include "Engine/LocalPlayer.h"
#include "Engine/World.h"
#include "Framework/Application/IInputProcessor.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/GameStateBase.h"
#include "GameFramework/PlayerController.h"
#include "LoadingProcessInterface.h"
#include "Misc/App.h"
#include "Modules/ModuleManager.h"
#include "Styling/CoreStyle.h"
#include "UObject/UObjectGlobals.h"
#include "Widgets/Images/SThrobber.h"
#include "Widgets/Layout/SBorder.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(LoadingScreenManager)

IMPLEMENT_MODULE(FDefaultModuleImpl, CommonLoadingScreen)

DEFINE_LOG_CATEGORY_STATIC(LogLoadingScreen, Log, All);

/** Swallows all input while the loading screen is up. */
class FLoadingScreenInputPreProcessor : public IInputProcessor
{
public:
	virtual void Tick(const float DeltaTime, FSlateApplication& SlateApp, TSharedRef<ICursor> Cursor) override {}
	virtual bool HandleKeyDownEvent(FSlateApplication& SlateApp, const FKeyEvent& InKeyEvent) override { return true; }
	virtual bool HandleKeyUpEvent(FSlateApplication& SlateApp, const FKeyEvent& InKeyEvent) override { return true; }
	virtual bool HandleAnalogInputEvent(FSlateApplication& SlateApp, const FAnalogInputEvent& InAnalogInputEvent) override { return true; }
	virtual bool HandleMouseMoveEvent(FSlateApplication& SlateApp, const FPointerEvent& MouseEvent) override { return true; }
	virtual bool HandleMouseButtonDownEvent(FSlateApplication& SlateApp, const FPointerEvent& MouseEvent) override { return true; }
	virtual bool HandleMouseButtonUpEvent(FSlateApplication& SlateApp, const FPointerEvent& MouseEvent) override { return true; }
	virtual bool HandleMouseButtonDoubleClickEvent(FSlateApplication& SlateApp, const FPointerEvent& MouseEvent) override { return true; }
	virtual bool HandleMouseWheelOrGestureEvent(FSlateApplication& SlateApp, const FPointerEvent& InWheelEvent, const FPointerEvent* InGestureEvent) override { return true; }
	virtual const TCHAR* GetDebugName() const override { return TEXT("LoadingScreenInputPreProcessor"); }
};

bool ILoadingProcessInterface::ShouldShowLoadingScreen(UObject* TestObject, FString& OutReason)
{
	if (TestObject != nullptr)
	{
		if (const ILoadingProcessInterface* LoadObserver = Cast<ILoadingProcessInterface>(TestObject))
		{
			FString ObserverReason;
			if (LoadObserver->ShouldShowLoadingScreen(ObserverReason))
			{
				OutReason = ObserverReason.IsEmpty() ? GetPathNameSafe(TestObject) : ObserverReason;
				return true;
			}
		}
	}
	return false;
}

void ULoadingScreenManager::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	FCoreUObjectDelegates::PreLoadMapWithContext.AddUObject(this, &ThisClass::HandlePreLoadMap);
	FCoreUObjectDelegates::PostLoadMapWithWorld.AddUObject(this, &ThisClass::HandlePostLoadMap);
}

void ULoadingScreenManager::Deinitialize()
{
	StopBlockingInput();
	RemoveWidgetFromViewport();
	FCoreUObjectDelegates::PreLoadMapWithContext.RemoveAll(this);
	FCoreUObjectDelegates::PostLoadMapWithWorld.RemoveAll(this);
	Super::Deinitialize();
}

bool ULoadingScreenManager::ShouldCreateSubsystem(UObject* Outer) const
{
	// Clients and standalone only: a dedicated server has no screen.
	const UGameInstance* GameInstance = CastChecked<UGameInstance>(Outer);
	return !GameInstance->IsDedicatedServerInstance();
}

void ULoadingScreenManager::Tick(float DeltaTime)
{
	UpdateLoadingScreen();
}

ETickableTickType ULoadingScreenManager::GetTickableTickType() const
{
	return IsTemplate() ? ETickableTickType::Never : ETickableTickType::Conditional;
}

bool ULoadingScreenManager::IsTickable() const
{
	// Tick only once the game instance has a viewport to draw on.
	const UGameInstance* GameInstance = GetGameInstance();
	return GameInstance && GameInstance->GetGameViewportClient() != nullptr;
}

TStatId ULoadingScreenManager::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(ULoadingScreenManager, STATGROUP_Tickables);
}

UWorld* ULoadingScreenManager::GetTickableGameObjectWorld() const
{
	return GetGameInstance() ? GetGameInstance()->GetWorld() : nullptr;
}

void ULoadingScreenManager::RegisterLoadingProcessor(TScriptInterface<ILoadingProcessInterface> Interface)
{
	ExternalLoadingProcessors.AddUnique(TWeakInterfacePtr<ILoadingProcessInterface>(Interface.GetObject()));
}

void ULoadingScreenManager::UnregisterLoadingProcessor(TScriptInterface<ILoadingProcessInterface> Interface)
{
	ExternalLoadingProcessors.Remove(TWeakInterfacePtr<ILoadingProcessInterface>(Interface.GetObject()));
}

void ULoadingScreenManager::HandlePreLoadMap(const FWorldContext& WorldContext, const FString& MapName)
{
	if (WorldContext.OwningGameInstance == GetGameInstance())
	{
		bCurrentlyInLoadMap = true;

		// LoadMap blocks the game thread: show the screen now rather than on the next tick.
		if (GEngine && GEngine->IsInitialized())
		{
			UpdateLoadingScreen();
		}
	}
}

void ULoadingScreenManager::HandlePostLoadMap(UWorld* World)
{
	if (World && World->GetGameInstance() == GetGameInstance())
	{
		bCurrentlyInLoadMap = false;
	}
}

void ULoadingScreenManager::UpdateLoadingScreen()
{
	const FString PreviousReason = DebugReasonForShowingOrHidingLoadingScreen;

	if (ShouldShowLoadingScreen())
	{
		ShowLoadingScreen();
	}
	else
	{
		HideLoadingScreen();
	}

	const UCommonLoadingScreenSettings* Settings = GetDefault<UCommonLoadingScreenSettings>();
	if (Settings->bLogLoadingScreenReasonChanges && PreviousReason != DebugReasonForShowingOrHidingLoadingScreen)
	{
		UE_LOG(LogLoadingScreen, Log, TEXT("Loading screen %s: %s"), bCurrentlyShowingLoadingScreen ? TEXT("shown") : TEXT("hidden"), *DebugReasonForShowingOrHidingLoadingScreen);
	}
}

bool ULoadingScreenManager::CheckForAnyNeedToShowLoadingScreen()
{
	DebugReasonForShowingOrHidingLoadingScreen = TEXT("Reason for showing/hiding not set");

	UGameInstance* GameInstance = GetGameInstance();
	if (bCurrentlyInLoadMap)
	{
		DebugReasonForShowingOrHidingLoadingScreen = TEXT("Inside LoadMap");
		return true;
	}

	const FWorldContext* Context = GameInstance->GetWorldContext();
	if (Context == nullptr)
	{
		DebugReasonForShowingOrHidingLoadingScreen = TEXT("The game instance has no world context");
		return true;
	}

	UWorld* World = Context->World();
	if (World == nullptr)
	{
		DebugReasonForShowingOrHidingLoadingScreen = TEXT("No world yet");
		return true;
	}

	if (!Context->TravelURL.IsEmpty())
	{
		DebugReasonForShowingOrHidingLoadingScreen = TEXT("Pending travel (TravelURL not empty)");
		return true;
	}

	if (Context->PendingNetGame != nullptr)
	{
		DebugReasonForShowingOrHidingLoadingScreen = TEXT("Connecting to another server (PendingNetGame)");
		return true;
	}

	if (!World->HasBegunPlay())
	{
		DebugReasonForShowingOrHidingLoadingScreen = TEXT("World has not begun play");
		return true;
	}

	if (World->IsInSeamlessTravel())
	{
		DebugReasonForShowingOrHidingLoadingScreen = TEXT("In seamless travel");
		return true;
	}

	AGameStateBase* GameState = World->GetGameState();
	if (GameState == nullptr)
	{
		DebugReasonForShowingOrHidingLoadingScreen = TEXT("Game state has not replicated yet");
		return true;
	}

	// The game state and its components (e.g. the experience manager).
	if (ILoadingProcessInterface::ShouldShowLoadingScreen(GameState, DebugReasonForShowingOrHidingLoadingScreen))
	{
		return true;
	}
	for (UActorComponent* Component : GameState->GetComponents())
	{
		if (ILoadingProcessInterface::ShouldShowLoadingScreen(Component, DebugReasonForShowingOrHidingLoadingScreen))
		{
			return true;
		}
	}

	// Each local player's controller and its components.
	for (ULocalPlayer* LocalPlayer : GameInstance->GetLocalPlayers())
	{
		APlayerController* PC = LocalPlayer ? LocalPlayer->GetPlayerController(World) : nullptr;
		if (PC == nullptr)
		{
			DebugReasonForShowingOrHidingLoadingScreen = TEXT("A local player has no player controller yet");
			return true;
		}

		if (ILoadingProcessInterface::ShouldShowLoadingScreen(PC, DebugReasonForShowingOrHidingLoadingScreen))
		{
			return true;
		}
		for (UActorComponent* Component : PC->GetComponents())
		{
			if (ILoadingProcessInterface::ShouldShowLoadingScreen(Component, DebugReasonForShowingOrHidingLoadingScreen))
			{
				return true;
			}
		}
	}

	for (const TWeakInterfacePtr<ILoadingProcessInterface>& Processor : ExternalLoadingProcessors)
	{
		if (ILoadingProcessInterface::ShouldShowLoadingScreen(Processor.GetObject(), DebugReasonForShowingOrHidingLoadingScreen))
		{
			return true;
		}
	}

	DebugReasonForShowingOrHidingLoadingScreen = TEXT("Nothing is loading");
	return false;
}

bool ULoadingScreenManager::ShouldShowLoadingScreen()
{
	const UCommonLoadingScreenSettings* Settings = GetDefault<UCommonLoadingScreenSettings>();

	if (GIsEditor && !Settings->bShowLoadingScreenInEditor)
	{
		DebugReasonForShowingOrHidingLoadingScreen = TEXT("Loading screen disabled in editor (bShowLoadingScreenInEditor)");
		return false;
	}

	if (CheckForAnyNeedToShowLoadingScreen())
	{
		return true;
	}

	// Hold a little longer so streaming textures settle before the reveal.
	const bool bHoldInThisMode = !GIsEditor || Settings->bHoldLoadingScreenAdditionalSecsEvenInEditor;
	if (bHoldInThisMode && bCurrentlyShowingLoadingScreen && Settings->HoldLoadingScreenAdditionalSecs > 0.f)
	{
		if (TimeLoadingScreenLastDismissed < 0.0)
		{
			TimeLoadingScreenLastDismissed = FPlatformTime::Seconds();
		}
		if (FPlatformTime::Seconds() - TimeLoadingScreenLastDismissed < Settings->HoldLoadingScreenAdditionalSecs)
		{
			DebugReasonForShowingOrHidingLoadingScreen = TEXT("Holding for HoldLoadingScreenAdditionalSecs");
			return true;
		}
	}
	return false;
}

void ULoadingScreenManager::ShowLoadingScreen()
{
	TimeLoadingScreenLastDismissed = -1.0;
	if (bCurrentlyShowingLoadingScreen)
	{
		return;
	}

	UGameInstance* GameInstance = GetGameInstance();
	UGameViewportClient* ViewportClient = GameInstance->GetGameViewportClient();
	if (ViewportClient == nullptr)
	{
		return;
	}

	bCurrentlyShowingLoadingScreen = true;

	const UCommonLoadingScreenSettings* Settings = GetDefault<UCommonLoadingScreenSettings>();
	TSubclassOf<UUserWidget> WidgetClass = Settings->LoadingScreenWidget.TryLoadClass<UUserWidget>();
	if (WidgetClass)
	{
		if (UUserWidget* Widget = UUserWidget::CreateWidgetInstance(*GameInstance, WidgetClass, NAME_None))
		{
			LoadingScreenWidget = Widget->TakeWidget();
		}
	}

	if (!LoadingScreenWidget.IsValid())
	{
		// No widget configured: a plain black screen with a throbber.
		LoadingScreenWidget = SNew(SBorder)
			.BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush"))
			.BorderBackgroundColor(FLinearColor::Black)
			.HAlign(HAlign_Center)
			.VAlign(VAlign_Center)
			[
				SNew(SThrobber)
			];
	}

	ViewportClient->AddViewportWidgetContent(LoadingScreenWidget.ToSharedRef(), Settings->LoadingScreenZOrder);
	StartBlockingInput();
	LoadingScreenVisibilityChanged.Broadcast(true);

	// Draw a frame now: LoadMap may block the game thread right after this.
	if (!GIsEditor && FSlateApplication::IsInitialized())
	{
		FSlateApplication::Get().Tick();
	}
}

void ULoadingScreenManager::HideLoadingScreen()
{
	if (!bCurrentlyShowingLoadingScreen)
	{
		return;
	}

	StopBlockingInput();
	RemoveWidgetFromViewport();
	bCurrentlyShowingLoadingScreen = false;
	TimeLoadingScreenLastDismissed = -1.0;
	LoadingScreenVisibilityChanged.Broadcast(false);
}

void ULoadingScreenManager::RemoveWidgetFromViewport()
{
	if (LoadingScreenWidget.IsValid())
	{
		if (UGameViewportClient* ViewportClient = GetGameInstance() ? GetGameInstance()->GetGameViewportClient() : nullptr)
		{
			ViewportClient->RemoveViewportWidgetContent(LoadingScreenWidget.ToSharedRef());
		}
		LoadingScreenWidget.Reset();
	}
}

void ULoadingScreenManager::StartBlockingInput()
{
	if (!InputPreProcessor.IsValid() && FSlateApplication::IsInitialized())
	{
		InputPreProcessor = MakeShared<FLoadingScreenInputPreProcessor>();
		FSlateApplication::Get().RegisterInputPreProcessor(InputPreProcessor, 0);
	}
}

void ULoadingScreenManager::StopBlockingInput()
{
	if (InputPreProcessor.IsValid())
	{
		if (FSlateApplication::IsInitialized())
		{
			FSlateApplication::Get().UnregisterInputPreProcessor(InputPreProcessor);
		}
		InputPreProcessor.Reset();
	}
}
