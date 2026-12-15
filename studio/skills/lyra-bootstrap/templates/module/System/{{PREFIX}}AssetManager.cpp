// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "System/{{PREFIX}}AssetManager.h"

#include "AbilitySystemGlobals.h"
#include "Character/{{PREFIX}}PawnData.h"
#include "Engine/Engine.h"
#include "{{PREFIX}}LogChannels.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME({{PREFIX}}AssetManager)

U{{PREFIX}}AssetManager::U{{PREFIX}}AssetManager()
{
}

U{{PREFIX}}AssetManager& U{{PREFIX}}AssetManager::Get()
{
	check(GEngine);

	if (U{{PREFIX}}AssetManager* Singleton = Cast<U{{PREFIX}}AssetManager>(GEngine->AssetManager))
	{
		return *Singleton;
	}

	UE_LOG(Log{{PREFIX}}, Fatal, TEXT("Invalid AssetManagerClassName in DefaultEngine.ini. It must be set to {{PREFIX}}AssetManager."));

	// Not reached: Fatal stops the program.
	return *NewObject<U{{PREFIX}}AssetManager>();
}

void U{{PREFIX}}AssetManager::StartInitialLoading()
{
	Super::StartInitialLoading();

	// Bring GAS globals (tags, cue manager) up before any ability system component needs them.
	UAbilitySystemGlobals::Get();
}

const U{{PREFIX}}PawnData* U{{PREFIX}}AssetManager::GetDefaultPawnData() const
{
	return GetAsset(DefaultPawnData);
}

UObject* U{{PREFIX}}AssetManager::SynchronousLoadAsset(const FSoftObjectPath& AssetPath)
{
	if (!AssetPath.IsValid())
	{
		return nullptr;
	}

	if (UAssetManager::IsInitialized())
	{
		return UAssetManager::GetStreamableManager().LoadSynchronous(AssetPath, false);
	}

	// Before the asset manager exists (very early startup).
	return AssetPath.TryLoad();
}

void U{{PREFIX}}AssetManager::AddLoadedAsset(const UObject* Asset)
{
	if (ensureAlways(Asset))
	{
		FScopeLock LoadedAssetsLock(&LoadedAssetsCritical);
		LoadedAssets.Add(Asset);
	}
}
