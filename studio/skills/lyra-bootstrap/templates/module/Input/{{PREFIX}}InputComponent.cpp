// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "Input/{{PREFIX}}InputComponent.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME({{PREFIX}}InputComponent)

U{{PREFIX}}InputComponent::U{{PREFIX}}InputComponent(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
}

void U{{PREFIX}}InputComponent::RemoveBinds(TArray<uint32>& BindHandles)
{
	for (const uint32 Handle : BindHandles)
	{
		RemoveBindingByHandle(Handle);
	}
	BindHandles.Reset();
}
