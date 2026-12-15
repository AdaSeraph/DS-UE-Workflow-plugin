// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "Widgets/UIExtensionPointWidget.h"

#include "Blueprint/UserWidget.h"
#include "CommonLocalPlayer.h"
#include "Engine/World.h"
#include "GameFramework/PlayerState.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(UIExtensionPointWidget)

UUIExtensionPointWidget::UUIExtensionPointWidget(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
}

TSharedRef<SWidget> UUIExtensionPointWidget::RebuildWidget()
{
	if (!IsDesignTime() && ExtensionPointTag.IsValid())
	{
		ResetExtensionPoint();
		RegisterExtensionPoint();

		if (UCommonLocalPlayer* LocalPlayer = Cast<UCommonLocalPlayer>(GetOwningLocalPlayer()))
		{
			BoundLocalPlayer = LocalPlayer;
			PlayerStateSetHandle = LocalPlayer->CallAndRegister_OnPlayerStateSet(
				UCommonLocalPlayer::FPlayerStateSetDelegate::FDelegate::CreateUObject(this, &ThisClass::RegisterExtensionPointForPlayerState));
		}
	}

	return Super::RebuildWidget();
}

void UUIExtensionPointWidget::ReleaseSlateResources(bool bReleaseChildren)
{
	ResetExtensionPoint();
	Super::ReleaseSlateResources(bReleaseChildren);
}

void UUIExtensionPointWidget::ResetExtensionPoint()
{
	ResetInternal();
	ExtensionMapping.Reset();

	for (FUIExtensionPointHandle& Handle : ExtensionPointHandles)
	{
		Handle.Unregister();
	}
	ExtensionPointHandles.Reset();

	PlayerStatePointHandle.Unregister();
	PlayerStatePointHandle = FUIExtensionPointHandle();

	if (UCommonLocalPlayer* LocalPlayer = BoundLocalPlayer.Get())
	{
		LocalPlayer->OnPlayerStateSet.Remove(PlayerStateSetHandle);
	}
	PlayerStateSetHandle.Reset();
	BoundLocalPlayer.Reset();
}

TArray<UClass*> UUIExtensionPointWidget::GetAllowedDataClasses() const
{
	TArray<UClass*> AllowedDataClasses;
	AllowedDataClasses.Add(UUserWidget::StaticClass());
	for (UClass* DataClass : DataClasses)
	{
		AllowedDataClasses.AddUnique(DataClass);
	}
	return AllowedDataClasses;
}

void UUIExtensionPointWidget::RegisterExtensionPoint()
{
	UUIExtensionSubsystem* ExtensionSubsystem = GetWorld() ? GetWorld()->GetSubsystem<UUIExtensionSubsystem>() : nullptr;
	if (ExtensionSubsystem == nullptr)
	{
		return;
	}

	const TArray<UClass*> AllowedDataClasses = GetAllowedDataClasses();
	const FExtendExtensionPointDelegate Callback = FExtendExtensionPointDelegate::CreateUObject(this, &ThisClass::OnAddOrRemoveExtension);

	ExtensionPointHandles.Add(ExtensionSubsystem->RegisterExtensionPoint(ExtensionPointTag, ExtensionPointTagMatch, AllowedDataClasses, Callback));
	if (ULocalPlayer* LocalPlayer = GetOwningLocalPlayer())
	{
		ExtensionPointHandles.Add(ExtensionSubsystem->RegisterExtensionPointForContext(ExtensionPointTag, LocalPlayer, ExtensionPointTagMatch, AllowedDataClasses, Callback));
	}
}

void UUIExtensionPointWidget::RegisterExtensionPointForPlayerState(UCommonLocalPlayer* LocalPlayer, APlayerState* PlayerState)
{
	PlayerStatePointHandle.Unregister();
	PlayerStatePointHandle = FUIExtensionPointHandle();

	UUIExtensionSubsystem* ExtensionSubsystem = GetWorld() ? GetWorld()->GetSubsystem<UUIExtensionSubsystem>() : nullptr;
	if (ExtensionSubsystem && PlayerState)
	{
		PlayerStatePointHandle = ExtensionSubsystem->RegisterExtensionPointForContext(ExtensionPointTag, PlayerState, ExtensionPointTagMatch, GetAllowedDataClasses(),
			FExtendExtensionPointDelegate::CreateUObject(this, &ThisClass::OnAddOrRemoveExtension));
	}
}

void UUIExtensionPointWidget::OnAddOrRemoveExtension(EUIExtensionAction Action, const FUIExtensionRequest& Request)
{
	if (Action == EUIExtensionAction::Removed)
	{
		if (UUserWidget* Existing = ExtensionMapping.FindRef(Request.ExtensionHandle))
		{
			RemoveEntryInternal(Existing);
			ExtensionMapping.Remove(Request.ExtensionHandle);
		}
		return;
	}

	if (Request.Data == nullptr || ExtensionMapping.Contains(Request.ExtensionHandle))
	{
		return;
	}

	// A widget extension carries its class directly.
	if (UClass* WidgetClass = Cast<UClass>(Request.Data); WidgetClass && WidgetClass->IsChildOf(UUserWidget::StaticClass()))
	{
		ExtensionMapping.Add(Request.ExtensionHandle, CreateEntryInternal(WidgetClass));
		return;
	}

	// A data extension needs the owner to pick and fill a widget for it.
	if (GetWidgetClassForData.IsBound())
	{
		const TSubclassOf<UUserWidget> EntryClass = GetWidgetClassForData.Execute(Request.Data);
		if (EntryClass)
		{
			UUserWidget* Widget = CreateEntryInternal(EntryClass);
			ExtensionMapping.Add(Request.ExtensionHandle, Widget);
			ConfigureWidgetForData.ExecuteIfBound(Widget, Request.Data);
		}
	}
}
