#include "AnimBuildHubHUD.h"

#include "AnimBuildCharacter.h"
#include "AnimBuildALSCharacter.h"
#include "AnimBuildCombatCombo.h"
#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/Character.h"

void AAnimBuildHubHUD::DrawHUD()
{
	Super::DrawHUD();
	if (!Canvas)
	{
		return;
	}

	FString Status = TEXT("AnimLoco Hub  |  F1 GASP  F2 ALS  F3 ALS-GASP  |  Q/E Overlay  |  LMB/R Attack");
	if (const APlayerController* PC = GetOwningPlayerController())
	{
		if (const ACharacter* Character = Cast<ACharacter>(PC->GetPawn()))
		{
			FString Architecture = Character->GetClass()->GetName();
			int32 Overlay = -1;
			if (const AAnimBuildCharacter* Showcase = Cast<AAnimBuildCharacter>(Character))
			{
				Architecture = Showcase->ArchitectureId.ToString();
				Overlay = Showcase->GetOverlayIndex();
			}
			else if (const AAnimBuildALSCharacter* ALS = Cast<AAnimBuildALSCharacter>(Character))
			{
				Architecture = TEXT("ALS_GASP");
				Overlay = ALS->OverlayIndex;
			}
			Status += FString::Printf(TEXT("\nArchitecture: %s  Overlay: %d"), *Architecture, Overlay);
			if (const UAnimBuildCombatComboComponent* Combo = Character->FindComponentByClass<UAnimBuildCombatComboComponent>())
			{
				Status += FString::Printf(TEXT("  Combo: %s  Buffered: %s  Window: %s  MoveCancel: %s"),
					*Combo->CurrentComboId.ToString(),
					Combo->bInputBuffered ? TEXT("Y") : TEXT("N"),
					Combo->bInComboWindow ? TEXT("Y") : TEXT("N"),
					Combo->bCanMoveCancel ? TEXT("Y") : TEXT("N"));
			}
		}
	}

	DrawText(Status, FColor::White, 24.f, 24.f, GEngine ? GEngine->GetSmallFont() : nullptr, 1.f, false);
}
