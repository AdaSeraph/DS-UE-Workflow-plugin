// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "Character/{{PREFIX}}PawnData.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME({{PREFIX}}PawnData)

U{{PREFIX}}PawnData::U{{PREFIX}}PawnData(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	PawnClass = nullptr;
	TagRelationshipMapping = nullptr;
	InputConfig = nullptr;
}
