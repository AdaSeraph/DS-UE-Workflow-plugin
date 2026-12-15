// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "System/{{PREFIX}}GameInstance.h"

#include "Components/GameFrameworkComponentManager.h"
#include "{{PREFIX}}GameplayTags.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME({{PREFIX}}GameInstance)

U{{PREFIX}}GameInstance::U{{PREFIX}}GameInstance(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
}

void U{{PREFIX}}GameInstance::Init()
{
	Super::Init();

	// The init-state chain, in order. Components move through it as their data arrives.
	if (UGameFrameworkComponentManager* ComponentManager = GetSubsystem<UGameFrameworkComponentManager>())
	{
		ComponentManager->RegisterInitState({{PREFIX}}GameplayTags::InitState_Spawned, false, FGameplayTag());
		ComponentManager->RegisterInitState({{PREFIX}}GameplayTags::InitState_DataAvailable, false, {{PREFIX}}GameplayTags::InitState_Spawned);
		ComponentManager->RegisterInitState({{PREFIX}}GameplayTags::InitState_DataInitialized, false, {{PREFIX}}GameplayTags::InitState_DataAvailable);
		ComponentManager->RegisterInitState({{PREFIX}}GameplayTags::InitState_GameplayReady, false, {{PREFIX}}GameplayTags::InitState_DataInitialized);
	}
}
