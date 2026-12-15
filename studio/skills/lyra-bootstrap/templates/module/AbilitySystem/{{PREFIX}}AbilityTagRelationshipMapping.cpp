// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "AbilitySystem/{{PREFIX}}AbilityTagRelationshipMapping.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME({{PREFIX}}AbilityTagRelationshipMapping)

void U{{PREFIX}}AbilityTagRelationshipMapping::GetAbilityTagsToBlockAndCancel(const FGameplayTagContainer& AbilityTags, FGameplayTagContainer* OutTagsToBlock, FGameplayTagContainer* OutTagsToCancel) const
{
	for (const F{{PREFIX}}AbilityTagRelationship& Row : AbilityTagRelationships)
	{
		if (AbilityTags.HasTag(Row.AbilityTag))
		{
			if (OutTagsToBlock)
			{
				OutTagsToBlock->AppendTags(Row.AbilityTagsToBlock);
			}
			if (OutTagsToCancel)
			{
				OutTagsToCancel->AppendTags(Row.AbilityTagsToCancel);
			}
		}
	}
}

void U{{PREFIX}}AbilityTagRelationshipMapping::GetRequiredAndBlockedActivationTags(const FGameplayTagContainer& AbilityTags, FGameplayTagContainer* OutActivationRequired, FGameplayTagContainer* OutActivationBlocked) const
{
	for (const F{{PREFIX}}AbilityTagRelationship& Row : AbilityTagRelationships)
	{
		if (AbilityTags.HasTag(Row.AbilityTag))
		{
			if (OutActivationRequired)
			{
				OutActivationRequired->AppendTags(Row.ActivationRequiredTags);
			}
			if (OutActivationBlocked)
			{
				OutActivationBlocked->AppendTags(Row.ActivationBlockedTags);
			}
		}
	}
}

bool U{{PREFIX}}AbilityTagRelationshipMapping::IsAbilityCancelledByTag(const FGameplayTagContainer& AbilityTags, const FGameplayTag& ActionTag) const
{
	for (const F{{PREFIX}}AbilityTagRelationship& Row : AbilityTagRelationships)
	{
		if (Row.AbilityTag == ActionTag && Row.AbilityTagsToCancel.HasAny(AbilityTags))
		{
			return true;
		}
	}
	return false;
}
