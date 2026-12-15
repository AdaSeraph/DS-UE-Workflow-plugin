// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "UObject/Object.h"

#include "GameUIPolicy.generated.h"

class UCommonLocalPlayer;
class UGameUIManagerSubsystem;
class ULocalPlayer;
class UPrimaryGameLayout;

/** Which local players get a root layout on screen. */
UENUM()
enum class ELocalMultiplayerInteractionMode : uint8
{
	/** Only the primary player's layout is shown. */
	PrimaryOnly,

	/** Every player's layout is shown (split screen). */
	Simultaneous
};

/** One local player's root layout and whether it is on screen. */
USTRUCT()
struct FRootViewportLayoutInfo
{
	GENERATED_BODY()

	FRootViewportLayoutInfo() = default;
	FRootViewportLayoutInfo(ULocalPlayer* InLocalPlayer, UPrimaryGameLayout* InRootLayout, bool bIsInViewport)
		: LocalPlayer(InLocalPlayer), RootLayout(InRootLayout), bAddedToViewport(bIsInViewport)
	{
	}

	bool operator==(const ULocalPlayer* OtherLocalPlayer) const { return LocalPlayer == OtherLocalPlayer; }

	UPROPERTY(Transient)
	TObjectPtr<ULocalPlayer> LocalPlayer = nullptr;

	UPROPERTY(Transient)
	TObjectPtr<UPrimaryGameLayout> RootLayout = nullptr;

	UPROPERTY(Transient)
	bool bAddedToViewport = false;
};

/**
 * Decides which root layout widget each local player gets and puts it on screen.
 * Create a Blueprint subclass, set LayoutClass, and name it in the UI manager's config.
 */
UCLASS(MinimalAPI, Abstract, Blueprintable, Within = GameUIManagerSubsystem)
class UGameUIPolicy : public UObject
{
	GENERATED_BODY()

public:
	template <typename GameUIPolicyClass = UGameUIPolicy>
	static GameUIPolicyClass* GetGameUIPolicyAs(const UObject* WorldContextObject)
	{
		return Cast<GameUIPolicyClass>(GetGameUIPolicy(WorldContextObject));
	}

	/** The active policy for WorldContextObject's game instance, or null. */
	static COMMONGAME_API UGameUIPolicy* GetGameUIPolicy(const UObject* WorldContextObject);

	//~ Begin UObject interface
	COMMONGAME_API virtual UWorld* GetWorld() const override;
	//~ End UObject interface

	COMMONGAME_API UGameUIManagerSubsystem* GetOwningUIManager() const;
	COMMONGAME_API UPrimaryGameLayout* GetRootLayout(const UCommonLocalPlayer* LocalPlayer) const;

	ELocalMultiplayerInteractionMode GetLocalMultiplayerInteractionMode() const { return LocalMultiplayerInteractionMode; }

protected:
	COMMONGAME_API void AddLayoutToViewport(UCommonLocalPlayer* LocalPlayer, UPrimaryGameLayout* Layout);
	COMMONGAME_API void RemoveLayoutFromViewport(UCommonLocalPlayer* LocalPlayer, UPrimaryGameLayout* Layout);

	COMMONGAME_API virtual void OnRootLayoutAddedToViewport(UCommonLocalPlayer* LocalPlayer, UPrimaryGameLayout* Layout);
	COMMONGAME_API virtual void OnRootLayoutRemovedFromViewport(UCommonLocalPlayer* LocalPlayer, UPrimaryGameLayout* Layout);
	COMMONGAME_API virtual void OnRootLayoutReleased(UCommonLocalPlayer* LocalPlayer, UPrimaryGameLayout* Layout);

	COMMONGAME_API void CreateLayoutWidget(UCommonLocalPlayer* LocalPlayer);
	COMMONGAME_API TSubclassOf<UPrimaryGameLayout> GetLayoutWidgetClass(UCommonLocalPlayer* LocalPlayer);

private:
	friend UGameUIManagerSubsystem;

	void NotifyPlayerAdded(UCommonLocalPlayer* LocalPlayer);
	void NotifyPlayerRemoved(UCommonLocalPlayer* LocalPlayer);
	void NotifyPlayerDestroyed(UCommonLocalPlayer* LocalPlayer);
	bool ShouldShowLayoutFor(const UCommonLocalPlayer* LocalPlayer) const;

	UPROPERTY(EditAnywhere, Category = "UI")
	ELocalMultiplayerInteractionMode LocalMultiplayerInteractionMode = ELocalMultiplayerInteractionMode::PrimaryOnly;

	/** The root layout widget class created for each player. */
	UPROPERTY(EditAnywhere, Category = "UI")
	TSoftClassPtr<UPrimaryGameLayout> LayoutClass;

	UPROPERTY(Transient)
	TArray<FRootViewportLayoutInfo> RootViewportLayouts;
};
