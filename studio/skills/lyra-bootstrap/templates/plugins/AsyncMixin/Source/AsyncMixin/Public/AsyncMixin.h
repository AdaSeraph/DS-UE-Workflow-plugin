// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Containers/Ticker.h"
#include "Engine/StreamableManager.h"
#include "Templates/SubclassOf.h"
#include "UObject/PrimaryAssetId.h"
#include "UObject/SoftObjectPtr.h"

#define UE_API ASYNCMIXIN_API

class FAsyncCondition;

/**
 * Sequences asynchronous work for the class that mixes it in.
 *
 * Queue any number of loads, conditions and events, then call StartAsyncLoading(). Loads start
 * streaming as soon as they are queued, but every callback runs in queue order, after all earlier
 * steps have completed. OnStartedLoading / OnFinishedLoading bracket the sequence. Destroying the
 * owner (or calling CancelAsyncLoading) drops every pending callback.
 *
 * Callbacks capture `this`; the mixin guarantees none runs after the mixin is destroyed.
 */
class FAsyncMixin : public FNoncopyable
{
public:
	UE_API FAsyncMixin();
	UE_API virtual ~FAsyncMixin();

protected:
	/** Called when StartAsyncLoading begins a non-empty sequence. */
	virtual void OnStartedLoading() {}

	/** Called after the last queued callback has run. */
	virtual void OnFinishedLoading() {}

	/** Loads a class, then calls Callback with it. */
	template <typename T = UObject>
	void AsyncLoad(TSoftClassPtr<T> SoftClass, TFunction<void(TSubclassOf<T>)>&& Callback)
	{
		AsyncLoad(SoftClass.ToSoftObjectPath(), FSimpleDelegate::CreateLambda([SoftClass, UserCallback = MoveTemp(Callback)]() mutable
		{
			UserCallback(SoftClass.Get());
		}));
	}

	/** Loads a class, then calls Callback. */
	template <typename T = UObject>
	void AsyncLoad(TSoftClassPtr<T> SoftClass, TFunction<void()>&& Callback)
	{
		AsyncLoad(SoftClass.ToSoftObjectPath(), FSimpleDelegate::CreateLambda(MoveTemp(Callback)));
	}

	/** Loads an object, then calls Callback with it. */
	template <typename T = UObject>
	void AsyncLoad(TSoftObjectPtr<T> SoftObject, TFunction<void(T*)>&& Callback)
	{
		AsyncLoad(SoftObject.ToSoftObjectPath(), FSimpleDelegate::CreateLambda([SoftObject, UserCallback = MoveTemp(Callback)]() mutable
		{
			UserCallback(SoftObject.Get());
		}));
	}

	/** Loads an object, then calls Callback. */
	template <typename T = UObject>
	void AsyncLoad(TSoftObjectPtr<T> SoftObject, TFunction<void()>&& Callback)
	{
		AsyncLoad(SoftObject.ToSoftObjectPath(), FSimpleDelegate::CreateLambda(MoveTemp(Callback)));
	}

	/** Loads a class, then calls the optional delegate. */
	template <typename T = UObject>
	void AsyncLoad(TSoftClassPtr<T> SoftClass, const FSimpleDelegate& Callback = FSimpleDelegate())
	{
		AsyncLoad(SoftClass.ToSoftObjectPath(), Callback);
	}

	/** Loads an object, then calls the optional delegate. */
	template <typename T = UObject>
	void AsyncLoad(TSoftObjectPtr<T> SoftObject, const FSimpleDelegate& Callback = FSimpleDelegate())
	{
		AsyncLoad(SoftObject.ToSoftObjectPath(), Callback);
	}

	/** Loads several objects, then calls Callback. */
	void AsyncLoad(const TArray<FSoftObjectPath>& SoftObjectPaths, TFunction<void()>&& Callback)
	{
		AsyncLoad(SoftObjectPaths, FSimpleDelegate::CreateLambda(MoveTemp(Callback)));
	}

	UE_API void AsyncLoad(FSoftObjectPath SoftObjectPath, const FSimpleDelegate& Callback = FSimpleDelegate());
	UE_API void AsyncLoad(const TArray<FSoftObjectPath>& SoftObjectPaths, const FSimpleDelegate& Callback = FSimpleDelegate());

	/** Preloads primary assets with the given bundles, then calls Callback. */
	void AsyncPreloadPrimaryAssetsAndBundles(const TArray<FPrimaryAssetId>& AssetIds, const TArray<FName>& LoadBundles, TFunction<void()>&& Callback)
	{
		AsyncPreloadPrimaryAssetsAndBundles(AssetIds, LoadBundles, FSimpleDelegate::CreateLambda(MoveTemp(Callback)));
	}

	UE_API void AsyncPreloadPrimaryAssetsAndBundles(const TArray<FPrimaryAssetId>& AssetIds, const TArray<FName>& LoadBundles, const FSimpleDelegate& Callback = FSimpleDelegate());

	/** Waits until Condition reports Complete, then calls Callback. */
	UE_API void AsyncCondition(TSharedRef<FAsyncCondition> Condition, const FSimpleDelegate& Callback = FSimpleDelegate());

	/** Calls Callback once every earlier step has completed. */
	void AsyncEvent(TFunction<void()>&& Callback)
	{
		AsyncEvent(FSimpleDelegate::CreateLambda(MoveTemp(Callback)));
	}

	UE_API void AsyncEvent(const FSimpleDelegate& Callback);

	/** Begins running the queued steps. Steps queued later in the same sequence are picked up too. */
	UE_API void StartAsyncLoading();

	/** Drops every pending step and callback. */
	UE_API void CancelAsyncLoading();

	/** True from StartAsyncLoading until the last callback has run (or the sequence was cancelled). */
	UE_API bool IsAsyncLoadingInProgress() const;

private:
	struct FStep
	{
		FSimpleDelegate Callback;
		TSharedPtr<FStreamableHandle> Handle;
		TSharedPtr<FAsyncCondition> Condition;

		bool IsComplete() const;
		void Cancel();
	};

	void EnqueueStep(TUniquePtr<FStep>&& Step);
	void WatchHandle(const TSharedPtr<FStreamableHandle>& Handle);
	void TryCompleteSteps();
	void EnsureTicking();
	void StopTicking();

	TArray<TUniquePtr<FStep>> Steps;
	FTSTicker::FDelegateHandle TickerHandle;
	bool bStarted = false;
	bool bCompletingSteps = false;

	/** Captured weakly by callbacks so none fires after the mixin is gone. */
	TSharedRef<bool> AliveToken;
};

/** Standalone FAsyncMixin for code that wants a sequence without mixing the class in. */
class FAsyncScope : public FAsyncMixin
{
public:
	using FAsyncMixin::AsyncLoad;
	using FAsyncMixin::AsyncPreloadPrimaryAssetsAndBundles;
	using FAsyncMixin::AsyncCondition;
	using FAsyncMixin::AsyncEvent;
	using FAsyncMixin::CancelAsyncLoading;
	using FAsyncMixin::StartAsyncLoading;
	using FAsyncMixin::IsAsyncLoadingInProgress;
};

/** Result of polling an FAsyncCondition. */
enum class EAsyncConditionResult : uint8
{
	TryAgain,
	Complete
};

DECLARE_DELEGATE_RetVal(EAsyncConditionResult, FAsyncConditionDelegate);

/** A condition polled once per frame until it reports Complete. */
class FAsyncCondition : public TSharedFromThis<FAsyncCondition>
{
public:
	explicit FAsyncCondition(const FAsyncConditionDelegate& InCondition) : Condition(InCondition) {}
	explicit FAsyncCondition(TFunction<EAsyncConditionResult()>&& InCondition) : Condition(FAsyncConditionDelegate::CreateLambda(MoveTemp(InCondition))) {}

	/** True once the condition has reported Complete (or is unbound). */
	UE_API bool Poll();

private:
	FAsyncConditionDelegate Condition;
	bool bComplete = false;
};

#undef UE_API
