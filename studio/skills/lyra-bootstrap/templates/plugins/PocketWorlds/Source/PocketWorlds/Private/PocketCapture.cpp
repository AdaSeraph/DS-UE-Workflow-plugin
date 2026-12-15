// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "PocketCapture.h"

#include "Camera/CameraComponent.h"
#include "Components/SceneCaptureComponent2D.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Engine/World.h"
#include "GameFramework/Actor.h"
#include "PocketCaptureSubsystem.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(PocketCapture)

void UPocketCapture::Initialize(UWorld* InWorld, int32 InRendererIndex)
{
	PrivateWorld = InWorld;
	RendererIndex = InRendererIndex;

	CaptureComponent = NewObject<USceneCaptureComponent2D>(this, TEXT("PocketCaptureComponent"), RF_Transient);
	CaptureComponent->bCaptureEveryFrame = false;
	CaptureComponent->bCaptureOnMovement = false;
	CaptureComponent->PrimitiveRenderMode = ESceneCapturePrimitiveRenderMode::PRM_UseShowOnlyList;
	CaptureComponent->RegisterComponentWithWorld(InWorld);
}

void UPocketCapture::Deinitialize()
{
	if (CaptureComponent)
	{
		CaptureComponent->UnregisterComponent();
		CaptureComponent->DestroyComponent();
		CaptureComponent = nullptr;
	}
	ReleaseResources();
}

void UPocketCapture::SetRenderTargetSize(int32 Width, int32 Height)
{
	SurfaceWidth = FMath::Max(Width, 1);
	SurfaceHeight = FMath::Max(Height, 1);

	if (DiffuseRT && (DiffuseRT->SizeX != SurfaceWidth || DiffuseRT->SizeY != SurfaceHeight))
	{
		DiffuseRT->ResizeTarget(SurfaceWidth, SurfaceHeight);
	}
}

UTextureRenderTarget2D* UPocketCapture::GetOrCreateDiffuseRenderTarget()
{
	if (DiffuseRT == nullptr)
	{
		DiffuseRT = NewObject<UTextureRenderTarget2D>(this, NAME_None, RF_Transient);
		DiffuseRT->RenderTargetFormat = ETextureRenderTargetFormat::RTF_RGBA8;
		DiffuseRT->ClearColor = FLinearColor::Transparent;
		DiffuseRT->InitAutoFormat(SurfaceWidth, SurfaceHeight);
		DiffuseRT->UpdateResourceImmediate(true);
	}
	return DiffuseRT;
}

void UPocketCapture::SetCaptureTarget(AActor* InCaptureTarget)
{
	CaptureTargetPtr = InCaptureTarget;
	OnCaptureTargetChanged(InCaptureTarget);
}

void UPocketCapture::OnCaptureTargetChanged_Implementation(AActor* InCaptureTarget)
{
}

void UPocketCapture::CaptureDiffuse()
{
	CaptureScene(GetOrCreateDiffuseRenderTarget(), GetCaptureTarget(), ESceneCaptureSource::SCS_FinalColorLDR);
}

void UPocketCapture::ReleaseResources()
{
	if (DiffuseRT)
	{
		DiffuseRT->ReleaseResource();
		DiffuseRT = nullptr;
	}
}

bool UPocketCapture::CaptureScene(UTextureRenderTarget2D* InRenderTarget, AActor* InCaptureActor, ESceneCaptureSource InCaptureSource)
{
	if (InRenderTarget == nullptr || InCaptureActor == nullptr || CaptureComponent == nullptr)
	{
		return false;
	}

	// Frame from the target's own camera when it has one, so designers frame shots in the pocket level.
	FTransform ViewTransform = InCaptureActor->GetActorTransform();
	float FieldOfView = 45.f;
	if (const UCameraComponent* Camera = InCaptureActor->FindComponentByClass<UCameraComponent>())
	{
		ViewTransform = Camera->GetComponentTransform();
		FieldOfView = Camera->FieldOfView;
	}

	TArray<AActor*> AttachedActors;
	InCaptureActor->GetAttachedActors(AttachedActors, /*bResetArray*/ true, /*bRecursivelyIncludeAttachedActors*/ true);

	CaptureComponent->ShowOnlyActors.Reset();
	CaptureComponent->ShowOnlyActors.Add(InCaptureActor);
	for (AActor* Attached : AttachedActors)
	{
		CaptureComponent->ShowOnlyActors.Add(Attached);
	}

	CaptureComponent->SetWorldTransform(ViewTransform);
	CaptureComponent->FOVAngle = FieldOfView;
	CaptureComponent->TextureTarget = InRenderTarget;
	CaptureComponent->CaptureSource = InCaptureSource;
	CaptureComponent->CaptureScene();
	return true;
}
