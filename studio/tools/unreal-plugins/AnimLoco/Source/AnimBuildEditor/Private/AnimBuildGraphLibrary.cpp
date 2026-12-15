#include "AnimBuildGraphLibrary.h"

#include "Animation/AnimBlueprint.h"
#include "Animation/AnimSequence.h"
#include "Animation/BlendSpace.h"
#include "Animation/BlendSpace1D.h"
#include "AnimGraphNode_Base.h"
#include "AnimGraphNode_Root.h"
#include "AnimGraphNode_SaveCachedPose.h"
#include "AnimGraphNode_UseCachedPose.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "Dom/JsonObject.h"
#include "Dom/JsonValue.h"
#include "EdGraph/EdGraph.h"
#include "EdGraphSchema_K2.h"
#include "Engine/Blueprint.h"
#include "GameFramework/PlayerController.h"
#include "HAL/FileManager.h"
#include "HAL/IConsoleManager.h"
#include "InputKeyEventArgs.h"
#include "K2Node_VariableGet.h"
#include "Kismet2/BlueprintEditorUtils.h"
#include "Kismet2/CompilerResultsLog.h"
#include "Kismet2/KismetEditorUtilities.h"
#include "Misc/FileHelper.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "Settings/LevelEditorPlaySettings.h"
#include "UObject/Package.h"
#include "UObject/UnrealType.h"

namespace
{
	FString ToObjectPath(const FString& InPath)
	{
		FString Path = InPath.TrimStartAndEnd();
		if (Path.StartsWith(TEXT("/All/")))
		{
			Path = Path.Mid(4);
		}
		if (!Path.Contains(TEXT(".")))
		{
			Path = Path + TEXT(".") + FPackageName::GetShortName(Path);
		}
		return Path;
	}

	FString JsonToString(const TSharedRef<FJsonObject>& Obj)
	{
		FString Out;
		TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&Out);
		FJsonSerializer::Serialize(Obj, Writer);
		return Out;
	}

	bool IsPosePin(const UEdGraphPin* Pin)
	{
		if (!Pin) return false;
		const FString SubObj = Pin->PinType.PinSubCategoryObject.IsValid() ? Pin->PinType.PinSubCategoryObject->GetName() : TEXT("");
		if (SubObj == TEXT("PoseLink") || SubObj == TEXT("ComponentSpacePoseLink"))
		{
			return true;
		}
		if (Pin->PinType.PinCategory != UEdGraphSchema_K2::PC_Struct)
		{
			return false;
		}
		const FString PinName = Pin->PinName.ToString();
		return PinName.Contains(TEXT("Pose"), ESearchCase::IgnoreCase) ||
			PinName == TEXT("Result") ||
			PinName == TEXT("Source") ||
			PinName == TEXT("Base") ||
			PinName == TEXT("Additive") ||
			PinName == TEXT("Locomotion") ||
			PinName == TEXT("Overlay") ||
			PinName.StartsWith(TEXT("BlendPoses"));
	}

	bool IsGenuineOverlayOrLayeringNode(const FString& ShortClass, const FString& Title, const FString& NodeExport)
	{
		if (ShortClass.Contains(TEXT("AnimBuildLayering")))
		{
			return true;
		}
		if (ShortClass.Contains(TEXT("LinkedAnimLayer")) || ShortClass.Contains(TEXT("LinkedAnimGraph")))
		{
			return Title.Contains(TEXT("Overlay"), ESearchCase::IgnoreCase) ||
				Title.Contains(TEXT("LayerBlending"), ESearchCase::IgnoreCase) ||
				Title.Contains(TEXT("LayerBleding"), ESearchCase::IgnoreCase) ||
				NodeExport.Contains(TEXT("Overlay"), ESearchCase::IgnoreCase) ||
				NodeExport.Contains(TEXT("LayerBlending"), ESearchCase::IgnoreCase);
		}
		if (ShortClass.Contains(TEXT("LayeredBoneBlend")))
		{
			return NodeExport.Contains(TEXT("Layering_"), ESearchCase::IgnoreCase) ||
				NodeExport.Contains(TEXT("Spine"), ESearchCase::IgnoreCase) ||
				NodeExport.Contains(TEXT("clavicle"), ESearchCase::IgnoreCase);
		}
		return false;
	}
}

bool UAnimBuildGraphLibrary::SetAlwaysDynamicProperties(UObject* AnimGraphNode, const TArray<FName>& Properties)
{
	UAnimGraphNode_Base* Node = Cast<UAnimGraphNode_Base>(AnimGraphNode);
	if (!Node)
	{
		return false;
	}
	Node->Modify();
	Node->AlwaysDynamicProperties.Append(Properties);
	return true;
}

UObject* UAnimBuildGraphLibrary::FindGraphNode(UObject* BlueprintObject, const FString& GraphName, const FString& NodeId)
{
	UBlueprint* Blueprint = Cast<UBlueprint>(BlueprintObject);
	if (!Blueprint)
	{
		return nullptr;
	}
	FGuid Guid;
	const bool bIsGuid = FGuid::Parse(NodeId, Guid);
	TArray<UEdGraph*> Graphs;
	Blueprint->GetAllGraphs(Graphs);
	for (UEdGraph* Graph : Graphs)
	{
		if (!Graph || !Graph->GetName().Equals(GraphName, ESearchCase::IgnoreCase))
		{
			continue;
		}
		for (UEdGraphNode* Node : Graph->Nodes)
		{
			if (Node && ((bIsGuid && Node->NodeGuid == Guid) || Node->GetName() == NodeId))
			{
				return Node;
			}
		}
	}
	return nullptr;
}

TArray<FString> UAnimBuildGraphLibrary::DescribePins(UObject* GraphNode)
{
	TArray<FString> Out;
	if (const UEdGraphNode* Node = Cast<UEdGraphNode>(GraphNode))
	{
		for (const UEdGraphPin* Pin : Node->Pins)
		{
			Out.Add(FString::Printf(TEXT("%s:%s:%s"), *Pin->PinName.ToString(), Pin->Direction == EGPD_Input ? TEXT("in") : TEXT("out"),
			                        *Pin->PinType.PinCategory.ToString()));
		}
	}
	return Out;
}

bool UAnimBuildGraphLibrary::ReconstructNode(UObject* GraphNode)
{
	if (UEdGraphNode* Node = Cast<UEdGraphNode>(GraphNode))
	{
		Node->ReconstructNode();
		return true;
	}
	return false;
}

FString UAnimBuildGraphLibrary::BindPinToVariable(UObject* AnimGraphNode, FName PinName, FName VariableName)
{
	UAnimGraphNode_Base* Node = Cast<UAnimGraphNode_Base>(AnimGraphNode);
	if (!Node || !Node->GetGraph())
	{
		return TEXT("not an AnimGraph node in a graph");
	}
	UBlueprint* Blueprint = FBlueprintEditorUtils::FindBlueprintForNode(Node);
	if (!Blueprint)
	{
		return TEXT("no blueprint for the node");
	}
	UEdGraphPin* Pin = Node->FindPin(PinName, EGPD_Input);
	if (!Pin)
	{
		const FString Wanted = PinName.ToString();
		bool bShown = false;
		for (FOptionalPinFromProperty& Optional : Node->ShowPinForProperties)
		{
			const FString Property = Optional.PropertyName.ToString();
			if (Property == Wanted || Wanted.StartsWith(Property + TEXT("_")))
			{
				Optional.bShowPin = true;
				bShown = true;
			}
		}
		if (bShown)
		{
			Node->ReconstructNode();
			Pin = Node->FindPin(PinName, EGPD_Input);
		}
	}
	if (!Pin)
	{
		FString Pins;
		for (const UEdGraphPin* P : Node->Pins)
		{
			Pins += P->PinName.ToString() + TEXT(" ");
		}
		return FString::Printf(TEXT("no input pin %s (pins: %s)"), *PinName.ToString(), *Pins);
	}
	UClass* Class = Blueprint->SkeletonGeneratedClass ? Blueprint->SkeletonGeneratedClass : Blueprint->GeneratedClass;
	if (!Class || !Class->FindPropertyByName(VariableName))
	{
		return FString::Printf(TEXT("no member variable %s"), *VariableName.ToString());
	}
	UEdGraph* Graph = Node->GetGraph();
	Graph->Modify();
	FGraphNodeCreator<UK2Node_VariableGet> Creator(*Graph);
	UK2Node_VariableGet* Getter = Creator.CreateNode();
	Getter->VariableReference.SetSelfMember(VariableName);
	Getter->NodePosX = Node->NodePosX - 280;
	Getter->NodePosY = Node->NodePosY + 30 * Node->Pins.Num();
	Creator.Finalize();
	UEdGraphPin* Out = Getter->FindPin(VariableName, EGPD_Output);
	if (!Out)
	{
		return TEXT("the getter has no output pin");
	}
	Pin->BreakAllPinLinks();
	if (!Graph->GetSchema()->TryCreateConnection(Out, Pin))
	{
		return FString::Printf(TEXT("could not link %s to %s (types %s / %s)"), *VariableName.ToString(), *PinName.ToString(),
		                       *Out->PinType.PinCategory.ToString(), *Pin->PinType.PinCategory.ToString());
	}
	FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	return FString();
}

UObject* UAnimBuildGraphLibrary::CreateBlendSpace(const FString& PackagePath, const FString& AssetName, USkeleton* Skeleton,
                                                  const FString& AxisX, float XMin, float XMax, int32 XDivisions,
                                                  const FString& AxisY, float YMin, float YMax, int32 YDivisions,
                                                  const TArray<UAnimSequence*>& Samples, const TArray<float>& SampleX,
                                                  const TArray<float>& SampleY, float InterpolationTime)
{
	const bool b1D = AxisY.IsEmpty();
	if (!Skeleton || Samples.Num() != SampleX.Num() || (!b1D && Samples.Num() != SampleY.Num()))
	{
		return nullptr;
	}
	const FString PackageName = PackagePath / AssetName;
	const FString ObjPath = PackageName + TEXT(".") + AssetName;
	if (FPackageName::DoesPackageExist(PackageName) || FindObject<UBlendSpace>(nullptr, *ObjPath) != nullptr)
	{
		return nullptr;
	}
	UPackage* Package = CreatePackage(*PackageName);
	UBlendSpace* BlendSpace = b1D
		? static_cast<UBlendSpace*>(NewObject<UBlendSpace1D>(Package, *AssetName, RF_Public | RF_Standalone | RF_Transactional))
		: NewObject<UBlendSpace>(Package, *AssetName, RF_Public | RF_Standalone | RF_Transactional);
	BlendSpace->SetSkeleton(Skeleton);
	FStructProperty* Params = FindFProperty<FStructProperty>(UBlendSpace::StaticClass(), TEXT("BlendParameters"));
	if (!Params)
	{
		return nullptr;
	}
	auto SetAxis = [&](int32 Index, const FString& Name, float Min, float Max, int32 Divisions)
	{
		FBlendParameter* P = Params->ContainerPtrToValuePtr<FBlendParameter>(BlendSpace, Index);
		P->DisplayName = Name;
		P->Min = Min;
		P->Max = Max;
		P->GridNum = FMath::Max(1, Divisions);
		BlendSpace->InterpolationParam[Index].InterpolationTime = InterpolationTime;
	};
	SetAxis(0, AxisX, XMin, XMax, XDivisions);
	if (!b1D)
	{
		SetAxis(1, AxisY, YMin, YMax, YDivisions);
	}
	for (int32 i = 0; i < Samples.Num(); ++i)
	{
		if (!Samples[i] || BlendSpace->AddSample(Samples[i], FVector(SampleX[i], b1D ? 0.f : SampleY[i], 0.f)) == INDEX_NONE)
		{
			return nullptr;
		}
	}
	BlendSpace->ValidateSampleData();
	BlendSpace->ResampleData();
	BlendSpace->PostEditChange();
	BlendSpace->MarkPackageDirty();
	FAssetRegistryModule::AssetCreated(BlendSpace);
	return BlendSpace;
}

bool UAnimBuildGraphLibrary::SetCachedPoseName(UObject* SaveCachedPoseNode, const FString& CacheName)
{
	UAnimGraphNode_SaveCachedPose* Save = Cast<UAnimGraphNode_SaveCachedPose>(SaveCachedPoseNode);
	if (!Save || CacheName.IsEmpty())
	{
		return false;
	}
	Save->Modify();
	Save->CacheName = CacheName;
	return true;
}

FString UAnimBuildGraphLibrary::AddUseCachedPose(UObject* SaveCachedPoseNode, int32 X, int32 Y)
{
	UAnimGraphNode_SaveCachedPose* Save = Cast<UAnimGraphNode_SaveCachedPose>(SaveCachedPoseNode);
	UEdGraph* Graph = Save ? Save->GetGraph() : nullptr;
	if (!Graph)
	{
		return FString();
	}
	Graph->Modify();
	FGraphNodeCreator<UAnimGraphNode_UseCachedPose> Creator(*Graph);
	UAnimGraphNode_UseCachedPose* Use = Creator.CreateNode(false);
	Use->SaveCachedPoseNode = Save;
	Use->NodePosX = X;
	Use->NodePosY = Y;
	Creator.Finalize();
	if (UBlueprint* Blueprint = FBlueprintEditorUtils::FindBlueprintForNode(Use))
	{
		FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	}
	return Use->NodeGuid.ToString();
}

TArray<UObject*> UAnimBuildGraphLibrary::ListGraphNodes(UObject* BlueprintObject)
{
	TArray<UObject*> Out;
	UBlueprint* Blueprint = Cast<UBlueprint>(BlueprintObject);
	if (!Blueprint)
	{
		return Out;
	}
	TArray<UEdGraph*> Graphs;
	Blueprint->GetAllGraphs(Graphs);
	for (UEdGraph* Graph : Graphs)
	{
		if (Graph)
		{
			for (UEdGraphNode* Node : Graph->Nodes)
			{
				if (Node)
				{
					Out.Add(Node);
				}
			}
		}
	}
	return Out;
}

FString UAnimBuildGraphLibrary::DescribeNode(UObject* GraphNode, int32 MaxValueLength)
{
	const UEdGraphNode* Node = Cast<UEdGraphNode>(GraphNode);
	if (!Node)
	{
		return FString();
	}
	const UBlueprint* Blueprint = FBlueprintEditorUtils::FindBlueprintForNode(Node);
	FString Text = FString::Printf(TEXT("NODE %s | class %s | graph %s | title %s\n"), *Node->GetName(), *Node->GetClass()->GetName(),
	                               Node->GetGraph() ? *Node->GetGraph()->GetPathName(Blueprint) : TEXT("?"),
	                               *Node->GetNodeTitle(ENodeTitleType::ListView).ToString().Replace(TEXT("\n"), TEXT(" / ")));
	for (TFieldIterator<FProperty> It(Node->GetClass()); It; ++It)
	{
		const FProperty* Property = *It;
		const UClass* Owner = Property->GetOwnerClass();
		if (!Owner || Owner == UEdGraphNode::StaticClass() || !Owner->IsChildOf(UEdGraphNode::StaticClass()))
		{
			continue;
		}
		FString Value;
		Property->ExportText_InContainer(0, Value, Node, Node, const_cast<UEdGraphNode*>(Node), PPF_None);
		if (Value.IsEmpty() || Value == TEXT("None") || Value == TEXT("()"))
		{
			continue;
		}
		const FString PropName = Property->GetName();
		const int32 Cap = (PropName == TEXT("Path") || PropName == TEXT("TextPath"))
			? FMath::Max(MaxValueLength, 2000)
			: MaxValueLength;
		if (Cap > 0 && Value.Len() > Cap)
		{
			Value = Value.Left(Cap) + TEXT("...");
		}
		Text += FString::Printf(TEXT("  PROP %s = %s\n"), *PropName, *Value.Replace(TEXT("\n"), TEXT(" ")));
	}
	if (const FObjectProperty* BindingProperty = FindFProperty<FObjectProperty>(Node->GetClass(), TEXT("Binding")))
	{
		if (const UObject* Binding = BindingProperty->GetObjectPropertyValue_InContainer(Node))
		{
			for (TFieldIterator<FProperty> It(Binding->GetClass()); It; ++It)
			{
				FString Value;
				It->ExportText_InContainer(0, Value, Binding, Binding, const_cast<UObject*>(Binding), PPF_None);
				if (!Value.IsEmpty() && Value != TEXT("()") && Value != TEXT("None"))
				{
					Text += FString::Printf(TEXT("  BIND %s = %s\n"), *It->GetName(), *Value.Left(FMath::Max(MaxValueLength, 4000)).Replace(TEXT("\n"), TEXT(" ")));
				}
			}
		}
	}
	for (const UEdGraphPin* Pin : Node->Pins)
	{
		if (!Pin || (Pin->bHidden && Pin->LinkedTo.IsEmpty()))
		{
			continue;
		}
		FString Links;
		for (const UEdGraphPin* Other : Pin->LinkedTo)
		{
			if (Other && Other->GetOwningNodeUnchecked())
			{
				Links += FString::Printf(TEXT(" %s.%s"), *Other->GetOwningNodeUnchecked()->GetName(), *Other->PinName.ToString());
			}
		}
		FString Default = Pin->DefaultObject ? Pin->DefaultObject->GetPathName() : (Pin->DefaultValue.IsEmpty() ? Pin->DefaultTextValue.ToString() : Pin->DefaultValue);
		if (Links.IsEmpty() && Default.IsEmpty() && Pin->Direction == EGPD_Output)
		{
			continue;
		}
		Text += FString::Printf(TEXT("  PIN %s %s %s%s%s%s%s\n"), Pin->Direction == EGPD_Input ? TEXT("in") : TEXT("out"), *Pin->PinName.ToString(),
		                        *Pin->PinType.PinCategory.ToString(), Default.IsEmpty() ? TEXT("") : TEXT(" = "), *Default,
		                        Links.IsEmpty() ? TEXT("") : TEXT(" ->"), *Links);
	}
	return Text;
}

TArray<int32> UAnimBuildGraphLibrary::SetPlayNetMode(int32 NetMode, int32 NumClients)
{
	ULevelEditorPlaySettings* Settings = GetMutableDefault<ULevelEditorPlaySettings>();
	EPlayNetMode OldMode = PIE_Standalone;
	int32 OldClients = 1;
	Settings->GetPlayNetMode(OldMode);
	Settings->GetPlayNumberOfClients(OldClients);
	Settings->SetPlayNetMode(static_cast<EPlayNetMode>(FMath::Clamp(NetMode, 0, 2)));
	Settings->SetPlayNumberOfClients(FMath::Max(1, NumClients));
	Settings->SetRunUnderOneProcess(true);
	return {static_cast<int32>(OldMode), OldClients};
}

bool UAnimBuildGraphLibrary::InjectKey(APlayerController* PlayerController, FName Key, bool bPressed)
{
	const FKey InKey(Key);
	if (!PlayerController || !InKey.IsValid())
	{
		return false;
	}
	PlayerController->InputKey(FInputKeyEventArgs::CreateSimulated(InKey, bPressed ? IE_Pressed : IE_Released, bPressed ? 1.f : 0.f));
	return true;
}

FString UAnimBuildGraphLibrary::TracePosePathToJson(const FString& AnimBlueprintPath, const FString& GraphName)
{
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UBlueprint* BP = LoadObject<UBlueprint>(nullptr, *ToObjectPath(AnimBlueprintPath), nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!BP)
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), FString::Printf(TEXT("Could not load AnimBlueprint at '%s'"), *AnimBlueprintPath));
		return JsonToString(Out);
	}

	auto BuildSaveCacheMap = [](UBlueprint* InBP, TArray<UEdGraph*>& OutAllGraphs, TMap<FString, UAnimGraphNode_SaveCachedPose*>& OutMap)
	{
		InBP->GetAllGraphs(OutAllGraphs);
		for (UEdGraph* G : OutAllGraphs)
		{
			if (!G) continue;
			for (UEdGraphNode* N : G->Nodes)
			{
				if (UAnimGraphNode_SaveCachedPose* SaveNode = Cast<UAnimGraphNode_SaveCachedPose>(N))
				{
					OutMap.Add(SaveNode->CacheName, SaveNode);
				}
			}
		}
	};

	TArray<UEdGraph*> AllGraphs;
	TMap<FString, UAnimGraphNode_SaveCachedPose*> RootSaveCacheMap;
	BuildSaveCacheMap(BP, AllGraphs, RootSaveCacheMap);

	UEdGraph* TargetGraph = nullptr;
	for (UEdGraph* G : AllGraphs)
	{
		if (G && G->GetName().Equals(GraphName, ESearchCase::IgnoreCase))
		{
			TargetGraph = G;
			break;
		}
	}

	if (!TargetGraph)
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), FString::Printf(TEXT("Graph '%s' not found in '%s'"), *GraphName, *AnimBlueprintPath));
		return JsonToString(Out);
	}

	UEdGraphNode* RootNode = nullptr;
	for (UEdGraphNode* N : TargetGraph->Nodes)
	{
		if (N && N->IsA<UAnimGraphNode_Root>())
		{
			RootNode = N;
			break;
		}
	}

	if (!RootNode)
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), FString::Printf(TEXT("No AnimGraphNode_Root in graph '%s'"), *GraphName));
		return JsonToString(Out);
	}

	TArray<TSharedPtr<FJsonValue>> ChainNodesJson;
	TArray<FString> SpineLines;
	TArray<FString> LinkedExternalAbps;
	TMap<FString, int32> LandmarkMinDepth;
	TSet<const UEdGraphNode*> Visited;
	TSet<const UBlueprint*> VisitedBlueprints;
	VisitedBlueprints.Add(BP);

	// True path-ancestor relation flags (downstream = closer to OutputPose, i.e. already in AncestorsOnPath)
	bool bPoseHistoryDownstreamOfOW = false;
	bool bOWDownstreamOfPoseHistory = false;
	bool bPoseHistoryDownstreamOfOverlay = false;
	bool bOverlayDownstreamOfPoseHistory = false;
	bool bSlotDownstreamOfOW = false;
	bool bOWDownstreamOfSlot = false;

	TFunction<void(const UEdGraphNode*, int32, const FString&, UBlueprint*, const TArray<UEdGraph*>&, const TMap<FString, UAnimGraphNode_SaveCachedPose*>&, const TSet<FString>&)> WalkPose;
	WalkPose = [&](
		const UEdGraphNode* Node,
		int32 Depth,
		const FString& ViaPin,
		UBlueprint* OwnerBP,
		const TArray<UEdGraph*>& OwnerGraphs,
		const TMap<FString, UAnimGraphNode_SaveCachedPose*>& CacheMap,
		const TSet<FString>& AncestorsOnPath)
	{
		if (!Node || Depth > 80)
		{
			return;
		}
		const FString ClassName = Node->GetClass()->GetName();
		const FString ShortClass = ClassName.Replace(TEXT("AnimGraphNode_"), TEXT(""));
		const FString Title = Node->GetNodeTitle(ENodeTitleType::ListView).ToString().Replace(TEXT("\n"), TEXT(" / "));

		FString NodeExport;
		UClass* LinkedInstanceClass = nullptr;
		if (const FStructProperty* NodeStructProp = FindFProperty<FStructProperty>(Node->GetClass(), TEXT("Node")))
		{
			NodeStructProp->ExportText_InContainer(0, NodeExport, Node, Node, const_cast<UEdGraphNode*>(Node), PPF_None);
			if (NodeStructProp->Struct)
			{
				const void* StructMem = NodeStructProp->ContainerPtrToValuePtr<void>(Node);
				if (const FClassProperty* InstClsProp = FindFProperty<FClassProperty>(NodeStructProp->Struct, TEXT("InstanceClass")))
				{
					LinkedInstanceClass = Cast<UClass>(InstClsProp->GetObjectPropertyValue_InContainer(StructMem));
				}
			}
		}

		FString Indent;
		for (int32 i = 0; i < FMath::Min(Depth, 24); ++i) Indent += TEXT("  ");
		SpineLines.Add(FString::Printf(TEXT("%s<- [%s] %s (%s)"), *Indent, *ViaPin, *Title, *ShortClass));

		TSet<FString> NextAncestors = AncestorsOnPath;
		auto MarkLandmark = [&](const FString& Key)
		{
			if (!LandmarkMinDepth.Contains(Key) || Depth < LandmarkMinDepth[Key])
			{
				LandmarkMinDepth.Add(Key, Depth);
			}
			if (Key == TEXT("OrientationWarping"))
			{
				if (AncestorsOnPath.Contains(TEXT("PoseHistory"))) bPoseHistoryDownstreamOfOW = true;
				if (AncestorsOnPath.Contains(TEXT("Slot"))) bSlotDownstreamOfOW = true;
			}
			else if (Key == TEXT("PoseHistory"))
			{
				if (AncestorsOnPath.Contains(TEXT("OrientationWarping"))) bOWDownstreamOfPoseHistory = true;
				if (AncestorsOnPath.Contains(TEXT("LayeringOrOverlay"))) bOverlayDownstreamOfPoseHistory = true;
			}
			else if (Key == TEXT("LayeringOrOverlay"))
			{
				if (AncestorsOnPath.Contains(TEXT("PoseHistory"))) bPoseHistoryDownstreamOfOverlay = true;
			}
			else if (Key == TEXT("Slot"))
			{
				if (AncestorsOnPath.Contains(TEXT("OrientationWarping"))) bOWDownstreamOfSlot = true;
			}
			NextAncestors.Add(Key);
		};

		if (ShortClass.Contains(TEXT("PoseSearchHistoryCollector")) || Title.Contains(TEXT("Pose History"))) MarkLandmark(TEXT("PoseHistory"));
		if (ShortClass.Contains(TEXT("MotionMatching")) || Title.Contains(TEXT("Motion Matching"))) MarkLandmark(TEXT("MotionMatching"));
		if (ShortClass.Contains(TEXT("OrientationWarping"))) MarkLandmark(TEXT("OrientationWarping"));
		if (ShortClass.Contains(TEXT("StrideWarping"))) MarkLandmark(TEXT("StrideWarping"));
		if (ShortClass.Contains(TEXT("OffsetRootBone"))) MarkLandmark(TEXT("OffsetRootBone"));
		if (ShortClass.Contains(TEXT("FootPlacement")) || ShortClass.Contains(TEXT("ControlRig"))) MarkLandmark(TEXT("FootPlacementOrCR"));
		if (ShortClass.Contains(TEXT("Slot"))) MarkLandmark(TEXT("Slot"));
		if (IsGenuineOverlayOrLayeringNode(ShortClass, Title, NodeExport)) MarkLandmark(TEXT("LayeringOrOverlay"));

		if (Visited.Contains(Node))
		{
			return;
		}
		Visited.Add(Node);

		TSharedRef<FJsonObject> NObj = MakeShared<FJsonObject>();
		NObj->SetNumberField(TEXT("depth_from_output"), Depth);
		NObj->SetStringField(TEXT("owner_bp"), OwnerBP ? OwnerBP->GetName() : TEXT(""));
		NObj->SetStringField(TEXT("node_name"), Node->GetName());
		NObj->SetStringField(TEXT("node_guid"), Node->NodeGuid.ToString());
		NObj->SetStringField(TEXT("class"), ShortClass);
		NObj->SetStringField(TEXT("title"), Title);
		NObj->SetStringField(TEXT("via_pin"), ViaPin);
		ChainNodesJson.Add(MakeShared<FJsonValueObject>(NObj));

		// 1. Penetrate UseCachedPose -> SaveCachedPose
		if (const UAnimGraphNode_UseCachedPose* UseCache = Cast<UAnimGraphNode_UseCachedPose>(Node))
		{
			UAnimGraphNode_SaveCachedPose* SaveNode = UseCache->SaveCachedPoseNode.Get();
			if (!SaveNode)
			{
				for (const auto& Pair : CacheMap)
				{
					if (Title.Contains(Pair.Key))
					{
						SaveNode = Pair.Value;
						break;
					}
				}
			}
			if (SaveNode)
			{
				WalkPose(SaveNode, Depth + 1, FString::Printf(TEXT("UseCache:%s"), *SaveNode->CacheName), OwnerBP, OwnerGraphs, CacheMap, NextAncestors);
			}
			return;
		}

		// 2. Penetrate owned subgraphs (e.g. AnimationBlendStackGraph inside MotionMatching, StateMachine states)
		for (UEdGraph* SubG : OwnerGraphs)
		{
			if (!SubG || SubG == Node->GetGraph()) continue;
			const bool bOwnedByNode = SubG->IsIn(const_cast<UEdGraphNode*>(Node));
			const bool bMatchedLocalLayer = !NodeExport.IsEmpty() && NodeExport.Contains(FString::Printf(TEXT("Layer=\"%s\""), *SubG->GetName()));
			if (bOwnedByNode || bMatchedLocalLayer)
			{
				for (UEdGraphNode* SubN : SubG->Nodes)
				{
					if (!SubN) continue;
					const FString SubCls = SubN->GetClass()->GetName();
					if (SubN->IsA<UAnimGraphNode_Root>() || SubCls.Contains(TEXT("StateResult")))
					{
						WalkPose(SubN, Depth + 1, FString::Printf(TEXT("SubGraph:%s"), *SubG->GetName()), OwnerBP, OwnerGraphs, CacheMap, NextAncestors);
					}
				}
			}
		}

		// 3. Penetrate external LinkedAnimGraph / LinkedAnimLayer InstanceClass AnimBlueprint (e.g. ABP_LayerBlending)
		if (LinkedInstanceClass)
		{
			if (UBlueprint* LinkedBP = Cast<UBlueprint>(LinkedInstanceClass->ClassGeneratedBy))
			{
				LinkedExternalAbps.AddUnique(LinkedBP->GetPathName());
				if (!VisitedBlueprints.Contains(LinkedBP))
				{
					VisitedBlueprints.Add(LinkedBP);
					TArray<UEdGraph*> ExtGraphs;
					TMap<FString, UAnimGraphNode_SaveCachedPose*> ExtCacheMap;
					BuildSaveCacheMap(LinkedBP, ExtGraphs, ExtCacheMap);
					for (UEdGraph* ExtG : ExtGraphs)
					{
						if (ExtG && ExtG->GetName().Equals(TEXT("AnimGraph"), ESearchCase::IgnoreCase))
						{
							for (UEdGraphNode* ExtN : ExtG->Nodes)
							{
								if (ExtN && ExtN->IsA<UAnimGraphNode_Root>())
								{
									WalkPose(ExtN, Depth + 1, FString::Printf(TEXT("LinkedBP:%s"), *LinkedBP->GetName()), LinkedBP, ExtGraphs, ExtCacheMap, NextAncestors);
									break;
								}
							}
							break;
						}
					}
					VisitedBlueprints.Remove(LinkedBP);
				}
			}
		}

		// 4. Walk input pose pins upstream
		for (const UEdGraphPin* Pin : Node->Pins)
		{
			if (!Pin || Pin->Direction != EGPD_Input || Pin->LinkedTo.IsEmpty() || !IsPosePin(Pin))
			{
				continue;
			}
			for (const UEdGraphPin* UpstreamPin : Pin->LinkedTo)
			{
				if (UpstreamPin && UpstreamPin->GetOwningNodeUnchecked())
				{
					WalkPose(UpstreamPin->GetOwningNodeUnchecked(), Depth + 1, Pin->PinName.ToString(), OwnerBP, OwnerGraphs, CacheMap, NextAncestors);
				}
			}
		}
	};

	TSet<FString> InitialAncestors;
	WalkPose(RootNode, 0, TEXT("OutputPose"), BP, AllGraphs, RootSaveCacheMap, InitialAncestors);

	TArray<TSharedPtr<FJsonValue>> ChecksJson;
	if (bPoseHistoryDownstreamOfOW)
	{
		ChecksJson.Add(MakeShared<FJsonValueString>(TEXT("OK (§3.2): PoseHistory is on the downstream path after OrientationWarping (records warped locomotion).")));
	}
	else if (bOWDownstreamOfPoseHistory)
	{
		ChecksJson.Add(MakeShared<FJsonValueString>(TEXT("INFO (§3.2): PoseHistory is upstream of OrientationWarping along the pose chain.")));
	}

	if (bPoseHistoryDownstreamOfOverlay)
	{
		ChecksJson.Add(MakeShared<FJsonValueString>(TEXT("INFO (§3.2/§3.3): PoseHistory is downstream of Overlay/Layering — ensure Layering_Legs=0 and Layering_Pelvis=0 so upper-body overlays do not pollute foot history.")));
	}
	else if (bOverlayDownstreamOfPoseHistory)
	{
		ChecksJson.Add(MakeShared<FJsonValueString>(TEXT("OK (§3.2): PoseHistory is upstream of Overlay/Layering.")));
	}

	if (bSlotDownstreamOfOW && !bOWDownstreamOfSlot)
	{
		ChecksJson.Add(MakeShared<FJsonValueString>(TEXT("OK (§3.8 Rule 3): Slot is downstream of OrientationWarping (warping only bends locomotion, not montages).")));
	}
	else if (bOWDownstreamOfSlot)
	{
		ChecksJson.Add(MakeShared<FJsonValueString>(TEXT("WARN (§3.8 Rule 3): OrientationWarping is downstream of a Slot on the same pose path — root-motion montages on that Slot will be warped!")));
	}

	TSharedRef<FJsonObject> LandmarksObj = MakeShared<FJsonObject>();
	for (const auto& Pair : LandmarkMinDepth)
	{
		LandmarksObj->SetNumberField(Pair.Key, Pair.Value);
	}

	TArray<TSharedPtr<FJsonValue>> LinkedAbpsJson;
	for (const FString& LPath : LinkedExternalAbps)
	{
		LinkedAbpsJson.Add(MakeShared<FJsonValueString>(LPath));
	}

	Out->SetBoolField(TEXT("ok"), true);
	Out->SetStringField(TEXT("asset"), BP->GetPathName());
	Out->SetStringField(TEXT("graph"), TargetGraph->GetName());
	Out->SetNumberField(TEXT("visited_pose_nodes"), ChainNodesJson.Num());
	Out->SetArrayField(TEXT("penetrated_linked_abps"), LinkedAbpsJson);
	Out->SetObjectField(TEXT("landmark_depths_from_output"), LandmarksObj);
	Out->SetArrayField(TEXT("architecture_checks"), ChecksJson);
	Out->SetStringField(TEXT("pose_tree_ascii"), FString::Join(SpineLines, TEXT("\n")));
	Out->SetArrayField(TEXT("nodes"), ChainNodesJson);
	return JsonToString(Out);
}

FString UAnimBuildGraphLibrary::DumpWithBlueprintDumpToolToJson(
	const FString& AssetPath,
	const FString& CommandMode,
	const FString& SectionFilter,
	int32 Offset,
	int32 MaxChars)
{
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	const FString CleanPath = AssetPath.TrimStartAndEnd();
	if (CleanPath.IsEmpty())
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), TEXT("Empty asset_path"));
		return JsonToString(Out);
	}

	UObject* Loaded = LoadObject<UObject>(nullptr, *ToObjectPath(CleanPath), nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!Loaded)
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), FString::Printf(TEXT("Could not load asset at '%s'"), *CleanPath));
		return JsonToString(Out);
	}

	const bool bIsAnimBP = Loaded->IsA<UAnimBlueprint>();
	FString ModeLower = CommandMode.TrimStartAndEnd().ToLower();
	const TCHAR* ConsoleCmd = TEXT("DumpBP");
	if (ModeLower == TEXT("anim") || ModeLower == TEXT("animbp") || (ModeLower != TEXT("bp") && bIsAnimBP))
	{
		ConsoleCmd = TEXT("DumpAnimBP");
	}

	IConsoleObject* ConsoleObj = IConsoleManager::Get().FindConsoleObject(ConsoleCmd);
	IConsoleCommand* Command = ConsoleObj ? ConsoleObj->AsCommand() : nullptr;
	if (!Command)
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(
			TEXT("error"),
			FString::Printf(TEXT("Console command '%s' is not registered — ensure BlueprintDumpTool plugin is enabled in the project."), ConsoleCmd));
		return JsonToString(Out);
	}

	const FString BaseName = FPaths::GetBaseFilename(CleanPath);
	const FString DumpFile = FPaths::ConvertRelativePathToFull(
		FPaths::Combine(FPaths::ProjectDir(), TEXT("Saved"), TEXT("AnimBPDumps"), BaseName + TEXT("_Dump.txt")));

	// Delete any stale output file first so a failed dump can never return stale text
	IFileManager::Get().Delete(*DumpFile, /*RequireExists=*/false, /*EvenReadOnly=*/true, /*Quiet=*/true);

	TArray<FString> Args;
	Args.Add(CleanPath);
	Command->Execute(Args, nullptr, *GLog);

	FString FullText;
	if (!FFileHelper::LoadFileToString(FullText, *DumpFile))
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(
			TEXT("error"),
			FString::Printf(TEXT("%s produced no output at '%s' for '%s'."), ConsoleCmd, *DumpFile, *CleanPath));
		return JsonToString(Out);
	}

	// Collect all top-level "=== ... ===" section headers & optionally filter
	TArray<FString> Lines;
	FullText.ParseIntoArrayLines(Lines, false);
	TArray<TSharedPtr<FJsonValue>> SectionsJson;
	FString FilteredText;
	const FString FilterClean = SectionFilter.TrimStartAndEnd();
	bool bIncludeCurrentSection = FilterClean.IsEmpty();

	for (const FString& Line : Lines)
	{
		const FString Trimmed = Line.TrimStartAndEnd();
		if (Trimmed.StartsWith(TEXT("=== ")) && Trimmed.EndsWith(TEXT(" ===")))
		{
			const FString HeaderName = Trimmed.Mid(4, Trimmed.Len() - 8);
			SectionsJson.Add(MakeShared<FJsonValueString>(HeaderName));
			if (!FilterClean.IsEmpty())
			{
				bIncludeCurrentSection = HeaderName.Contains(FilterClean, ESearchCase::IgnoreCase);
			}
		}
		if (bIncludeCurrentSection)
		{
			FilteredText += Line + TEXT("\n");
		}
	}

	const int32 TotalChars = FilteredText.Len();
	const int32 ClampedOffset = FMath::Clamp(Offset, 0, TotalChars);
	const int32 ClampedMax = FMath::Max(1000, MaxChars);
	const int32 SliceLen = FMath::Min(ClampedMax, TotalChars - ClampedOffset);
	const FString Slice = FilteredText.Mid(ClampedOffset, SliceLen);
	const bool bTruncated = (ClampedOffset + SliceLen) < TotalChars;

	Out->SetBoolField(TEXT("ok"), true);
	Out->SetStringField(TEXT("asset"), Loaded->GetPathName());
	Out->SetStringField(TEXT("asset_class"), Loaded->GetClass()->GetName());
	Out->SetStringField(TEXT("command_used"), ConsoleCmd);
	Out->SetStringField(TEXT("section_filter"), FilterClean);
	Out->SetArrayField(TEXT("sections"), SectionsJson);
	Out->SetNumberField(TEXT("total_chars"), TotalChars);
	Out->SetNumberField(TEXT("offset"), ClampedOffset);
	Out->SetNumberField(TEXT("returned_chars"), SliceLen);
	Out->SetBoolField(TEXT("truncated"), bTruncated);
	Out->SetNumberField(TEXT("next_offset"), bTruncated ? (ClampedOffset + SliceLen) : -1);
	Out->SetStringField(TEXT("dump"), Slice);
	return JsonToString(Out);
}

FString UAnimBuildGraphLibrary::CompileBlueprintWithReportToJson(const FString& BlueprintAssetPath)
{
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UBlueprint* BP = LoadObject<UBlueprint>(nullptr, *ToObjectPath(BlueprintAssetPath), nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!BP)
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), FString::Printf(TEXT("Could not load UBlueprint at '%s'"), *BlueprintAssetPath));
		return JsonToString(Out);
	}

	FCompilerResultsLog Results;
	Results.bSilentMode = true;
	FKismetEditorUtilities::CompileBlueprint(BP, EBlueprintCompileOptions::None, &Results);

	TArray<TSharedPtr<FJsonValue>> MessagesJson;
	for (const TSharedRef<FTokenizedMessage>& Msg : Results.Messages)
	{
		const EMessageSeverity::Type Sev = Msg->GetSeverity();
		const FString SevStr = (Sev == EMessageSeverity::Error) ? TEXT("Error")
			: (Sev == EMessageSeverity::Warning || Sev == EMessageSeverity::PerformanceWarning) ? TEXT("Warning")
			: TEXT("Info");
		TSharedRef<FJsonObject> MObj = MakeShared<FJsonObject>();
		MObj->SetStringField(TEXT("severity"), SevStr);
		MObj->SetStringField(TEXT("message"), Msg->ToText().ToString());
		MessagesJson.Add(MakeShared<FJsonValueObject>(MObj));
	}

	const bool bUpToDate = (BP->Status == BS_UpToDate || BP->Status == BS_UpToDateWithWarnings) && Results.NumErrors == 0;
	Out->SetBoolField(TEXT("ok"), bUpToDate);
	Out->SetStringField(TEXT("asset"), BP->GetPathName());
	Out->SetNumberField(TEXT("num_errors"), Results.NumErrors);
	Out->SetNumberField(TEXT("num_warnings"), Results.NumWarnings);
	Out->SetArrayField(TEXT("messages"), MessagesJson);
	return JsonToString(Out);
}
