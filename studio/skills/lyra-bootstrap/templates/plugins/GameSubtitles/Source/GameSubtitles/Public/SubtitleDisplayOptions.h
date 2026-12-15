// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Engine/DataAsset.h"
#include "Fonts/SlateFontInfo.h"
#include "Styling/SlateBrush.h"

#include "SubtitleDisplayOptions.generated.h"

UENUM(BlueprintType)
enum class ESubtitleDisplayTextSize : uint8
{
	ExtraSmall,
	Small,
	Medium,
	Large,
	ExtraLarge,
	MAX UMETA(Hidden)
};

UENUM(BlueprintType)
enum class ESubtitleDisplayTextColor : uint8
{
	White,
	Yellow,
	MAX UMETA(Hidden)
};

UENUM(BlueprintType)
enum class ESubtitleDisplayTextBorder : uint8
{
	None,
	Outline,
	DropShadow,
	MAX UMETA(Hidden)
};

UENUM(BlueprintType)
enum class ESubtitleDisplayBackgroundOpacity : uint8
{
	Clear,
	Low,
	Medium,
	High,
	Solid,
	MAX UMETA(Hidden)
};

/**
 * Art-side lookup tables that turn the player's FSubtitleFormat choices into concrete
 * font sizes, colours, borders and background opacity. One asset per look.
 */
UCLASS(MinimalAPI, BlueprintType)
class USubtitleDisplayOptions : public UDataAsset
{
	GENERATED_BODY()

public:
	UPROPERTY(EditDefaultsOnly, Category = "Display Info")
	FSlateFontInfo Font;

	/** Font size per ESubtitleDisplayTextSize. */
	UPROPERTY(EditDefaultsOnly, Category = "Display Info")
	int32 DisplayTextSizes[(int32)ESubtitleDisplayTextSize::MAX] = { 14, 18, 22, 28, 36 };

	/** Text colour per ESubtitleDisplayTextColor. */
	UPROPERTY(EditDefaultsOnly, Category = "Display Info")
	FLinearColor DisplayTextColors[(int32)ESubtitleDisplayTextColor::MAX] = { FLinearColor::White, FLinearColor::Yellow };

	/** Outline size / shadow offset per ESubtitleDisplayTextBorder. */
	UPROPERTY(EditDefaultsOnly, Category = "Display Info")
	float DisplayBorderSize[(int32)ESubtitleDisplayTextBorder::MAX] = { 0.f, 2.f, 2.f };

	/** Background alpha per ESubtitleDisplayBackgroundOpacity. */
	UPROPERTY(EditDefaultsOnly, Category = "Display Info")
	float DisplayBackgroundOpacity[(int32)ESubtitleDisplayBackgroundOpacity::MAX] = { 0.f, 0.25f, 0.5f, 0.75f, 1.f };

	UPROPERTY(EditDefaultsOnly, Category = "Display Info")
	FSlateBrush BackgroundBrush;
};
