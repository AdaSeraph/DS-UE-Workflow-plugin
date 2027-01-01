#include "AnimBuildHubPlayerController.h"

#include "AnimBuildHubGameMode.h"
#include "Engine/World.h"
#include "InputCoreTypes.h"
#include "Components/InputComponent.h"

void AAnimBuildHubPlayerController::BeginPlay()
{
	Super::BeginPlay();
	bShowMouseCursor = false;
	SetInputMode(FInputModeGameOnly());
}

void AAnimBuildHubPlayerController::SetupInputComponent()
{
	Super::SetupInputComponent();
	if (!InputComponent)
	{
		return;
	}
	InputComponent->BindKey(EKeys::F1, IE_Pressed, this, &AAnimBuildHubPlayerController::SelectGASP);
	InputComponent->BindKey(EKeys::F2, IE_Pressed, this, &AAnimBuildHubPlayerController::SelectALS);
	InputComponent->BindKey(EKeys::F3, IE_Pressed, this, &AAnimBuildHubPlayerController::SelectALSGASP);
}

void AAnimBuildHubPlayerController::SelectGASP()
{
	if (AAnimBuildHubGameMode* Hub = GetWorld() ? GetWorld()->GetAuthGameMode<AAnimBuildHubGameMode>() : nullptr)
	{
		Hub->SwitchArchitecture(TEXT("GASP"));
	}
}

void AAnimBuildHubPlayerController::SelectALS()
{
	if (AAnimBuildHubGameMode* Hub = GetWorld() ? GetWorld()->GetAuthGameMode<AAnimBuildHubGameMode>() : nullptr)
	{
		Hub->SwitchArchitecture(TEXT("ALS"));
	}
}

void AAnimBuildHubPlayerController::SelectALSGASP()
{
	if (AAnimBuildHubGameMode* Hub = GetWorld() ? GetWorld()->GetAuthGameMode<AAnimBuildHubGameMode>() : nullptr)
	{
		Hub->SwitchArchitecture(TEXT("ALS_GASP"));
	}
}
