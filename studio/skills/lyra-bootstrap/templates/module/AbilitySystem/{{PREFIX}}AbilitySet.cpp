// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "AbilitySystem/{{PREFIX}}AbilitySet.h"

#include "AbilitySystem/Abilities/{{PREFIX}}GameplayAbility.h"
#include "AbilitySystem/{{PREFIX}}AbilitySystemComponent.h"
#include "GameplayEffect.h"
#include "{{PREFIX}}LogChannels.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME({{PREFIX}}AbilitySet)

void F{{PREFIX}}AbilitySet_GrantedHandles::AddAbilitySpecHandle(const FGameplayAbilitySpecHandle& Handle)
{
	if (Handle.IsValid())
	{
		AbilitySpecHandles.Add(Handle);
	}
}

void F{{PREFIX}}AbilitySet_GrantedHandles::AddGameplayEffectHandle(const FActiveGameplayEffectHandle& Handle)
{
	if (Handle.IsValid())
	{
		GameplayEffectHandles.Add(Handle);
	}
}

void F{{PREFIX}}AbilitySet_GrantedHandles::AddAttributeSet(UAttributeSet* Set)
{
	GrantedAttributeSets.Add(Set);
}

void F{{PREFIX}}AbilitySet_GrantedHandles::TakeFromAbilitySystem(U{{PREFIX}}AbilitySystemComponent* ASC)
{
	check(ASC);
	if (!ASC->IsOwnerActorAuthoritative())
	{
		return;
	}

	for (const FGameplayAbilitySpecHandle& Handle : AbilitySpecHandles)
	{
		if (Handle.IsValid())
		{
			ASC->ClearAbility(Handle);
		}
	}
	for (const FActiveGameplayEffectHandle& Handle : GameplayEffectHandles)
	{
		if (Handle.IsValid())
		{
			ASC->RemoveActiveGameplayEffect(Handle);
		}
	}
	for (UAttributeSet* Set : GrantedAttributeSets)
	{
		ASC->RemoveSpawnedAttribute(Set);
	}

	AbilitySpecHandles.Reset();
	GameplayEffectHandles.Reset();
	GrantedAttributeSets.Reset();
}

void U{{PREFIX}}AbilitySet::GiveToAbilitySystem(U{{PREFIX}}AbilitySystemComponent* ASC, F{{PREFIX}}AbilitySet_GrantedHandles* OutGrantedHandles, UObject* SourceObject) const
{
	check(ASC);
	if (!ASC->IsOwnerActorAuthoritative())
	{
		return;
	}

	// Attribute sets first, so effects and abilities granted below can touch them.
	for (int32 Index = 0; Index < GrantedAttributes.Num(); ++Index)
	{
		const F{{PREFIX}}AbilitySet_AttributeSet& Entry = GrantedAttributes[Index];
		if (!IsValid(Entry.AttributeSet))
		{
			UE_LOG(Log{{PREFIX}}AbilitySystem, Error, TEXT("GrantedAttributes[%d] on ability set %s is not valid."), Index, *GetNameSafe(this));
			continue;
		}

		UAttributeSet* NewSet = NewObject<UAttributeSet>(ASC->GetOwner(), Entry.AttributeSet);
		ASC->AddAttributeSetSubobject(NewSet);
		if (OutGrantedHandles)
		{
			OutGrantedHandles->AddAttributeSet(NewSet);
		}
	}

	for (int32 Index = 0; Index < GrantedGameplayAbilities.Num(); ++Index)
	{
		const F{{PREFIX}}AbilitySet_GameplayAbility& Entry = GrantedGameplayAbilities[Index];
		if (!IsValid(Entry.Ability))
		{
			UE_LOG(Log{{PREFIX}}AbilitySystem, Error, TEXT("GrantedGameplayAbilities[%d] on ability set %s is not valid."), Index, *GetNameSafe(this));
			continue;
		}

		FGameplayAbilitySpec Spec(Entry.Ability->GetDefaultObject<U{{PREFIX}}GameplayAbility>(), Entry.AbilityLevel);
		Spec.SourceObject = SourceObject;
		Spec.GetDynamicSpecSourceTags().AddTag(Entry.InputTag);

		const FGameplayAbilitySpecHandle Handle = ASC->GiveAbility(Spec);
		if (OutGrantedHandles)
		{
			OutGrantedHandles->AddAbilitySpecHandle(Handle);
		}
	}

	for (int32 Index = 0; Index < GrantedGameplayEffects.Num(); ++Index)
	{
		const F{{PREFIX}}AbilitySet_GameplayEffect& Entry = GrantedGameplayEffects[Index];
		if (!IsValid(Entry.GameplayEffect))
		{
			UE_LOG(Log{{PREFIX}}AbilitySystem, Error, TEXT("GrantedGameplayEffects[%d] on ability set %s is not valid."), Index, *GetNameSafe(this));
			continue;
		}

		const UGameplayEffect* Effect = Entry.GameplayEffect->GetDefaultObject<UGameplayEffect>();
		const FActiveGameplayEffectHandle Handle = ASC->ApplyGameplayEffectToSelf(Effect, Entry.EffectLevel, ASC->MakeEffectContext());
		if (OutGrantedHandles)
		{
			OutGrantedHandles->AddGameplayEffectHandle(Handle);
		}
	}
}
