// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Subsystems/GameInstanceSubsystem.h"
#include "SubtitleDisplayOptions.h"

#include "SubtitleDisplaySubsystem.generated.h"

class ULocalPlayer;

/** The player's subtitle look, as chosen in the settings screen. */
USTRUCT(BlueprintType)
struct FSubtitleFormat
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Display Info")
	ESubtitleDisplayTextSize SubtitleTextSize = ESubtitleDisplayTextSize::Medium;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Display Info")
	ESubtitleDisplayTextColor SubtitleTextColor = ESubtitleDisplayTextColor::White;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Display Info")
	ESubtitleDisplayTextBorder SubtitleTextBorder = ESubtitleDisplayTextBorder::None;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Display Info")
	ESubtitleDisplayBackgroundOpacity SubtitleBackgroundOpacity = ESubtitleDisplayBackgroundOpacity::Medium;
};

/** Holds the current subtitle format and tells subtitle widgets when it changes. */
UCLASS(MinimalAPI, DisplayName = "Subtitle Display")
class USubtitleDisplaySubsystem : public UGameInstanceSubsystem
{
	GENERATED_BODY()

public:
	DECLARE_EVENT_OneParam(USubtitleDisplaySubsystem, FDisplayFormatChangedEvent, const FSubtitleFormat& /*DisplayFormat*/);

	/** The subsystem for LocalPlayer's game instance, or null. */
	static GAMESUBTITLES_API USubtitleDisplaySubsystem* Get(const ULocalPlayer* LocalPlayer);

	GAMESUBTITLES_API const FSubtitleFormat& GetSubtitleDisplayOptions() const { return SubtitleFormat; }
	GAMESUBTITLES_API void SetSubtitleDisplayOptions(const FSubtitleFormat& InOptions);

	/** Broadcast whenever SetSubtitleDisplayOptions changes the format. */
	FDisplayFormatChangedEvent DisplayFormatChangedEvent;

private:
	UPROPERTY()
	FSubtitleFormat SubtitleFormat;
};
