#include "ALSBridgeSubsystem.h"

#include "ALSBridgeAssetToolset.h"
#include "ALSBridgeGraphToolset.h"
#include "ALSBridgeRuntimeToolset.h"
#include "Subsystems/SubsystemCollection.h"
#include "ToolsetRegistry/ToolsetRegistrySubsystem.h"
#include "ToolsetRegistry/UToolsetRegistry.h"

namespace
{
	TArray<UClass*> GetToolsetClasses()
	{
		return {
			UALSBridgeAssetToolset::StaticClass(),
			UALSBridgeGraphToolset::StaticClass(),
			UALSBridgeRuntimeToolset::StaticClass(),
		};
	}
}

void UALSBridgeSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	// RegisterToolsetClass silently does nothing if the registry subsystem is not initialized yet.
	Collection.InitializeDependency<UToolsetRegistrySubsystem>();
	for (UClass* ToolsetClass : GetToolsetClasses())
	{
		UToolsetRegistry::RegisterToolsetClass(ToolsetClass);
	}
	bRegistered = true;
}

void UALSBridgeSubsystem::Deinitialize()
{
	if (bRegistered)
	{
		for (UClass* ToolsetClass : GetToolsetClasses())
		{
			UToolsetRegistry::UnregisterToolsetClass(ToolsetClass);
		}
		bRegistered = false;
	}
	Super::Deinitialize();
}
