// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Subsystems/GameInstanceSubsystem.h"

#include "GameUIManagerSubsystem.generated.h"

class UCommonLocalPlayer;
class UGameUIPolicy;

/**
 * Owns the active UGameUIPolicy and tells it when local players come and go.
 *
 * Abstract: the project derives one class (config section of that subclass sets
 * DefaultUIPolicyClass) and only the most-derived class is instantiated.
 */
UCLASS(MinimalAPI, Abstract, Config = Game)
class UGameUIManagerSubsystem : public UGameInstanceSubsystem
{
	GENERATED_BODY()

public:
	//~ Begin USubsystem interface
	COMMONGAME_API virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	COMMONGAME_API virtual void Deinitialize() override;
	COMMONGAME_API virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	//~ End USubsystem interface

	const UGameUIPolicy* GetCurrentUIPolicy() const { return CurrentPolicy; }
	UGameUIPolicy* GetCurrentUIPolicy() { return CurrentPolicy; }

	COMMONGAME_API virtual void NotifyPlayerAdded(UCommonLocalPlayer* LocalPlayer);
	COMMONGAME_API virtual void NotifyPlayerRemoved(UCommonLocalPlayer* LocalPlayer);
	COMMONGAME_API virtual void NotifyPlayerDestroyed(UCommonLocalPlayer* LocalPlayer);

protected:
	COMMONGAME_API void SwitchToPolicy(UGameUIPolicy* InPolicy);

private:
	UPROPERTY(Transient)
	TObjectPtr<UGameUIPolicy> CurrentPolicy = nullptr;

	/** The policy created at startup. Set in the project subclass's config section. */
	UPROPERTY(Config, EditAnywhere, Category = "UI")
	TSoftClassPtr<UGameUIPolicy> DefaultUIPolicyClass;
};
