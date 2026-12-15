#include "ALSBridgeAssetBuilder.h"

#include "UObject/ObjectRedirector.h"
#include "ALSBridgeBuilder.h"
#include "ALSBridgeUtils.h"
#include "AlsSkeletonUtility.h"
#include "AnimationModifier.h"
#include "AnimationModifiersAssetUserData.h"
#include "Animation/AnimCurveTypes.h"
#include "Animation/AnimData/CurveIdentifier.h"
#include "Animation/AnimData/IAnimationDataController.h"
#include "Animation/AnimData/IAnimationDataModel.h"
#include "Animation/AnimMontage.h"
#include "Animation/AnimNotifies/AnimNotify.h"
#include "Animation/AnimNotifies/AnimNotifyState.h"
#include "Animation/AnimSequence.h"
#include "Animation/AnimSequenceBase.h"
#include "Animation/BlendProfile.h"
#include "Animation/BlendSpace.h"
#include "Animation/Skeleton.h"
#include "AssetCompilingManager.h"
#include "AnimationBlueprintLibrary.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "BehaviorTree/BehaviorTree.h"
#include "AIGraphNode.h"
#include "BehaviorTreeGraph.h"
#include "BehaviorTreeGraphNode_Root.h"
#include "EdGraph/EdGraphSchema.h"
#include "Kismet2/BlueprintEditorUtils.h"
#include "Engine/SkeletalMeshSocket.h"
#include "IAnimationModifiersModule.h"
#include "Engine/UserDefinedEnum.h"
#include "StructUtils/UserDefinedStruct.h"
#include "Kismet2/EnumEditorUtils.h"
#include "Kismet2/StructureEditorUtils.h"
#include "UserDefinedStructure/UserDefinedStructEditorData.h"
#include "Misc/PackageName.h"
#include "Modules/ModuleManager.h"
#include "UObject/Package.h"

namespace UE::ALSBridge::Assets
{
	namespace
	{
		/** Imports UE text into a stand-alone value of Property's type (used to read recipe arrays without touching the asset). */
		template <typename T>
		bool ParseProperty(const UClass* OwnerClass, const TCHAR* PropertyName, const FString& Text, T& OutValue, FString& OutError)
		{
			const FProperty* Property = FindFProperty<FProperty>(OwnerClass, PropertyName);
			if (!Property)
			{
				OutError = FString::Printf(TEXT("no property %s on %s"), PropertyName, *OwnerClass->GetName());
				return false;
			}
			if (!Property->ImportText_Direct(*Text, &OutValue, nullptr, PPF_None))
			{
				OutError = FString::Printf(TEXT("could not parse %s"), PropertyName);
				return false;
			}
			return true;
		}

		TArray<TSharedPtr<FJsonObject>> SubobjectsOfClass(const TSharedPtr<FJsonObject>& Recipe, const FString& ClassName)
		{
			TArray<TSharedPtr<FJsonObject>> Out;
			for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Recipe, TEXT("subobjects")))
			{
				const TSharedPtr<FJsonObject> Sub = Value->AsObject();
				if (GetStringOr(Sub, TEXT("class")).EndsWith(TEXT(".") + ClassName))
				{
					Out.Add(Sub);
				}
			}
			return Out;
		}

		void AddArray(const TSharedRef<FJsonObject>& Report, const FString& Field, const TArray<FString>& Values)
		{
			TArray<TSharedPtr<FJsonValue>> Json;
			for (const FString& V : Values)
			{
				Json.Add(MakeShared<FJsonValueString>(V));
			}
			Report->SetArrayField(Field, Json);
		}

		void ApplyModifiers(FALSBridgeResult& Result, UAnimSequenceBase* Animation, const TSharedPtr<FJsonObject>& UserDataRecipe, const TSharedRef<FJsonObject>& Report)
		{
			UAnimSequence* Sequence = Cast<UAnimSequence>(Animation);
			if (!Sequence)
			{
				AddFail(Result, FString::Printf(TEXT("%s: animation modifiers need an AnimSequence."), *Animation->GetName()));
				return;
			}
			TArray<FString> Applied;
			for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(UserDataRecipe, TEXT("subobjects")))
			{
				const TSharedPtr<FJsonObject> ModifierRecipe = Value->AsObject();
				UClass* ModifierClass = LoadClassByPath(GetStringOr(ModifierRecipe, TEXT("class")));
				if (!ModifierClass || !ModifierClass->IsChildOf(UAnimationModifier::StaticClass()))
				{
					AddFail(Result, FString::Printf(TEXT("%s: modifier class %s not found."), *Animation->GetName(), *GetStringOr(ModifierRecipe, TEXT("class"))));
					continue;
				}
				if (!UAnimationModifiersAssetUserData::AddAnimationModifierOfClass(Sequence, ModifierClass))
				{
					AddFail(Result, FString::Printf(TEXT("%s: could not add modifier %s."), *Animation->GetName(), *ModifierClass->GetName()));
					continue;
				}
				UAnimationModifiersAssetUserData* UserData = Sequence->GetAssetUserData<UAnimationModifiersAssetUserData>();
				UAnimationModifier* Instance = UserData && UserData->GetAnimationModifierInstances().Num() ? UserData->GetAnimationModifierInstances().Last() : nullptr;
				ImportProperties(Result, Instance, GetObjectOrNull(ModifierRecipe, TEXT("props")), Animation->GetName() + TEXT(" modifier"));
				Applied.Add(ModifierClass->GetPathName());
			}
			if (Applied.Num())
			{
				IAnimationModifiersModule& Module = FModuleManager::LoadModuleChecked<IAnimationModifiersModule>("AnimationModifiers");
				Module.ApplyAnimationModifiers({Sequence}, /*bForceApply*/ true);
			}
			AddArray(Report, Animation->GetPathName() + TEXT(" modifiers_applied"), Applied);
		}

		/**
		 * Compares what the reconstructed modifiers generated with the spec. The shipped ALS data was generated by an
		 * earlier engine version of some modifiers, so 5.8.3 can differ; the spec value is then applied and the
		 * override is reported (it is a documented deviation, never silent).
		 */
		/**
		 * Sets a curve's keys so that the data model gives them back bit-exact. The animation data model stores curves as
		 * sequencer channels (key tangents per frame, cast to float) and regenerates its float curves from them, which can
		 * move a value by an ulp. Each mismatching input is nudged by the observed ulp error and the keys are set again.
		 * Must be called with no controller bracket open: inside one, the model regenerates nothing until the bracket
		 * closes, and the read-back would only return the keys just set (or their auto tangents).
		 * Returns the number of key fields still differing (0 = exact); -1 when the curve could not be read back.
		 */
		int32 SetCurveKeysExact(IAnimationDataController& Controller, const UAnimSequenceBase* Animation, const FAnimationCurveIdentifier& Id, const TArray<FRichCurveKey>& Wanted)
		{
			TArray<FRichCurveKey> Input = Wanted;
			int32 Mismatch = 0;
			for (int32 Attempt = 0; Attempt < 8; ++Attempt)
			{
				Controller.SetCurveKeys(Id, Input);
				const FFloatCurve* Stored = Animation->GetDataModel()->FindFloatCurve(Id);
				if (!Stored || Stored->FloatCurve.GetNumKeys() != Wanted.Num())
				{
					return -1;
				}
				const TArray<FRichCurveKey>& Got = Stored->FloatCurve.GetConstRefOfKeys();
				Mismatch = 0;
				auto Nudge = [&Mismatch](float WantedValue, float GotValue, float& InputValue)
				{
					int32 W, G, I;
					FMemory::Memcpy(&W, &WantedValue, 4);
					FMemory::Memcpy(&G, &GotValue, 4);
					if (W == G)
					{
						return;
					}
					++Mismatch;
					FMemory::Memcpy(&I, &InputValue, 4);
					I += W - G;
					FMemory::Memcpy(&InputValue, &I, 4);
				};
				for (int32 Index = 0; Index < Wanted.Num(); ++Index)
				{
					Nudge(Wanted[Index].Time, Got[Index].Time, Input[Index].Time);
					Nudge(Wanted[Index].Value, Got[Index].Value, Input[Index].Value);
					Nudge(Wanted[Index].ArriveTangent, Got[Index].ArriveTangent, Input[Index].ArriveTangent);
					Nudge(Wanted[Index].LeaveTangent, Got[Index].LeaveTangent, Input[Index].LeaveTangent);
				}
				if (Mismatch == 0)
				{
					return 0;
				}
			}
			return Mismatch;
		}

		void ReconcileModifierOutput(FALSBridgeResult& Result, UAnimSequenceBase* Animation, const TSharedPtr<FJsonObject>& Expected, const TSharedRef<FJsonObject>& Report)
		{
			UAnimSequence* Sequence = Cast<UAnimSequence>(Animation);
			if (!Sequence || !Expected.IsValid())
			{
				return;
			}
			TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
			FString MarkerText;
			if (Expected->TryGetStringField(TEXT("sync_markers"), MarkerText))
			{
				TArray<FAnimSyncMarker> Spec;
				FString Error;
				const FProperty* MarkersProperty = FindFProperty<FProperty>(UAnimSequence::StaticClass(), TEXT("AuthoredSyncMarkers"));
				FString Exact;
				if (!ParseProperty(UAnimSequence::StaticClass(), TEXT("AuthoredSyncMarkers"), MarkerText, Spec, Error)
					|| (Expected->TryGetStringField(TEXT("sync_markers_exact"), Exact) && !ApplyExactFloats(MarkersProperty, &Spec, Exact, Error)))
				{
					AddFail(Result, Animation->GetName() + TEXT(": expected sync markers: ") + Error);
				}
				else
				{
					// Bit-exact comparison: the shipped markers are the specification; the modifier's own output is kept
					// only when it is identical to them.
					auto Key = [](const TArray<FAnimSyncMarker>& Markers)
					{
						TArray<FString> Keys;
						for (const FAnimSyncMarker& Marker : Markers)
						{
							uint32 Bits;
							FMemory::Memcpy(&Bits, &Marker.Time, 4);
							Keys.Add(FString::Printf(TEXT("%s@%.3f#%08X"), *Marker.MarkerName.ToString(), Marker.Time, Bits));
						}
						Keys.Sort();
						return FString::Join(Keys, TEXT(" "));
					};
					const FString Generated = Key(Sequence->AuthoredSyncMarkers);
					const FString Wanted = Key(Spec);
					Out->SetStringField(TEXT("sync_markers_generated"), Generated);
					if (Generated != Wanted)
					{
						Sequence->AuthoredSyncMarkers = Spec;
						Sequence->RefreshSyncMarkerDataFromAuthored();
						Out->SetStringField(TEXT("sync_markers_overridden_with_spec"), Wanted);
					}
				}
			}
			TArray<FString> CurvesOverridden;
			for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Expected, TEXT("curves")))
			{
				const TSharedPtr<FJsonObject> C = Value->AsObject();
				FFloatCurve SpecCurve;
				FString ExactError;
				if (!FFloatCurve::StaticStruct()->ImportText(*GetStringOr(C, TEXT("curve_text")), &SpecCurve, nullptr, PPF_None, nullptr, TEXT("FFloatCurve"))
					|| (C->HasField(TEXT("curve_exact")) && !ApplyExactFloatsInStruct(FFloatCurve::StaticStruct(), &SpecCurve, GetStringOr(C, TEXT("curve_exact")), ExactError)))
				{
					AddFail(Result, Animation->GetName() + TEXT(": expected modifier curve does not parse. ") + ExactError);
					continue;
				}
				const FName Name(*GetStringOr(C, TEXT("name")));
				const FAnimationCurveIdentifier Id(Name, ERawCurveTrackTypes::RCT_Float);
				const FFloatCurve* Generated = Animation->GetDataModel()->FindFloatCurve(Id);
				bool bSame = Generated && Generated->FloatCurve.GetNumKeys() == SpecCurve.FloatCurve.GetNumKeys();
				if (bSame)
				{
					const TArray<FRichCurveKey>& A = Generated->FloatCurve.GetConstRefOfKeys();
					const TArray<FRichCurveKey>& B = SpecCurve.FloatCurve.GetConstRefOfKeys();
					for (int32 Index = 0; Index < A.Num() && bSame; ++Index)
					{
						// Bit-exact: the shipped curve is the specification (see deviation D-1).
						bSame = A[Index].Time == B[Index].Time && A[Index].Value == B[Index].Value && A[Index].InterpMode == B[Index].InterpMode
							&& A[Index].TangentMode == B[Index].TangentMode && A[Index].ArriveTangent == B[Index].ArriveTangent && A[Index].LeaveTangent == B[Index].LeaveTangent;
					}
				}
				if (!bSame)
				{
					// No bracket: SetCurveKeysExact reads back what the model regenerates.
					IAnimationDataController& Controller = Animation->GetController();
					if (!Generated)
					{
						Controller.AddCurve(Id, SpecCurve.GetCurveTypeFlags());
					}
					if (SetCurveKeysExact(Controller, Animation, Id, SpecCurve.FloatCurve.GetConstRefOfKeys()) != 0)
					{
						AddFail(Result, FString::Printf(TEXT("%s: modifier curve %s does not store bit-exact."), *Animation->GetName(), *Name.ToString()));
					}
					CurvesOverridden.Add(Name.ToString());
				}
				// The display colour of a curve the modifier created is random; the specification's colour is set.
				if (const FFloatCurve* Current = Animation->GetDataModel()->FindFloatCurve(Id); Current && Current->Color != SpecCurve.Color)
				{
					IAnimationDataController& Controller = Animation->GetController();
					Controller.SetCurveColor(Id, SpecCurve.Color);
				}
			}
			if (CurvesOverridden.Num())
			{
				TArray<TSharedPtr<FJsonValue>> Names;
				for (const FString& Name : CurvesOverridden)
				{
					Names.Add(MakeShared<FJsonValueString>(Name));
				}
				Out->SetArrayField(TEXT("curves_overridden_with_spec"), Names);
			}
			Report->SetObjectField(Animation->GetPathName() + TEXT(" modifier_output"), Out);
		}

		UObject* CreateAssetObject(FALSBridgeResult& Result, const FString& ObjectPath, UClass* Class)
		{
			const FString PackageName = PackageOf(ObjectPath);
			const FString AssetName = FPackageName::GetShortName(PackageName);
			UPackage* Existing = FindPackage(nullptr, *PackageName);
			if (FPackageName::DoesPackageExist(PackageName) || (Existing && StaticFindObjectFast(UObject::StaticClass(), Existing, FName(*AssetName), EFindObjectFlags::None, RF_NoFlags, EInternalObjectFlags::Garbage)))
			{
				AddFail(Result, FString::Printf(TEXT("%s already exists; the builder never overwrites."), *PackageName));
				return nullptr;
			}
			UPackage* Package = CreatePackage(*PackageName);
			UObject* Asset = NewObject<UObject>(Package, Class, FName(*AssetName), RF_Public | RF_Standalone | RF_Transactional);
			FAssetRegistryModule::AssetCreated(Asset);
			Package->MarkPackageDirty();
			return Asset;
		}
	}

	void ApplyAnimationCurves(FALSBridgeResult& Result, UAnimSequenceBase* Animation, const TSharedPtr<FJsonObject>& AnimationData, const TSharedRef<FJsonObject>& Report)
	{
		const TArray<TSharedPtr<FJsonValue>>& Curves = GetArrayOrEmpty(AnimationData, TEXT("float_curves"));
		if (!Curves.Num())
		{
			return;
		}
		// No bracket: SetCurveKeysExact reads back what the model regenerates from its channels.
		IAnimationDataController& Controller = Animation->GetController();
		TArray<FString> Applied;
		for (const TSharedPtr<FJsonValue>& Value : Curves)
		{
			const TSharedPtr<FJsonObject> C = Value->AsObject();
			FFloatCurve Curve;
			const FString Text = GetStringOr(C, TEXT("curve_text"));
			if (!FFloatCurve::StaticStruct()->ImportText(*Text, &Curve, nullptr, PPF_None, nullptr, TEXT("FFloatCurve")))
			{
				AddFail(Result, FString::Printf(TEXT("%s: curve %s text does not parse."), *Animation->GetName(), *GetStringOr(C, TEXT("name"))));
				continue;
			}
			FString ExactError;
			if (C->HasField(TEXT("curve_exact")) && !ApplyExactFloatsInStruct(FFloatCurve::StaticStruct(), &Curve, GetStringOr(C, TEXT("curve_exact")), ExactError))
			{
				AddFail(Result, FString::Printf(TEXT("%s: curve %s exact keys: %s"), *Animation->GetName(), *GetStringOr(C, TEXT("name")), *ExactError));
			}
			const FName CurveName(*GetStringOr(C, TEXT("name")));
			const FAnimationCurveIdentifier Id(CurveName, ERawCurveTrackTypes::RCT_Float);
			if (!Animation->GetDataModel()->FindFloatCurve(Id))
			{
				Controller.AddCurve(Id, Curve.GetCurveTypeFlags());
			}
			Controller.SetCurveFlags(Id, Curve.GetCurveTypeFlags());
			const int32 Mismatch = SetCurveKeysExact(Controller, Animation, Id, Curve.FloatCurve.GetConstRefOfKeys());
			if (Mismatch != 0)
			{
				AddFail(Result, FString::Printf(TEXT("%s: curve %s does not store bit-exact (%d key fields differ)."), *Animation->GetName(), *CurveName.ToString(), Mismatch));
			}
			Controller.SetCurveColor(Id, Curve.Color);
			if (!Curve.Comment.IsEmpty())
			{
				Controller.SetCurveComment(Id, Curve.Comment);
			}
			Applied.Add(CurveName.ToString());
		}
		AddArray(Report, Animation->GetPathName() + TEXT(" curves_applied"), Applied);
	}

	// UE 5.8 compresses an animation sequence on a worker thread that reads the live sequence: its properties (additive
	// type, reference pose, flags) and, under the data model's evaluation lock, its tracks. Every model change outside a
	// controller bracket, RefreshCacheData and PostEditChange start such a build. Nothing the build reads may change while
	// one runs: a skeleton (H attempt-2, 2026-10-04: "Array index out of bounds: 68 into an array of size 68" after virtual
	// bones were removed) or a property written directly on a sequence (cold-cache rehearsal at R7: ACL "!bIsAdditive ||
	// bIsAdditiveBakedIntoRaw" while sanitize reset AdditiveAnimType / RefPoseSeq). Changes through the data controller
	// take the model's evaluation lock. Every asynchronous build finishes before such a change (animation compression is
	// registered with the asset compiling manager).
	void FinishAsyncBuilds()
	{
		FAssetCompilingManager::Get().FinishAllCompilation();
	}

	void ApplySkeleton(FALSBridgeResult& Result, USkeleton* Skeleton, const TSharedPtr<FJsonObject>& Recipe, const TSharedRef<FJsonObject>& Report)
	{
		FinishAsyncBuilds();
		Skeleton->Modify();
		const TSharedPtr<FJsonObject> Props = GetObjectOrNull(Recipe, TEXT("props"));
		FString Error;

		// Curves (+ their metadata flags).
		TArray<FName> CurveNames;
		for (const TSharedPtr<FJsonObject>& Meta : SubobjectsOfClass(Recipe, TEXT("AnimCurveMetaData")))
		{
			TMap<FName, FCurveMetaData> CurveMap;
			const FString CurveText = GetStringOr(GetObjectOrNull(Meta, TEXT("props")), TEXT("CurveMetaData"));
			if (CurveText.IsEmpty())
			{
				continue; // the skeleton carries a metadata object without curves
			}
			if (ParseProperty(UAnimCurveMetaData::StaticClass(), TEXT("CurveMetaData"), CurveText, CurveMap, Error))
			{
				CurveMap.GetKeys(CurveNames);
				UAlsSkeletonUtility::AddAnimationCurves(Skeleton, CurveNames);
				for (const TPair<FName, FCurveMetaData>& Pair : CurveMap)
				{
					if (FCurveMetaData* Existing = Skeleton->GetCurveMetaData(Pair.Key))
					{
						*Existing = Pair.Value;
					}
				}
			}
			else
			{
				AddFail(Result, TEXT("Skeleton curve metadata: ") + Error);
			}
		}

		// Slots.
		TArray<FAnimSlotGroup> SlotGroups;
		const FString SlotText = GetStringOr(Props, TEXT("SlotGroups"));
		if (!SlotText.IsEmpty())
		{
			if (ParseProperty(USkeleton::StaticClass(), TEXT("SlotGroups"), SlotText, SlotGroups, Error))
			{
				for (const FAnimSlotGroup& Group : SlotGroups)
				{
					for (const FName& Slot : Group.SlotNames)
					{
						UAlsSkeletonUtility::AddOrReplaceSlot(Skeleton, Slot, Group.GroupName);
					}
				}
			}
			else
			{
				AddFail(Result, TEXT("Skeleton slots: ") + Error);
			}
		}

		// Virtual bones (in recipe order: later bones may use earlier ones as source).
		TArray<FVirtualBone> VirtualBones;
		const FString VBText = GetStringOr(Props, TEXT("VirtualBones"));
		if (!VBText.IsEmpty())
		{
			if (ParseProperty(USkeleton::StaticClass(), TEXT("VirtualBones"), VBText, VirtualBones, Error))
			{
				for (const FVirtualBone& Bone : VirtualBones)
				{
					UAlsSkeletonUtility::AddOrReplaceVirtualBone(Skeleton, Bone.SourceBoneName, Bone.TargetBoneName, Bone.VirtualBoneName);
				}
			}
			else
			{
				AddFail(Result, TEXT("Skeleton virtual bones: ") + Error);
			}
		}

		// Sockets: read each recipe socket into a transient socket object, then add through ALS's utility.
		for (const TSharedPtr<FJsonObject>& SocketRecipe : SubobjectsOfClass(Recipe, TEXT("SkeletalMeshSocket")))
		{
			USkeletalMeshSocket* Temp = NewObject<USkeletalMeshSocket>(GetTransientPackage());
			ImportProperties(Result, Temp, GetObjectOrNull(SocketRecipe, TEXT("props")), TEXT("socket recipe"));
			UAlsSkeletonUtility::AddOrReplaceSocket(Skeleton, Temp->SocketName, Temp->BoneName, Temp->RelativeLocation, Temp->RelativeRotation);
			if (USkeletalMeshSocket* Socket = Skeleton->FindSocket(Temp->SocketName))
			{
				Socket->RelativeScale = Temp->RelativeScale;
				Socket->bForceAlwaysAnimated = Temp->bForceAlwaysAnimated;
			}
		}

		// Blend profiles.
		for (const TSharedPtr<FJsonObject>& ProfileRecipe : SubobjectsOfClass(Recipe, TEXT("BlendProfile")))
		{
			const FName ProfileName(*GetStringOr(ProfileRecipe, TEXT("name")));
			UBlendProfile* Profile = Skeleton->GetBlendProfile(ProfileName);
			if (!Profile)
			{
				Profile = Skeleton->CreateNewBlendProfile(ProfileName);
			}
			if (!Profile)
			{
				AddFail(Result, FString::Printf(TEXT("Could not create blend profile %s."), *ProfileName.ToString()));
				continue;
			}
			TSharedPtr<FJsonObject> ProfileProps = MakeShared<FJsonObject>(*GetObjectOrNull(ProfileRecipe, TEXT("props")));
			ProfileProps->RemoveField(TEXT("OwningSkeleton"));
			Profile->Modify();
			ImportProperties(Result, Profile, ProfileProps, TEXT("blend profile ") + ProfileName.ToString());
		}

		// Retarget modes: per bone, as recorded in BoneTree (index order == reference skeleton order).
		TArray<FBoneNode> BoneTree;
		const FString TreeText = GetStringOr(Props, TEXT("BoneTree"));
		if (!TreeText.IsEmpty())
		{
			if (ParseProperty(USkeleton::StaticClass(), TEXT("BoneTree"), TreeText, BoneTree, Error))
			{
				const FReferenceSkeleton& Ref = Skeleton->GetReferenceSkeleton();
				for (int32 Index = 0; Index < BoneTree.Num() && Index < Ref.GetRawBoneNum(); ++Index)
				{
					if (Skeleton->GetBoneTranslationRetargetingMode(Index) != BoneTree[Index].TranslationRetargetingMode)
					{
						Skeleton->SetBoneTranslationRetargetingMode(Index, BoneTree[Index].TranslationRetargetingMode, /*bChildrenToo*/ false);
					}
				}
				if (BoneTree.Num() != Ref.GetRawBoneNum())
				{
					AddFail(Result, FString::Printf(TEXT("Recipe BoneTree has %d bones, skeleton has %d."), BoneTree.Num(), Ref.GetRawBoneNum()));
				}
			}
			else
			{
				AddFail(Result, TEXT("Skeleton bone tree: ") + Error);
			}
		}
		Skeleton->PostEditChange();
		Skeleton->MarkPackageDirty();
		Report->SetNumberField(TEXT("curves"), CurveNames.Num());
		Report->SetNumberField(TEXT("slot_groups"), SlotGroups.Num());
		Report->SetNumberField(TEXT("virtual_bones"), VirtualBones.Num());
		Report->SetNumberField(TEXT("sockets"), Skeleton->Sockets.Num());
		Report->SetNumberField(TEXT("blend_profiles"), Skeleton->BlendProfiles.Num());
	}

	void SanitizeSkeleton(FALSBridgeResult& Result, USkeleton* Skeleton, const TSharedRef<FJsonObject>& Report)
	{
		FinishAsyncBuilds();
		Skeleton->Modify();
		TArray<FName> Curves;
		Skeleton->GetCurveMetaDataNames(Curves);
		if (Curves.Num())
		{
			Skeleton->RemoveCurveMetaData(Curves);
		}
		TArray<FString> Slots;
		for (const FAnimSlotGroup& Group : TArray<FAnimSlotGroup>(Skeleton->GetSlotGroups()))
		{
			for (const FName& Slot : Group.SlotNames)
			{
				if (Slot != FAnimSlotGroup::DefaultSlotName)
				{
					Slots.Add(Group.GroupName.ToString() + TEXT(".") + Slot.ToString());
					Skeleton->RemoveSlotName(Slot);
				}
			}
			if (Group.GroupName != FAnimSlotGroup::DefaultGroupName)
			{
				Skeleton->RemoveSlotGroup(Group.GroupName);
			}
		}
		TArray<FName> VirtualBones;
		for (const FVirtualBone& Bone : Skeleton->GetVirtualBones())
		{
			VirtualBones.Add(Bone.VirtualBoneName);
		}
		if (VirtualBones.Num())
		{
			Skeleton->RemoveVirtualBones(VirtualBones);
		}
		TArray<FString> Sockets;
		for (const USkeletalMeshSocket* Socket : Skeleton->Sockets)
		{
			Sockets.Add(Socket ? Socket->SocketName.ToString() : FString());
		}
		Skeleton->Sockets.Empty();
		TArray<FString> Profiles;
		for (UBlendProfile* Profile : Skeleton->BlendProfiles)
		{
			if (Profile)
			{
				Profiles.Add(Profile->GetName());
				Profile->Rename(nullptr, GetTransientPackage(), REN_DontCreateRedirectors | REN_NonTransactional);
				Profile->MarkAsGarbage();
			}
		}
		Skeleton->BlendProfiles.Empty();
		int32 RetargetResets = 0;
		for (int32 Index = 0; Index < Skeleton->GetReferenceSkeleton().GetRawBoneNum(); ++Index)
		{
			if (Skeleton->GetBoneTranslationRetargetingMode(Index) != EBoneTranslationRetargetingMode::Animation)
			{
				Skeleton->SetBoneTranslationRetargetingMode(Index, EBoneTranslationRetargetingMode::Animation, false);
				++RetargetResets;
			}
		}
		Skeleton->PostEditChange();
		Skeleton->MarkPackageDirty();
		TArray<FString> CurveStrings;
		for (const FName& Name : Curves)
		{
			CurveStrings.Add(Name.ToString());
		}
		TArray<FString> VBStrings;
		for (const FName& Name : VirtualBones)
		{
			VBStrings.Add(Name.ToString());
		}
		AddArray(Report, TEXT("removed_curves"), CurveStrings);
		AddArray(Report, TEXT("removed_slots"), Slots);
		AddArray(Report, TEXT("removed_virtual_bones"), VBStrings);
		AddArray(Report, TEXT("removed_sockets"), Sockets);
		AddArray(Report, TEXT("removed_blend_profiles"), Profiles);
		Report->SetNumberField(TEXT("retarget_modes_reset"), RetargetResets);
	}

	void SanitizeAnimation(FALSBridgeResult& Result, UAnimSequenceBase* Animation, const TSharedRef<FJsonObject>& Report)
	{
		FinishAsyncBuilds();
		Animation->Modify();
		TArray<FString> Curves;
		for (const FFloatCurve& Curve : Animation->GetDataModel()->GetFloatCurves())
		{
			Curves.Add(Curve.GetName().ToString());
		}
		if (Curves.Num())
		{
			IAnimationDataController& Controller = Animation->GetController();
			IAnimationDataController::FScopedBracket Bracket(Controller, NSLOCTEXT("ALSAgentBridge", "Sanitize", "ALSAgentBridge: sanitize"));
			Controller.RemoveAllCurvesOfType(ERawCurveTrackTypes::RCT_Float);
		}
		FinishAsyncBuilds();
		TArray<FString> Notifies;
		for (const FAnimNotifyEvent& Event : Animation->Notifies)
		{
			const UObject* Object = Event.NotifyStateClass ? static_cast<const UObject*>(Event.NotifyStateClass) : static_cast<const UObject*>(Event.Notify);
			Notifies.Add(Event.NotifyName.ToString() + TEXT(" (") + (Object ? Object->GetClass()->GetName() : FString(TEXT("named"))) + TEXT(")"));
			TArray<UObject*, TInlineAllocator<2>> Instances;
			Instances.Add(Event.Notify.Get());
			Instances.Add(Event.NotifyStateClass.Get());
			for (UObject* Instance : Instances)
			{
				if (Instance && Instance->GetOuter() == Animation)
				{
					Instance->Rename(nullptr, GetTransientPackage(), REN_DontCreateRedirectors | REN_NonTransactional);
					Instance->MarkAsGarbage();
				}
			}
		}
		Animation->Notifies.Empty();
		TArray<FString> Markers;
		if (UAnimSequence* Sequence = Cast<UAnimSequence>(Animation))
		{
			for (const FAnimSyncMarker& Marker : Sequence->AuthoredSyncMarkers)
			{
				Markers.Add(FString::Printf(TEXT("%s@%.4f"), *Marker.MarkerName.ToString(), Marker.Time));
			}
			Sequence->AuthoredSyncMarkers.Empty();
			Sequence->RateScale = 1.f;
			Sequence->bLoop = false;
			Sequence->bEnableRootMotion = false;
			Sequence->bForceRootLock = false;
			Sequence->AdditiveAnimType = AAT_None;
			Sequence->RefPoseType = ABPT_None;
			Sequence->RefPoseSeq = nullptr;
			Sequence->Interpolation = EAnimInterpolationType::Linear;
		}
#if WITH_EDITORONLY_DATA
		Animation->AnimNotifyTracks.Reset();
		Animation->AnimNotifyTracks.Add(FAnimNotifyTrack(TEXT("1"), FLinearColor::White));
#endif
		const bool bHadModifiers = Animation->GetAssetUserData<UAnimationModifiersAssetUserData>() != nullptr;
		Animation->RemoveUserDataOfClass(UAnimationModifiersAssetUserData::StaticClass());
		Animation->RefreshCacheData();
		Animation->PostEditChange();
		Animation->MarkPackageDirty();
		AddArray(Report, TEXT("removed_curves"), Curves);
		AddArray(Report, TEXT("removed_notifies"), Notifies);
		AddArray(Report, TEXT("removed_sync_markers"), Markers);
		Report->SetBoolField(TEXT("removed_modifier_user_data"), bHadModifiers);
	}

	namespace
	{
		bool PrecheckCreate(FALSBridgeResult& Result, const FString& ObjectPath, UPackage*& OutPackage, FString& OutName)
		{
			const FString PackageName = PackageOf(ObjectPath);
			OutName = FPackageName::GetShortName(PackageName);
			UPackage* Existing = FindPackage(nullptr, *PackageName);
			if (FPackageName::DoesPackageExist(PackageName) || (Existing && StaticFindObjectFast(UObject::StaticClass(), Existing, FName(*OutName), EFindObjectFlags::None, RF_NoFlags, EInternalObjectFlags::Garbage)))
			{
				AddFail(Result, FString::Printf(TEXT("%s already exists; the builder never overwrites."), *PackageName));
				return false;
			}
			OutPackage = CreatePackage(*PackageName);
			return true;
		}

		/** User-defined struct: created by the structure editor; members restored with their GUIDs (property names contain them). */
		UObject* BuildUserDefinedStruct(FALSBridgeResult& Result, const TSharedPtr<FJsonObject>& Recipe, const FString& ObjectPath)
		{
			UPackage* Package = nullptr;
			FString Name;
			if (!PrecheckCreate(Result, ObjectPath, Package, Name))
			{
				return nullptr;
			}
			UUserDefinedStruct* Struct = FStructureEditorUtils::CreateUserDefinedStruct(Package, FName(*Name), RF_Public | RF_Standalone | RF_Transactional);
			UUserDefinedStructEditorData* EditorData = Struct ? Cast<UUserDefinedStructEditorData>(Struct->EditorData) : nullptr;
			if (!EditorData)
			{
				AddFail(Result, FString::Printf(TEXT("CreateUserDefinedStruct failed for %s."), *ObjectPath));
				return nullptr;
			}
			for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Recipe, TEXT("subobjects")))
			{
				const TSharedPtr<FJsonObject> Sub = Value->AsObject();
				if (GetStringOr(Sub, TEXT("class")).EndsWith(TEXT(".UserDefinedStructEditorData")))
				{
					EditorData->Modify();
					ImportProperties(Result, EditorData, GetObjectOrNull(Sub, TEXT("props")), Name + TEXT(" editor data"));
				}
			}
			TSharedPtr<FJsonObject> Props = MakeShared<FJsonObject>(*GetObjectOrNull(Recipe, TEXT("props")));
			Props->RemoveField(TEXT("EditorData"));
			ImportProperties(Result, Struct, Props, Name);
			FStructureEditorUtils::OnStructureChanged(Struct, FStructureEditorUtils::Unknown);
			FAssetRegistryModule::AssetCreated(Struct);
			Package->MarkPackageDirty();
			if (Struct->Status != UDSS_UpToDate)
			{
				AddFail(Result, FString::Printf(TEXT("%s did not compile (status %d): %s"), *ObjectPath, static_cast<int32>(Struct->Status.GetValue()), *Struct->ErrorMessage));
			}
			return Struct;
		}

		/** User-defined enum: enumerators added in order (NewEnumerator0..N), display names set through the enum editor. */
		UObject* BuildUserDefinedEnum(FALSBridgeResult& Result, const TSharedPtr<FJsonObject>& Recipe, const FString& ObjectPath)
		{
			UPackage* Package = nullptr;
			FString Name;
			if (!PrecheckCreate(Result, ObjectPath, Package, Name))
			{
				return nullptr;
			}
			UUserDefinedEnum* Enum = Cast<UUserDefinedEnum>(FEnumEditorUtils::CreateUserDefinedEnum(Package, FName(*Name), RF_Public | RF_Standalone | RF_Transactional));
			if (!Enum)
			{
				AddFail(Result, FString::Printf(TEXT("CreateUserDefinedEnum failed for %s."), *ObjectPath));
				return nullptr;
			}
			TMap<FName, FText> DisplayNames;
			FString Error;
			const TSharedPtr<FJsonObject> Props = GetObjectOrNull(Recipe, TEXT("props"));
			if (!ParseProperty(UUserDefinedEnum::StaticClass(), TEXT("DisplayNameMap"), GetStringOr(Props, TEXT("DisplayNameMap")), DisplayNames, Error))
			{
				AddFail(Result, TEXT("enum display names: ") + Error);
			}
			TArray<FName> Keys;
			DisplayNames.GetKeys(Keys);
			Keys.Sort([](const FName& A, const FName& B)
			{
				const FString SA = A.ToString(), SB = B.ToString();
				return SA.Len() == SB.Len() ? SA < SB : SA.Len() < SB.Len();
			});
			for (int32 Index = 0; Index < Keys.Num(); ++Index)
			{
				FEnumEditorUtils::AddNewEnumeratorForUserDefinedEnum(Enum);
			}
			for (int32 Index = 0; Index < Keys.Num(); ++Index)
			{
				const FString Actual = Enum->GetNameStringByIndex(Index);
				if (Actual != Keys[Index].ToString())
				{
					AddFail(Result, FString::Printf(TEXT("%s: enumerator %d is %s, recipe expects %s."), *Name, Index, *Actual, *Keys[Index].ToString()));
				}
				FEnumEditorUtils::SetEnumeratorDisplayName(Enum, Index, DisplayNames[Keys[Index]]);
			}
			// Display names set through the editor get fresh localization keys; restore the recipe's keys.
			TSharedPtr<FJsonObject> NameMap = MakeShared<FJsonObject>();
			NameMap->SetStringField(TEXT("DisplayNameMap"), GetStringOr(Props, TEXT("DisplayNameMap")));
			ImportProperties(Result, Enum, NameMap, Name);
			FAssetRegistryModule::AssetCreated(Enum);
			Package->MarkPackageDirty();
			return Enum;
		}
	}

	namespace
	{
		/**
		 * A behavior tree is authored as its BTGraph; the runtime tree (RootNode, composite Children, node parents and
		 * execution indices) is generated from the graph by UBehaviorTreeGraph::UpdateAsset. Built the way the behavior
		 * tree editor builds a new tree (FBehaviorTreeEditor::RestoreBehaviorTree), then the recipe's graph is built and
		 * the asset updated from it. The runtime node instances already exist (asset subobjects), so each graph node
		 * adopts its instance through its NodeInstance property.
		 */
		UEdGraph* BuildBehaviorTreeGraph(FALSBridgeResult& Result, UBehaviorTree* Tree, const TSharedPtr<FJsonObject>& RecipeGraph, const TSharedRef<FJsonObject>& Report)
		{
			UClass* GraphClass = LoadClassByPath(GetStringOr(RecipeGraph, TEXT("class")));
			UClass* SchemaClass = LoadClassByPath(GetStringOr(RecipeGraph, TEXT("schema")));
			if (!GraphClass || !GraphClass->IsChildOf(UBehaviorTreeGraph::StaticClass()) || !SchemaClass)
			{
				AddFail(Result, FString::Printf(TEXT("%s: behavior tree graph class/schema %s / %s not found."), *Tree->GetName(), *GetStringOr(RecipeGraph, TEXT("class")), *GetStringOr(RecipeGraph, TEXT("schema"))));
				return nullptr;
			}
			if (GetArrayOrEmpty(RecipeGraph, TEXT("sub_nodes")).Num())
			{
				AddFail(Result, FString::Printf(TEXT("%s: graph sub-nodes (decorators/services) are not supported by this builder version."), *Tree->GetName()));
				return nullptr;
			}
			UBehaviorTreeGraph* Graph = Cast<UBehaviorTreeGraph>(FBlueprintEditorUtils::CreateNewGraph(Tree, FName(*GetStringOr(RecipeGraph, TEXT("name"))), GraphClass, SchemaClass));
			Tree->BTGraph = Graph;
			Graph->GetSchema()->CreateDefaultNodesForGraph(*Graph);
			Graph->OnCreated();
			Graph->Initialize();
			// Freeze asset updates while nodes are added, as the editor does for a paste: each connection change would
			// otherwise regenerate the tree from a half-built graph and discard every node instance not yet referenced
			// (UAIGraph::RemoveOrphanedNodes).
			Graph->LockUpdates();
			Build::BuildGraphContents(Result, Graph, RecipeGraph, Report);
			// Every tree node must own its runtime instance before the tree is generated (UpdateAsset dereferences them).
			bool bInstancesComplete = true;
			for (const UEdGraphNode* Node : Graph->Nodes)
			{
				const UAIGraphNode* AINode = Cast<UAIGraphNode>(Node);
				const bool bRoot = AINode && Graph->RootNodeClass && AINode->IsA(Graph->RootNodeClass);
				if (AINode && !bRoot && !AINode->NodeInstance)
				{
					AddFail(Result, FString::Printf(TEXT("%s: graph node %s has no node instance; the runtime tree was not generated."), *Tree->GetName(), *AINode->GetName()));
					bInstancesComplete = false;
				}
			}
			if (bInstancesComplete)
			{
				Graph->UnlockUpdates(); // regenerates the runtime tree from the complete graph
				// The graph's own bookkeeping (ModCounter, the subtree refresh counter) is the recipe's value, not a count
				// of this build's regenerations.
				ImportProperties(Result, Graph, GetObjectOrNull(RecipeGraph, TEXT("props")), Tree->GetName() + TEXT(".") + Graph->GetName());
			}
			return Graph;
		}
	}

	UObject* BuildAsset(FALSBridgeResult& Result, const TSharedPtr<FJsonObject>& Recipe, const TSharedRef<FJsonObject>& Report)
	{
		const TSharedPtr<FJsonObject> AssetInfo = GetObjectOrNull(Recipe, TEXT("asset"));
		const FString ObjectPath = GetStringOr(AssetInfo, TEXT("path"));
		UClass* Class = LoadClassByPath(GetStringOr(AssetInfo, TEXT("class")));
		const FString Mode = GetStringOr(Recipe, TEXT("mode"), TEXT("create"));
		if (!Class)
		{
			AddFail(Result, FString::Printf(TEXT("Asset class %s not found."), *GetStringOr(AssetInfo, TEXT("class"))));
			return nullptr;
		}

		if (Mode != TEXT("apply") && Class->IsChildOf(UUserDefinedStruct::StaticClass()))
		{
			return BuildUserDefinedStruct(Result, Recipe, ObjectPath);
		}
		if (Mode != TEXT("apply") && Class->IsChildOf(UUserDefinedEnum::StaticClass()))
		{
			return BuildUserDefinedEnum(Result, Recipe, ObjectPath);
		}

		if (Mode != TEXT("apply") && Class->IsChildOf(UObjectRedirector::StaticClass()))
		{
			// A redirector holds no content: it resolves references saved under its path to its destination, which
			// is built from its own recipe first (build-plan dependency).
			const FString Destination = GetStringOr(GetObjectOrNull(Recipe, TEXT("redirector")), TEXT("destination"));
			UObject* Target = LoadAssetByPath(Destination);
			if (!Target)
			{
				AddFail(Result, FString::Printf(TEXT("redirector %s: destination %s not found."), *ObjectPath, *Destination));
				return nullptr;
			}
			UObjectRedirector* Redirector = Cast<UObjectRedirector>(CreateAssetObject(Result, ObjectPath, Class));
			if (!Redirector)
			{
				return nullptr;
			}
			Redirector->DestinationObject = Target;
			Redirector->MarkPackageDirty();
			Report->SetStringField(TEXT("redirector_destination"), Target->GetPathName());
			return Redirector;
		}

		UObject* Asset = nullptr;
		if (Mode == TEXT("apply"))
		{
			Asset = LoadAssetByPath(ObjectPath);
			if (!Asset || !Asset->IsA(Class))
			{
				AddFail(Result, FString::Printf(TEXT("apply: %s is not an existing %s."), *ObjectPath, *Class->GetName()));
				return nullptr;
			}
		}
		else
		{
			Asset = CreateAssetObject(Result, ObjectPath, Class);
			if (!Asset)
			{
				return nullptr;
			}
		}
		Asset->Modify();

		if (USkeleton* Skeleton = Cast<USkeleton>(Asset))
		{
			ApplySkeleton(Result, Skeleton, Recipe, Report);
			return Asset;
		}
		if (Mode == TEXT("apply"))
		{
			// Re-applying must not stack: start from the sanitized input every time.
			if (UAnimSequenceBase* Animation = Cast<UAnimSequenceBase>(Asset))
			{
				TSharedRef<FJsonObject> Reset = MakeShared<FJsonObject>();
				SanitizeAnimation(Result, Animation, Reset);
				Report->SetObjectField(TEXT("reset_before_apply"), Reset);
			}
		}

		// Modifier user data is attached through the public API (it tracks applied revisions), not by raw import.
		TSharedPtr<FJsonObject> Generic = MakeShared<FJsonObject>(*Recipe);
		TSharedPtr<FJsonObject> ModifierUserData;
		TArray<TSharedPtr<FJsonValue>> Subobjects;
		for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Recipe, TEXT("subobjects")))
		{
			if (GetStringOr(Value->AsObject(), TEXT("class")).EndsWith(TEXT(".AnimationModifiersAssetUserData")))
			{
				ModifierUserData = Value->AsObject();
			}
			else
			{
				Subobjects.Add(Value);
			}
		}
		Generic->SetArrayField(TEXT("subobjects"), Subobjects);
		if (const TSharedPtr<FJsonObject> Props = GetObjectOrNull(Recipe, TEXT("props")))
		{
			TSharedPtr<FJsonObject> Filtered = MakeShared<FJsonObject>(*Props);
			if (ModifierUserData.IsValid())
			{
				Filtered->RemoveField(TEXT("AssetUserData"));
			}
			Generic->SetObjectField(TEXT("props"), Filtered);
		}

		// Properties holding an asset graph are set by building the graph, not by import (the graph does not exist yet).
		const TArray<TSharedPtr<FJsonValue>>& AssetGraphs = GetArrayOrEmpty(Recipe, TEXT("graphs"));
		if (AssetGraphs.Num())
		{
			TSharedPtr<FJsonObject> Props = MakeShared<FJsonObject>(GetObjectOrNull(Generic, TEXT("props")).IsValid() ? *GetObjectOrNull(Generic, TEXT("props")) : FJsonObject());
			for (const TSharedPtr<FJsonValue>& Value : AssetGraphs)
			{
				Props->RemoveField(GetStringOr(Value->AsObject(), TEXT("property")));
			}
			if (Class->IsChildOf(UBehaviorTree::StaticClass()))
			{
				// Generated from the graph by UpdateAsset. Set beforehand, the new graph's OnCreated would spawn graph
				// nodes for this runtime tree (SpawnMissingNodes), which a new tree in the editor never has.
				for (const TCHAR* Generated : {TEXT("RootNode"), TEXT("RootDecorators"), TEXT("RootDecoratorOps")})
				{
					Props->RemoveField(Generated);
				}
			}
			Generic->SetObjectField(TEXT("props"), Props);
		}

		FDeferredImports Deferred;
		if (Cast<UAnimSequenceBase>(Asset))
		{
			FinishAsyncBuilds();
		}
		ApplyObjectRecipe(Result, Asset, Generic, Asset->GetName(), &Deferred);
		ApplyDeferredImports(Result, Deferred);

		for (const TSharedPtr<FJsonValue>& Value : AssetGraphs)
		{
			const TSharedPtr<FJsonObject> RecipeGraph = Value->AsObject();
			if (UBehaviorTree* Tree = Cast<UBehaviorTree>(Asset); Tree && GetStringOr(RecipeGraph, TEXT("property")) == TEXT("BTGraph"))
			{
				BuildBehaviorTreeGraph(Result, Tree, RecipeGraph, Report);
			}
			else
			{
				AddFail(Result, FString::Printf(TEXT("%s: asset graph %s (%s, property %s) is not supported by this builder version."), *Asset->GetName(),
					*GetStringOr(RecipeGraph, TEXT("name")), *GetStringOr(RecipeGraph, TEXT("class")), *GetStringOr(RecipeGraph, TEXT("property"))));
			}
		}

		if (UAnimSequenceBase* Animation = Cast<UAnimSequenceBase>(Asset))
		{
			ApplyAnimationCurves(Result, Animation, GetObjectOrNull(Recipe, TEXT("animation_data")), Report);
			Animation->RefreshCacheData();
			if (ModifierUserData.IsValid())
			{
				FinishAsyncBuilds();
				ApplyModifiers(Result, Animation, ModifierUserData, Report);
			}
			FinishAsyncBuilds();
			ReconcileModifierOutput(Result, Animation, GetObjectOrNull(Recipe, TEXT("expected_modifier_output")), Report);
			Animation->RefreshCacheData();
		}
		if (UBlendSpace* BlendSpace = Cast<UBlendSpace>(Asset))
		{
			// The runtime triangulation (BlendSpaceData) is derived from the samples and axes; a bare PostEditChange does
			// not rebuild it, and without it the blend space evaluates no sample at runtime (no pose, no curves).
			BlendSpace->ValidateSampleData();
			BlendSpace->ResampleData();
		}
		Asset->PostEditChange();
		Asset->MarkPackageDirty();
		Report->SetStringField(TEXT("asset"), Asset->GetPathName());
		Report->SetStringField(TEXT("mode"), Mode);
		return Asset;
	}
}
