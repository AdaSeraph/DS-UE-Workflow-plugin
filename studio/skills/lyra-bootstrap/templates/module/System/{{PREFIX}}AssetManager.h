// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Engine/AssetManager.h"
#include "Misc/ScopeLock.h"

#include "{{PREFIX}}AssetManager.generated.h"

class U{{PREFIX}}PawnData;

/**
 * The project's asset manager (set as AssetManagerClassName in DefaultEngine.ini). Holds the
 * fallback PawnData and offers synchronous-load helpers that keep loaded assets in memory.
 */
UCLASS(Config = Game)
class {{MODULE_API}} U{{PREFIX}}AssetManager : public UAssetManager
{
	GENERATED_BODY()

public:
	U{{PREFIX}}AssetManager();

	/** The project asset manager. Fatal if AssetManagerClassName is not this class. */
	static U{{PREFIX}}AssetManager& Get();

	/** Loads (synchronously if needed) the asset behind AssetPointer. */
	template <typename AssetType>
	static AssetType* GetAsset(const TSoftObjectPtr<AssetType>& AssetPointer, bool bKeepInMemory = true);

	/** Loads (synchronously if needed) the class behind AssetPointer. */
	template <typename AssetType>
	static TSubclassOf<AssetType> GetSubclass(const TSoftClassPtr<AssetType>& AssetPointer, bool bKeepInMemory = true);

	/** PawnData used when neither the player state nor the experience provides one. */
	const U{{PREFIX}}PawnData* GetDefaultPawnData() const;

protected:
	//~ Begin UAssetManager interface
	virtual void StartInitialLoading() override;
	//~ End UAssetManager interface

	static UObject* SynchronousLoadAsset(const FSoftObjectPath& AssetPath);
	void AddLoadedAsset(const UObject* Asset);

	UPROPERTY(Config)
	TSoftObjectPtr<U{{PREFIX}}PawnData> DefaultPawnData;

private:
	UPROPERTY()
	TSet<TObjectPtr<const UObject>> LoadedAssets;

	FCriticalSection LoadedAssetsCritical;
};

template <typename AssetType>
AssetType* U{{PREFIX}}AssetManager::GetAsset(const TSoftObjectPtr<AssetType>& AssetPointer, bool bKeepInMemory)
{
	AssetType* LoadedAsset = nullptr;
	const FSoftObjectPath& AssetPath = AssetPointer.ToSoftObjectPath();
	if (AssetPath.IsValid())
	{
		LoadedAsset = AssetPointer.Get();
		if (!LoadedAsset)
		{
			LoadedAsset = Cast<AssetType>(SynchronousLoadAsset(AssetPath));
			ensureAlwaysMsgf(LoadedAsset, TEXT("Failed to load asset [%s]"), *AssetPointer.ToString());
		}
		if (LoadedAsset && bKeepInMemory)
		{
			Get().AddLoadedAsset(Cast<UObject>(LoadedAsset));
		}
	}
	return LoadedAsset;
}

template <typename AssetType>
TSubclassOf<AssetType> U{{PREFIX}}AssetManager::GetSubclass(const TSoftClassPtr<AssetType>& AssetPointer, bool bKeepInMemory)
{
	TSubclassOf<AssetType> LoadedSubclass;
	const FSoftObjectPath& AssetPath = AssetPointer.ToSoftObjectPath();
	if (AssetPath.IsValid())
	{
		LoadedSubclass = AssetPointer.Get();
		if (!LoadedSubclass)
		{
			LoadedSubclass = Cast<UClass>(SynchronousLoadAsset(AssetPath));
			ensureAlwaysMsgf(LoadedSubclass, TEXT("Failed to load asset class [%s]"), *AssetPointer.ToString());
		}
		if (LoadedSubclass && bKeepInMemory)
		{
			Get().AddLoadedAsset(Cast<UObject>(LoadedSubclass));
		}
	}
	return LoadedSubclass;
}
