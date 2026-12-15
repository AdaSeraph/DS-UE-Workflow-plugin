#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "GameFramework/GameModeBase.h"
#include "AnimBuildHubGameMode.generated.h"

/** Game mode that initializes the three-pawn architecture hot-switch hub. */
UCLASS()
class ANIMBUILDRUNTIME_API AAnimBuildHubGameMode : public AGameModeBase
{
	GENERATED_BODY()

public:
	AAnimBuildHubGameMode();

	UPROPERTY(EditDefaultsOnly, BlueprintReadWrite, Category = "Showcase")
	TSubclassOf<ACharacter> GASPCharacterClass;

	UPROPERTY(EditDefaultsOnly, BlueprintReadWrite, Category = "Showcase")
	TSubclassOf<ACharacter> ALSCharacterClass;

	UPROPERTY(EditDefaultsOnly, BlueprintReadWrite, Category = "Showcase")
	TSubclassOf<ACharacter> ALSGASPCharacterClass;

	UPROPERTY(EditDefaultsOnly, BlueprintReadWrite, Category = "Showcase")
	FName InitialArchitecture = FName(TEXT("GASP"));

	UFUNCTION(BlueprintCallable, Category = "Showcase")
	ACharacter* SwitchArchitecture(FName Architecture);

protected:
	virtual void BeginPlay() override;

private:
	TSubclassOf<ACharacter> ResolveArchitectureClass(FName Architecture);
	TWeakObjectPtr<ACharacter> ActivePawn;
};
