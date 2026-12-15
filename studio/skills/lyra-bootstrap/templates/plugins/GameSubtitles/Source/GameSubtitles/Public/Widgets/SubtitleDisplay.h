// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Components/Widget.h"
#include "SubtitleDisplaySubsystem.h"

#include "SubtitleDisplay.generated.h"

class SBorder;
class STextBlock;
class USubtitleDisplayOptions;

/**
 * Shows the engine subtitle manager's current line, styled by USubtitleDisplayOptions and the
 * player's FSubtitleFormat. Place one in the HUD layout.
 *
 * Minimal-template note: Lyra also ships a media-subtitles player; add it in the story that plays
 * subtitled media.
 */
UCLASS(MinimalAPI)
class USubtitleDisplay : public UWidget
{
	GENERATED_BODY()

public:
	/** Look-up tables for the player's format choices. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Display Info")
	TObjectPtr<USubtitleDisplayOptions> Options;

	/** Wrap width in slate units; 0 disables wrapping. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Display Info")
	float WrapTextAt = 0.f;

	/** Shows PreviewText instead of live subtitles (settings screens, the designer). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Preview")
	bool bPreviewMode = false;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Preview")
	FText PreviewText;

	/** The format used while previewing or when no subsystem is reachable. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Preview")
	FSubtitleFormat PreviewFormat;

	/** True while a subtitle line is showing. */
	UFUNCTION(BlueprintPure, Category = "Subtitles")
	GAMESUBTITLES_API bool HasSubtitles() const;

	//~ Begin UWidget interface
	GAMESUBTITLES_API virtual void SynchronizeProperties() override;
	GAMESUBTITLES_API virtual void ReleaseSlateResources(bool bReleaseChildren) override;
	//~ End UWidget interface

protected:
	//~ Begin UWidget interface
	GAMESUBTITLES_API virtual TSharedRef<SWidget> RebuildWidget() override;
	//~ End UWidget interface

private:
	void HandleSubtitleText(const FText& InText);
	void HandleFormatChanged(const FSubtitleFormat& InFormat);
	void ApplyFormat(const FSubtitleFormat& InFormat);
	void BindToSources();
	void UnbindFromSources();

	TSharedPtr<SBorder> Background;
	TSharedPtr<STextBlock> TextBlock;
	FText CurrentText;
	FDelegateHandle SubtitleHandle;
	FDelegateHandle FormatHandle;
	TWeakObjectPtr<USubtitleDisplaySubsystem> BoundSubsystem;
};
