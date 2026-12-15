// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "GameUIPolicy.h"

#include "CommonLocalPlayer.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "GameFramework/PlayerController.h"
#include "GameUIManagerSubsystem.h"
#include "PrimaryGameLayout.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(GameUIPolicy)

DEFINE_LOG_CATEGORY_STATIC(LogCommonGameUI, Log, All);

UGameUIPolicy* UGameUIPolicy::GetGameUIPolicy(const UObject* WorldContextObject)
{
	if (UWorld* World = GEngine->GetWorldFromContextObject(WorldContextObject, EGetWorldErrorMode::LogAndReturnNull))
	{
		if (UGameInstance* GameInstance = World->GetGameInstance())
		{
			if (UGameUIManagerSubsystem* UIManager = GameInstance->GetSubsystem<UGameUIManagerSubsystem>())
			{
				return UIManager->GetCurrentUIPolicy();
			}
		}
	}
	return nullptr;
}

UGameUIManagerSubsystem* UGameUIPolicy::GetOwningUIManager() const
{
	return CastChecked<UGameUIManagerSubsystem>(GetOuter());
}

UWorld* UGameUIPolicy::GetWorld() const
{
	return GetOwningUIManager()->GetGameInstance()->GetWorld();
}

UPrimaryGameLayout* UGameUIPolicy::GetRootLayout(const UCommonLocalPlayer* LocalPlayer) const
{
	const FRootViewportLayoutInfo* LayoutInfo = RootViewportLayouts.FindByKey(LocalPlayer);
	return LayoutInfo ? LayoutInfo->RootLayout : nullptr;
}

bool UGameUIPolicy::ShouldShowLayoutFor(const UCommonLocalPlayer* LocalPlayer) const
{
	if (LocalMultiplayerInteractionMode == ELocalMultiplayerInteractionMode::Simultaneous)
	{
		return true;
	}
	const UGameInstance* GameInstance = GetOwningUIManager()->GetGameInstance();
	return GameInstance && GameInstance->GetFirstGamePlayer() == LocalPlayer;
}

void UGameUIPolicy::NotifyPlayerAdded(UCommonLocalPlayer* LocalPlayer)
{
	auto HandleControllerSet = [this](UCommonLocalPlayer* InLocalPlayer, APlayerController* /*PlayerController*/)
	{
		NotifyPlayerRemoved(InLocalPlayer);

		if (FRootViewportLayoutInfo* LayoutInfo = RootViewportLayouts.FindByKey(InLocalPlayer))
		{
			AddLayoutToViewport(InLocalPlayer, LayoutInfo->RootLayout);
			LayoutInfo->bAddedToViewport = true;
		}
		else
		{
			CreateLayoutWidget(InLocalPlayer);
		}
	};

	// A new controller (seamless travel, respawn of the controller) gets the existing layout back.
	LocalPlayer->OnPlayerControllerSet.AddWeakLambda(this, HandleControllerSet);

	if (APlayerController* PC = LocalPlayer->GetPlayerController(GetWorld()))
	{
		HandleControllerSet(LocalPlayer, PC);
	}
}

void UGameUIPolicy::NotifyPlayerRemoved(UCommonLocalPlayer* LocalPlayer)
{
	if (FRootViewportLayoutInfo* LayoutInfo = RootViewportLayouts.FindByKey(LocalPlayer))
	{
		RemoveLayoutFromViewport(LocalPlayer, LayoutInfo->RootLayout);
		LayoutInfo->bAddedToViewport = false;
	}
}

void UGameUIPolicy::NotifyPlayerDestroyed(UCommonLocalPlayer* LocalPlayer)
{
	NotifyPlayerRemoved(LocalPlayer);
	LocalPlayer->OnPlayerControllerSet.RemoveAll(this);

	const int32 LayoutIndex = RootViewportLayouts.IndexOfByKey(LocalPlayer);
	if (LayoutIndex != INDEX_NONE)
	{
		UPrimaryGameLayout* Layout = RootViewportLayouts[LayoutIndex].RootLayout;
		RootViewportLayouts.RemoveAt(LayoutIndex);
		RemoveLayoutFromViewport(LocalPlayer, Layout);
		OnRootLayoutReleased(LocalPlayer, Layout);
	}
}

void UGameUIPolicy::AddLayoutToViewport(UCommonLocalPlayer* LocalPlayer, UPrimaryGameLayout* Layout)
{
	if (Layout == nullptr || !ShouldShowLayoutFor(LocalPlayer))
	{
		return;
	}

	UE_LOG(LogCommonGameUI, Log, TEXT("Adding root layout %s for %s."), *GetNameSafe(Layout), *GetNameSafe(LocalPlayer));
	Layout->SetPlayerContext(FLocalPlayerContext(LocalPlayer));
	Layout->AddToPlayerScreen(1000);
	OnRootLayoutAddedToViewport(LocalPlayer, Layout);
}

void UGameUIPolicy::RemoveLayoutFromViewport(UCommonLocalPlayer* LocalPlayer, UPrimaryGameLayout* Layout)
{
	if (Layout == nullptr || !Layout->IsInViewport())
	{
		return;
	}

	UE_LOG(LogCommonGameUI, Log, TEXT("Removing root layout %s for %s."), *GetNameSafe(Layout), *GetNameSafe(LocalPlayer));
	Layout->RemoveFromParent();
	OnRootLayoutRemovedFromViewport(LocalPlayer, Layout);
}

void UGameUIPolicy::OnRootLayoutAddedToViewport(UCommonLocalPlayer* LocalPlayer, UPrimaryGameLayout* Layout)
{
}

void UGameUIPolicy::OnRootLayoutRemovedFromViewport(UCommonLocalPlayer* LocalPlayer, UPrimaryGameLayout* Layout)
{
}

void UGameUIPolicy::OnRootLayoutReleased(UCommonLocalPlayer* LocalPlayer, UPrimaryGameLayout* Layout)
{
}

void UGameUIPolicy::CreateLayoutWidget(UCommonLocalPlayer* LocalPlayer)
{
	APlayerController* PlayerController = LocalPlayer->GetPlayerController(GetWorld());
	if (PlayerController == nullptr)
	{
		return;
	}

	const TSubclassOf<UPrimaryGameLayout> LayoutWidgetClass = GetLayoutWidgetClass(LocalPlayer);
	if (!ensureMsgf(LayoutWidgetClass && !LayoutWidgetClass->HasAnyClassFlags(CLASS_Abstract), TEXT("UI policy %s has no concrete LayoutClass."), *GetNameSafe(this)))
	{
		return;
	}

	UPrimaryGameLayout* NewLayout = CreateWidget<UPrimaryGameLayout>(PlayerController, LayoutWidgetClass);
	RootViewportLayouts.Emplace(LocalPlayer, NewLayout, true);
	AddLayoutToViewport(LocalPlayer, NewLayout);
}

TSubclassOf<UPrimaryGameLayout> UGameUIPolicy::GetLayoutWidgetClass(UCommonLocalPlayer* LocalPlayer)
{
	return LayoutClass.LoadSynchronous();
}
