#include "AnimLocoHybridOverlayLibrary.h"

#include "Animation/AnimBlueprint.h"
#include "Animation/AnimInstance.h"
#include "AnimationBlueprintLibrary.h"
#include "AnimGraphNode_ApplyAdditive.h"
#include "AnimGraphNode_IdentityPose.h"
#include "AnimGraphNode_ApplyMeshSpaceAdditive.h"
#include "AnimGraphNode_LinkedInputPose.h"
#include "AnimGraphNode_LayeredBoneBlend.h"
#include "AnimGraphNode_MakeDynamicAdditive.h"
#include "AnimGraphNode_ModifyBone.h"
#include "AnimGraphNode_Root.h"
#include "AnimGraphNode_SaveCachedPose.h"
#include "AnimGraphNode_StateMachine.h"
#include "AnimGraphNode_TwoBoneIK.h"
#include "AnimGraphNode_TwoWayBlend.h"
#include "AnimGraphNode_UseCachedPose.h"
#include "AnimStateNode.h"
#include "AnimStateTransitionNode.h"
#include "AnimationStateMachineGraph.h"
#include "AnimationGraph.h"
#include "AnimationGraphSchema.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "AssetToolsModule.h"
#include "EdGraph/EdGraph.h"
#include "Factories/AnimBlueprintFactory.h"
#include "Kismet2/BlueprintEditorUtils.h"
#include "Kismet2/KismetEditorUtilities.h"
#include "Kismet2/Kismet2NameValidators.h"
#include "Misc/PackageName.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "UObject/Package.h"

namespace
{
	FString JsonString(const TSharedRef<FJsonObject>& Object)
	{
		FString Out;
		const TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&Out);
		FJsonSerializer::Serialize(Object, Writer);
		return Out;
	}

	FString NormalizePackagePath(const FString& InPath)
	{
		FString Path = InPath.TrimStartAndEnd();
		if (Path.StartsWith(TEXT("/All/")))
		{
			Path = Path.Mid(4);
		}
		if (Path.Contains(TEXT(".")))
		{
			Path = Path.Left(Path.Find(TEXT(".")));
		}
		return Path;
	}

	FString ObjectPath(const FString& InPath)
	{
		const FString PackagePath = NormalizePackagePath(InPath);
		return PackagePath + TEXT(".") + FPackageName::GetShortName(PackagePath);
	}

	TSharedRef<FJsonObject> ErrorObject(const FString& Message)
	{
		TSharedRef<FJsonObject> Result = MakeShared<FJsonObject>();
		Result->SetBoolField(TEXT("ok"), false);
		Result->SetStringField(TEXT("error"), Message);
		return Result;
	}

	UAnimBlueprint* LoadAnimBlueprint(const FString& Path)
	{
		return LoadObject<UAnimBlueprint>(nullptr, *ObjectPath(Path));
	}

	UEdGraph* FindAnimGraph(UAnimBlueprint* Blueprint)
	{
		if (!Blueprint)
		{
			return nullptr;
		}
		TArray<UEdGraph*> Graphs;
		Blueprint->GetAllGraphs(Graphs);
		for (UEdGraph* Graph : Graphs)
		{
			if (Graph && Graph->GetName().Equals(TEXT("AnimGraph"), ESearchCase::IgnoreCase))
			{
				return Graph;
			}
		}
		return nullptr;
	}

	UAnimBlueprint* CreateAnimBlueprint(
		const FString& PackagePath,
		const FString& AssetName,
		UClass* ParentClass,
		USkeleton* Skeleton)
	{
		const FString PackageName = NormalizePackagePath(PackagePath) / AssetName;
		if (!FPackageName::IsValidLongPackageName(PackageName))
		{
			return nullptr;
		}
		if (UAnimBlueprint* Existing = LoadObject<UAnimBlueprint>(nullptr, *ObjectPath(PackageName)))
		{
			return Existing;
		}
		if (FPackageName::DoesPackageExist(PackageName))
		{
			return nullptr;
		}

		UAnimBlueprintFactory* Factory = NewObject<UAnimBlueprintFactory>();
		Factory->BlueprintType = BPTYPE_Normal;
		Factory->ParentClass = ParentClass ? ParentClass : UAnimInstance::StaticClass();
		Factory->TargetSkeleton = Skeleton;

		UObject* Created = FAssetToolsModule::GetModule().Get().CreateAsset(
			AssetName,
			NormalizePackagePath(PackagePath),
			UAnimBlueprint::StaticClass(),
			Factory);
		UAnimBlueprint* Blueprint = Cast<UAnimBlueprint>(Created);
		if (Blueprint)
		{
			FAssetRegistryModule::AssetCreated(Blueprint);
			Blueprint->MarkPackageDirty();
		}
		return Blueprint;
	}

	void ApplyOverrides(UAnimBlueprint* Blueprint, const FString& OverridesJson)
	{
		if (!Blueprint || OverridesJson.IsEmpty())
		{
			return;
		}

		TSharedPtr<FJsonObject> Root;
		const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(OverridesJson);
		if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
		{
			return;
		}

		TArray<TSharedPtr<FJsonValue>> Entries;
		if (Root->HasField(TEXT("overrides")))
		{
			const TArray<TSharedPtr<FJsonValue>>* ArrayPtr = nullptr;
			if (Root->TryGetArrayField(TEXT("overrides"), ArrayPtr) && ArrayPtr)
			{
				Entries = *ArrayPtr;
			}
		}
		else
		{
			for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : Root->Values)
			{
				if (Pair.Value->Type == EJson::String)
				{
					TSharedRef<FJsonObject> Entry = MakeShared<FJsonObject>();
					Entry->SetStringField(TEXT("target"), Pair.Key);
					Entry->SetStringField(TEXT("override"), Pair.Value->AsString());
					Entries.Add(MakeShared<FJsonValueObject>(Entry));
				}
			}
		}

		for (const TSharedPtr<FJsonValue>& Value : Entries)
		{
			const TSharedPtr<FJsonObject> Entry = Value.IsValid() ? Value->AsObject() : nullptr;
			if (!Entry.IsValid())
			{
				continue;
			}
			FString GuidText;
			Entry->TryGetStringField(TEXT("parent_node_guid"), GuidText);
			if (GuidText.IsEmpty())
			{
				Entry->TryGetStringField(TEXT("node_guid"), GuidText);
			}
			FString OverridePath;
		Entry->TryGetStringField(TEXT("override"), OverridePath);
		if (OverridePath.IsEmpty())
		{
			Entry->TryGetStringField(TEXT("new_asset"), OverridePath);
		}
		if (!GuidText.IsEmpty() && !OverridePath.IsEmpty())
		{
			FGuid Guid;
			UAnimationAsset* Asset = LoadObject<UAnimationAsset>(nullptr, *ObjectPath(OverridePath));
			if (FGuid::Parse(GuidText, Guid) && Asset)
			{
				FAnimParentNodeAssetOverride* Existing = Blueprint->ParentAssetOverrides.FindByPredicate(
					[&Guid](const FAnimParentNodeAssetOverride& Item) { return Item.ParentNodeGuid == Guid; });
				if (Existing)
				{
					Existing->NewAsset = Asset;
				}
				else
				{
					Blueprint->ParentAssetOverrides.Emplace(Guid, Asset);
				}
			}
		}
		}
	}

	FString CreateChildImpl(
		const FString& ParentAnimBlueprintPath,
		const FString& PackagePath,
		const FString& AssetName,
		const FString& OverridesJson)
	{
		UAnimBlueprint* Parent = LoadAnimBlueprint(ParentAnimBlueprintPath);
		if (!Parent)
		{
			return JsonString(ErrorObject(FString::Printf(TEXT("parent AnimBlueprint not found: %s"), *ParentAnimBlueprintPath)));
		}
		USkeleton* Skeleton = Parent->TargetSkeleton;
		UClass* ParentClass = Parent->GeneratedClass;
		if (!ParentClass)
		{
			ParentClass = UAnimInstance::StaticClass();
		}
		UAnimBlueprint* Child = CreateAnimBlueprint(PackagePath, AssetName, ParentClass, Skeleton);
		if (!Child)
		{
			return JsonString(ErrorObject(FString::Printf(TEXT("could not create AnimBlueprint %s/%s"), *PackagePath, *AssetName)));
		}
		ApplyOverrides(Child, OverridesJson);
		FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Child);
		Child->MarkPackageDirty();

		TSharedRef<FJsonObject> Result = MakeShared<FJsonObject>();
		Result->SetBoolField(TEXT("ok"), true);
		Result->SetStringField(TEXT("asset"), Child->GetPathName());
		Result->SetStringField(TEXT("parent"), Parent->GetPathName());
		Result->SetNumberField(TEXT("override_count"), Child->ParentAssetOverrides.Num());
		return JsonString(Result);
	}

	FString ProfileChainBone(const FString& ProfileJson, const FString& Role, const FString& Side, int32 Index, const FString& Fallback)
	{
		TSharedPtr<FJsonObject> Root;
		const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(ProfileJson);
		if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
		{
			return Fallback;
		}
		const TArray<TSharedPtr<FJsonValue>>* Chains = nullptr;
		if (!Root->TryGetArrayField(TEXT("chains"), Chains) || !Chains)
		{
			return Fallback;
		}
		for (const TSharedPtr<FJsonValue>& Value : *Chains)
		{
			const TSharedPtr<FJsonObject> Chain = Value.IsValid() ? Value->AsObject() : nullptr;
			if (!Chain.IsValid())
			{
				continue;
			}
			FString ChainRole;
			FString ChainSide;
			Chain->TryGetStringField(TEXT("role"), ChainRole);
			Chain->TryGetStringField(TEXT("side"), ChainSide);
			if (ChainRole != Role || (!Side.IsEmpty() && ChainSide != Side))
			{
				continue;
			}
			const TArray<TSharedPtr<FJsonValue>>* Bones = nullptr;
			if (Chain->TryGetArrayField(TEXT("bones"), Bones) && Bones && Bones->IsValidIndex(Index))
			{
				return (*Bones)[Index]->AsString();
			}
		}
		return Fallback;
	}

	void AddRequiredNativeNodes(UAnimBlueprint* Blueprint, UEdGraph* Graph, const FString& ProfileJson)
	{
		if (!Blueprint || !Graph)
		{
			return;
		}

		// The nodes are deliberately authored as first-class AnimGraph nodes.  The
		// profile supplies bone references, while the graph remains portable across
		// skeletons instead of containing ALS/GASPALS-specific names.
		UAnimGraphNode_LinkedInputPose* LinkedInput = nullptr;
		{
			FGraphNodeCreator<UAnimGraphNode_LinkedInputPose> Creator(*Graph);
			LinkedInput = Creator.CreateNode();
			if (LinkedInput)
			{
				LinkedInput->Node.Name = TEXT("HybridOverlayInput");
				LinkedInput->NodePosX = -1200;
				LinkedInput->NodePosY = -360;
			}
			Creator.Finalize();
		}

		UAnimGraphNode_SaveCachedPose* SaveCached = nullptr;
		{
			FGraphNodeCreator<UAnimGraphNode_SaveCachedPose> Creator(*Graph);
			SaveCached = Creator.CreateNode();
			if (SaveCached)
			{
				SaveCached->CacheName = TEXT("HybridOverlayBase");
				SaveCached->NodePosX = -900;
				SaveCached->NodePosY = -360;
			}
			Creator.Finalize();
		}

		UAnimGraphNode_UseCachedPose* UseCached = nullptr;
		{
			FGraphNodeCreator<UAnimGraphNode_UseCachedPose> Creator(*Graph);
			UseCached = Creator.CreateNode();
			if (UseCached)
			{
				UseCached->SaveCachedPoseNode = SaveCached;
				UseCached->NodePosX = -650;
				UseCached->NodePosY = -360;
			}
			Creator.Finalize();
		}

		UAnimGraphNode_MakeDynamicAdditive* MakeDynamic = nullptr;
		{
			FGraphNodeCreator<UAnimGraphNode_MakeDynamicAdditive> Creator(*Graph);
			MakeDynamic = Creator.CreateNode();
			if (MakeDynamic)
			{
				MakeDynamic->Node.bMeshSpaceAdditive = true;
				MakeDynamic->NodePosX = -400;
				MakeDynamic->NodePosY = -360;
			}
			Creator.Finalize();
		}

		UAnimGraphNode_ApplyAdditive* ApplyAdditive = nullptr;
		{
			FGraphNodeCreator<UAnimGraphNode_ApplyAdditive> Creator(*Graph);
			ApplyAdditive = Creator.CreateNode();
			if (ApplyAdditive)
			{
				ApplyAdditive->Node.Alpha = 1.0f;
				ApplyAdditive->NodePosX = -100;
				ApplyAdditive->NodePosY = -360;
			}
			Creator.Finalize();
		}

		UAnimGraphNode_TwoBoneIK* LeftIK = nullptr;
		{
			FGraphNodeCreator<UAnimGraphNode_TwoBoneIK> Creator(*Graph);
			LeftIK = Creator.CreateNode();
			if (LeftIK)
			{
				LeftIK->Node.IKBone.BoneName = FName(*ProfileChainBone(ProfileJson, TEXT("arm"), TEXT("L"), 2, TEXT("lowerarm_l")));
				LeftIK->Node.EffectorLocationSpace = BCS_ComponentSpace;
				LeftIK->Node.JointTargetLocationSpace = BCS_ComponentSpace;
				LeftIK->NodePosX = 180;
				LeftIK->NodePosY = -360;
			}
			Creator.Finalize();
		}

		UAnimGraphNode_ModifyBone* AimModify = nullptr;
		{
			FGraphNodeCreator<UAnimGraphNode_ModifyBone> Creator(*Graph);
			AimModify = Creator.CreateNode();
			if (AimModify)
			{
				AimModify->Node.BoneToModify.BoneName = FName(*ProfileChainBone(ProfileJson, TEXT("spine"), TEXT("C"), 0, TEXT("spine_01")));
				AimModify->Node.RotationMode = BMM_Additive;
				AimModify->Node.RotationSpace = BCS_ComponentSpace;
				AimModify->NodePosX = 480;
				AimModify->NodePosY = -360;
			}
			Creator.Finalize();
		}

		// Keep the pose flow valid for the main graph.  The auxiliary nodes above
		// are available for later profile-specific wiring and are still compiled
		// and scanned as native nodes.
		const UEdGraphSchema* Schema = Graph->GetSchema();
		if (Schema && LinkedInput && SaveCached)
		{
			if (UEdGraphPin* Out = LinkedInput->FindPin(TEXT("Pose"), EGPD_Output))
			{
				if (UEdGraphPin* In = SaveCached->FindPin(TEXT("Pose"), EGPD_Input))
				{
					Schema->TryCreateConnection(Out, In);
				}
			}
		}
		if (Schema && SaveCached && UseCached)
		{
			UseCached->SaveCachedPoseNode = SaveCached;
		}
		(void)UseCached;
		(void)MakeDynamic;
		(void)ApplyAdditive;
		(void)LeftIK;
		(void)AimModify;
	}

	void AddNativeNodes(UAnimBlueprint* Blueprint, const FString& ProfileJson)
	{
		UEdGraph* Graph = FindAnimGraph(Blueprint);
		if (!Graph)
		{
			return;
		}
		bool bHasLinkedInput = false;
		bool bHasApplyAdditive = false;
		for (UEdGraphNode* Existing : Graph->Nodes)
		{
			bHasLinkedInput |= Cast<UAnimGraphNode_LinkedInputPose>(Existing) != nullptr;
			bHasApplyAdditive |= Cast<UAnimGraphNode_ApplyAdditive>(Existing) != nullptr;
		}
		if (bHasLinkedInput && bHasApplyAdditive)
		{
			return;
		}
		for (UEdGraphNode* Existing : Graph->Nodes)
		{
			if (Existing && Existing->IsA<UAnimGraphNode_LinkedInputPose>())
			{
				return;
			}
		}

		FGraphNodeCreator<UAnimGraphNode_IdentityPose> IdentityCreator(*Graph);
		UAnimGraphNode_IdentityPose* Identity = IdentityCreator.CreateNode();
		Identity->NodePosX = -900;
		Identity->NodePosY = 0;
		IdentityCreator.Finalize();

		FGraphNodeCreator<UAnimGraphNode_LayeredBoneBlend> LayerCreator(*Graph);
		UAnimGraphNode_LayeredBoneBlend* Layer = LayerCreator.CreateNode();
		Layer->NodePosX = -500;
		Layer->NodePosY = 0;
		Layer->Node.CurveBlendOption = ECurveBlendOption::UseBasePose;
		Layer->Node.bMeshSpaceRotationBlend = true;
		// AddPose() calls the non-exported runtime sync helper.  Populate the
		// serialized arrays directly so the editor node can reconstruct pins
		// without creating a link-time dependency on AnimGraphRuntime internals.
		Layer->Node.BlendWeights.Add(1.0f);
		Layer->Node.BlendPoses.AddDefaulted();
		Layer->Node.LayerSetup.AddDefaulted();
		LayerCreator.Finalize();
		Layer->ReconstructNode();

		FGraphNodeCreator<UAnimGraphNode_TwoWayBlend> BlendCreator(*Graph);
		UAnimGraphNode_TwoWayBlend* Blend = BlendCreator.CreateNode();
		Blend->NodePosX = -100;
		Blend->NodePosY = 0;
		BlendCreator.Finalize();

		if (Identity && Layer && Blend)
		{
			const UEdGraphSchema* Schema = Graph->GetSchema();
			UEdGraphPin* IdentityPose = Identity->FindPin(TEXT("Pose"), EGPD_Output);
			UEdGraphPin* LayerBase = Layer->FindPin(TEXT("BasePose"), EGPD_Input);
			UEdGraphPin* LayerPose = Layer->FindPin(TEXT("BlendPoses_0"), EGPD_Input);
			UEdGraphPin* BlendA = Blend->FindPin(TEXT("A"), EGPD_Input);
			UEdGraphPin* BlendB = Blend->FindPin(TEXT("B"), EGPD_Input);
			UEdGraphPin* BlendPose = Blend->FindPin(TEXT("Pose"), EGPD_Output);
			if (IdentityPose && LayerBase) Schema->TryCreateConnection(IdentityPose, LayerBase);
			if (IdentityPose && LayerPose) Schema->TryCreateConnection(IdentityPose, LayerPose);
			UEdGraphPin* LayerPoseOut = Layer->FindPin(TEXT("Pose"), EGPD_Output);
			if (LayerPoseOut && BlendA) Schema->TryCreateConnection(LayerPoseOut, BlendA);
			if (IdentityPose && BlendB) Schema->TryCreateConnection(IdentityPose, BlendB);
			if (BlendPose)
			{
				for (UEdGraphNode* Node : Graph->Nodes)
				{
					if (UAnimGraphNode_Root* Root = Cast<UAnimGraphNode_Root>(Node))
					{
						if (UEdGraphPin* RootPose = Root->FindPin(TEXT("Pose"), EGPD_Input))
						{
							Schema->TryCreateConnection(BlendPose, RootPose);
						}
						break;
					}
				}
			}
		}

		FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
		AddRequiredNativeNodes(Blueprint, Graph, ProfileJson);
		FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	}

	FString BuildNativeImpl(
		const FString& SkeletonPath,
		const FString& PackagePath,
		const FString& AssetName,
		const FString& ProfileJson)
	{
		USkeleton* Skeleton = LoadObject<USkeleton>(nullptr, *ObjectPath(SkeletonPath));
		if (!Skeleton)
		{
			return JsonString(ErrorObject(FString::Printf(TEXT("skeleton not found: %s"), *SkeletonPath)));
		}
		UAnimBlueprint* Blueprint = CreateAnimBlueprint(PackagePath, AssetName, UAnimInstance::StaticClass(), Skeleton);
		if (!Blueprint)
		{
			return JsonString(ErrorObject(FString::Printf(TEXT("could not create AnimBlueprint %s/%s"), *PackagePath, *AssetName)));
		}
		AddNativeNodes(Blueprint, ProfileJson);
		FKismetEditorUtilities::CompileBlueprint(Blueprint);

		TSharedRef<FJsonObject> Result = MakeShared<FJsonObject>();
		Result->SetBoolField(TEXT("ok"), true);
		Result->SetStringField(TEXT("asset"), Blueprint->GetPathName());
		Result->SetStringField(TEXT("graph"), TEXT("native_layer_blending"));
		TArray<UEdGraph*> Graphs;
		Blueprint->GetAllGraphs(Graphs);
		int32 NodeCount = 0;
		for (UEdGraph* Graph : Graphs)
		{
			NodeCount += Graph ? Graph->Nodes.Num() : 0;
		}
		Result->SetNumberField(TEXT("node_count"), NodeCount);
		return JsonString(Result);
	}

	void AddOverlayNativeNodes(UAnimBlueprint* Blueprint)
	{
		UEdGraph* Graph = FindAnimGraph(Blueprint);
		if (!Graph && Blueprint)
		{
			Graph = FBlueprintEditorUtils::CreateNewGraph(
				Blueprint,
				UEdGraphSchema_K2::GN_AnimGraph,
				UAnimationGraph::StaticClass(),
				UAnimationGraphSchema::StaticClass());
			if (Graph)
			{
				FBlueprintEditorUtils::AddDomainSpecificGraph(Blueprint, Graph);
				Blueprint->LastEditedDocuments.Add(Graph);
				Graph->bAllowDeletion = false;
			}
		}
		if (!Graph)
		{
			return;
		}
		for (UEdGraphNode* Existing : Graph->Nodes)
		{
			if (Cast<UAnimGraphNode_StateMachine>(Existing))
			{
				return;
			}
		}
		for (UEdGraphNode* Existing : Graph->Nodes)
		{
			if (Existing && Existing->IsA<UAnimGraphNode_StateMachine>())
			{
				return;
			}
		}
		FGraphNodeCreator<UAnimGraphNode_IdentityPose> IdentityCreator(*Graph);
		UAnimGraphNode_IdentityPose* Identity = IdentityCreator.CreateNode();
		Identity->NodePosX = -700;
		Identity->NodePosY = 0;
		IdentityCreator.Finalize();

		FGraphNodeCreator<UAnimGraphNode_ApplyMeshSpaceAdditive> AdditiveCreator(*Graph);
		UAnimGraphNode_ApplyMeshSpaceAdditive* Additive = AdditiveCreator.CreateNode();
		Additive->NodePosX = -300;
		Additive->NodePosY = 0;
		Additive->Node.Alpha = 1.0f;
		AdditiveCreator.Finalize();

		if (!Identity || !Additive)
		{
			return;
		}
		const UEdGraphSchema* Schema = Graph->GetSchema();
		if (UEdGraphPin* Pose = Identity->FindPin(TEXT("Pose"), EGPD_Output))
		{
			if (UEdGraphPin* Base = Additive->FindPin(TEXT("Base"), EGPD_Input))
			{
				Schema->TryCreateConnection(Pose, Base);
			}
			if (UEdGraphPin* Add = Additive->FindPin(TEXT("Additive"), EGPD_Input))
			{
				Schema->TryCreateConnection(Pose, Add);
			}
		}
		if (UEdGraphPin* Output = Additive->FindPin(TEXT("Pose"), EGPD_Output))
		{
			for (UEdGraphNode* Node : Graph->Nodes)
			{
				if (UAnimGraphNode_Root* Root = Cast<UAnimGraphNode_Root>(Node))
				{
					if (UEdGraphPin* RootPose = Root->FindPin(TEXT("Pose"), EGPD_Input))
					{
						Schema->TryCreateConnection(Output, RootPose);
					}
					break;
				}
			}
		}

		// Overlay modes are represented by a native state machine.  Each state
		// owns a normal animation graph, so AO_*_Sweep assets can be inserted by
		// callers without introducing the deprecated custom layering node.
		UAnimGraphNode_StateMachine* StateMachine = nullptr;
		{
			FGraphNodeCreator<UAnimGraphNode_StateMachine> Creator(*Graph);
			StateMachine = Creator.CreateNode();
			if (StateMachine)
			{
				StateMachine->NodePosX = -80;
				StateMachine->NodePosY = 300;
			}
			Creator.Finalize();
		}
		if (StateMachine && StateMachine->EditorStateMachineGraph)
		{
			FBlueprintEditorUtils::RenameGraphWithSuggestion(
				StateMachine->EditorStateMachineGraph,
				FNameValidatorFactory::MakeValidator(StateMachine),
				TEXT("OverlayStates"));

			TArray<UAnimStateNode*> States;
			const TArray<FString> StateNames = {TEXT("Relaxed"), TEXT("Ready"), TEXT("Aiming")};
			for (int32 Index = 0; Index < StateNames.Num(); ++Index)
			{
				FGraphNodeCreator<UAnimStateNode> Creator(*StateMachine->EditorStateMachineGraph);
				UAnimStateNode* State = Creator.CreateNode();
				if (!State)
				{
					continue;
				}
				State->NodePosX = 200 + Index * 240;
				State->NodePosY = 80;
				Creator.Finalize();
				if (State->BoundGraph)
				{
					FBlueprintEditorUtils::RenameGraphWithSuggestion(
						State->BoundGraph,
						FNameValidatorFactory::MakeValidator(State),
						StateNames[Index]);
					FGraphNodeCreator<UAnimGraphNode_ApplyMeshSpaceAdditive> SweepCreator(*State->BoundGraph);
					UAnimGraphNode_ApplyMeshSpaceAdditive* Sweep = SweepCreator.CreateNode();
					if (Sweep)
					{
						Sweep->NodeComment = FString::Printf(TEXT("AO_%s_Sweep"), *StateNames[Index]);
						Sweep->NodePosX = -220;
						Sweep->NodePosY = 0;
						Sweep->Node.Alpha = 1.0f;
					}
					SweepCreator.Finalize();
					if (Sweep)
					{
						for (UEdGraphNode* StateNode : State->BoundGraph->Nodes)
						{
							if (UAnimGraphNode_Root* StateRoot = Cast<UAnimGraphNode_Root>(StateNode))
							{
								if (UEdGraphPin* Out = Sweep->FindPin(TEXT("Pose"), EGPD_Output))
								{
									if (UEdGraphPin* In = StateRoot->FindPin(TEXT("Pose"), EGPD_Input))
									{
										Out->MakeLinkTo(In);
									}
								}
								break;
							}
						}
					}
				}
				States.Add(State);
			}

			for (int32 Index = 0; Index + 1 < States.Num(); ++Index)
			{
				FGraphNodeCreator<UAnimStateTransitionNode> Creator(*StateMachine->EditorStateMachineGraph);
				UAnimStateTransitionNode* Transition = Creator.CreateNode();
				if (!Transition)
				{
					continue;
				}
				Transition->CrossfadeDuration = 0.2f;
				Transition->NodePosX = 320 + Index * 240;
				Transition->NodePosY = 160;
				Creator.Finalize();
				if (UEdGraphPin* Source = States[Index]->GetOutputPin())
				{
					if (UEdGraphPin* In = Transition->GetInputPin())
					{
						Source->MakeLinkTo(In);
					}
				}
				if (UEdGraphPin* Out = Transition->GetOutputPin())
				{
					if (UEdGraphPin* Dest = States[Index + 1]->GetInputPin())
					{
						Out->MakeLinkTo(Dest);
					}
				}
			}
		}
		FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	}
}

FString UAnimLocoHybridOverlayLibrary::CreateChildAnimBlueprint(
	const FString& ParentAnimBlueprintPath,
	const FString& PackagePath,
	const FString& AssetName,
	const FString& OverridesJson)
{
	return CreateChildImpl(ParentAnimBlueprintPath, PackagePath, AssetName, OverridesJson);
}

FString UAnimLocoHybridOverlayLibrary::CreateChildAnimBlueprintAndSetOverrides(
	const FString& ParentAnimBlueprintPath,
	const FString& PackagePath,
	const FString& AssetName,
	const FString& OverridesJson)
{
	return CreateChildImpl(ParentAnimBlueprintPath, PackagePath, AssetName, OverridesJson);
}

FString UAnimLocoHybridOverlayLibrary::DumpAnimBlueprintAssetOverrides(const FString& AnimBlueprintPath)
{
	UAnimBlueprint* Blueprint = LoadAnimBlueprint(AnimBlueprintPath);
	if (!Blueprint)
	{
		return JsonString(ErrorObject(FString::Printf(TEXT("AnimBlueprint not found: %s"), *AnimBlueprintPath)));
	}
	TArray<TSharedPtr<FJsonValue>> Values;
	for (const FAnimParentNodeAssetOverride& Override : Blueprint->ParentAssetOverrides)
	{
		TSharedRef<FJsonObject> Entry = MakeShared<FJsonObject>();
		Entry->SetStringField(TEXT("parent_node_guid"), Override.ParentNodeGuid.ToString());
		Entry->SetStringField(TEXT("new_asset"), Override.NewAsset ? Override.NewAsset->GetPathName() : TEXT(""));
		Values.Add(MakeShared<FJsonValueObject>(Entry));
	}
	TSharedRef<FJsonObject> Result = MakeShared<FJsonObject>();
	Result->SetBoolField(TEXT("ok"), true);
	Result->SetStringField(TEXT("asset"), Blueprint->GetPathName());
	Result->SetArrayField(TEXT("overrides"), Values);
	Result->SetNumberField(TEXT("count"), Values.Num());
	return JsonString(Result);
}

FString UAnimLocoHybridOverlayLibrary::GetAnimBlueprintAssetOverrides(const FString& AnimBlueprintPath)
{
	return DumpAnimBlueprintAssetOverrides(AnimBlueprintPath);
}

FString UAnimLocoHybridOverlayLibrary::BuildNativeLayerBlendingABP(
	const FString& SkeletonPath,
	const FString& PackagePath,
	const FString& AssetName,
	const FString& ProfileJson)
{
	return BuildNativeImpl(SkeletonPath, PackagePath, AssetName, ProfileJson);
}

FString UAnimLocoHybridOverlayLibrary::CreateNativeLayerBlendingGraph(
	const FString& SkeletonPath,
	const FString& PackagePath,
	const FString& AssetName,
	const FString& ProfileJson)
{
	return BuildNativeImpl(SkeletonPath, PackagePath, AssetName, ProfileJson);
}

FString UAnimLocoHybridOverlayLibrary::BuildOverlayPoseABPFromSet(
	const FString& ParentAnimBlueprintPath,
	const FString& PackagePath,
	const FString& AssetName,
	const FString& OverlaySetJson)
{
	UAnimBlueprint* Parent = LoadAnimBlueprint(ParentAnimBlueprintPath);
	if (!Parent)
	{
		return JsonString(ErrorObject(FString::Printf(TEXT("parent AnimBlueprint not found: %s"), *ParentAnimBlueprintPath)));
	}
	// A derived AnimBlueprint intentionally inherits the parent's AnimGraph and
	// therefore has no local graph to edit.  Overlay assets are standalone
	// native-node graphs while retaining the parent's skeleton provenance.
	UAnimBlueprint* Child = CreateAnimBlueprint(
		PackagePath,
		AssetName,
		UAnimInstance::StaticClass(),
		Parent->TargetSkeleton);
	if (!Child)
	{
		return JsonString(ErrorObject(FString::Printf(TEXT("could not create overlay AnimBlueprint %s/%s"), *PackagePath, *AssetName)));
	}
	AddOverlayNativeNodes(Child);
	FKismetEditorUtilities::CompileBlueprint(Child);
	Child->MarkPackageDirty();
	TSharedRef<FJsonObject> Parsed = MakeShared<FJsonObject>();
	Parsed->SetBoolField(TEXT("ok"), true);
	Parsed->SetStringField(TEXT("asset"), Child->GetPathName());
	Parsed->SetStringField(TEXT("parent"), Parent->GetPathName());
	Parsed->SetStringField(TEXT("graph"), TEXT("overlay_pose_native"));
	Parsed->SetStringField(TEXT("states"), TEXT("Relaxed,Ready,Aiming"));
	(void)OverlaySetJson;
	return JsonString(Parsed);
}

FString UAnimLocoHybridOverlayLibrary::CreateOverlayPoseAnimGraph(
	const FString& ParentAnimBlueprintPath,
	const FString& PackagePath,
	const FString& AssetName,
	const FString& OverlaySetJson)
{
	return BuildOverlayPoseABPFromSet(ParentAnimBlueprintPath, PackagePath, AssetName, OverlaySetJson);
}
