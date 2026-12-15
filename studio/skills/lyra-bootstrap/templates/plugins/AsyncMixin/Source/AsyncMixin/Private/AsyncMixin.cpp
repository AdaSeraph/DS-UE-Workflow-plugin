// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "AsyncMixin.h"

#include "Engine/AssetManager.h"
#include "Modules/ModuleManager.h"

IMPLEMENT_MODULE(FDefaultModuleImpl, AsyncMixin)

bool FAsyncCondition::Poll()
{
	if (!bComplete)
	{
		bComplete = !Condition.IsBound() || Condition.Execute() == EAsyncConditionResult::Complete;
	}
	return bComplete;
}

bool FAsyncMixin::FStep::IsComplete() const
{
	if (Handle.IsValid() && !Handle->HasLoadCompleted() && !Handle->WasCanceled())
	{
		return false;
	}
	if (Condition.IsValid() && !Condition->Poll())
	{
		return false;
	}
	return true;
}

void FAsyncMixin::FStep::Cancel()
{
	if (Handle.IsValid() && Handle->IsActive())
	{
		Handle->CancelHandle();
	}
	Handle.Reset();
	Condition.Reset();
	Callback.Unbind();
}

FAsyncMixin::FAsyncMixin()
	: AliveToken(MakeShared<bool>(true))
{
}

FAsyncMixin::~FAsyncMixin()
{
	CancelAsyncLoading();
}

void FAsyncMixin::AsyncLoad(FSoftObjectPath SoftObjectPath, const FSimpleDelegate& Callback)
{
	TUniquePtr<FStep> Step = MakeUnique<FStep>();
	Step->Callback = Callback;
	if (!SoftObjectPath.IsNull())
	{
		Step->Handle = UAssetManager::GetStreamableManager().RequestAsyncLoad(SoftObjectPath);
	}
	EnqueueStep(MoveTemp(Step));
}

void FAsyncMixin::AsyncLoad(const TArray<FSoftObjectPath>& SoftObjectPaths, const FSimpleDelegate& Callback)
{
	TUniquePtr<FStep> Step = MakeUnique<FStep>();
	Step->Callback = Callback;
	if (SoftObjectPaths.Num() > 0)
	{
		Step->Handle = UAssetManager::GetStreamableManager().RequestAsyncLoad(SoftObjectPaths);
	}
	EnqueueStep(MoveTemp(Step));
}

void FAsyncMixin::AsyncPreloadPrimaryAssetsAndBundles(const TArray<FPrimaryAssetId>& AssetIds, const TArray<FName>& LoadBundles, const FSimpleDelegate& Callback)
{
	TUniquePtr<FStep> Step = MakeUnique<FStep>();
	Step->Callback = Callback;
	if (AssetIds.Num() > 0)
	{
		Step->Handle = UAssetManager::Get().PreloadPrimaryAssets(AssetIds, LoadBundles, /*bLoadRecursive*/ false);
	}
	EnqueueStep(MoveTemp(Step));
}

void FAsyncMixin::AsyncCondition(TSharedRef<FAsyncCondition> Condition, const FSimpleDelegate& Callback)
{
	TUniquePtr<FStep> Step = MakeUnique<FStep>();
	Step->Callback = Callback;
	Step->Condition = Condition;
	EnqueueStep(MoveTemp(Step));
}

void FAsyncMixin::AsyncEvent(const FSimpleDelegate& Callback)
{
	TUniquePtr<FStep> Step = MakeUnique<FStep>();
	Step->Callback = Callback;
	EnqueueStep(MoveTemp(Step));
}

void FAsyncMixin::EnqueueStep(TUniquePtr<FStep>&& Step)
{
	const TSharedPtr<FStreamableHandle> Handle = Step->Handle;
	const bool bNeedsPolling = Step->Condition.IsValid();
	Steps.Add(MoveTemp(Step));

	if (Handle.IsValid())
	{
		WatchHandle(Handle);
	}
	if (bNeedsPolling && bStarted)
	{
		EnsureTicking();
	}
	if (bStarted)
	{
		TryCompleteSteps();
	}
}

void FAsyncMixin::WatchHandle(const TSharedPtr<FStreamableHandle>& Handle)
{
	if (Handle->HasLoadCompleted() || Handle->WasCanceled())
	{
		return;
	}

	TWeakPtr<bool> WeakAlive = AliveToken;
	Handle->BindCompleteDelegate(FStreamableDelegate::CreateLambda([this, WeakAlive]()
	{
		if (WeakAlive.IsValid())
		{
			TryCompleteSteps();
		}
	}));
}

void FAsyncMixin::StartAsyncLoading()
{
	if (bStarted)
	{
		TryCompleteSteps();
		return;
	}

	bStarted = true;
	OnStartedLoading();

	for (const TUniquePtr<FStep>& Step : Steps)
	{
		if (Step->Condition.IsValid())
		{
			EnsureTicking();
			break;
		}
	}
	TryCompleteSteps();
}

void FAsyncMixin::TryCompleteSteps()
{
	if (!bStarted || bCompletingSteps)
	{
		return;
	}

	TWeakPtr<bool> WeakAlive = AliveToken;
	bCompletingSteps = true;

	while (Steps.Num() > 0 && Steps[0]->IsComplete())
	{
		TUniquePtr<FStep> Step = MoveTemp(Steps[0]);
		Steps.RemoveAt(0);
		Step->Callback.ExecuteIfBound();

		// The callback may have destroyed or cancelled us.
		if (!WeakAlive.IsValid())
		{
			return;
		}
		if (!bStarted)
		{
			bCompletingSteps = false;
			return;
		}
	}

	bCompletingSteps = false;

	if (Steps.Num() == 0)
	{
		bStarted = false;
		StopTicking();
		OnFinishedLoading();
	}
}

void FAsyncMixin::EnsureTicking()
{
	if (TickerHandle.IsValid())
	{
		return;
	}

	TWeakPtr<bool> WeakAlive = AliveToken;
	TickerHandle = FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateLambda([this, WeakAlive](float)
	{
		if (!WeakAlive.IsValid())
		{
			return false;
		}
		TryCompleteSteps();
		return bStarted;
	}));
}

void FAsyncMixin::StopTicking()
{
	if (TickerHandle.IsValid())
	{
		FTSTicker::GetCoreTicker().RemoveTicker(TickerHandle);
		TickerHandle.Reset();
	}
}

void FAsyncMixin::CancelAsyncLoading()
{
	for (const TUniquePtr<FStep>& Step : Steps)
	{
		Step->Cancel();
	}
	Steps.Reset();
	StopTicking();
	bStarted = false;
	bCompletingSteps = false;
}

bool FAsyncMixin::IsAsyncLoadingInProgress() const
{
	return bStarted && Steps.Num() > 0;
}
