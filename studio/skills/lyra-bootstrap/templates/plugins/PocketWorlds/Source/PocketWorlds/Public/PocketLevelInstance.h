// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "UObject/Object.h"

#include "PocketLevelInstance.generated.h"

class ULevelStreamingDynamic;
class ULocalPlayer;
class UPocketLevel;
class UPocketLevelInstance;
class UPocketLevelSubsystem;
class UWorld;

DECLARE_MULTICAST_DELEGATE_OneParam(FPocketLevelInstanceEvent, UPocketLevelInstance*);

/** One local player's streamed copy of a UPocketLevel. Created by UPocketLevelSubsystem. */
UCLASS(MinimalAPI, Within = PocketLevelSubsystem, BlueprintType)
class UPocketLevelInstance : public UObject
{
	GENERATED_BODY()

public:
	/** Makes the level visible (loading it first if needed). */
	POCKETWORLDS_API void StreamIn();

	/** Hides the level; it stays loaded. */
	POCKETWORLDS_API void StreamOut();

	/** Calls Callback once the level is loaded and visible — immediately if it already is. */
	POCKETWORLDS_API FDelegateHandle AddReadyCallback(FPocketLevelInstanceEvent::FDelegate Callback);
	POCKETWORLDS_API void RemoveReadyCallback(FDelegateHandle CallbackToRemove);

	POCKETWORLDS_API bool IsReady() const;

	ULocalPlayer* GetLocalPlayer() const { return LocalPlayer; }
	UPocketLevel* GetPocketLevel() const { return PocketLevel; }
	ULevelStreamingDynamic* GetStreamingLevel() const { return StreamingPocketLevel; }

	//~ Begin UObject interface
	POCKETWORLDS_API virtual void BeginDestroy() override;
	virtual UWorld* GetWorld() const override { return World.Get(); }
	//~ End UObject interface

private:
	friend UPocketLevelSubsystem;

	bool Initialize(ULocalPlayer* InLocalPlayer, UPocketLevel* InPocketLevel, const FVector& InSpawnPoint);

	UFUNCTION()
	void HandlePocketLevelLoaded();

	UFUNCTION()
	void HandlePocketLevelShown();

	UPROPERTY()
	TObjectPtr<ULocalPlayer> LocalPlayer;

	UPROPERTY()
	TObjectPtr<UPocketLevel> PocketLevel;

	UPROPERTY()
	TObjectPtr<ULevelStreamingDynamic> StreamingPocketLevel;

	TWeakObjectPtr<UWorld> World;
	FPocketLevelInstanceEvent OnReadyEvent;
};
