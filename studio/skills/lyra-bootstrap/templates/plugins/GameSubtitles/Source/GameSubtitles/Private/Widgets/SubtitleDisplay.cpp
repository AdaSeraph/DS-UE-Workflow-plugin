// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "Widgets/SubtitleDisplay.h"

#include "SubtitleDisplayOptions.h"
#include "SubtitleManager.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Text/STextBlock.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(SubtitleDisplay)

TSharedRef<SWidget> USubtitleDisplay::RebuildWidget()
{
	SAssignNew(Background, SBorder)
		.Padding(FMargin(8.f, 4.f))
		[
			SAssignNew(TextBlock, STextBlock)
			.AutoWrapText(false)
			.Justification(ETextJustify::Center)
		];

	BindToSources();
	return Background.ToSharedRef();
}

void USubtitleDisplay::SynchronizeProperties()
{
	Super::SynchronizeProperties();

	if (!TextBlock.IsValid())
	{
		return;
	}

	TextBlock->SetWrapTextAt(WrapTextAt);

	const USubtitleDisplaySubsystem* Subsystem = BoundSubsystem.Get();
	ApplyFormat((bPreviewMode || Subsystem == nullptr) ? PreviewFormat : Subsystem->GetSubtitleDisplayOptions());
	TextBlock->SetText(bPreviewMode ? PreviewText : CurrentText);
	Background->SetVisibility(HasSubtitles() ? EVisibility::HitTestInvisible : EVisibility::Collapsed);
}

void USubtitleDisplay::ReleaseSlateResources(bool bReleaseChildren)
{
	Super::ReleaseSlateResources(bReleaseChildren);
	UnbindFromSources();
	TextBlock.Reset();
	Background.Reset();
}

bool USubtitleDisplay::HasSubtitles() const
{
	return bPreviewMode ? !PreviewText.IsEmpty() : !CurrentText.IsEmpty();
}

void USubtitleDisplay::BindToSources()
{
	UnbindFromSources();

	if (bPreviewMode || IsDesignTime())
	{
		return;
	}

	if (FSubtitleManager* Manager = FSubtitleManager::GetSubtitleManager())
	{
		SubtitleHandle = Manager->OnSetSubtitleText().AddUObject(this, &ThisClass::HandleSubtitleText);
	}

	if (USubtitleDisplaySubsystem* Subsystem = USubtitleDisplaySubsystem::Get(GetOwningLocalPlayer()))
	{
		BoundSubsystem = Subsystem;
		FormatHandle = Subsystem->DisplayFormatChangedEvent.AddUObject(this, &ThisClass::HandleFormatChanged);
	}
}

void USubtitleDisplay::UnbindFromSources()
{
	if (SubtitleHandle.IsValid())
	{
		if (FSubtitleManager* Manager = FSubtitleManager::GetSubtitleManager())
		{
			Manager->OnSetSubtitleText().Remove(SubtitleHandle);
		}
		SubtitleHandle.Reset();
	}

	if (USubtitleDisplaySubsystem* Subsystem = BoundSubsystem.Get())
	{
		Subsystem->DisplayFormatChangedEvent.Remove(FormatHandle);
	}
	FormatHandle.Reset();
	BoundSubsystem.Reset();
}

void USubtitleDisplay::HandleSubtitleText(const FText& InText)
{
	CurrentText = InText;
	SynchronizeProperties();
}

void USubtitleDisplay::HandleFormatChanged(const FSubtitleFormat& InFormat)
{
	SynchronizeProperties();
}

void USubtitleDisplay::ApplyFormat(const FSubtitleFormat& InFormat)
{
	if (!TextBlock.IsValid() || !Background.IsValid() || Options == nullptr)
	{
		return;
	}

	const int32 SizeIndex = FMath::Clamp((int32)InFormat.SubtitleTextSize, 0, (int32)ESubtitleDisplayTextSize::MAX - 1);
	const int32 ColorIndex = FMath::Clamp((int32)InFormat.SubtitleTextColor, 0, (int32)ESubtitleDisplayTextColor::MAX - 1);
	const int32 BorderIndex = FMath::Clamp((int32)InFormat.SubtitleTextBorder, 0, (int32)ESubtitleDisplayTextBorder::MAX - 1);
	const int32 OpacityIndex = FMath::Clamp((int32)InFormat.SubtitleBackgroundOpacity, 0, (int32)ESubtitleDisplayBackgroundOpacity::MAX - 1);

	FSlateFontInfo Font = Options->Font;
	Font.Size = Options->DisplayTextSizes[SizeIndex];

	const float BorderSize = Options->DisplayBorderSize[BorderIndex];
	Font.OutlineSettings.OutlineSize = InFormat.SubtitleTextBorder == ESubtitleDisplayTextBorder::Outline ? FMath::RoundToInt(BorderSize) : 0;
	TextBlock->SetFont(Font);
	TextBlock->SetColorAndOpacity(Options->DisplayTextColors[ColorIndex]);

	const bool bShadow = InFormat.SubtitleTextBorder == ESubtitleDisplayTextBorder::DropShadow;
	TextBlock->SetShadowOffset(bShadow ? FVector2D(BorderSize, BorderSize) : FVector2D::ZeroVector);
	TextBlock->SetShadowColorAndOpacity(bShadow ? FLinearColor::Black : FLinearColor::Transparent);

	Background->SetBorderImage(&Options->BackgroundBrush);
	Background->SetBorderBackgroundColor(FLinearColor(0.f, 0.f, 0.f, Options->DisplayBackgroundOpacity[OpacityIndex]));
}
