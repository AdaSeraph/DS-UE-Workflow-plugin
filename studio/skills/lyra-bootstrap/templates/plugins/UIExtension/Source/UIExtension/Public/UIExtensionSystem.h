// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "GameplayTagContainer.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "Subsystems/WorldSubsystem.h"
#include "Templates/SharedPointer.h"

#include "UIExtensionSystem.generated.h"

class UUIExtensionSubsystem;
class UUserWidget;
struct FUIExtensionRequest;

/** How an extension point matches extension tags. */
UENUM(BlueprintType)
enum class EUIExtensionPointMatch : uint8
{
	/** Only extensions on exactly this tag. */
	ExactMatch,
	/** Extensions on this tag or any tag under it. */
	PartialMatch
};

UENUM(BlueprintType)
enum class EUIExtensionAction : uint8
{
	Added,
	Removed
};

DECLARE_DELEGATE_TwoParams(FExtendExtensionPointDelegate, EUIExtensionAction /*Action*/, const FUIExtensionRequest& /*Request*/);

/** One registered extension: a widget class or data object offered to a tagged point. */
struct FUIExtension : TSharedFromThis<FUIExtension>
{
	FGameplayTag ExtensionPointTag;
	int32 Priority = INDEX_NONE;
	TWeakObjectPtr<UObject> ContextObject;
	TObjectPtr<UObject> Data = nullptr;
};

/** One registered point: a tag, the data classes it accepts and the callback that builds them. */
struct FUIExtensionPoint : TSharedFromThis<FUIExtensionPoint>
{
	FGameplayTag ExtensionPointTag;
	TWeakObjectPtr<UObject> ContextObject;
	EUIExtensionPointMatch ExtensionPointTagMatchType = EUIExtensionPointMatch::ExactMatch;
	TArray<TObjectPtr<UClass>> AllowedDataClasses;
	FExtendExtensionPointDelegate Callback;

	/** Same context, and the data's class (or the class the data is) is one this point accepts. */
	bool DoesExtensionPassContract(const FUIExtension* Extension) const;
};

USTRUCT(BlueprintType)
struct FUIExtensionPointHandle
{
	GENERATED_BODY()

	FUIExtensionPointHandle() = default;

	UIEXTENSION_API void Unregister();
	bool IsValid() const { return DataPtr.IsValid(); }

	bool operator==(const FUIExtensionPointHandle& Other) const { return DataPtr == Other.DataPtr; }
	bool operator!=(const FUIExtensionPointHandle& Other) const { return !operator==(Other); }

	friend uint32 GetTypeHash(const FUIExtensionPointHandle& Handle) { return PointerHash(Handle.DataPtr.Get()); }

private:
	friend UUIExtensionSubsystem;

	FUIExtensionPointHandle(UUIExtensionSubsystem* InSource, const TSharedPtr<FUIExtensionPoint>& InDataPtr) : ExtensionSource(InSource), DataPtr(InDataPtr) {}

	TWeakObjectPtr<UUIExtensionSubsystem> ExtensionSource;
	TSharedPtr<FUIExtensionPoint> DataPtr;
};

template <>
struct TStructOpsTypeTraits<FUIExtensionPointHandle> : public TStructOpsTypeTraitsBase2<FUIExtensionPointHandle>
{
	enum { WithCopy = true, WithIdenticalViaEquality = true };
};

USTRUCT(BlueprintType)
struct FUIExtensionHandle
{
	GENERATED_BODY()

	FUIExtensionHandle() = default;

	UIEXTENSION_API void Unregister();
	bool IsValid() const { return DataPtr.IsValid(); }

	bool operator==(const FUIExtensionHandle& Other) const { return DataPtr == Other.DataPtr; }
	bool operator!=(const FUIExtensionHandle& Other) const { return !operator==(Other); }

	friend uint32 GetTypeHash(const FUIExtensionHandle& Handle) { return PointerHash(Handle.DataPtr.Get()); }

private:
	friend UUIExtensionSubsystem;

	FUIExtensionHandle(UUIExtensionSubsystem* InSource, const TSharedPtr<FUIExtension>& InDataPtr) : ExtensionSource(InSource), DataPtr(InDataPtr) {}

	TWeakObjectPtr<UUIExtensionSubsystem> ExtensionSource;
	TSharedPtr<FUIExtension> DataPtr;
};

template <>
struct TStructOpsTypeTraits<FUIExtensionHandle> : public TStructOpsTypeTraitsBase2<FUIExtensionHandle>
{
	enum { WithCopy = true, WithIdenticalViaEquality = true };
};

/** What an extension point's callback receives. */
USTRUCT(BlueprintType)
struct FUIExtensionRequest
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "UI Extension")
	FUIExtensionHandle ExtensionHandle;

	UPROPERTY(BlueprintReadOnly, Category = "UI Extension")
	FGameplayTag ExtensionPointTag;

	UPROPERTY(BlueprintReadOnly, Category = "UI Extension")
	int32 Priority = INDEX_NONE;

	UPROPERTY(BlueprintReadOnly, Category = "UI Extension")
	TObjectPtr<UObject> Data = nullptr;

	UPROPERTY(BlueprintReadOnly, Category = "UI Extension")
	TObjectPtr<UObject> ContextObject = nullptr;
};

DECLARE_DYNAMIC_DELEGATE_TwoParams(FExtendExtensionPointDynamicDelegate, EUIExtensionAction, Action, const FUIExtensionRequest&, ExtensionRequest);

/**
 * Brokers between extension points (slots in a HUD, tagged e.g. HUD.Slot.Reticle) and extensions
 * (widgets or data offered to a tag). Either side can register first; both are notified when the
 * other appears or disappears. Context objects (a local player, a player state) scope a pair to
 * one player.
 */
UCLASS(MinimalAPI)
class UUIExtensionSubsystem : public UWorldSubsystem
{
	GENERATED_BODY()

public:
	UIEXTENSION_API FUIExtensionPointHandle RegisterExtensionPoint(const FGameplayTag& ExtensionPointTag, EUIExtensionPointMatch ExtensionPointTagMatchType, const TArray<UClass*>& AllowedDataClasses, FExtendExtensionPointDelegate ExtensionCallback);
	UIEXTENSION_API FUIExtensionPointHandle RegisterExtensionPointForContext(const FGameplayTag& ExtensionPointTag, UObject* ContextObject, EUIExtensionPointMatch ExtensionPointTagMatchType, const TArray<UClass*>& AllowedDataClasses, FExtendExtensionPointDelegate ExtensionCallback);

	UIEXTENSION_API FUIExtensionHandle RegisterExtensionAsWidget(const FGameplayTag& ExtensionPointTag, TSubclassOf<UUserWidget> WidgetClass, int32 Priority);
	UIEXTENSION_API FUIExtensionHandle RegisterExtensionAsWidgetForContext(const FGameplayTag& ExtensionPointTag, UObject* ContextObject, TSubclassOf<UUserWidget> WidgetClass, int32 Priority);
	UIEXTENSION_API FUIExtensionHandle RegisterExtensionAsData(const FGameplayTag& ExtensionPointTag, UObject* ContextObject, UObject* Data, int32 Priority);

	UIEXTENSION_API void UnregisterExtension(const FUIExtensionHandle& ExtensionHandle);
	UIEXTENSION_API void UnregisterExtensionPoint(const FUIExtensionPointHandle& ExtensionPointHandle);

	static UIEXTENSION_API void AddReferencedObjects(UObject* InThis, FReferenceCollector& Collector);

	//~ Begin USubsystem interface
	UIEXTENSION_API virtual void Deinitialize() override;
	//~ End USubsystem interface

protected:
	UFUNCTION(BlueprintCallable, BlueprintCosmetic, Category = "UI Extension", meta = (DisplayName = "Register Extension Point"))
	UIEXTENSION_API FUIExtensionPointHandle K2_RegisterExtensionPoint(FGameplayTag ExtensionPointTag, EUIExtensionPointMatch ExtensionPointTagMatchType, const TArray<UClass*>& AllowedDataClasses, FExtendExtensionPointDynamicDelegate ExtensionCallback);

	UFUNCTION(BlueprintCallable, BlueprintCosmetic, Category = "UI Extension", meta = (DisplayName = "Register Extension (Widget)"))
	UIEXTENSION_API FUIExtensionHandle K2_RegisterExtensionAsWidget(FGameplayTag ExtensionPointTag, TSubclassOf<UUserWidget> WidgetClass, int32 Priority = -1);

	UFUNCTION(BlueprintCallable, BlueprintCosmetic, Category = "UI Extension", meta = (DisplayName = "Register Extension (Widget For Context)"))
	UIEXTENSION_API FUIExtensionHandle K2_RegisterExtensionAsWidgetForContext(FGameplayTag ExtensionPointTag, TSubclassOf<UUserWidget> WidgetClass, UObject* ContextObject, int32 Priority = -1);

	UFUNCTION(BlueprintCallable, BlueprintCosmetic, Category = "UI Extension", meta = (DisplayName = "Register Extension (Data)"))
	UIEXTENSION_API FUIExtensionHandle K2_RegisterExtensionAsData(FGameplayTag ExtensionPointTag, UObject* Data, int32 Priority = -1);

	UFUNCTION(BlueprintCallable, BlueprintCosmetic, Category = "UI Extension", meta = (DisplayName = "Register Extension (Data For Context)"))
	UIEXTENSION_API FUIExtensionHandle K2_RegisterExtensionAsDataForContext(FGameplayTag ExtensionPointTag, UObject* ContextObject, UObject* Data, int32 Priority = -1);

private:
	void NotifyPointOfExistingExtensions(const TSharedPtr<FUIExtensionPoint>& ExtensionPoint);
	void NotifyPointsOfExtension(EUIExtensionAction Action, const TSharedPtr<FUIExtension>& Extension);
	FUIExtensionRequest CreateExtensionRequest(const TSharedPtr<FUIExtension>& Extension);
	FUIExtensionPointHandle AddExtensionPoint(const TSharedPtr<FUIExtensionPoint>& ExtensionPoint);
	FUIExtensionHandle AddExtension(const TSharedPtr<FUIExtension>& Extension);

	TMap<FGameplayTag, TArray<TSharedPtr<FUIExtensionPoint>>> ExtensionPointMap;
	TMap<FGameplayTag, TArray<TSharedPtr<FUIExtension>>> ExtensionMap;
};

UCLASS(MinimalAPI)
class UUIExtensionHandleFunctions : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintCallable, BlueprintCosmetic, Category = "UI Extension")
	static UIEXTENSION_API void Unregister(UPARAM(ref) FUIExtensionHandle& Handle);

	UFUNCTION(BlueprintCallable, BlueprintCosmetic, Category = "UI Extension")
	static UIEXTENSION_API bool IsValid(UPARAM(ref) FUIExtensionHandle& Handle);
};

UCLASS(MinimalAPI)
class UUIExtensionPointHandleFunctions : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintCallable, BlueprintCosmetic, Category = "UI Extension")
	static UIEXTENSION_API void Unregister(UPARAM(ref) FUIExtensionPointHandle& Handle);

	UFUNCTION(BlueprintCallable, BlueprintCosmetic, Category = "UI Extension")
	static UIEXTENSION_API bool IsValid(UPARAM(ref) FUIExtensionPointHandle& Handle);
};
