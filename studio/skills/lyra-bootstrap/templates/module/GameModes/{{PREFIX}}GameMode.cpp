// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "GameModes/{{PREFIX}}GameMode.h"

#include "Character/{{PREFIX}}Character.h"
#include "Character/{{PREFIX}}PawnData.h"
#include "Character/{{PREFIX}}PawnExtensionComponent.h"
#include "Engine/AssetManager.h"
#include "Engine/World.h"
#include "GameModes/{{PREFIX}}ExperienceDefinition.h"
#include "GameModes/{{PREFIX}}ExperienceManagerComponent.h"
#include "GameModes/{{PREFIX}}ExperienceSettings.h"
#include "GameModes/{{PREFIX}}GameState.h"
#include "GameModes/{{PREFIX}}WorldSettings.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Player/{{PREFIX}}PlayerController.h"
#include "Player/{{PREFIX}}PlayerState.h"
#include "System/{{PREFIX}}AssetManager.h"
#include "TimerManager.h"
#include "UI/{{PREFIX}}HUD.h"
#include "{{PREFIX}}LogChannels.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME({{PREFIX}}GameMode)

A{{PREFIX}}GameMode::A{{PREFIX}}GameMode(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	GameStateClass = A{{PREFIX}}GameState::StaticClass();
	PlayerControllerClass = A{{PREFIX}}PlayerController::StaticClass();
	PlayerStateClass = A{{PREFIX}}PlayerState::StaticClass();
	DefaultPawnClass = A{{PREFIX}}Character::StaticClass();
	HUDClass = A{{PREFIX}}HUD::StaticClass();
}

const U{{PREFIX}}PawnData* A{{PREFIX}}GameMode::GetPawnDataForController(const AController* InController) const
{
	if (InController)
	{
		if (const A{{PREFIX}}PlayerState* PS = InController->GetPlayerState<A{{PREFIX}}PlayerState>())
		{
			if (const U{{PREFIX}}PawnData* PawnData = PS->GetPawnData<U{{PREFIX}}PawnData>())
			{
				return PawnData;
			}
		}
	}

	check(GameState);
	const U{{PREFIX}}ExperienceManagerComponent* ExperienceComponent = GameState->FindComponentByClass<U{{PREFIX}}ExperienceManagerComponent>();
	if (ExperienceComponent && ExperienceComponent->IsExperienceLoaded())
	{
		const U{{PREFIX}}ExperienceDefinition* Experience = ExperienceComponent->GetCurrentExperienceChecked();
		if (Experience->DefaultPawnData)
		{
			return Experience->DefaultPawnData;
		}
		return U{{PREFIX}}AssetManager::Get().GetDefaultPawnData();
	}

	// Not loaded yet: no pawn can be spawned.
	return nullptr;
}

void A{{PREFIX}}GameMode::InitGame(const FString& MapName, const FString& Options, FString& ErrorMessage)
{
	Super::InitGame(MapName, Options, ErrorMessage);

	// Wait a frame so the world (and its settings) are fully up before choosing.
	GetWorld()->GetTimerManager().SetTimerForNextTick(this, &ThisClass::HandleMatchAssignmentIfNotExpectingOne);
}

void A{{PREFIX}}GameMode::HandleMatchAssignmentIfNotExpectingOne()
{
	const FPrimaryAssetType ExperienceType(U{{PREFIX}}ExperienceDefinition::StaticClass()->GetFName());
	FPrimaryAssetId ExperienceId;
	FString ExperienceIdSource;

	// 1. URL option: ?Experience=Name
	if (UGameplayStatics::HasOption(OptionsString, TEXT("Experience")))
	{
		const FString FromOptions = UGameplayStatics::ParseOption(OptionsString, TEXT("Experience"));
		ExperienceId = FPrimaryAssetId(ExperienceType, FName(*FromOptions));
		ExperienceIdSource = TEXT("OptionsString");
	}

	// 2. Command line: -Experience=Name (or Type:Name)
	if (!ExperienceId.IsValid())
	{
		FString FromCommandLine;
		if (FParse::Value(FCommandLine::Get(), TEXT("Experience="), FromCommandLine))
		{
			ExperienceId = FPrimaryAssetId::ParseTypeAndName(FromCommandLine);
			if (!ExperienceId.PrimaryAssetType.IsValid())
			{
				ExperienceId = FPrimaryAssetId(ExperienceType, FName(*FromCommandLine));
			}
			ExperienceIdSource = TEXT("CommandLine");
		}
	}

	// 3. The map's world settings.
	if (!ExperienceId.IsValid())
	{
		if (const A{{PREFIX}}WorldSettings* TypedWorldSettings = Cast<A{{PREFIX}}WorldSettings>(GetWorldSettings()))
		{
			ExperienceId = TypedWorldSettings->GetDefaultGameplayExperience();
			ExperienceIdSource = TEXT("WorldSettings");
		}
	}

	FAssetData Dummy;
	if (ExperienceId.IsValid() && !UAssetManager::Get().GetPrimaryAssetData(ExperienceId, Dummy))
	{
		UE_LOG(Log{{PREFIX}}Experience, Error, TEXT("EXPERIENCE: %s (from %s) is not a known primary asset; check the asset manager scan for {{PREFIX}}ExperienceDefinition. Falling back to the default."), *ExperienceId.ToString(), *ExperienceIdSource);
		ExperienceId = FPrimaryAssetId();
	}

	// 4. Project Settings → Game → {{PREFIX}} Experiences.
	if (!ExperienceId.IsValid())
	{
		ExperienceId = GetDefault<U{{PREFIX}}ExperienceSettings>()->DefaultExperience;
		ExperienceIdSource = TEXT("ProjectDefault");
	}

	if (!ExperienceId.IsValid())
	{
		UE_LOG(Log{{PREFIX}}Experience, Error, TEXT("EXPERIENCE: none selected. Set the map's world settings DefaultGameplayExperience or Project Settings → Game → {{PREFIX}} Experiences → DefaultExperience."));
		return;
	}

	// The project default is not checked above; a fresh project has the setting before the asset exists.
	if (!UAssetManager::Get().GetPrimaryAssetData(ExperienceId, Dummy))
	{
		UE_LOG(Log{{PREFIX}}Experience, Error, TEXT("EXPERIENCE: the project default %s does not exist yet. Create it (a Blueprint class with parent {{PREFIX}}ExperienceDefinition under /Game/System/Experiences) or change DefaultExperience."), *ExperienceId.ToString());
		return;
	}

	OnMatchAssignmentGiven(ExperienceId, ExperienceIdSource);
}

void A{{PREFIX}}GameMode::OnMatchAssignmentGiven(FPrimaryAssetId ExperienceId, const FString& ExperienceIdSource)
{
	UE_LOG(Log{{PREFIX}}Experience, Log, TEXT("EXPERIENCE: Identified %s (source: %s)"), *ExperienceId.ToString(), *ExperienceIdSource);

	U{{PREFIX}}ExperienceManagerComponent* ExperienceComponent = GameState->FindComponentByClass<U{{PREFIX}}ExperienceManagerComponent>();
	check(ExperienceComponent);
	ExperienceComponent->SetCurrentExperience(ExperienceId);
}

void A{{PREFIX}}GameMode::InitGameState()
{
	Super::InitGameState();

	U{{PREFIX}}ExperienceManagerComponent* ExperienceComponent = GameState->FindComponentByClass<U{{PREFIX}}ExperienceManagerComponent>();
	check(ExperienceComponent);
	ExperienceComponent->CallOrRegister_OnExperienceLoaded(FOn{{PREFIX}}ExperienceLoaded::FDelegate::CreateUObject(this, &ThisClass::OnExperienceLoaded));
}

void A{{PREFIX}}GameMode::OnExperienceLoaded(const U{{PREFIX}}ExperienceDefinition* CurrentExperience)
{
	// Players who joined while the experience loaded have no pawn yet: spawn them now.
	for (FConstPlayerControllerIterator Iterator = GetWorld()->GetPlayerControllerIterator(); Iterator; ++Iterator)
	{
		APlayerController* PC = Iterator->Get();
		if (PC && PC->GetPawn() == nullptr && PlayerCanRestart(PC))
		{
			RestartPlayer(PC);
		}
	}
}

bool A{{PREFIX}}GameMode::IsExperienceLoaded() const
{
	check(GameState);
	const U{{PREFIX}}ExperienceManagerComponent* ExperienceComponent = GameState->FindComponentByClass<U{{PREFIX}}ExperienceManagerComponent>();
	return ExperienceComponent && ExperienceComponent->IsExperienceLoaded();
}

UClass* A{{PREFIX}}GameMode::GetDefaultPawnClassForController_Implementation(AController* InController)
{
	if (const U{{PREFIX}}PawnData* PawnData = GetPawnDataForController(InController))
	{
		if (PawnData->PawnClass)
		{
			return PawnData->PawnClass;
		}
	}
	return Super::GetDefaultPawnClassForController_Implementation(InController);
}

APawn* A{{PREFIX}}GameMode::SpawnDefaultPawnAtTransform_Implementation(AController* NewPlayer, const FTransform& SpawnTransform)
{
	FActorSpawnParameters SpawnInfo;
	SpawnInfo.Instigator = GetInstigator();
	SpawnInfo.ObjectFlags |= RF_Transient;
	SpawnInfo.bDeferConstruction = true;

	UClass* PawnClass = GetDefaultPawnClassForController(NewPlayer);
	if (PawnClass == nullptr)
	{
		UE_LOG(Log{{PREFIX}}, Error, TEXT("Game mode could not find a pawn class for %s."), *GetNameSafe(NewPlayer));
		return nullptr;
	}

	APawn* SpawnedPawn = GetWorld()->SpawnActor<APawn>(PawnClass, SpawnTransform, SpawnInfo);
	if (SpawnedPawn == nullptr)
	{
		UE_LOG(Log{{PREFIX}}, Error, TEXT("Game mode could not spawn %s for %s."), *GetNameSafe(PawnClass), *GetNameSafe(NewPlayer));
		return nullptr;
	}

	// PawnData goes in before construction finishes, so the init chain sees it from the start.
	if (U{{PREFIX}}PawnExtensionComponent* PawnExtension = U{{PREFIX}}PawnExtensionComponent::FindPawnExtensionComponent(SpawnedPawn))
	{
		if (const U{{PREFIX}}PawnData* PawnData = GetPawnDataForController(NewPlayer))
		{
			PawnExtension->SetPawnData(PawnData);
		}
		else
		{
			UE_LOG(Log{{PREFIX}}, Error, TEXT("Game mode was unable to set PawnData on the spawned pawn [%s]."), *GetNameSafe(SpawnedPawn));
		}
	}

	SpawnedPawn->FinishSpawning(SpawnTransform);
	return SpawnedPawn;
}

void A{{PREFIX}}GameMode::HandleStartingNewPlayer_Implementation(APlayerController* NewPlayer)
{
	// Spawning waits for the experience: OnExperienceLoaded restarts anyone skipped here.
	if (IsExperienceLoaded())
	{
		Super::HandleStartingNewPlayer_Implementation(NewPlayer);
	}
}

void A{{PREFIX}}GameMode::FailedToRestartPlayer(AController* NewPlayer)
{
	Super::FailedToRestartPlayer(NewPlayer);

	// Retry only when there is a pawn class to spawn (the experience may still be loading).
	if (GetDefaultPawnClassForController(NewPlayer) != nullptr)
	{
		if (APlayerController* NewPC = Cast<APlayerController>(NewPlayer))
		{
			if (PlayerCanRestart(NewPC))
			{
				RequestPlayerRestartNextFrame(NewPlayer, false);
			}
		}
	}
}

void A{{PREFIX}}GameMode::RequestPlayerRestartNextFrame(AController* Controller, bool bForceReset)
{
	if (bForceReset && Controller)
	{
		Controller->Reset();
	}

	if (APlayerController* PC = Cast<APlayerController>(Controller))
	{
		GetWorldTimerManager().SetTimerForNextTick(PC, &APlayerController::ServerRestartPlayer_Implementation);
	}
}
