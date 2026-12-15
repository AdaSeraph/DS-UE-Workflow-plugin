#include "AnimBuildHubGameMode.h"

#include "AnimBuildCharacter.h"
#include "AnimBuildHubHUD.h"
#include "AnimBuildHubPlayerController.h"
#include "GameFramework/Character.h"
#include "Engine/World.h"
#include "Kismet/GameplayStatics.h"
#include "GameFramework/PlayerStart.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"

AAnimBuildHubGameMode::AAnimBuildHubGameMode()
{
	PlayerControllerClass = AAnimBuildHubPlayerController::StaticClass();
	HUDClass = AAnimBuildHubHUD::StaticClass();
	DefaultPawnClass = nullptr;
}

void AAnimBuildHubGameMode::BeginPlay()
{
	Super::BeginPlay();
	SwitchArchitecture(InitialArchitecture.IsNone() ? FName(TEXT("GASP")) : InitialArchitecture);
}

TSubclassOf<ACharacter> AAnimBuildHubGameMode::ResolveArchitectureClass(FName Architecture)
{
	TSubclassOf<ACharacter>* Configured = nullptr;
	if (Architecture == TEXT("GASP"))
	{
		Configured = &GASPCharacterClass;
	}
	else if (Architecture == TEXT("ALS"))
	{
		Configured = &ALSCharacterClass;
	}
	else if (Architecture == TEXT("ALS_GASP"))
	{
		Configured = &ALSGASPCharacterClass;
	}
	if (!Configured)
	{
		return nullptr;
	}
	if (*Configured)
	{
		return *Configured;
	}

	const FString AssetName = Architecture == TEXT("GASP")
		? TEXT("/Game/_AnimBuild/Showcase_GASP/BP_GASP_Showcase.BP_GASP_Showcase_C")
		: Architecture == TEXT("ALS")
		? TEXT("/Game/_AnimBuild/Showcase_ALS/BP_ALS_Showcase.BP_ALS_Showcase_C")
		: TEXT("/Game/_AnimBuild/Showcase_ALS_GASP/BP_ALS_GASP_Showcase.BP_ALS_GASP_Showcase_C");
	*Configured = LoadClass<ACharacter>(nullptr, *AssetName);
	return *Configured;
}

ACharacter* AAnimBuildHubGameMode::SwitchArchitecture(FName Architecture)
{
	if (!GetWorld() || Architecture.IsNone())
	{
		return nullptr;
	}

	APlayerController* PC = GetWorld()->GetFirstPlayerController();
	ACharacter* OldPawn = PC ? Cast<ACharacter>(PC->GetPawn()) : ActivePawn.Get();
	FVector SpawnLocation(0.f, 0.f, 100.f);
	FRotator SpawnRotation = FRotator::ZeroRotator;
	if (OldPawn)
	{
		SpawnLocation = OldPawn->GetActorLocation();
		SpawnRotation = OldPawn->GetActorRotation();
	}
	else if (APlayerStart* Start = Cast<APlayerStart>(UGameplayStatics::GetActorOfClass(GetWorld(), APlayerStart::StaticClass())))
	{
		SpawnLocation = Start->GetActorLocation();
		SpawnRotation = Start->GetActorRotation();
	}

	TSubclassOf<ACharacter> PawnClass = ResolveArchitectureClass(Architecture);
	if (!PawnClass)
	{
		return nullptr;
	}
	if (OldPawn && OldPawn->GetClass() == PawnClass && ActivePawn.Get() == OldPawn)
	{
		return OldPawn;
	}

	if (PC && OldPawn)
	{
		PC->UnPossess();
	}
	if (OldPawn && IsValid(OldPawn))
	{
		OldPawn->Destroy();
	}

	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AdjustIfPossibleButAlwaysSpawn;
	ACharacter* NewPawn = GetWorld()->SpawnActor<ACharacter>(PawnClass, SpawnLocation, SpawnRotation, Params);
	if (!NewPawn)
	{
		return nullptr;
	}
	if (AAnimBuildCharacter* AnimBuildPawn = Cast<AAnimBuildCharacter>(NewPawn))
	{
		AnimBuildPawn->ArchitectureId = Architecture;
	}
	ActivePawn = NewPawn;
	if (PC)
	{
		PC->Possess(NewPawn);
	}
	return NewPawn;
}
