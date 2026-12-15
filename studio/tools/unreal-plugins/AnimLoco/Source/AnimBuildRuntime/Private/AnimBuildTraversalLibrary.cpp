#include "AnimBuildTraversalLibrary.h"

#include "Animation/AnimMontage.h"
#include "Chooser.h"
#include "ChooserPropertyAccess.h"
#include "IObjectChooser.h"
#include "StructUtils/InstancedStruct.h"
#include "UObject/UnrealType.h"

namespace
{
FProperty* FindAuthoredProperty(UScriptStruct* Struct, const TCHAR* DesiredName)
{
	if (!Struct)
	{
		return nullptr;
	}

	const FString Desired(DesiredName);
	for (TFieldIterator<FProperty> It(Struct); It; ++It)
	{
		const FString AuthoredName = It->GetAuthoredName();
		if (AuthoredName.Equals(Desired, ESearchCase::IgnoreCase)
			|| AuthoredName.StartsWith(Desired + TEXT("_"), ESearchCase::IgnoreCase))
		{
			return *It;
		}
	}
	return nullptr;
}

UScriptStruct* FindTraversalContextStruct(const UChooserTable* Chooser)
{
	if (Chooser)
	{
		for (const FInstancedStruct& ContextData : Chooser->GetContextData())
		{
			if (const FContextObjectTypeStruct* StructContext = ContextData.GetPtr<FContextObjectTypeStruct>())
			{
				if (StructContext->Struct)
				{
					return StructContext->Struct.Get();
				}
			}
		}
	}

	// Preserve compatibility with the original GASP C++ project while allowing
	// pure Blueprint projects to provide their own chooser context struct.
	return FindObject<UScriptStruct>(nullptr, TEXT("/Script/GameAnimationSample.MovementChooserParams"));
}
}

UAnimMontage* UAnimBuildTraversalLibrary::EvaluateTraversalChooser(
	UObject* ChooserObject,
	uint8 ParkourAction,
	uint8 Gait,
	float ObstacleHeight,
	float ObstacleDepth,
	float Speed)
{
	UChooserTable* Chooser = Cast<UChooserTable>(ChooserObject);
	UScriptStruct* ContextStruct = FindTraversalContextStruct(Chooser);
	UObject* Selected = nullptr;
	if (Chooser && ContextStruct)
	{
		FInstancedStruct Params;
		Params.InitializeAs(ContextStruct);
		void* Memory = Params.GetMutableMemory();
		auto SetEnumValue = [Memory, ContextStruct](const TCHAR* PropertyName, uint8 Value)
		{
			if (FProperty* Property = FindAuthoredProperty(ContextStruct, PropertyName))
			{
				if (FEnumProperty* EnumProperty = CastField<FEnumProperty>(Property))
				{
					EnumProperty->GetUnderlyingProperty()->SetIntPropertyValue(
						EnumProperty->ContainerPtrToValuePtr<void>(Memory), static_cast<uint64>(Value));
				}
				else if (FNumericProperty* NumericProperty = CastField<FNumericProperty>(Property))
				{
					NumericProperty->SetIntPropertyValue(
						NumericProperty->ContainerPtrToValuePtr<void>(Memory), static_cast<uint64>(Value));
				}
			}
		};
		SetEnumValue(TEXT("Gait"), Gait);
		SetEnumValue(TEXT("ParkourAction"), ParkourAction);

		for (const TPair<const TCHAR*, float>& Value : {
			TPair<const TCHAR*, float>(TEXT("ObstacleHeight"), ObstacleHeight),
			TPair<const TCHAR*, float>(TEXT("ObstacleDepth"), ObstacleDepth),
			TPair<const TCHAR*, float>(TEXT("Speed"), Speed)})
		{
			if (FFloatProperty* Property = CastField<FFloatProperty>(FindAuthoredProperty(ContextStruct, Value.Key)))
			{
				Property->SetPropertyValue(
					Property->ContainerPtrToValuePtr<void>(Memory), Value.Value);
			}
		}

		FChooserEvaluationContext EvaluationContext;
		EvaluationContext.AddStructViewParam(FStructView(Params));
		UChooserTable::EvaluateChooser(
			EvaluationContext,
			Chooser,
			FObjectChooserBase::FObjectChooserIteratorCallback::CreateLambda(
				[&Selected](UObject* Result)
				{
					if (Result)
					{
						Selected = Result;
					}
					return FObjectChooserBase::EIteratorStatus::Stop;
				}));
	}
	if (!Selected)
	{
		static const TCHAR* FallbackMontages[] = {
			TEXT("/Game/Characters/UEFN_Mannequin/Animations/Traversal/Hurdle/AM_M_Neutral_Traversal_Hurdle_1_0_stand_F_V2_Lfoot"),
			TEXT("/Game/Characters/UEFN_Mannequin/Animations/Traversal/Vault/AM_M_Neutral_Traversal_Vault_1_0_stand_F_Lfoot"),
			TEXT("/Game/Characters/UEFN_Mannequin/Animations/Traversal/Climb/AM_M_Neutral_Traversal_Climb_Start_2_5_stand_F_Lfoot")
		};
		if (ParkourAction < UE_ARRAY_COUNT(FallbackMontages))
		{
			Selected = StaticLoadObject(UObject::StaticClass(), nullptr, FallbackMontages[ParkourAction]);
		}
	}
	return Cast<UAnimMontage>(Selected);
}
