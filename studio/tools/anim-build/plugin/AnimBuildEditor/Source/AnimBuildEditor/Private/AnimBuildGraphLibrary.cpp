#include "AnimBuildGraphLibrary.h"

#include "Animation/AnimSequence.h"
#include "Animation/BlendSpace.h"
#include "Animation/BlendSpace1D.h"
#include "AnimGraphNode_Base.h"
#include "AnimGraphNode_SaveCachedPose.h"
#include "AnimGraphNode_UseCachedPose.h"
#include "Engine/Blueprint.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "EdGraph/EdGraph.h"
#include "EdGraphSchema_K2.h"
#include "K2Node_VariableGet.h"
#include "Kismet2/BlueprintEditorUtils.h"
#include "Misc/PackageName.h"
#include "UObject/Package.h"
#include "Settings/LevelEditorPlaySettings.h"
#include "GameFramework/PlayerController.h"
#include "InputKeyEventArgs.h"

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
		// hidden by default: show the optional pin whose property the name is (arrays show "Name_<i>")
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
	// AnimGraph pins are checked by the graph's own (anim) schema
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
	if (FindPackage(nullptr, *PackageName) || FPackageName::DoesPackageExist(PackageName))
	{
		return nullptr;
	}
	UPackage* Package = CreatePackage(*PackageName);
	UBlendSpace* BlendSpace = b1D
		? static_cast<UBlendSpace*>(NewObject<UBlendSpace1D>(Package, *AssetName, RF_Public | RF_Standalone | RF_Transactional))
		: NewObject<UBlendSpace>(Package, *AssetName, RF_Public | RF_Standalone | RF_Transactional);
	BlendSpace->SetSkeleton(Skeleton);
	// the axes are protected members: set them through reflection, as the details panel does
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
	// the node's own properties (declared below UEdGraphNode: the anim node struct, a transition's settings, ...)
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
		if (MaxValueLength > 0 && Value.Len() > MaxValueLength)
		{
			Value = Value.Left(MaxValueLength) + TEXT("...");
		}
		Text += FString::Printf(TEXT("  PROP %s = %s\n"), *Property->GetName(), *Value.Replace(TEXT("\n"), TEXT(" ")));
	}
	// an anim node's pin bindings (property access: "Alpha <- VelocityBlend.F") live in its Binding sub-object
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
