// Fixture for test_check_specifiers.py: typical invented / misplaced specifiers.
#pragma once
#include "Hallucinated.generated.h"

UCLASS(BlueprintType, Blueprintable)
class UHallucinated : public UObject
{
	GENERATED_BODY()
public:
	// clean: every name is real
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Stats", meta = (ClampMin = "0", UIMin = "0"))
	float Health = 100.f;

	// invented meta key (compiles, does nothing) -> UNKNOWN_META
	UPROPERTY(EditAnywhere, Category = "Stats", meta = (ClampRange = "0,100"))
	float Armor = 0.f;

	// meta key written bare -> META_USED_BARE
	UPROPERTY(EditAnywhere, ClampMin = "0", Category = "Stats")
	int32 Level = 1;

	// main specifier inside meta -> MAIN_IN_META
	UPROPERTY(EditAnywhere, Category = "Stats", meta = (BlueprintReadOnly))
	int32 Gold = 0;

	// two visibility specifiers -> INCOMPATIBLE
	UPROPERTY(EditAnywhere, VisibleAnywhere, Category = "Stats")
	int32 Xp = 0;

	// invented bare specifier -> UNKNOWN_MAIN
	UPROPERTY(EditAnywhere, ReplicatedAlways, Category = "Net")
	int32 Score = 0;

	// benui documents SerializeText, but UE 5.8.4's UHT has no such specifier -> NOT_IN_UHT
	UPROPERTY(EditAnywhere, SerializeText, Category = "Stats")
	int32 Legacy = 0;

	// bare DisplayName is accepted by UHT -> no observation
	UPROPERTY(EditAnywhere, Category = "Stats", DisplayName = "Mana Pool")
	float Mana = 0.f;

	// clean function with meta
	UFUNCTION(BlueprintCallable, Category = "Stats", meta = (DisplayName = "Heal", AdvancedDisplay = "Amount"))
	void Heal(float Amount);

	// UFUNCTION meta key that only exists for UPROPERTY -> META_OTHER_MACRO
	UFUNCTION(BlueprintCallable, Category = "Stats", meta = (ClampMin = "0"))
	void Damage(float Amount);
};
