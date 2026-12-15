// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "PocketCaptureSubsystem.h"

#include "PocketCapture.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(PocketCaptureSubsystem)

UPocketCapture* UPocketCaptureSubsystem::CreateThumbnailRenderer(TSubclassOf<UPocketCapture> PocketCaptureClass)
{
	UClass* RendererClass = PocketCaptureClass ? PocketCaptureClass.Get() : UPocketCapture::StaticClass();
	UPocketCapture* Renderer = NewObject<UPocketCapture>(this, RendererClass);
	Renderer->Initialize(GetWorld(), NextRendererIndex++);
	ThumbnailRenderers.Add(Renderer);
	return Renderer;
}

void UPocketCaptureSubsystem::DestroyThumbnailRenderer(UPocketCapture* ThumbnailRenderer)
{
	if (ThumbnailRenderer && ThumbnailRenderers.Remove(ThumbnailRenderer) > 0)
	{
		ThumbnailRenderer->Deinitialize();
	}
}

void UPocketCaptureSubsystem::Deinitialize()
{
	for (UPocketCapture* Renderer : ThumbnailRenderers)
	{
		if (Renderer)
		{
			Renderer->Deinitialize();
		}
	}
	ThumbnailRenderers.Reset();
	Super::Deinitialize();
}
