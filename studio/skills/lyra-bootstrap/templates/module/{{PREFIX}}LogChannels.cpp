// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "{{PREFIX}}LogChannels.h"

#include "Engine/Engine.h"
#include "Engine/World.h"
#include "GameFramework/Actor.h"

DEFINE_LOG_CATEGORY(Log{{PREFIX}});
DEFINE_LOG_CATEGORY(Log{{PREFIX}}Experience);
DEFINE_LOG_CATEGORY(Log{{PREFIX}}AbilitySystem);

FString GetClientServerContextString(UObject* ContextObject)
{
	ENetRole Role = ROLE_None;
	if (const AActor* Actor = Cast<AActor>(ContextObject))
	{
		Role = Actor->GetLocalRole();
	}
	else if (const UActorComponent* Component = Cast<UActorComponent>(ContextObject))
	{
		Role = Component->GetOwnerRole();
	}

	if (Role != ROLE_None)
	{
		return (Role == ROLE_Authority) ? TEXT("Server") : TEXT("Client");
	}

#if WITH_EDITOR
	if (GIsEditor)
	{
		extern ENGINE_API FString GPlayInEditorContextString;
		return GPlayInEditorContextString;
	}
#endif

	return TEXT("[]");
}
