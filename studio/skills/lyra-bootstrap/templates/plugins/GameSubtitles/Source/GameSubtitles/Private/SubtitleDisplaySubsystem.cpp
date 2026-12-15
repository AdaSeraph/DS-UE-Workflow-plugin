// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "SubtitleDisplaySubsystem.h"

#include "Engine/GameInstance.h"
#include "Engine/LocalPlayer.h"
#include "Modules/ModuleManager.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(SubtitleDisplaySubsystem)

IMPLEMENT_MODULE(FDefaultModuleImpl, GameSubtitles)

USubtitleDisplaySubsystem* USubtitleDisplaySubsystem::Get(const ULocalPlayer* LocalPlayer)
{
	return LocalPlayer ? UGameInstance::GetSubsystem<USubtitleDisplaySubsystem>(LocalPlayer->GetGameInstance()) : nullptr;
}

void USubtitleDisplaySubsystem::SetSubtitleDisplayOptions(const FSubtitleFormat& InOptions)
{
	SubtitleFormat = InOptions;
	DisplayFormatChangedEvent.Broadcast(SubtitleFormat);
}
