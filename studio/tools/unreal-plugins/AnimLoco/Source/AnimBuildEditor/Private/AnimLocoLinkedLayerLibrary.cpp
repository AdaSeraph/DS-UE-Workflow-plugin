#include "AnimLocoLinkedLayerLibrary.h"

#include "Animation/AnimBlueprint.h"
#include "Animation/AnimInstance.h"
#include "Animation/AnimLayerInterface.h"
#include "AnimationGraph.h"
#include "AnimationGraphSchema.h"
#include "AnimGraphNode_BlendListByBool.h"
#include "AnimGraphNode_LinkedInputPose.h"
#include "AnimGraphNode_Root.h"
#include "AnimGraphNode_LinkedAnimGraph.h"
#include "AnimGraphNode_LinkedAnimLayer.h"
#include "AssetRegistry/AssetData.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "Components/SkeletalMeshComponent.h"
#include "Dom/JsonObject.h"
#include "Dom/JsonValue.h"
#include "EdGraph/EdGraph.h"
#include "EdGraph/EdGraphPin.h"
#include "EdGraphSchema_K2.h"
#include "Factories/AnimBlueprintFactory.h"
#include "Factories/BlueprintFactory.h"
#include "GameplayTagsManager.h"
#include "K2Node_CallFunction.h"
#include "K2Node_CustomEvent.h"
#include "K2Node_VariableGet.h"
#include "Kismet2/BlueprintEditorUtils.h"
#include "Kismet2/KismetEditorUtilities.h"
#include "Misc/PackageName.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "UObject/Field.h"
#include "UObject/Package.h"
#include "UObject/SoftObjectPath.h"
#include "UObject/UnrealType.h"
#include "UObject/UObjectGlobals.h"
#include "Engine/DataAsset.h"
#include "Engine/Blueprint.h"
#include "Engine/BlueprintGeneratedClass.h"

namespace
{
    FString JsonObjectToString(const TSharedRef<FJsonObject>& Object)
    {
        FString Output;
        const TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&Output);
        FJsonSerializer::Serialize(Object, Writer);
        return Output;
    }

    FString Envelope(const TCHAR* Tool, bool bOk, const FString& Error = FString())
    {
        const TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
        Out->SetBoolField(TEXT("ok"), bOk);
        Out->SetStringField(TEXT("tool"), Tool);
        if (!Error.IsEmpty())
        {
            Out->SetStringField(TEXT("error"), Error);
        }
        return JsonObjectToString(Out);
    }

    FString EnvelopeData(const TCHAR* Tool, const TSharedRef<FJsonObject>& Data, bool bOk = true, const FString& Error = FString())
    {
        const TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
        Out->SetBoolField(TEXT("ok"), bOk);
        Out->SetStringField(TEXT("tool"), Tool);
        Out->SetObjectField(TEXT("data"), Data);
        if (!Error.IsEmpty())
        {
            Out->SetStringField(TEXT("error"), Error);
        }
        return JsonObjectToString(Out);
    }

    bool ParseObject(const FString& Text, TSharedPtr<FJsonObject>& Out, FString& Error)
    {
        Out.Reset();
        if (Text.TrimStartAndEnd().IsEmpty())
        {
            Out = MakeShared<FJsonObject>();
            return true;
        }
        const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Text);
        if (!FJsonSerializer::Deserialize(Reader, Out) || !Out.IsValid())
        {
            Error = TEXT("Invalid JSON object");
            return false;
        }
        return true;
    }

    bool ParseArray(const FString& Text, TArray<TSharedPtr<FJsonValue>>& Out, FString& Error)
    {
        Out.Reset();
        if (Text.TrimStartAndEnd().IsEmpty())
        {
            return true;
        }
        const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Text);
        if (!FJsonSerializer::Deserialize(Reader, Out))
        {
            Error = TEXT("Invalid JSON array");
            return false;
        }
        return true;
    }

    FString NormalizePackagePath(const FString& InPath)
    {
        FString Path = InPath.TrimStartAndEnd();
        if (Path.Contains(TEXT(".")))
        {
            Path = Path.Left(Path.Find(TEXT(".")));
        }
        return Path;
    }

    bool IsAllowedWritePath(const FString& PackagePath)
    {
        const FString Normalized = NormalizePackagePath(PackagePath);
        return Normalized.Equals(TEXT("/Game/_AnimBuild"), ESearchCase::IgnoreCase)
            || Normalized.StartsWith(TEXT("/Game/_AnimBuild/"), ESearchCase::IgnoreCase);
    }

    UObject* LoadAny(const FString& Path)
    {
        FString ObjectPath = Path.TrimStartAndEnd();
        if (!ObjectPath.Contains(TEXT(".")))
        {
            ObjectPath += TEXT(".") + FPackageName::GetShortName(ObjectPath);
        }
        return LoadObject<UObject>(nullptr, *ObjectPath, nullptr, LOAD_NoWarn | LOAD_Quiet);
    }

    UClass* LoadClassPath(const FString& Path)
    {
        FString ObjectPath = Path.TrimStartAndEnd();
        if (ObjectPath.IsEmpty())
        {
            return nullptr;
        }
        if (UClass* Direct = LoadClass<UObject>(nullptr, *ObjectPath))
        {
            return Direct;
        }
        UObject* Object = LoadAny(ObjectPath);
        if (UBlueprint* Blueprint = Cast<UBlueprint>(Object))
        {
            return Blueprint->GeneratedClass;
        }
        return Cast<UClass>(Object);
    }

    UEdGraph* FindGraph(UBlueprint* Blueprint, const FString& GraphName)
    {
        if (!Blueprint)
        {
            return nullptr;
        }
        for (UEdGraph* Graph : Blueprint->FunctionGraphs)
        {
            if (Graph && (GraphName.IsEmpty() || Graph->GetName().Equals(GraphName, ESearchCase::IgnoreCase)))
            {
                return Graph;
            }
        }
        for (UEdGraph* Graph : Blueprint->UbergraphPages)
        {
            if (Graph && (GraphName.IsEmpty() || Graph->GetName().Equals(GraphName, ESearchCase::IgnoreCase)))
            {
                return Graph;
            }
        }
        for (UEdGraph* Graph : Blueprint->MacroGraphs)
        {
            if (Graph && (GraphName.IsEmpty() || Graph->GetName().Equals(GraphName, ESearchCase::IgnoreCase)))
            {
                return Graph;
            }
        }
        return nullptr;
    }

    UEdGraph* FindInterfaceGraph(UBlueprint* Blueprint, const FString& GraphName)
    {
        if (!Blueprint)
        {
            return nullptr;
        }
        for (FBPInterfaceDescription& Description : Blueprint->ImplementedInterfaces)
        {
            for (UEdGraph* Graph : Description.Graphs)
            {
                if (Graph && (GraphName.IsEmpty() || Graph->GetName().Equals(GraphName, ESearchCase::IgnoreCase)))
                {
                    return Graph;
                }
            }
        }
        return nullptr;
    }

    UEdGraphNode* FindNodeById(UEdGraph* Graph, const FString& NodeId)
    {
        if (!Graph)
        {
            return nullptr;
        }
        for (UEdGraphNode* Node : Graph->Nodes)
        {
            if (Node && (Node->GetName().Equals(NodeId, ESearchCase::IgnoreCase)
                || Node->NodeGuid.ToString(EGuidFormats::DigitsWithHyphens).Equals(NodeId, ESearchCase::IgnoreCase)))
            {
                return Node;
            }
        }
        return nullptr;
    }

    UEdGraphPin* FindPin(UEdGraphNode* Node, const FString& PinName, EEdGraphPinDirection Direction)
    {
        if (!Node)
        {
            return nullptr;
        }
        return Node->FindPin(FName(*PinName), Direction);
    }

    bool AddNodeToGraph(UEdGraph* Graph, UEdGraphNode* Node, int32 X, int32 Y)
    {
        if (!Graph || !Node)
        {
            return false;
        }
        Node->CreateNewGuid();
        Node->NodePosX = X;
        Node->NodePosY = Y;
        Graph->AddNode(Node, true, true);
        Node->PostPlacedNewNode();
        Node->AllocateDefaultPins();
        Node->ReconstructNode();
        return true;
    }

    bool LinkPins(UEdGraph* Graph, UEdGraphPin* Source, UEdGraphPin* Target, FString& Error)
    {
        if (!Graph || !Source || !Target)
        {
            Error = TEXT("source or target pin not found");
            return false;
        }
        if (Source->Direction != EGPD_Output || Target->Direction != EGPD_Input)
        {
            Error = TEXT("links must run from an output pin to an input pin");
            return false;
        }
        if (!Graph->GetSchema() || !Graph->GetSchema()->TryCreateConnection(Source, Target))
        {
            Error = FString::Printf(TEXT("could not connect %s to %s"), *Source->PinName.ToString(), *Target->PinName.ToString());
            return false;
        }
        Source->GetOwningNode()->PinConnectionListChanged(Source);
        Target->GetOwningNode()->PinConnectionListChanged(Target);
        return true;
    }

    bool BuildLayerGraph(UBlueprint* Blueprint, UEdGraph* Graph, const TSharedPtr<FJsonObject>& Spec, TArray<FString>& OutNodes, TArray<FString>& OutLinks, FString& Error)
    {
        if (!Blueprint || !Graph || !Spec.IsValid())
        {
            Error = TEXT("invalid layer graph specification");
            return false;
        }

        FString LayerName;
        Spec->TryGetStringField(TEXT("name"), LayerName);
        if (LayerName.IsEmpty())
        {
            LayerName = Graph->GetName();
        }
        FString InputPoseName;
        Spec->TryGetStringField(TEXT("input_pose"), InputPoseName);
        if (InputPoseName.IsEmpty())
        {
            InputPoseName = TEXT("BasePose");
        }

        UAnimGraphNode_LinkedInputPose* Input = nullptr;
        UAnimGraphNode_BlendListByBool* Blend = nullptr;
        UAnimGraphNode_Root* Root = nullptr;
        for (UEdGraphNode* Existing : Graph->Nodes)
        {
            if (!Existing)
            {
                continue;
            }
            if (!Input)
            {
                Input = Cast<UAnimGraphNode_LinkedInputPose>(Existing);
            }
            if (!Blend)
            {
                Blend = Cast<UAnimGraphNode_BlendListByBool>(Existing);
            }
            if (!Root)
            {
                Root = Cast<UAnimGraphNode_Root>(Existing);
            }
        }

        if (!Input)
        {
            Input = NewObject<UAnimGraphNode_LinkedInputPose>(Graph);
            Input->Node.Name = FName(*InputPoseName);
            if (!AddNodeToGraph(Graph, Input, -420, 0))
            {
                Error = TEXT("could not create linked input pose node");
                return false;
            }
        }
        else
        {
            Input->Node.Name = FName(*InputPoseName);
            Input->ReconstructNode();
        }

        if (!Blend)
        {
            Blend = NewObject<UAnimGraphNode_BlendListByBool>(Graph);
            if (!AddNodeToGraph(Graph, Blend, -120, 0))
            {
                Error = TEXT("could not create blend node");
                return false;
            }
        }
        if (!Root)
        {
            Root = NewObject<UAnimGraphNode_Root>(Graph);
            if (!AddNodeToGraph(Graph, Root, 220, 0))
            {
                Error = TEXT("could not create output root node");
                return false;
            }
        }

        Root->Node.SetName(FName(*LayerName));
        Root->Node.SetGroup(FAnimNode_Root::DefaultSharedGroup);
        Input->Node.Name = FName(*InputPoseName);
        Input->ReconstructNode();
        Blend->ReconstructNode();
        Root->ReconstructNode();

        UEdGraphPin* InputPose = FindPin(Input, TEXT("Pose"), EGPD_Output);
        UEdGraphPin* FalsePose = FindPin(Blend, TEXT("BlendPose_0"), EGPD_Input);
        UEdGraphPin* TruePose = FindPin(Blend, TEXT("BlendPose_1"), EGPD_Input);
        UEdGraphPin* BlendPose = FindPin(Blend, TEXT("Pose"), EGPD_Output);
        if (!BlendPose)
        {
            BlendPose = FindPin(Blend, TEXT("Result"), EGPD_Output);
        }
        UEdGraphPin* RootResult = FindPin(Root, TEXT("Result"), EGPD_Input);
        if (!InputPose || !FalsePose || !TruePose || !BlendPose || !RootResult)
        {
            Error = TEXT("generated layer graph is missing one or more pose pins");
            return false;
        }

        InputPose->BreakAllPinLinks();
        FalsePose->BreakAllPinLinks();
        TruePose->BreakAllPinLinks();
        RootResult->BreakAllPinLinks();
        FString LinkError;
        if (!LinkPins(Graph, InputPose, FalsePose, LinkError)
            || !LinkPins(Graph, InputPose, TruePose, LinkError)
            || !LinkPins(Graph, BlendPose, RootResult, LinkError))
        {
            Error = LinkError;
            return false;
        }
        OutNodes = {Input->GetName(), Blend->GetName(), Root->GetName()};
        OutLinks = {
            Input->GetName() + TEXT(".Pose -> ") + Blend->GetName() + TEXT(".BlendPose_0"),
            Input->GetName() + TEXT(".Pose -> ") + Blend->GetName() + TEXT(".BlendPose_1"),
            Blend->GetName() + TEXT(".Pose -> ") + Root->GetName() + TEXT(".Result")
        };
        Graph->NotifyGraphChanged();
        return true;
    }

    bool ApplyExplicitBindings(UEdGraph* Graph, UEdGraphNode* NewNode, const FString& PinBindingsJson, TArray<FString>& OutLinks, FString& Error)
    {
        TSharedPtr<FJsonObject> Bindings;
        if (!ParseObject(PinBindingsJson, Bindings, Error) || !Bindings.IsValid())
        {
            return false;
        }
        TArray<TPair<FString, FString>> Requested;
        if (const TArray<TSharedPtr<FJsonValue>>* Links = nullptr; Bindings->TryGetArrayField(TEXT("links"), Links) && Links)
        {
            for (const TSharedPtr<FJsonValue>& LinkValue : *Links)
            {
                const TSharedPtr<FJsonObject> Link = LinkValue.IsValid() && LinkValue->Type == EJson::Object ? LinkValue->AsObject() : nullptr;
                FString Source;
                FString Target;
                if (Link.IsValid())
                {
                    Link->TryGetStringField(TEXT("from"), Source);
                    Link->TryGetStringField(TEXT("to"), Target);
                }
                if (!Source.IsEmpty() && !Target.IsEmpty())
                {
                    Requested.Emplace(Target, Source);
                }
            }
        }
        else
        {
            for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : Bindings->Values)
            {
                FString Source;
                if (Pair.Value->Type == EJson::String)
                {
                    Source = Pair.Value->AsString();
                }
                else if (Pair.Value->Type == EJson::Object)
                {
                    Pair.Value->AsObject()->TryGetStringField(TEXT("source"), Source);
                }
                if (Pair.Key.Contains(TEXT(".")) && Source.Contains(TEXT(".")))
                {
                    Requested.Emplace(Pair.Key, Source);
                }
            }
        }
        for (const TPair<FString, FString>& Pair : Requested)
        {
            const FString& Source = Pair.Value;
            FString SourceNodeId;
            FString SourcePinName;
            if (!Source.Split(TEXT("."), &SourceNodeId, &SourcePinName))
            {
                Error = FString::Printf(TEXT("binding source '%s' must be node.pin"), *Source);
                return false;
            }
            FString TargetNodeId;
            FString TargetPinName;
            if (!Pair.Key.Split(TEXT("."), &TargetNodeId, &TargetPinName))
            {
                Error = FString::Printf(TEXT("binding target '%s' must be node.pin"), *Pair.Key);
                return false;
            }
            UEdGraphNode* SourceNode = FindNodeById(Graph, SourceNodeId);
            UEdGraphNode* TargetNode = TargetNodeId.Equals(TEXT("$self"), ESearchCase::IgnoreCase)
                || TargetNodeId.Equals(TEXT("self"), ESearchCase::IgnoreCase)
                ? NewNode
                : FindNodeById(Graph, TargetNodeId);
            UEdGraphPin* SourcePin = FindPin(SourceNode, SourcePinName, EGPD_Output);
            UEdGraphPin* TargetPin = FindPin(TargetNode, TargetPinName, EGPD_Input);
            if (!SourcePin || !TargetPin || !LinkPins(Graph, SourcePin, TargetPin, Error))
            {
                return false;
            }
            OutLinks.Add(Source + TEXT(" -> ") + Pair.Key);
        }
        return true;
    }

    void SetLinkedLayerFunctionReference(UAnimGraphNode_LinkedAnimLayer* Node, const FName& LayerName, UClass* InterfaceClass, const FGuid& FunctionGuid)
    {
        if (!Node || !InterfaceClass)
        {
            return;
        }
        if (FStructProperty* Property = FindFProperty<FStructProperty>(Node->GetClass(), FName(TEXT("FunctionReference"))))
        {
            FMemberReference* Reference = Property->ContainerPtrToValuePtr<FMemberReference>(Node);
            Reference->SetExternalMember(LayerName, InterfaceClass, FunctionGuid);
        }
    }

    UEdGraphNode* FindNode(UBlueprint* Blueprint, const FString& GraphName, const FString& NodeId)
    {
        UEdGraph* Graph = FindGraph(Blueprint, GraphName);
        if (!Graph)
        {
            return nullptr;
        }
        for (UEdGraphNode* Node : Graph->Nodes)
        {
            if (Node && (Node->GetName().Equals(NodeId, ESearchCase::IgnoreCase)
                || Node->NodeGuid.ToString(EGuidFormats::DigitsWithHyphens).Equals(NodeId, ESearchCase::IgnoreCase)))
            {
                return Node;
            }
        }
        return nullptr;
    }

    void ApplyPinDefaults(UEdGraphNode* Node, const FString& PinValuesJson)
    {
        TSharedPtr<FJsonObject> Values;
        FString ParseError;
        if (!ParseObject(PinValuesJson, Values, ParseError) || !Values.IsValid())
        {
            return;
        }
        for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : Values->Values)
        {
            UEdGraphPin* Pin = Node ? Node->FindPin(FName(*Pair.Key)) : nullptr;
            if (!Pin || Pin->Direction != EGPD_Input)
            {
                continue;
            }
            if (Pair.Value->Type == EJson::String)
            {
                Pin->DefaultValue = Pair.Value->AsString();
            }
            else if (Pair.Value->Type == EJson::Boolean)
            {
                Pin->DefaultValue = Pair.Value->AsBool() ? TEXT("true") : TEXT("false");
            }
            else if (Pair.Value->Type == EJson::Number)
            {
                Pin->DefaultValue = FString::SanitizeFloat(Pair.Value->AsNumber());
            }
        }
    }

    UEdGraphPin* FindPinByNames(UEdGraphNode* Node, std::initializer_list<const TCHAR*> Names, EEdGraphPinDirection Direction)
    {
        for (const TCHAR* Name : Names)
        {
            if (UEdGraphPin* Pin = FindPin(Node, Name, Direction))
            {
                return Pin;
            }
        }
        return nullptr;
    }

    UK2Node_VariableGet* AddMeshGetter(UEdGraph* Graph, int32 X, int32 Y)
    {
        UK2Node_VariableGet* Getter = NewObject<UK2Node_VariableGet>(Graph);
        Getter->VariableReference.SetSelfMember(FName(TEXT("Mesh")));
        Getter->NodeComment = TEXT("AnimLocoDynamicLayer");
        if (!AddNodeToGraph(Graph, Getter, X, Y))
        {
            return nullptr;
        }
        return Getter;
    }

    bool AddDynamicLayerCall(UEdGraph* Graph, const FString& EventName, const FName& FunctionName,
        const FString& ClassPath, int32 Y, TArray<FString>& OutNodes, FString& Error)
    {
        if (!Graph)
        {
            Error = TEXT("event graph is missing");
            return false;
        }

        UK2Node_CustomEvent* Event = NewObject<UK2Node_CustomEvent>(Graph);
        Event->CustomFunctionName = FName(*EventName);
        Event->NodeComment = TEXT("AnimLocoDynamicLayer");
        if (!AddNodeToGraph(Graph, Event, -720, Y))
        {
            Error = FString::Printf(TEXT("could not create %s event"), *EventName);
            return false;
        }

        UK2Node_CallFunction* Call = NewObject<UK2Node_CallFunction>(Graph);
        Call->FunctionReference.SetExternalMember(FunctionName, USkeletalMeshComponent::StaticClass());
        Call->NodeComment = TEXT("AnimLocoDynamicLayer");
        if (!AddNodeToGraph(Graph, Call, -260, Y))
        {
            Error = FString::Printf(TEXT("could not create %s call"), *FunctionName.ToString());
            return false;
        }

        UK2Node_VariableGet* MeshGetter = AddMeshGetter(Graph, -520, Y);
        if (!MeshGetter)
        {
            Error = TEXT("could not create Mesh getter for dynamic layer call");
            return false;
        }

        UEdGraphPin* EventThen = FindPinByNames(Event, {TEXT("then")}, EGPD_Output);
        UEdGraphPin* CallExecute = FindPinByNames(Call, {TEXT("execute")}, EGPD_Input);
        UEdGraphPin* MeshOutput = FindPinByNames(MeshGetter, {TEXT("Mesh")}, EGPD_Output);
        if (!MeshOutput)
        {
            MeshOutput = FindPinByNames(MeshGetter, {TEXT("ReturnValue")}, EGPD_Output);
        }
        UEdGraphPin* CallTarget = FindPinByNames(Call, {TEXT("self")}, EGPD_Input);
        UEdGraphPin* ClassPin = FindPinByNames(Call, {TEXT("InClass")}, EGPD_Input);
        if (!EventThen || !CallExecute || !MeshOutput || !CallTarget || !ClassPin)
        {
            Error = FString::Printf(TEXT("generated %s graph is missing a required pin"), *FunctionName.ToString());
            return false;
        }
        if (!LinkPins(Graph, EventThen, CallExecute, Error)
            || !LinkPins(Graph, MeshOutput, CallTarget, Error))
        {
            return false;
        }

        if (!ClassPath.IsEmpty())
        {
            if (UClass* LayerClass = LoadClassPath(ClassPath))
            {
                ClassPin->DefaultObject = LayerClass;
            }
            else
            {
                Error = FString::Printf(TEXT("could not load dynamic layer class %s"), *ClassPath);
                return false;
            }
        }

        OutNodes.Add(Event->GetName());
        OutNodes.Add(Call->GetName());
        OutNodes.Add(MeshGetter->GetName());
        return true;
    }

    void RemoveGeneratedDynamicLayerNodes(UEdGraph* Graph)
    {
        if (!Graph)
        {
            return;
        }
        TArray<UEdGraphNode*> ToRemove;
        for (UEdGraphNode* Node : Graph->Nodes)
        {
            if (Node && Node->NodeComment.Equals(TEXT("AnimLocoDynamicLayer")))
            {
                ToRemove.Add(Node);
            }
        }
        for (UEdGraphNode* Node : ToRemove)
        {
            Graph->RemoveNode(Node);
        }
    }

    void AddDynamicLayerCalls(UBlueprint* Blueprint, UEdGraph* Graph, const FString& DefaultClassPath,
        const FString& DynamicSwitchJson, TArray<FString>& OutNodes, FString& Error)
    {
        if (!Blueprint || !Graph)
        {
            return;
        }

        TSharedPtr<FJsonObject> Switches;
        if (!ParseObject(DynamicSwitchJson, Switches, Error) || !Switches.IsValid())
        {
            return;
        }

        RemoveGeneratedDynamicLayerNodes(Graph);

        FString Prefix;
        Switches->TryGetStringField(TEXT("name"), Prefix);
        if (Prefix.IsEmpty())
        {
            Prefix = TEXT("AnimLocoLayer");
        }
        FString ClassPath = DefaultClassPath;
        Switches->TryGetStringField(TEXT("class_path"), ClassPath);
        Switches->TryGetStringField(TEXT("layer_class_path"), ClassPath);

        FString LinkEvent;
        FString UnlinkEvent;
        Switches->TryGetStringField(TEXT("link_event"), LinkEvent);
        Switches->TryGetStringField(TEXT("unlink_event"), UnlinkEvent);
        if (LinkEvent.IsEmpty())
        {
            LinkEvent = Prefix + TEXT("_Link");
        }
        if (UnlinkEvent.IsEmpty())
        {
            UnlinkEvent = Prefix + TEXT("_Unlink");
        }

        if (!AddDynamicLayerCall(Graph, LinkEvent, FName(TEXT("LinkAnimClassLayers")), ClassPath, 0, OutNodes, Error)
            || !AddDynamicLayerCall(Graph, UnlinkEvent, FName(TEXT("UnlinkAnimClassLayers")), ClassPath, 220, OutNodes, Error))
        {
            return;
        }
        Graph->NotifyGraphChanged();
    }

    bool SetPropertyFromJson(FProperty* Property, void* ValuePtr, const TSharedPtr<FJsonValue>& Value, UObject* Owner)
    {
        if (!Property || !ValuePtr || !Value.IsValid())
        {
            return false;
        }
        if (Value->Type == EJson::Null)
        {
            return false;
        }

        if (FStructProperty* StructProperty = CastField<FStructProperty>(Property))
        {
            if (Value->Type != EJson::Object)
            {
                // FGameplayTag and other importable value structs accept their
                // textual form through the normal property importer.
                if (Value->Type == EJson::String)
                {
                    return Property->ImportText_Direct(*Value->AsString(), ValuePtr, Owner, PPF_None) != nullptr;
                }
                return false;
            }

            bool bApplied = false;
            const TSharedPtr<FJsonObject> Object = Value->AsObject();
            for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : Object->Values)
            {
                FProperty* Child = StructProperty->Struct->FindPropertyByName(FName(*Pair.Key));
                if (!Child)
                {
                    continue;
                }
                void* ChildValue = Child->ContainerPtrToValuePtr<void>(ValuePtr);
                bApplied = SetPropertyFromJson(Child, ChildValue, Pair.Value, Owner) || bApplied;
            }
            return bApplied;
        }

        if (FArrayProperty* ArrayProperty = CastField<FArrayProperty>(Property))
        {
            if (Value->Type != EJson::Array)
            {
                return false;
            }
            FScriptArrayHelper ArrayHelper(ArrayProperty, ValuePtr);
            ArrayHelper.EmptyValues();
            bool bApplied = true;
            for (const TSharedPtr<FJsonValue>& Element : Value->AsArray())
            {
                const int32 Index = ArrayHelper.AddValue();
                bApplied = SetPropertyFromJson(ArrayProperty->Inner, ArrayHelper.GetRawPtr(Index), Element, Owner) && bApplied;
            }
            return bApplied;
        }

        FString Text;
        switch (Value->Type)
        {
        case EJson::String:
            Text = Value->AsString();
            break;
        case EJson::Boolean:
            Text = Value->AsBool() ? TEXT("true") : TEXT("false");
            break;
        case EJson::Number:
            Text = FString::SanitizeFloat(Value->AsNumber());
            break;
        default:
            return false;
        }
        return Property->ImportText_Direct(*Text, ValuePtr, Owner, PPF_None) != nullptr;
    }
}

FString UAnimLocoLinkedLayerLibrary::CreateAnimLayerInterface(const FString& PackagePath, const FString& AssetName, const FString& LayerSignaturesJson)
{
    if (!IsAllowedWritePath(PackagePath))
    {
        return Envelope(TEXT("AnimLocoLinkedLayerLibrary.create_anim_layer_interface"), false, TEXT("Writes are limited to /Game/_AnimBuild/"));
    }
    const FString PackageName = NormalizePackagePath(PackagePath) / AssetName;
    if (UAnimBlueprint* Existing = Cast<UAnimBlueprint>(LoadAny(PackageName)))
    {
        const TSharedRef<FJsonObject> ExistingData = MakeShared<FJsonObject>();
        ExistingData->SetStringField(TEXT("interface"), Existing->GetPathName());
        ExistingData->SetStringField(TEXT("class"), Existing->GeneratedClass ? Existing->GeneratedClass->GetPathName() : FString());
        ExistingData->SetBoolField(TEXT("existing"), true);
        return EnvelopeData(TEXT("AnimLocoLinkedLayerLibrary.create_anim_layer_interface"), ExistingData);
    }
    UPackage* Package = CreatePackage(*PackageName);
    if (!Package)
    {
        return Envelope(TEXT("AnimLocoLinkedLayerLibrary.create_anim_layer_interface"), false, TEXT("Could not create package"));
    }

    UAnimLayerInterfaceFactory* Factory = NewObject<UAnimLayerInterfaceFactory>();
    Factory->BlueprintType = BPTYPE_Interface;
    UAnimBlueprint* Blueprint = Cast<UAnimBlueprint>(Factory->FactoryCreateNew(
        UAnimBlueprint::StaticClass(), Package, FName(*AssetName), RF_Public | RF_Standalone, nullptr, GWarn));
    if (!Blueprint)
    {
        return Envelope(TEXT("AnimLocoLinkedLayerLibrary.create_anim_layer_interface"), false, TEXT("AnimLayerInterface factory failed"));
    }

    FAssetRegistryModule::AssetCreated(Blueprint);
    Package->MarkPackageDirty();

    TArray<TSharedPtr<FJsonValue>> ParsedSignatures;
    FString ParseError;
    if (!ParseArray(LayerSignaturesJson, ParsedSignatures, ParseError) || ParsedSignatures.Num() == 0)
    {
        return Envelope(TEXT("AnimLocoLinkedLayerLibrary.create_anim_layer_interface"), false,
            ParseError.IsEmpty() ? TEXT("LayerSignaturesJson must be a non-empty array") : ParseError);
    }

    TArray<TSharedPtr<FJsonValue>> BuiltLayers;
    for (const TSharedPtr<FJsonValue>& Value : ParsedSignatures)
    {
        const TSharedPtr<FJsonObject> Signature = Value.IsValid() && Value->Type == EJson::Object ? Value->AsObject() : nullptr;
        if (!Signature.IsValid())
        {
            return Envelope(TEXT("AnimLocoLinkedLayerLibrary.create_anim_layer_interface"), false, TEXT("Each layer signature must be an object"));
        }
        FString LayerName;
        Signature->TryGetStringField(TEXT("name"), LayerName);
        if (LayerName.IsEmpty())
        {
            return Envelope(TEXT("AnimLocoLinkedLayerLibrary.create_anim_layer_interface"), false, TEXT("Layer signature is missing name"));
        }
        UEdGraph* Graph = FBlueprintEditorUtils::CreateNewGraph(
            Blueprint, FName(*LayerName), UAnimationGraph::StaticClass(), UAnimationGraphSchema::StaticClass());
        if (!Graph)
        {
            return Envelope(TEXT("AnimLocoLinkedLayerLibrary.create_anim_layer_interface"), false,
                FString::Printf(TEXT("Could not create layer graph %s"), *LayerName));
        }
        FBlueprintEditorUtils::AddDomainSpecificGraph(Blueprint, Graph);
        TArray<FString> Nodes;
        TArray<FString> Links;
        FString GraphError;
        if (!BuildLayerGraph(Blueprint, Graph, Signature, Nodes, Links, GraphError))
        {
            return Envelope(TEXT("AnimLocoLinkedLayerLibrary.create_anim_layer_interface"), false,
                FString::Printf(TEXT("Layer %s: %s"), *LayerName, *GraphError));
        }
        const TSharedRef<FJsonObject> LayerData = MakeShared<FJsonObject>();
        LayerData->SetStringField(TEXT("name"), LayerName);
        LayerData->SetNumberField(TEXT("node_count"), Nodes.Num());
        LayerData->SetNumberField(TEXT("link_count"), Links.Num());
        BuiltLayers.Add(MakeShared<FJsonValueObject>(LayerData));
    }
    FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
    const TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
    Data->SetStringField(TEXT("interface"), Blueprint->GetPathName());
    Data->SetStringField(TEXT("class"), Blueprint->GeneratedClass ? Blueprint->GeneratedClass->GetPathName() : FString());
    Data->SetArrayField(TEXT("requested_layers"), ParsedSignatures);
    Data->SetArrayField(TEXT("built_layers"), BuiltLayers);
    Data->SetStringField(TEXT("note"), TEXT("Interface asset and layer graphs created."));
    return EnvelopeData(TEXT("AnimLocoLinkedLayerLibrary.create_anim_layer_interface"), Data);
}

FString UAnimLocoLinkedLayerLibrary::CreateAnimBlueprint(
    const FString& PackagePath,
    const FString& AssetName,
    const FString& SkeletonPath,
    const FString& ParentClassPath)
{
    if (!IsAllowedWritePath(PackagePath))
    {
        return Envelope(TEXT("AnimLocoLinkedLayerLibrary.create_anim_blueprint"), false, TEXT("Writes are limited to /Game/_AnimBuild/"));
    }
    const FString PackageName = NormalizePackagePath(PackagePath) / AssetName;
    if (UAnimBlueprint* Existing = Cast<UAnimBlueprint>(LoadAny(PackageName)))
    {
        const TSharedRef<FJsonObject> ExistingData = MakeShared<FJsonObject>();
        ExistingData->SetStringField(TEXT("blueprint"), Existing->GetPathName());
        ExistingData->SetStringField(TEXT("class"), Existing->GeneratedClass ? Existing->GeneratedClass->GetPathName() : FString());
        ExistingData->SetBoolField(TEXT("existing"), true);
        return EnvelopeData(TEXT("AnimLocoLinkedLayerLibrary.create_anim_blueprint"), ExistingData);
    }
    UClass* ParentClass = LoadClassPath(ParentClassPath);
    UObject* SkeletonObject = LoadAny(SkeletonPath);
    USkeleton* Skeleton = Cast<USkeleton>(SkeletonObject);
    if (!ParentClass || !ParentClass->IsChildOf(UAnimInstance::StaticClass()))
    {
        return Envelope(TEXT("AnimLocoLinkedLayerLibrary.create_anim_blueprint"), false, TEXT("Parent class is not an AnimInstance subclass"));
    }
    if (!Skeleton)
    {
        return Envelope(TEXT("AnimLocoLinkedLayerLibrary.create_anim_blueprint"), false, TEXT("Skeleton could not be loaded"));
    }
    UPackage* Package = CreatePackage(*PackageName);
    if (!Package)
    {
        return Envelope(TEXT("AnimLocoLinkedLayerLibrary.create_anim_blueprint"), false, TEXT("Could not create package"));
    }
    UAnimBlueprintFactory* Factory = NewObject<UAnimBlueprintFactory>();
    Factory->BlueprintType = BPTYPE_Normal;
    Factory->ParentClass = ParentClass;
    Factory->TargetSkeleton = Skeleton;
    UAnimBlueprint* Blueprint = Cast<UAnimBlueprint>(Factory->FactoryCreateNew(
        UAnimBlueprint::StaticClass(), Package, FName(*AssetName), RF_Public | RF_Standalone, nullptr, GWarn));
    if (!Blueprint)
    {
        return Envelope(TEXT("AnimLocoLinkedLayerLibrary.create_anim_blueprint"), false, TEXT("AnimBlueprint factory failed"));
    }
    FAssetRegistryModule::AssetCreated(Blueprint);
    Package->MarkPackageDirty();
    const TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
    Data->SetStringField(TEXT("blueprint"), Blueprint->GetPathName());
    Data->SetStringField(TEXT("class"), Blueprint->GeneratedClass ? Blueprint->GeneratedClass->GetPathName() : FString());
    Data->SetStringField(TEXT("skeleton"), Skeleton->GetPathName());
    Data->SetStringField(TEXT("parent_class"), ParentClass->GetPathName());
    return EnvelopeData(TEXT("AnimLocoLinkedLayerLibrary.create_anim_blueprint"), Data);
}

FString UAnimLocoLinkedLayerLibrary::ImplementAnimLayerInterface(const FString& TargetAnimBlueprintPath, const FString& InterfacePath, const FString& LayerGraphsJson)
{
    UBlueprint* Blueprint = Cast<UBlueprint>(LoadAny(TargetAnimBlueprintPath));
    UClass* InterfaceClass = LoadClassPath(InterfacePath);
    bool bIsAnimLayerInterface = InterfaceClass && InterfaceClass->IsChildOf(UInterface::StaticClass());
    if (InterfaceClass && InterfaceClass->ClassGeneratedBy)
    {
        if (const UAnimBlueprint* InterfaceBlueprint = Cast<UAnimBlueprint>(InterfaceClass->ClassGeneratedBy))
        {
            bIsAnimLayerInterface = InterfaceBlueprint->BlueprintType == BPTYPE_Interface;
        }
    }
    if (!Blueprint || !InterfaceClass || !bIsAnimLayerInterface)
    {
        return Envelope(TEXT("AnimLocoLinkedLayerLibrary.implement_anim_layer_interface"), false, TEXT("Target blueprint or interface class could not be loaded"));
    }

    const bool bImplemented = FBlueprintEditorUtils::ImplementNewInterface(Blueprint, InterfaceClass->GetClassPathName());
    TArray<TSharedPtr<FJsonValue>> GraphSpecs;
    FString ParseError;
    if (!ParseArray(LayerGraphsJson, GraphSpecs, ParseError))
    {
        return Envelope(TEXT("AnimLocoLinkedLayerLibrary.implement_anim_layer_interface"), false, ParseError);
    }
    TArray<TSharedPtr<FJsonValue>> BuiltGraphs;
    for (const TSharedPtr<FJsonValue>& Value : GraphSpecs)
    {
        const TSharedPtr<FJsonObject> Spec = Value.IsValid() && Value->Type == EJson::Object ? Value->AsObject() : nullptr;
        if (!Spec.IsValid())
        {
            continue;
        }
        FString GraphName;
        Spec->TryGetStringField(TEXT("name"), GraphName);
        UEdGraph* Graph = FindInterfaceGraph(Blueprint, GraphName);
        if (!Graph)
        {
            return Envelope(TEXT("AnimLocoLinkedLayerLibrary.implement_anim_layer_interface"), false,
                FString::Printf(TEXT("Interface graph %s was not created"), *GraphName));
        }
        TArray<FString> Nodes;
        TArray<FString> Links;
        FString GraphError;
        if (!BuildLayerGraph(Blueprint, Graph, Spec, Nodes, Links, GraphError))
        {
            return Envelope(TEXT("AnimLocoLinkedLayerLibrary.implement_anim_layer_interface"), false,
                FString::Printf(TEXT("Layer %s: %s"), *GraphName, *GraphError));
        }
        const TSharedRef<FJsonObject> GraphData = MakeShared<FJsonObject>();
        GraphData->SetStringField(TEXT("name"), GraphName);
        GraphData->SetNumberField(TEXT("node_count"), Nodes.Num());
        GraphData->SetNumberField(TEXT("link_count"), Links.Num());
        BuiltGraphs.Add(MakeShared<FJsonValueObject>(GraphData));
    }
    if (bImplemented || BuiltGraphs.Num() > 0)
    {
        FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
    }
    const TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
    Data->SetStringField(TEXT("target"), Blueprint->GetPathName());
    Data->SetStringField(TEXT("interface"), InterfaceClass->GetPathName());
    Data->SetBoolField(TEXT("implemented"), bImplemented);
    Data->SetArrayField(TEXT("built_layer_graphs"), BuiltGraphs);
    return EnvelopeData(TEXT("AnimLocoLinkedLayerLibrary.implement_anim_layer_interface"), Data,
        (bImplemented || BuiltGraphs.Num() > 0),
        (bImplemented || BuiltGraphs.Num() > 0) ? FString() : TEXT("Interface was already implemented or could not be added"));
}

FString UAnimLocoLinkedLayerLibrary::AddAndBindLinkedAnimNode(
    const FString& AnimBlueprintPath,
    const FString& GraphName,
    const FString& NodeKind,
    const FString& InterfacePath,
    const FString& LayerName,
    const FString& InstanceClassPath,
    const FString& PinBindingsJson,
    bool bDynamicSwitch,
    const FString& DynamicSwitchJson)
{
    UBlueprint* Blueprint = Cast<UBlueprint>(LoadAny(AnimBlueprintPath));
    UEdGraph* Graph = FindGraph(Blueprint, GraphName);
    if (!Blueprint || !Graph)
    {
        return Envelope(TEXT("AnimLocoLinkedLayerLibrary.add_and_bind_linked_anim_node"), false, TEXT("AnimBlueprint or graph could not be loaded"));
    }

    UEdGraphNode* NewNode = nullptr;
    if (NodeKind.Equals(TEXT("linked_anim_graph"), ESearchCase::IgnoreCase)
        || NodeKind.Equals(TEXT("graph"), ESearchCase::IgnoreCase))
    {
        UAnimGraphNode_LinkedAnimGraph* TypedNode = NewObject<UAnimGraphNode_LinkedAnimGraph>(Graph);
        TypedNode->Node.InstanceClass = Cast<UClass>(LoadClassPath(InstanceClassPath));
        NewNode = TypedNode;
    }
    else
    {
        UAnimGraphNode_LinkedAnimLayer* TypedNode = NewObject<UAnimGraphNode_LinkedAnimLayer>(Graph);
        TypedNode->Node.Interface = LoadClassPath(InterfacePath);
        TypedNode->Node.Layer = FName(*LayerName);
        NewNode = TypedNode;
    }

    if (!NewNode)
    {
        return Envelope(TEXT("AnimLocoLinkedLayerLibrary.add_and_bind_linked_anim_node"), false, TEXT("Could not allocate linked node"));
    }

    NewNode->CreateNewGuid();
    NewNode->NodePosX = 0;
    NewNode->NodePosY = 0;
    Graph->AddNode(NewNode, true, true);
    NewNode->PostPlacedNewNode();
    NewNode->AllocateDefaultPins();
    NewNode->ReconstructNode();
    if (UAnimGraphNode_LinkedAnimLayer* TypedNode = Cast<UAnimGraphNode_LinkedAnimLayer>(NewNode))
    {
        // ReconstructNode refreshes pins from the interface and may clear the
        // layer selector. Restore both fields after reconstruction so the
        // generated node compiles with a concrete interface layer.
        TypedNode->Node.Interface = LoadClassPath(InterfacePath);
        const FName LayerFName(*LayerName);
        const UClass* InterfaceClass = LoadClassPath(InterfacePath);
        FGuid FunctionGuid;
        FBlueprintEditorUtils::GetFunctionGuidFromClassByFieldName(
            FBlueprintEditorUtils::GetMostUpToDateClass(const_cast<UClass*>(InterfaceClass)), LayerFName, FunctionGuid);
        TypedNode->Node.Layer = LayerFName;
        SetLinkedLayerFunctionReference(TypedNode, LayerFName, const_cast<UClass*>(InterfaceClass), FunctionGuid);
        TypedNode->ReconstructNode();
        TypedNode->Node.Interface = LoadClassPath(InterfacePath);
        TypedNode->Node.Layer = LayerFName;
        SetLinkedLayerFunctionReference(TypedNode, LayerFName, const_cast<UClass*>(InterfaceClass), FunctionGuid);
    }
    else if (UAnimGraphNode_LinkedAnimGraph* TypedGraphNode = Cast<UAnimGraphNode_LinkedAnimGraph>(NewNode))
    {
        // Mirror UAnimGraphNode_LinkedAnimGraph::SetupFromAsset by populating
        // FunctionReference via reflection before reconstructing pins so
        // LinkedInputPose pins on the target AnimBlueprint are exposed.
        UClass* TargetClass = Cast<UClass>(LoadClassPath(InstanceClassPath));
        if (TargetClass)
        {
            TypedGraphNode->Node.InstanceClass = TargetClass;
            if (FStructProperty* Property = FindFProperty<FStructProperty>(TypedGraphNode->GetClass(), FName(TEXT("FunctionReference"))))
            {
                FGuid FunctionGuid;
                FBlueprintEditorUtils::GetFunctionGuidFromClassByFieldName(
                    FBlueprintEditorUtils::GetMostUpToDateClass(TargetClass), UEdGraphSchema_K2::GN_AnimGraph, FunctionGuid);
                FMemberReference* Reference = Property->ContainerPtrToValuePtr<FMemberReference>(TypedGraphNode);
                Reference->SetExternalMember(UEdGraphSchema_K2::GN_AnimGraph, TargetClass, FunctionGuid);
            }
            TypedGraphNode->ReconstructNode();
            TypedGraphNode->Node.InstanceClass = TargetClass;
        }
    }
    ApplyPinDefaults(NewNode, PinBindingsJson);
    TArray<FString> BindingLinks;
    FString BindingError;
    if (!ApplyExplicitBindings(Graph, NewNode, PinBindingsJson, BindingLinks, BindingError))
    {
        return Envelope(TEXT("AnimLocoLinkedLayerLibrary.add_and_bind_linked_anim_node"), false, BindingError);
    }
    TArray<FString> DynamicNodes;
    if (bDynamicSwitch)
    {
        UEdGraph* EventGraph = FindGraph(Blueprint, TEXT("EventGraph"));
        FString DynamicError;
        AddDynamicLayerCalls(Blueprint, EventGraph ? EventGraph : Graph, InstanceClassPath,
            DynamicSwitchJson, DynamicNodes, DynamicError);
        if (!DynamicError.IsEmpty())
        {
            return Envelope(TEXT("AnimLocoLinkedLayerLibrary.add_and_bind_linked_anim_node"), false, DynamicError);
        }
    }
    Graph->NotifyGraphChanged();
    FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);

    const TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
    Data->SetStringField(TEXT("blueprint"), Blueprint->GetPathName());
    Data->SetStringField(TEXT("graph"), Graph->GetName());
    Data->SetStringField(TEXT("node"), NewNode->GetName());
    Data->SetStringField(TEXT("node_kind"), NodeKind);
    Data->SetBoolField(TEXT("dynamic_switch_requested"), bDynamicSwitch);
    Data->SetArrayField(TEXT("binding_links"), [&BindingLinks]()
    {
        TArray<TSharedPtr<FJsonValue>> Values;
        for (const FString& Link : BindingLinks)
        {
            Values.Add(MakeShared<FJsonValueString>(Link));
        }
        return Values;
    }());
    TArray<TSharedPtr<FJsonValue>> DynamicNodeValues;
    for (const FString& DynamicNode : DynamicNodes)
    {
        DynamicNodeValues.Add(MakeShared<FJsonValueString>(DynamicNode));
    }
    Data->SetArrayField(TEXT("dynamic_switch_nodes"), DynamicNodeValues);
    Data->SetBoolField(TEXT("reconstructed"), true);
    return EnvelopeData(TEXT("AnimLocoLinkedLayerLibrary.add_and_bind_linked_anim_node"), Data);
}

FString UAnimLocoLinkedLayerLibrary::ListGameplayTags(const FString& Prefix)
{
    FGameplayTagContainer Tags;
    UGameplayTagsManager::Get().RequestAllGameplayTags(Tags, true);
    TArray<TSharedPtr<FJsonValue>> Values;
    for (const FGameplayTag& Tag : Tags)
    {
        const FString TagName = Tag.ToString();
        if (Prefix.IsEmpty() || TagName.StartsWith(Prefix, ESearchCase::IgnoreCase))
        {
            Values.Add(MakeShared<FJsonValueString>(TagName));
        }
    }
    const TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
    Data->SetNumberField(TEXT("count"), Values.Num());
    Data->SetArrayField(TEXT("tags"), Values);
    return EnvelopeData(TEXT("AnimLocoLinkedLayerLibrary.list_gameplay_tags"), Data);
}

FString UAnimLocoLinkedLayerLibrary::ConfigureGameplayTagPins(
    const FString& AnimBlueprintPath,
    const FString& GraphName,
    const FString& NodeId,
    const FString& PinValuesJson)
{
    UBlueprint* Blueprint = Cast<UBlueprint>(LoadAny(AnimBlueprintPath));
    UEdGraphNode* Node = FindNode(Blueprint, GraphName, NodeId);
    if (!Blueprint || !Node)
    {
        return Envelope(TEXT("AnimLocoLinkedLayerLibrary.configure_gameplay_tag_pins"), false, TEXT("Node or blueprint could not be loaded"));
    }
    ApplyPinDefaults(Node, PinValuesJson);
    Node->GetGraph()->NotifyGraphChanged();
    FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
    const TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
    Data->SetStringField(TEXT("node"), Node->GetName());
    Data->SetStringField(TEXT("pin_values"), PinValuesJson);
    return EnvelopeData(TEXT("AnimLocoLinkedLayerLibrary.configure_gameplay_tag_pins"), Data);
}

FString UAnimLocoLinkedLayerLibrary::CreateOrUpdateDataAsset(
    const FString& PackagePath,
    const FString& AssetName,
    const FString& ClassPath,
    const FString& PropertiesJson)
{
    if (!IsAllowedWritePath(PackagePath))
    {
        return Envelope(TEXT("AnimLocoLinkedLayerLibrary.create_or_update_data_asset"), false, TEXT("Writes are limited to /Game/_AnimBuild/"));
    }
    UClass* AssetClass = LoadClassPath(ClassPath);
    if (!AssetClass || !AssetClass->IsChildOf(UDataAsset::StaticClass()))
    {
        return Envelope(TEXT("AnimLocoLinkedLayerLibrary.create_or_update_data_asset"), false, TEXT("Class is not a UDataAsset subclass"));
    }

    const FString PackageName = NormalizePackagePath(PackagePath) / AssetName;
    UObject* Asset = LoadAny(PackageName);
    if (!Asset)
    {
        UPackage* Package = CreatePackage(*PackageName);
        Asset = NewObject<UDataAsset>(Package, AssetClass, FName(*AssetName), RF_Public | RF_Standalone);
        if (Asset)
        {
            FAssetRegistryModule::AssetCreated(Asset);
        }
    }
    if (!Asset)
    {
        return Envelope(TEXT("AnimLocoLinkedLayerLibrary.create_or_update_data_asset"), false, TEXT("Could not create data asset"));
    }

    TSharedPtr<FJsonObject> Properties;
    FString ParseError;
    if (!ParseObject(PropertiesJson, Properties, ParseError))
    {
        return Envelope(TEXT("AnimLocoLinkedLayerLibrary.create_or_update_data_asset"), false, ParseError);
    }
    Asset->Modify();
    int32 Applied = 0;
    for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : Properties->Values)
    {
        if (FProperty* Property = FindFProperty<FProperty>(AssetClass, FName(*Pair.Key)))
        {
            void* ValuePtr = Property->ContainerPtrToValuePtr<void>(Asset);
            if (SetPropertyFromJson(Property, ValuePtr, Pair.Value, Asset))
            {
                ++Applied;
            }
        }
    }
    Asset->MarkPackageDirty();

    const TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
    Data->SetStringField(TEXT("asset"), Asset->GetPathName());
    Data->SetNumberField(TEXT("properties_applied"), Applied);
    Data->SetNumberField(TEXT("properties_requested"), Properties->Values.Num());
    return EnvelopeData(TEXT("AnimLocoLinkedLayerLibrary.create_or_update_data_asset"), Data);
}
