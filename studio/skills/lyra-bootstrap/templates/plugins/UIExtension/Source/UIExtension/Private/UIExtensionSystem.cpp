// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "UIExtensionSystem.h"

#include "Blueprint/UserWidget.h"
#include "Modules/ModuleManager.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(UIExtensionSystem)

IMPLEMENT_MODULE(FDefaultModuleImpl, UIExtension)

DEFINE_LOG_CATEGORY_STATIC(LogUIExtension, Log, All);

bool FUIExtensionPoint::DoesExtensionPassContract(const FUIExtension* Extension) const
{
	if (Extension == nullptr || Extension->Data == nullptr)
	{
		return false;
	}

	// A point scoped to a context (a player) only takes extensions for that same context, and vice versa.
	if (ContextObject.Get() != Extension->ContextObject.Get())
	{
		return false;
	}

	// Widget extensions carry a class; data extensions carry an instance.
	const UClass* DataClass = Extension->Data->IsA<UClass>() ? Cast<UClass>(Extension->Data) : Extension->Data->GetClass();
	for (const UClass* AllowedClass : AllowedDataClasses)
	{
		if (AllowedClass && (DataClass->IsChildOf(AllowedClass) || DataClass->ImplementsInterface(AllowedClass)))
		{
			return true;
		}
	}
	return false;
}

void FUIExtensionPointHandle::Unregister()
{
	if (UUIExtensionSubsystem* Source = ExtensionSource.Get())
	{
		Source->UnregisterExtensionPoint(*this);
	}
}

void FUIExtensionHandle::Unregister()
{
	if (UUIExtensionSubsystem* Source = ExtensionSource.Get())
	{
		Source->UnregisterExtension(*this);
	}
}

void UUIExtensionSubsystem::AddReferencedObjects(UObject* InThis, FReferenceCollector& Collector)
{
	Super::AddReferencedObjects(InThis, Collector);

	UUIExtensionSubsystem* This = CastChecked<UUIExtensionSubsystem>(InThis);
	for (TPair<FGameplayTag, TArray<TSharedPtr<FUIExtensionPoint>>>& Pair : This->ExtensionPointMap)
	{
		for (TSharedPtr<FUIExtensionPoint>& Point : Pair.Value)
		{
			Collector.AddReferencedObjects(Point->AllowedDataClasses);
		}
	}
	for (TPair<FGameplayTag, TArray<TSharedPtr<FUIExtension>>>& Pair : This->ExtensionMap)
	{
		for (TSharedPtr<FUIExtension>& Extension : Pair.Value)
		{
			Collector.AddReferencedObject(Extension->Data);
		}
	}
}

void UUIExtensionSubsystem::Deinitialize()
{
	ExtensionPointMap.Reset();
	ExtensionMap.Reset();
	Super::Deinitialize();
}

FUIExtensionPointHandle UUIExtensionSubsystem::RegisterExtensionPoint(const FGameplayTag& ExtensionPointTag, EUIExtensionPointMatch ExtensionPointTagMatchType, const TArray<UClass*>& AllowedDataClasses, FExtendExtensionPointDelegate ExtensionCallback)
{
	return RegisterExtensionPointForContext(ExtensionPointTag, nullptr, ExtensionPointTagMatchType, AllowedDataClasses, ExtensionCallback);
}

FUIExtensionPointHandle UUIExtensionSubsystem::RegisterExtensionPointForContext(const FGameplayTag& ExtensionPointTag, UObject* ContextObject, EUIExtensionPointMatch ExtensionPointTagMatchType, const TArray<UClass*>& AllowedDataClasses, FExtendExtensionPointDelegate ExtensionCallback)
{
	if (!ExtensionPointTag.IsValid() || !ExtensionCallback.IsBound() || AllowedDataClasses.Num() == 0)
	{
		UE_LOG(LogUIExtension, Warning, TEXT("Extension point not registered: needs a valid tag, a callback and at least one allowed data class (tag %s)."), *ExtensionPointTag.ToString());
		return FUIExtensionPointHandle();
	}

	TSharedPtr<FUIExtensionPoint> Point = MakeShared<FUIExtensionPoint>();
	Point->ExtensionPointTag = ExtensionPointTag;
	Point->ContextObject = ContextObject;
	Point->ExtensionPointTagMatchType = ExtensionPointTagMatchType;
	Point->AllowedDataClasses.Append(AllowedDataClasses);
	Point->Callback = MoveTemp(ExtensionCallback);
	return AddExtensionPoint(Point);
}

FUIExtensionHandle UUIExtensionSubsystem::RegisterExtensionAsWidget(const FGameplayTag& ExtensionPointTag, TSubclassOf<UUserWidget> WidgetClass, int32 Priority)
{
	return RegisterExtensionAsData(ExtensionPointTag, nullptr, WidgetClass, Priority);
}

FUIExtensionHandle UUIExtensionSubsystem::RegisterExtensionAsWidgetForContext(const FGameplayTag& ExtensionPointTag, UObject* ContextObject, TSubclassOf<UUserWidget> WidgetClass, int32 Priority)
{
	return RegisterExtensionAsData(ExtensionPointTag, ContextObject, WidgetClass, Priority);
}

FUIExtensionHandle UUIExtensionSubsystem::RegisterExtensionAsData(const FGameplayTag& ExtensionPointTag, UObject* ContextObject, UObject* Data, int32 Priority)
{
	if (!ExtensionPointTag.IsValid() || Data == nullptr)
	{
		UE_LOG(LogUIExtension, Warning, TEXT("Extension not registered: needs a valid tag and data (tag %s)."), *ExtensionPointTag.ToString());
		return FUIExtensionHandle();
	}

	TSharedPtr<FUIExtension> Extension = MakeShared<FUIExtension>();
	Extension->ExtensionPointTag = ExtensionPointTag;
	Extension->ContextObject = ContextObject;
	Extension->Data = Data;
	Extension->Priority = Priority;
	return AddExtension(Extension);
}

FUIExtensionPointHandle UUIExtensionSubsystem::AddExtensionPoint(const TSharedPtr<FUIExtensionPoint>& ExtensionPoint)
{
	ExtensionPointMap.FindOrAdd(ExtensionPoint->ExtensionPointTag).Add(ExtensionPoint);
	NotifyPointOfExistingExtensions(ExtensionPoint);
	return FUIExtensionPointHandle(this, ExtensionPoint);
}

FUIExtensionHandle UUIExtensionSubsystem::AddExtension(const TSharedPtr<FUIExtension>& Extension)
{
	ExtensionMap.FindOrAdd(Extension->ExtensionPointTag).Add(Extension);
	NotifyPointsOfExtension(EUIExtensionAction::Added, Extension);
	return FUIExtensionHandle(this, Extension);
}

void UUIExtensionSubsystem::UnregisterExtension(const FUIExtensionHandle& ExtensionHandle)
{
	const TSharedPtr<FUIExtension> Extension = ExtensionHandle.DataPtr;
	if (!Extension.IsValid() || ExtensionHandle.ExtensionSource.Get() != this)
	{
		return;
	}

	if (TArray<TSharedPtr<FUIExtension>>* List = ExtensionMap.Find(Extension->ExtensionPointTag))
	{
		if (List->Remove(Extension) > 0)
		{
			NotifyPointsOfExtension(EUIExtensionAction::Removed, Extension);
		}
		if (List->IsEmpty())
		{
			ExtensionMap.Remove(Extension->ExtensionPointTag);
		}
	}
}

void UUIExtensionSubsystem::UnregisterExtensionPoint(const FUIExtensionPointHandle& ExtensionPointHandle)
{
	const TSharedPtr<FUIExtensionPoint> Point = ExtensionPointHandle.DataPtr;
	if (!Point.IsValid() || ExtensionPointHandle.ExtensionSource.Get() != this)
	{
		return;
	}

	if (TArray<TSharedPtr<FUIExtensionPoint>>* List = ExtensionPointMap.Find(Point->ExtensionPointTag))
	{
		List->Remove(Point);
		if (List->IsEmpty())
		{
			ExtensionPointMap.Remove(Point->ExtensionPointTag);
		}
	}
}

void UUIExtensionSubsystem::NotifyPointOfExistingExtensions(const TSharedPtr<FUIExtensionPoint>& ExtensionPoint)
{
	for (const TPair<FGameplayTag, TArray<TSharedPtr<FUIExtension>>>& Pair : ExtensionMap)
	{
		const bool bTagMatches = Pair.Key == ExtensionPoint->ExtensionPointTag
			|| (ExtensionPoint->ExtensionPointTagMatchType == EUIExtensionPointMatch::PartialMatch && Pair.Key.MatchesTag(ExtensionPoint->ExtensionPointTag));
		if (!bTagMatches)
		{
			continue;
		}

		const TArray<TSharedPtr<FUIExtension>> Extensions = Pair.Value;
		for (const TSharedPtr<FUIExtension>& Extension : Extensions)
		{
			if (ExtensionPoint->DoesExtensionPassContract(Extension.Get()))
			{
				ExtensionPoint->Callback.ExecuteIfBound(EUIExtensionAction::Added, CreateExtensionRequest(Extension));
			}
		}
	}
}

void UUIExtensionSubsystem::NotifyPointsOfExtension(EUIExtensionAction Action, const TSharedPtr<FUIExtension>& Extension)
{
	// Exact points listen on the extension's own tag; partial points also listen on its ancestors.
	bool bOnExtensionTag = true;
	for (FGameplayTag Tag = Extension->ExtensionPointTag; Tag.IsValid(); Tag = Tag.RequestDirectParent())
	{
		if (const TArray<TSharedPtr<FUIExtensionPoint>>* Points = ExtensionPointMap.Find(Tag))
		{
			const TArray<TSharedPtr<FUIExtensionPoint>> PointsCopy = *Points;
			for (const TSharedPtr<FUIExtensionPoint>& Point : PointsCopy)
			{
				if ((bOnExtensionTag || Point->ExtensionPointTagMatchType == EUIExtensionPointMatch::PartialMatch) && Point->DoesExtensionPassContract(Extension.Get()))
				{
					Point->Callback.ExecuteIfBound(Action, CreateExtensionRequest(Extension));
				}
			}
		}
		bOnExtensionTag = false;
	}
}

FUIExtensionRequest UUIExtensionSubsystem::CreateExtensionRequest(const TSharedPtr<FUIExtension>& Extension)
{
	FUIExtensionRequest Request;
	Request.ExtensionHandle = FUIExtensionHandle(this, Extension);
	Request.ExtensionPointTag = Extension->ExtensionPointTag;
	Request.Priority = Extension->Priority;
	Request.Data = Extension->Data;
	Request.ContextObject = Extension->ContextObject.Get();
	return Request;
}

FUIExtensionPointHandle UUIExtensionSubsystem::K2_RegisterExtensionPoint(FGameplayTag ExtensionPointTag, EUIExtensionPointMatch ExtensionPointTagMatchType, const TArray<UClass*>& AllowedDataClasses, FExtendExtensionPointDynamicDelegate ExtensionCallback)
{
	return RegisterExtensionPoint(ExtensionPointTag, ExtensionPointTagMatchType, AllowedDataClasses,
		FExtendExtensionPointDelegate::CreateWeakLambda(ExtensionCallback.GetUObject(), [ExtensionCallback](EUIExtensionAction Action, const FUIExtensionRequest& Request)
		{
			ExtensionCallback.ExecuteIfBound(Action, Request);
		}));
}

FUIExtensionHandle UUIExtensionSubsystem::K2_RegisterExtensionAsWidget(FGameplayTag ExtensionPointTag, TSubclassOf<UUserWidget> WidgetClass, int32 Priority)
{
	return RegisterExtensionAsWidget(ExtensionPointTag, WidgetClass, Priority);
}

FUIExtensionHandle UUIExtensionSubsystem::K2_RegisterExtensionAsWidgetForContext(FGameplayTag ExtensionPointTag, TSubclassOf<UUserWidget> WidgetClass, UObject* ContextObject, int32 Priority)
{
	if (ContextObject == nullptr)
	{
		UE_LOG(LogUIExtension, Warning, TEXT("Register Extension (Widget For Context) needs a context object (tag %s)."), *ExtensionPointTag.ToString());
		return FUIExtensionHandle();
	}
	return RegisterExtensionAsWidgetForContext(ExtensionPointTag, ContextObject, WidgetClass, Priority);
}

FUIExtensionHandle UUIExtensionSubsystem::K2_RegisterExtensionAsData(FGameplayTag ExtensionPointTag, UObject* Data, int32 Priority)
{
	return RegisterExtensionAsData(ExtensionPointTag, nullptr, Data, Priority);
}

FUIExtensionHandle UUIExtensionSubsystem::K2_RegisterExtensionAsDataForContext(FGameplayTag ExtensionPointTag, UObject* ContextObject, UObject* Data, int32 Priority)
{
	if (ContextObject == nullptr)
	{
		UE_LOG(LogUIExtension, Warning, TEXT("Register Extension (Data For Context) needs a context object (tag %s)."), *ExtensionPointTag.ToString());
		return FUIExtensionHandle();
	}
	return RegisterExtensionAsData(ExtensionPointTag, ContextObject, Data, Priority);
}

void UUIExtensionHandleFunctions::Unregister(FUIExtensionHandle& Handle)
{
	Handle.Unregister();
}

bool UUIExtensionHandleFunctions::IsValid(FUIExtensionHandle& Handle)
{
	return Handle.IsValid();
}

void UUIExtensionPointHandleFunctions::Unregister(FUIExtensionPointHandle& Handle)
{
	Handle.Unregister();
}

bool UUIExtensionPointHandleFunctions::IsValid(FUIExtensionPointHandle& Handle)
{
	return Handle.IsValid();
}
