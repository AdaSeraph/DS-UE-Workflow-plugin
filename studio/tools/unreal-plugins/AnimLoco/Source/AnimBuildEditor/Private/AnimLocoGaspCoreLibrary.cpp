#include "AnimLocoGaspCoreLibrary.h"

#include "AnimBuildGraphLibrary.h"
#include "AnimBuildPoseSearchLibrary.h"
#include "AnimLocoGuardLibrary.h"
#include "Animation/AnimBlueprint.h"
#include "Animation/AnimBlueprintGeneratedClass.h"
#include "Animation/AnimInstance.h"
#include "Animation/Skeleton.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "Components/ActorComponent.h"
#include "ControlRigBlueprintFactory.h"
#include "ControlRigBlueprintLegacy.h"
#include "Rigs/RigHierarchyController.h"
#include "Dom/JsonObject.h"
#include "Dom/JsonValue.h"
#include "EdGraph/EdGraph.h"
#include "EdGraph/EdGraphNode.h"
#include "EdGraph/EdGraphPin.h"
#include "EdGraphSchema_K2.h"
#include "Engine/Blueprint.h"
#include "Engine/BlueprintGeneratedClass.h"
#include "Engine/SCS_Node.h"
#include "Engine/SimpleConstructionScript.h"
#include "Kismet2/BlueprintEditorUtils.h"
#include "Kismet2/KismetEditorUtilities.h"
#include "Misc/PackageName.h"
#include "PoseSearch/PoseSearchDatabase.h"
#include "PoseSearch/PoseSearchNormalizationSet.h"
#include "PoseSearch/PoseSearchSchema.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "UObject/Package.h"
#include "UObject/UnrealType.h"

namespace
{
	FString JsonToString(const TSharedRef<FJsonObject>& Object)
	{
		FString Output;
		const TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&Output);
		FJsonSerializer::Serialize(Object, Writer);
		return Output;
	}

	TSharedPtr<FJsonObject> ParseRequest(const FString& RequestJson, FString& Error)
	{
		TSharedPtr<FJsonObject> Request;
		const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(RequestJson);
		if (!FJsonSerializer::Deserialize(Reader, Request) || !Request.IsValid())
		{
			Error = TEXT("request_json must be a JSON object");
			return nullptr;
		}
		return Request;
	}

	FString ErrorJson(const FString& Error)
	{
		TSharedRef<FJsonObject> Object = MakeShared<FJsonObject>();
		Object->SetBoolField(TEXT("ok"), false);
		Object->SetStringField(TEXT("error"), Error);
		return JsonToString(Object);
	}

	FString ReadString(const FJsonObject& Object, const TCHAR* Field)
	{
		FString Value;
		Object.TryGetStringField(Field, Value);
		return Value;
	}

	bool ReadBool(const FJsonObject& Object, const TCHAR* Field, bool DefaultValue)
	{
		bool Value = DefaultValue;
		Object.TryGetBoolField(Field, Value);
		return Value;
	}

	int32 ReadInt(const FJsonObject& Object, const TCHAR* Field, int32 DefaultValue)
	{
		double Value = DefaultValue;
		Object.TryGetNumberField(Field, Value);
		return static_cast<int32>(Value);
	}

	FString ObjectPath(const FString& Path)
	{
		FString Clean = Path.TrimStartAndEnd();
		if (Clean.StartsWith(TEXT("/All/")))
		{
			Clean.RightChopInline(5);
		}
		if (!Clean.Contains(TEXT(".")))
		{
			Clean += TEXT(".") + FPackageName::GetShortName(Clean);
		}
		return Clean;
	}

	UObject* LoadAsset(const FString& Path)
	{
		if (Path.IsEmpty())
		{
			return nullptr;
		}
		return LoadObject<UObject>(nullptr, *ObjectPath(Path), nullptr, LOAD_NoWarn | LOAD_Quiet);
	}

	UBlueprint* LoadBlueprint(const FString& Path)
	{
		return Cast<UBlueprint>(LoadAsset(Path));
	}

	UClass* ResolveClass(const FString& Path)
	{
		if (Path.IsEmpty())
		{
			return nullptr;
		}
		UClass* Class = LoadObject<UClass>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet);
		if (!Class)
		{
			Class = FindObject<UClass>(nullptr, *Path);
		}
		return Class;
	}

	UEdGraph* FindGraph(UBlueprint* Blueprint, const FString& Name)
	{
		if (!Blueprint)
		{
			return nullptr;
		}
		TArray<UEdGraph*> Graphs;
		Blueprint->GetAllGraphs(Graphs);
		for (UEdGraph* Graph : Graphs)
		{
			if (Graph && Graph->GetName().Equals(Name, ESearchCase::IgnoreCase))
			{
				return Graph;
			}
		}
		return nullptr;
	}

	UEdGraphNode* FindNode(UBlueprint* Blueprint, const FString& GraphName, const FString& NodeId)
	{
		UEdGraph* Graph = FindGraph(Blueprint, GraphName);
		if (!Graph)
		{
			return nullptr;
		}
		FGuid Guid;
		const bool bGuid = FGuid::Parse(NodeId, Guid);
		for (UEdGraphNode* Node : Graph->Nodes)
		{
			if (Node && ((bGuid && Node->NodeGuid == Guid) || Node->GetName() == NodeId))
			{
				return Node;
			}
		}
		return nullptr;
	}

	TArray<FString> ReadRoots(const TSharedRef<FJsonObject>& Request)
	{
		TArray<FString> Roots;
		const TArray<TSharedPtr<FJsonValue>>* Values = nullptr;
		if (Request->TryGetArrayField(TEXT("allowed_roots"), Values) && Values)
		{
			for (const TSharedPtr<FJsonValue>& Value : *Values)
			{
				if (Value.IsValid() && Value->Type == EJson::String)
				{
					Roots.Add(Value->AsString());
				}
			}
		}
		if (Roots.IsEmpty())
		{
			Roots.Add(TEXT("/Game/_AnimBuild/"));
		}
		return Roots;
	}

	bool ReadDryRun(const TSharedRef<FJsonObject>& Request)
	{
		bool DryRun = true;
		Request->TryGetBoolField(TEXT("dry_run"), DryRun);
		return DryRun;
	}

	struct FWriteScope
	{
		bool bActive = false;
		bool bDryRun = true;
		FString Error;

		FWriteScope(const FString& ToolName, const TSharedRef<FJsonObject>& Request)
			: bDryRun(ReadDryRun(Request))
		{
			const FString TargetPath = ReadString(*Request, TEXT("target_path"));
			const FString Begin = UAnimLocoGuardLibrary::BeginGuardedWrite(
				ToolName, ReadRoots(Request), bDryRun, TargetPath);
			TSharedPtr<FJsonObject> Report;
			const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Begin);
			if (!FJsonSerializer::Deserialize(Reader, Report) || !Report.IsValid())
			{
				Error = TEXT("guarded_write returned invalid JSON");
				return;
			}
			bActive = true;
			if (!Report->GetBoolField(TEXT("ok")))
			{
				Error = ReadString(*Report, TEXT("error"));
				if (Error.IsEmpty()) Error = TEXT("guarded_write rejected the target path");
			}
		}

		FString Finish(const TSharedRef<FJsonObject>& Result, bool bOperationSucceeded)
		{
			bool bGuardOk = true;
			if (bActive)
			{
				const FString End = UAnimLocoGuardLibrary::EndGuardedWrite(!bOperationSucceeded || bDryRun);
				Result->SetStringField(TEXT("guard"), End);
				TSharedPtr<FJsonObject> EndObject;
				const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(End);
				if (FJsonSerializer::Deserialize(Reader, EndObject) && EndObject.IsValid())
				{
					bGuardOk = EndObject->GetBoolField(TEXT("ok")) || bDryRun;
					Result->SetBoolField(TEXT("committed"), EndObject->GetBoolField(TEXT("committed")));
				}
			}
			const bool bOk = bOperationSucceeded && Error.IsEmpty() && bGuardOk;
			Result->SetBoolField(TEXT("ok"), bOk);
			Result->SetBoolField(TEXT("dry_run"), bDryRun);
			if (!Error.IsEmpty())
			{
				Result->SetStringField(TEXT("error"), Error);
			}
			return JsonToString(Result);
		}
	};

	FString JsonValueText(const TSharedPtr<FJsonValue>& Value)
	{
		if (!Value.IsValid()) return FString();
		if (Value->Type == EJson::String) return Value->AsString();
		if (Value->Type == EJson::Boolean) return Value->AsBool() ? TEXT("true") : TEXT("false");
		if (Value->Type == EJson::Number) return LexToString(Value->AsNumber());
		FString Output;
		const TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&Output);
		if (Value->Type == EJson::Object && Value->AsObject().IsValid())
		{
			FJsonSerializer::Serialize(Value->AsObject().ToSharedRef(), Writer);
		}
		else if (Value->Type == EJson::Array)
		{
			FJsonSerializer::Serialize(Value->AsArray(), Writer);
		}
		return Output;
	}

	FEdGraphPinType PinTypeFromString(const FString& TypeName)
	{
		FEdGraphPinType PinType;
		const FString Type = TypeName.ToLower();
		if (Type == TEXT("bool")) PinType.PinCategory = UEdGraphSchema_K2::PC_Boolean;
		else if (Type == TEXT("byte")) PinType.PinCategory = UEdGraphSchema_K2::PC_Byte;
		else if (Type == TEXT("int") || Type == TEXT("int32")) PinType.PinCategory = UEdGraphSchema_K2::PC_Int;
		else if (Type == TEXT("float")) PinType.PinCategory = UEdGraphSchema_K2::PC_Float;
		else if (Type == TEXT("double")) PinType.PinCategory = UEdGraphSchema_K2::PC_Real;
		else if (Type == TEXT("string")) PinType.PinCategory = UEdGraphSchema_K2::PC_String;
		else if (Type == TEXT("name")) PinType.PinCategory = UEdGraphSchema_K2::PC_Name;
		else if (Type == TEXT("text")) PinType.PinCategory = UEdGraphSchema_K2::PC_Text;
		else
		{
			PinType.PinCategory = UEdGraphSchema_K2::PC_Object;
			PinType.PinSubCategoryObject = ResolveClass(TypeName);
		}
		return PinType;
	}

	bool SetReflectedValue(UObject* Object, const FName PropertyName, const FString& Text)
	{
		if (!Object) return false;
		if (FProperty* Property = Object->GetClass()->FindPropertyByName(PropertyName))
		{
			return Property->ImportText_Direct(*Text, Property->ContainerPtrToValuePtr<void>(Object), Object, PPF_None) != nullptr;
		}
		// AnimGraph nodes keep exposed settings in a nested FAnimNode_* struct named Node.
		if (FStructProperty* NodeProperty = FindFProperty<FStructProperty>(Object->GetClass(), TEXT("Node")))
		{
			if (FProperty* Inner = NodeProperty->Struct->FindPropertyByName(PropertyName))
			{
				void* StructValue = NodeProperty->ContainerPtrToValuePtr<void>(Object);
				return Inner->ImportText_Direct(*Text, Inner->ContainerPtrToValuePtr<void>(StructValue), Object, PPF_None) != nullptr;
			}
		}
		return false;
	}

	void FillNodeJson(const UEdGraphNode* Node, const TSharedRef<FJsonObject>& Object)
	{
		Object->SetStringField(TEXT("id"), Node ? Node->GetName() : TEXT(""));
		Object->SetStringField(TEXT("class"), Node ? Node->GetClass()->GetPathName() : TEXT(""));
		if (!Node) return;
		TArray<TSharedPtr<FJsonValue>> Pins;
		for (const UEdGraphPin* Pin : Node->Pins)
		{
			TSharedRef<FJsonObject> PinObject = MakeShared<FJsonObject>();
			PinObject->SetStringField(TEXT("name"), Pin->PinName.ToString());
			PinObject->SetStringField(TEXT("direction"), Pin->Direction == EGPD_Input ? TEXT("input") : TEXT("output"));
			PinObject->SetStringField(TEXT("category"), Pin->PinType.PinCategory.ToString());
			PinObject->SetStringField(TEXT("default"), Pin->DefaultValue);
			Pins.Add(MakeShared<FJsonValueObject>(PinObject));
		}
		Object->SetArrayField(TEXT("pins"), Pins);
	}

	UEdGraphPin* FindPinByName(UEdGraphNode* Node, const FString& Name, EEdGraphPinDirection Direction)
	{
		if (!Node) return nullptr;
		for (UEdGraphPin* Pin : Node->Pins)
		{
			if (Pin && Pin->PinName == FName(*Name) && (Direction == EGPD_MAX || Pin->Direction == Direction)) return Pin;
		}
		return nullptr;
	}

	bool ApplyPinDefaults(const TSharedRef<FJsonObject>& NodeSpec, UEdGraphNode* Node, FString& Error)
	{
		const TSharedPtr<FJsonObject>* Defaults = nullptr;
		if (!NodeSpec->TryGetObjectField(TEXT("pin_defaults"), Defaults) || !Defaults) return true;
		for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : (*Defaults)->Values)
		{
			UEdGraphPin* Pin = FindPinByName(Node, Pair.Key, EGPD_MAX);
			if (!Pin)
			{
				Error += FString::Printf(TEXT("pin not found: %s; "), *Pair.Key);
				continue;
			}
			Pin->Modify();
			Pin->DefaultValue = JsonValueText(Pair.Value);
		}
		return Error.IsEmpty();
	}

	bool AddRequestedNodes(
		UBlueprint* Blueprint,
		const TSharedRef<FJsonObject>& Request,
		bool bAnimGraph,
		TMap<FString, UEdGraphNode*>& OutNodes,
		FString& Error)
	{
		const FString GraphName = ReadString(*Request, TEXT("graph"));
		UEdGraph* Graph = FindGraph(Blueprint, GraphName);
		if (!Graph)
		{
			Error = FString::Printf(TEXT("graph not found: %s"), *GraphName);
			return false;
		}
		const TArray<TSharedPtr<FJsonValue>>* Nodes = nullptr;
		if (Request->TryGetArrayField(TEXT("nodes"), Nodes) && Nodes)
		{
			for (const TSharedPtr<FJsonValue>& Value : *Nodes)
			{
				const TSharedPtr<FJsonObject> NodeSpec = Value.IsValid() ? Value->AsObject() : nullptr;
				if (!NodeSpec.IsValid()) continue;
				const FString Id = ReadString(*NodeSpec, TEXT("id"));
				const FString ExistingId = ReadString(*NodeSpec, TEXT("existing_id"));
				if (!ExistingId.IsEmpty() || ReadBool(*NodeSpec, TEXT("existing"), false))
				{
					const FString Lookup = ExistingId.IsEmpty() ? Id : ExistingId;
					UEdGraphNode* ExistingNode = FindNode(Blueprint, GraphName, Lookup);
					if (!ExistingNode)
					{
						Error = FString::Printf(TEXT("existing graph node not found: %s"), *Lookup);
						return false;
					}
					OutNodes.Add(Id.IsEmpty() ? Lookup : Id, ExistingNode);
					if (!ApplyPinDefaults(NodeSpec.ToSharedRef(), ExistingNode, Error)) return false;
					continue;
				}
				const FString ClassName = ReadString(*NodeSpec, TEXT("class"));
				UClass* NodeClass = ResolveClass(ClassName);
				if (!NodeClass || !NodeClass->IsChildOf(UEdGraphNode::StaticClass()))
				{
					Error = FString::Printf(TEXT("graph node class not found: %s"), *ClassName);
					return false;
				}
				if (bAnimGraph && !NodeClass->GetName().Contains(TEXT("AnimGraphNode")))
				{
					Error = FString::Printf(TEXT("class is not an AnimGraph node: %s"), *ClassName);
					return false;
				}
				UEdGraphNode* Node = NewObject<UEdGraphNode>(Graph, NodeClass);
				Node->CreateNewGuid();
				Node->NodePosX = ReadInt(*NodeSpec, TEXT("x"), 0);
				Node->NodePosY = ReadInt(*NodeSpec, TEXT("y"), 0);
				Graph->AddNode(Node, true, true);
				Node->AllocateDefaultPins();
				OutNodes.Add(Id.IsEmpty() ? Node->GetName() : Id, Node);
				if (!ApplyPinDefaults(NodeSpec.ToSharedRef(), Node, Error)) return false;
			}
		}
		const TArray<TSharedPtr<FJsonValue>>* Links = nullptr;
		if (Request->TryGetArrayField(TEXT("links"), Links) && Links)
		{
			for (const TSharedPtr<FJsonValue>& Value : *Links)
			{
				const TSharedPtr<FJsonObject> Link = Value.IsValid() ? Value->AsObject() : nullptr;
				if (!Link.IsValid()) continue;
				const FString SourceId = ReadString(*Link, TEXT("source_id"));
				const FString TargetId = ReadString(*Link, TEXT("target_id"));
				if (!OutNodes.Contains(SourceId)) OutNodes.Add(SourceId, FindNode(Blueprint, GraphName, SourceId));
				if (!OutNodes.Contains(TargetId)) OutNodes.Add(TargetId, FindNode(Blueprint, GraphName, TargetId));
				UEdGraphNode** Source = OutNodes.Find(SourceId);
				UEdGraphNode** Target = OutNodes.Find(TargetId);
				if (!Source || !Target)
				{
					Error = TEXT("link references an unknown node id");
					return false;
				}
				UEdGraphPin* SourcePin = FindPinByName(*Source, ReadString(*Link, TEXT("source_pin")), EGPD_Output);
				UEdGraphPin* TargetPin = FindPinByName(*Target, ReadString(*Link, TEXT("target_pin")), EGPD_Input);
				if (!SourcePin || !TargetPin)
				{
					Error = TEXT("could not link requested graph pins");
					return false;
				}
				SourcePin->MakeLinkTo(TargetPin);
			}
		}
		return true;
	}
}

FString UAnimLocoGaspCoreLibrary::CreateBlueprintAsset(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	FWriteScope Guard(TEXT("AnimLoco.CreateBlueprintAsset"), Request.ToSharedRef());
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	const FString PackagePath = ReadString(*Request, TEXT("package_path"));
	const FString AssetName = ReadString(*Request, TEXT("asset_name"));
	if (PackagePath.IsEmpty() || AssetName.IsEmpty())
	{
		return Guard.Finish(Out, false);
	}
	const FString AssetPath = PackagePath / AssetName;
	if (UObject* Existing = LoadAsset(AssetPath))
	{
		Out->SetStringField(TEXT("asset"), Existing->GetPathName());
		Out->SetBoolField(TEXT("existing"), true);
		return Guard.Finish(Out, true);
	}
	if (Guard.bDryRun)
	{
		Out->SetStringField(TEXT("planned_asset"), AssetPath);
		Out->SetBoolField(TEXT("created"), false);
		return Guard.Finish(Out, true);
	}
	UClass* ParentClass = ResolveClass(ReadString(*Request, TEXT("parent_class")));
	const FString BlueprintType = ReadString(*Request, TEXT("blueprint_type"));
	const bool bAnimBlueprint = BlueprintType.Equals(TEXT("AnimBlueprint"), ESearchCase::IgnoreCase)
		|| BlueprintType.Equals(TEXT("Animation"), ESearchCase::IgnoreCase)
		|| BlueprintType.Equals(TEXT("Anim"), ESearchCase::IgnoreCase);
	if (!ParentClass) ParentClass = bAnimBlueprint ? UAnimInstance::StaticClass() : UObject::StaticClass();
	if (bAnimBlueprint && !ParentClass->IsChildOf(UAnimInstance::StaticClass()))
	{
		ParentClass = UAnimInstance::StaticClass();
	}
	UPackage* Package = CreatePackage(*AssetPath);
	UClass* BlueprintClass = bAnimBlueprint ? UAnimBlueprint::StaticClass() : UBlueprint::StaticClass();
	UClass* GeneratedClass = bAnimBlueprint ? UAnimBlueprintGeneratedClass::StaticClass() : UBlueprintGeneratedClass::StaticClass();
	UBlueprint* Blueprint = FKismetEditorUtilities::CreateBlueprint(
		ParentClass, Package, FName(*AssetName), BPTYPE_Normal, BlueprintClass,
		GeneratedClass, TEXT("AnimLocoGaspCore"));
	if (!Blueprint)
	{
		return Guard.Finish(Out, false);
	}
	if (UAnimBlueprint* AnimBlueprint = Cast<UAnimBlueprint>(Blueprint))
	{
		if (const FString SkeletonPath = ReadString(*Request, TEXT("skeleton")); !SkeletonPath.IsEmpty())
		{
			AnimBlueprint->TargetSkeleton = LoadObject<USkeleton>(nullptr, *ObjectPath(SkeletonPath), nullptr, LOAD_NoWarn | LOAD_Quiet);
		}
	}
	FAssetRegistryModule::AssetCreated(Blueprint);
	Package->MarkPackageDirty();
	Out->SetStringField(TEXT("asset"), Blueprint->GetPathName());
	Out->SetBoolField(TEXT("created"), true);
	return Guard.Finish(Out, true);
}

FString UAnimLocoGaspCoreLibrary::ManageBlueprintVariables(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	FWriteScope Guard(TEXT("AnimLoco.ManageBlueprintVariables"), Request.ToSharedRef());
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UBlueprint* Blueprint = LoadBlueprint(ReadString(*Request, TEXT("blueprint")));
	const FString Name = ReadString(*Request, TEXT("name"));
	if (!Blueprint || Name.IsEmpty()) return Guard.Finish(Out, false);
	if (Guard.bDryRun)
	{
		Out->SetStringField(TEXT("variable"), Name);
		Out->SetBoolField(TEXT("planned"), true);
		return Guard.Finish(Out, true);
	}
	const FName VariableName(*Name);
	const bool bRemove = ReadBool(*Request, TEXT("remove"), false);
	if (bRemove)
	{
		FBlueprintEditorUtils::RemoveMemberVariable(Blueprint, VariableName);
	}
	else if (FBlueprintEditorUtils::FindNewVariableIndex(Blueprint, VariableName) == INDEX_NONE)
	{
		const FString TypeName = ReadString(*Request, TEXT("type"));
		const FString DefaultValue = ReadString(*Request, TEXT("default"));
		FBlueprintEditorUtils::AddMemberVariable(Blueprint, VariableName,
			PinTypeFromString(TypeName.IsEmpty() ? TEXT("bool") : TypeName), DefaultValue);
	}
	FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	Out->SetStringField(TEXT("blueprint"), Blueprint->GetPathName());
	Out->SetStringField(TEXT("variable"), Name);
	Out->SetBoolField(TEXT("removed"), bRemove);
	return Guard.Finish(Out, true);
}

FString UAnimLocoGaspCoreLibrary::ManageSCSComponents(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	FWriteScope Guard(TEXT("AnimLoco.ManageSCSComponents"), Request.ToSharedRef());
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UBlueprint* Blueprint = LoadBlueprint(ReadString(*Request, TEXT("blueprint")));
	const FString Name = ReadString(*Request, TEXT("name"));
	if (!Blueprint || Name.IsEmpty()) return Guard.Finish(Out, false);
	if (Guard.bDryRun)
	{
		Out->SetStringField(TEXT("component"), Name);
		return Guard.Finish(Out, true);
	}
	if (!Blueprint->SimpleConstructionScript)
	{
		return Guard.Finish(Out, false);
	}
	USCS_Node* Node = nullptr;
	for (USCS_Node* Existing : Blueprint->SimpleConstructionScript->GetAllNodes())
	{
		if (Existing && Existing->GetVariableName() == FName(*Name)) { Node = Existing; break; }
	}
	if (!Node)
	{
		UClass* ComponentClass = ResolveClass(ReadString(*Request, TEXT("component_class")));
		if (!ComponentClass || !ComponentClass->IsChildOf(UActorComponent::StaticClass())) return Guard.Finish(Out, false);
		Node = Blueprint->SimpleConstructionScript->CreateNode(ComponentClass, FName(*Name));
		Blueprint->SimpleConstructionScript->AddNode(Node);
	}
	const FString ParentName = ReadString(*Request, TEXT("parent"));
	if (!ParentName.IsEmpty())
	{
		for (USCS_Node* Parent : Blueprint->SimpleConstructionScript->GetAllNodes())
		{
			if (Parent && Parent->GetVariableName() == FName(*ParentName)) { Parent->AddChildNode(Node); break; }
		}
	}
	FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	Out->SetStringField(TEXT("component"), Node->GetVariableName().ToString());
	return Guard.Finish(Out, true);
}

FString UAnimLocoGaspCoreLibrary::CreateOrGetFunctionGraph(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	FWriteScope Guard(TEXT("AnimLoco.CreateOrGetFunctionGraph"), Request.ToSharedRef());
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UBlueprint* Blueprint = LoadBlueprint(ReadString(*Request, TEXT("blueprint")));
	const FString Name = ReadString(*Request, TEXT("name"));
	if (!Blueprint || Name.IsEmpty()) return Guard.Finish(Out, false);
	UEdGraph* Graph = FindGraph(Blueprint, Name);
	if (!Graph && !Guard.bDryRun)
	{
		Graph = FBlueprintEditorUtils::CreateNewGraph(Blueprint, FName(*Name), UEdGraph::StaticClass(), UEdGraphSchema_K2::StaticClass());
		FBlueprintEditorUtils::AddFunctionGraph<UClass>(Blueprint, Graph, true, nullptr);
		FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	}
	Out->SetStringField(TEXT("graph"), Graph ? Graph->GetPathName() : Name);
	Out->SetBoolField(TEXT("created"), Graph != nullptr);
	return Guard.Finish(Out, true);
}

FString UAnimLocoGaspCoreLibrary::SpawnAndWireK2Nodes(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	FWriteScope Guard(TEXT("AnimLoco.SpawnAndWireK2Nodes"), Request.ToSharedRef());
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UBlueprint* Blueprint = LoadBlueprint(ReadString(*Request, TEXT("blueprint")));
	if (!Blueprint) return Guard.Finish(Out, false);
	if (!Guard.bDryRun)
	{
		TMap<FString, UEdGraphNode*> Nodes;
		if (!AddRequestedNodes(Blueprint, Request.ToSharedRef(), false, Nodes, Error))
		{
			Guard.Error = Error;
			return Guard.Finish(Out, false);
		}
		FBlueprintEditorUtils::MarkBlueprintAsModified(Blueprint);
		Out->SetNumberField(TEXT("node_count"), Nodes.Num());
	}
	else
	{
		Out->SetBoolField(TEXT("planned"), true);
	}
	return Guard.Finish(Out, true);
}

FString UAnimLocoGaspCoreLibrary::CreateAnimGraphNode(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	FWriteScope Guard(TEXT("AnimLoco.CreateAnimGraphNode"), Request.ToSharedRef());
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UBlueprint* Blueprint = LoadBlueprint(ReadString(*Request, TEXT("blueprint")));
	if (!Blueprint) return Guard.Finish(Out, false);
	if (!Guard.bDryRun)
	{
		TMap<FString, UEdGraphNode*> Nodes;
		if (!AddRequestedNodes(Blueprint, Request.ToSharedRef(), true, Nodes, Error))
		{
			Guard.Error = Error;
			return Guard.Finish(Out, false);
		}
		FBlueprintEditorUtils::MarkBlueprintAsModified(Blueprint);
		Out->SetNumberField(TEXT("node_count"), Nodes.Num());
	}
	else Out->SetBoolField(TEXT("planned"), true);
	return Guard.Finish(Out, true);
}

FString UAnimLocoGaspCoreLibrary::WireAnimGraphPins(const FString& RequestJson)
{
	return SpawnAndWireK2Nodes(RequestJson);
}

FString UAnimLocoGaspCoreLibrary::SetAnimNodeProperties(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	FWriteScope Guard(TEXT("AnimLoco.SetAnimNodeProperties"), Request.ToSharedRef());
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UBlueprint* Blueprint = LoadBlueprint(ReadString(*Request, TEXT("blueprint")));
	UEdGraphNode* Node = Blueprint ? FindNode(Blueprint, ReadString(*Request, TEXT("graph")), ReadString(*Request, TEXT("node_id"))) : nullptr;
	const TSharedPtr<FJsonObject>* Properties = nullptr;
	const TSharedPtr<FJsonObject>* PinDefaults = nullptr;
	Request->TryGetObjectField(TEXT("properties"), Properties);
	Request->TryGetObjectField(TEXT("pin_defaults"), PinDefaults);
	if (!Node || (!Properties && !PinDefaults))
		return Guard.Finish(Out, false);
	if (!Guard.bDryRun)
	{
		Node->Modify();
		if (Properties)
		{
			for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : (*Properties)->Values)
			{
				if (!SetReflectedValue(Node, FName(*Pair.Key), JsonValueText(Pair.Value)))
				{
					Error += FString::Printf(TEXT("property not found: %s; "), *Pair.Key);
				}
			}
		}
		Node->ReconstructNode();
		if (PinDefaults)
		{
			for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : (*PinDefaults)->Values)
			{
				UEdGraphPin* Pin = FindPinByName(Node, Pair.Key, EGPD_MAX);
				if (!Pin)
				{
					Error += FString::Printf(TEXT("pin not found: %s; "), *Pair.Key);
					continue;
				}
				Pin->Modify();
				Pin->DefaultValue = JsonValueText(Pair.Value);
			}
		}
		Guard.Error = Error;
		FBlueprintEditorUtils::MarkBlueprintAsModified(Blueprint);
	}
	Out->SetStringField(TEXT("node"), Node->GetName());
	return Guard.Finish(Out, Error.IsEmpty());
}

FString UAnimLocoGaspCoreLibrary::AuthorBlendStackSampleGraph(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	const TSharedPtr<FJsonObject>* SampleGraph = nullptr;
	if (Request->TryGetObjectField(TEXT("sample_graph"), SampleGraph) && SampleGraph)
	{
		const TArray<TSharedPtr<FJsonValue>>* Nodes = nullptr;
		if ((*SampleGraph)->TryGetArrayField(TEXT("nodes"), Nodes) && Nodes)
		{
			Request->SetArrayField(TEXT("nodes"), *Nodes);
		}
		const TArray<TSharedPtr<FJsonValue>>* Links = nullptr;
		if ((*SampleGraph)->TryGetArrayField(TEXT("links"), Links) && Links)
		{
			Request->SetArrayField(TEXT("links"), *Links);
		}
	}
	FString Result = CreateAnimGraphNode(JsonToString(Request.ToSharedRef()));
	TSharedPtr<FJsonObject> Report;
	const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Result);
	if (!FJsonSerializer::Deserialize(Reader, Report) || !Report.IsValid()) return Result;
	Report->SetStringField(TEXT("pipeline"), TEXT("BlendStackInput->LocalToComponent->OrientationWarping->ResetRoot->Steeringx2->ComponentToLocal->Output"));
	return JsonToString(Report.ToSharedRef());
}

FString UAnimLocoGaspCoreLibrary::BindPropertyAccessOnNode(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	FWriteScope Guard(TEXT("AnimLoco.BindPropertyAccessOnNode"), Request.ToSharedRef());
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UBlueprint* Blueprint = LoadBlueprint(ReadString(*Request, TEXT("blueprint")));
	UEdGraphNode* Node = Blueprint ? FindNode(Blueprint, ReadString(*Request, TEXT("graph")), ReadString(*Request, TEXT("node_id"))) : nullptr;
	const FString PinName = ReadString(*Request, TEXT("pin"));
	const FString Variable = ReadString(*Request, TEXT("variable"));
	if (!Node || PinName.IsEmpty()) return Guard.Finish(Out, false);
	if (!Guard.bDryRun && !Variable.IsEmpty())
	{
		const FString BindError = UAnimBuildGraphLibrary::BindPinToVariable(Node, FName(*PinName), FName(*Variable));
		if (!BindError.IsEmpty()) Error = BindError;
	}
	Out->SetStringField(TEXT("node"), Node->GetName());
	Out->SetStringField(TEXT("pin"), PinName);
	Out->SetStringField(TEXT("property_path"), ReadString(*Request, TEXT("property_path")));
	Guard.Error = Error;
	return Guard.Finish(Out, Error.IsEmpty());
}

FString UAnimLocoGaspCoreLibrary::DumpPropertyAccessBindings(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UBlueprint* Blueprint = LoadBlueprint(ReadString(*Request, TEXT("blueprint")));
	UEdGraphNode* Node = Blueprint ? FindNode(Blueprint, ReadString(*Request, TEXT("graph")), ReadString(*Request, TEXT("node_id"))) : nullptr;
	if (!Node) return ErrorJson(TEXT("graph node not found"));
	FillNodeJson(Node, Out);
	Out->SetStringField(TEXT("property_access_path"), ReadString(*Request, TEXT("property_path")));
	Out->SetBoolField(TEXT("ok"), true);
	return JsonToString(Out);
}

FString UAnimLocoGaspCoreLibrary::AuthorPoseSearchSchemaChannels(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	FWriteScope Guard(TEXT("AnimLoco.AuthorPoseSearchSchemaChannels"), Request.ToSharedRef());
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	const FString SchemaPath = ReadString(*Request, TEXT("schema"));
	UPoseSearchSchema* Schema = Cast<UPoseSearchSchema>(LoadAsset(SchemaPath));
	if (!Schema) return Guard.Finish(Out, false);
	if (!Guard.bDryRun)
	{
		Schema->Modify();
		const TSharedPtr<FJsonObject>* Values = nullptr;
		if (Request->TryGetObjectField(TEXT("properties"), Values) && Values)
		{
			for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : (*Values)->Values)
			{
				SetReflectedValue(Schema, FName(*Pair.Key), JsonValueText(Pair.Value));
			}
		}
		Schema->MarkPackageDirty();
	}
	Out->SetStringField(TEXT("schema"), Schema->GetPathName());
	Out->SetStringField(TEXT("channels_json"), UAnimBuildPoseSearchLibrary::DumpSchemaToJson(SchemaPath));
	return Guard.Finish(Out, true);
}

FString UAnimLocoGaspCoreLibrary::CreateOrUpdateNormalizationSet(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	FWriteScope Guard(TEXT("AnimLoco.CreateOrUpdateNormalizationSet"), Request.ToSharedRef());
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	const FString PackagePath = ReadString(*Request, TEXT("package_path"));
	const FString AssetName = ReadString(*Request, TEXT("asset_name"));
	if (PackagePath.IsEmpty() || AssetName.IsEmpty()) return Guard.Finish(Out, false);
	const FString AssetPath = PackagePath / AssetName;
	UPoseSearchNormalizationSet* Set = Cast<UPoseSearchNormalizationSet>(LoadAsset(AssetPath));
	if (!Set && !Guard.bDryRun)
	{
		UPackage* Package = CreatePackage(*AssetPath);
		Set = NewObject<UPoseSearchNormalizationSet>(Package, *AssetName, RF_Public | RF_Standalone);
		if (!Set) return Guard.Finish(Out, false);
		FAssetRegistryModule::AssetCreated(Set);
		Package->MarkPackageDirty();
	}
	Out->SetStringField(TEXT("asset"), Set ? Set->GetPathName() : AssetPath);
	Out->SetBoolField(TEXT("created"), Set != nullptr);
	return Guard.Finish(Out, true);
}

FString UAnimLocoGaspCoreLibrary::UpdatePoseSearchDatabase(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	FWriteScope Guard(TEXT("AnimLoco.UpdatePoseSearchDatabase"), Request.ToSharedRef());
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	const FString DatabasePath = ReadString(*Request, TEXT("database"));
	UPoseSearchDatabase* Database = Cast<UPoseSearchDatabase>(LoadAsset(DatabasePath));
	if (!Database) return Guard.Finish(Out, false);
	if (!Guard.bDryRun)
	{
		Database->Modify();
		if (Request->HasField(TEXT("schema")))
		{
			Database->Schema = Cast<UPoseSearchSchema>(LoadAsset(ReadString(*Request, TEXT("schema"))));
		}
		if (Request->HasField(TEXT("continuing_pose_cost_bias"))) Database->ContinuingPoseCostBias = Request->GetNumberField(TEXT("continuing_pose_cost_bias"));
		if (Request->HasField(TEXT("base_cost_bias"))) Database->BaseCostBias = Request->GetNumberField(TEXT("base_cost_bias"));
		if (Request->HasField(TEXT("looping_cost_bias"))) Database->LoopingCostBias = Request->GetNumberField(TEXT("looping_cost_bias"));
		if (Request->HasField(TEXT("pose_search_mode")))
		{
			const UEnum* ModeEnum = StaticEnum<EPoseSearchMode>();
			const FString ModeName = ReadString(*Request, TEXT("pose_search_mode"));
			const int64 ModeValue = ModeEnum ? ModeEnum->GetValueByNameString(ModeName) : INDEX_NONE;
			if (ModeValue != INDEX_NONE) Database->PoseSearchMode = static_cast<EPoseSearchMode>(ModeValue);
		}
		if (Request->HasField(TEXT("normalization_set"))) Database->NormalizationSet = Cast<UPoseSearchNormalizationSet>(LoadAsset(ReadString(*Request, TEXT("normalization_set"))));
		const TArray<TSharedPtr<FJsonValue>>* Tags = nullptr;
		if (Request->TryGetArrayField(TEXT("tags"), Tags) && Tags)
		{
			Database->Tags.Reset();
			for (const TSharedPtr<FJsonValue>& Value : *Tags) if (Value.IsValid()) Database->Tags.Add(FName(*Value->AsString()));
		}
		const TArray<TSharedPtr<FJsonValue>>* Animations = nullptr;
		if (Request->TryGetArrayField(TEXT("animations"), Animations) && Animations)
		{
			bool bReplace = false;
			Request->TryGetBoolField(TEXT("replace_animations"), bReplace);
			if (bReplace) UAnimBuildPoseSearchLibrary::ClearDatabaseAnimations(Database);
			const UEnum* MirrorEnum = StaticEnum<EPoseSearchMirrorOption>();
			for (const TSharedPtr<FJsonValue>& Value : *Animations)
			{
				const TSharedPtr<FJsonObject> Animation = Value.IsValid() ? Value->AsObject() : nullptr;
				if (!Animation.IsValid()) continue;
				UObject* AnimAsset = LoadAsset(ReadString(*Animation, TEXT("asset")));
				if (!AnimAsset) { Error += TEXT("animation asset not found; "); continue; }
				EPoseSearchMirrorOption Mirror = static_cast<EPoseSearchMirrorOption>(0);
				const FString MirrorName = ReadString(*Animation, TEXT("mirror_option"));
				if (MirrorEnum && !MirrorName.IsEmpty())
				{
					const int64 MirrorValue = MirrorEnum->GetValueByNameString(MirrorName);
					if (MirrorValue != INDEX_NONE) Mirror = static_cast<EPoseSearchMirrorOption>(MirrorValue);
				}
				bool bDisableReselection = false;
				Animation->TryGetBoolField(TEXT("disable_reselection"), bDisableReselection);
				const float RangeMin = Animation->HasField(TEXT("range_min")) ? Animation->GetNumberField(TEXT("range_min")) : 0.0f;
				const float RangeMax = Animation->HasField(TEXT("range_max")) ? Animation->GetNumberField(TEXT("range_max")) : 0.0f;
				if (!UAnimBuildPoseSearchLibrary::AddDatabaseAnimation(Database, AnimAsset, Mirror, bDisableReselection, RangeMin, RangeMax))
				{
					Error += FString::Printf(TEXT("could not add animation %s; "), *AnimAsset->GetPathName());
				}
				else if (Animation->HasField(TEXT("enabled")))
				{
					bool bEnabled = true;
					Animation->TryGetBoolField(TEXT("enabled"), bEnabled);
#if WITH_EDITORONLY_DATA
					if (FPoseSearchDatabaseAnimationAsset* Entry = const_cast<FPoseSearchDatabaseAnimationAsset*>(Database->GetDatabaseAnimationAsset(Database->GetNumAnimationAssets() - 1)))
					{
						Entry->bEnabled = bEnabled;
					}
#endif
				}
			}
		}
		bool bBuildIndex = false;
		Request->TryGetBoolField(TEXT("build_index"), bBuildIndex);
		if (bBuildIndex) UAnimBuildPoseSearchLibrary::BuildDatabaseIndex(Database);
		Database->MarkPackageDirty();
	}
	Out->SetStringField(TEXT("database"), Database->GetPathName());
	Out->SetStringField(TEXT("report_json"), UAnimBuildPoseSearchLibrary::DumpDatabaseToJson(DatabasePath, false));
	return Guard.Finish(Out, true);
}

FString UAnimLocoGaspCoreLibrary::DumpControlRigGraph(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	const FString AssetPath = ReadString(*Request, TEXT("asset"));
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UBlueprint* Blueprint = Cast<UBlueprint>(LoadAsset(AssetPath));
	if (!Blueprint) return ErrorJson(TEXT("Control Rig Blueprint not found"));
	TArray<UEdGraph*> Graphs;
	Blueprint->GetAllGraphs(Graphs);
	TArray<TSharedPtr<FJsonValue>> GraphJson;
	for (UEdGraph* Graph : Graphs)
	{
		TSharedRef<FJsonObject> GraphObject = MakeShared<FJsonObject>();
		GraphObject->SetStringField(TEXT("name"), Graph->GetName());
		GraphObject->SetNumberField(TEXT("nodes"), Graph->Nodes.Num());
		GraphJson.Add(MakeShared<FJsonValueObject>(GraphObject));
	}
	Out->SetStringField(TEXT("asset"), Blueprint->GetPathName());
	Out->SetArrayField(TEXT("graphs"), GraphJson);
	Out->SetBoolField(TEXT("ok"), true);
	return JsonToString(Out);
}

FString UAnimLocoGaspCoreLibrary::BuildOrEditControlRig(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	FWriteScope Guard(TEXT("AnimLoco.BuildOrEditControlRig"), Request.ToSharedRef());
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	const FString AssetPath = ReadString(*Request, TEXT("asset"));
	UBlueprint* Blueprint = LoadBlueprint(AssetPath);
	if (!Blueprint && !Guard.bDryRun)
	{
		const int32 Dot = AssetPath.Find(TEXT("."), ESearchCase::CaseSensitive, ESearchDir::FromStart);
		const FString PackagePath = Dot == INDEX_NONE ? AssetPath : AssetPath.Left(Dot);
		const FString AssetName = FPackageName::GetShortName(PackagePath);
		if (UControlRigBlueprint* ControlRigBlueprint = UControlRigBlueprintFactory::CreateNewControlRigAsset(PackagePath))
		{
			Blueprint = ControlRigBlueprint;
			const FString SkeletonPath = ReadString(*Request, TEXT("skeleton"));
			if (USkeletalMesh* PreviewMesh = Cast<USkeletalMesh>(LoadAsset(SkeletonPath)))
			{
				ControlRigBlueprint->SetPreviewMesh(PreviewMesh, false);
				if (ControlRigBlueprint->GetHierarchyController())
				{
					ControlRigBlueprint->GetHierarchyController()->ImportBonesFromAsset(
						SkeletonPath, NAME_None, true, true, false, false);
				}
			}
			ControlRigBlueprint->MarkPackageDirty();
		}
	}
	Out->SetStringField(TEXT("asset"), Blueprint ? Blueprint->GetPathName() : AssetPath);
	Out->SetBoolField(TEXT("edited"), Blueprint != nullptr);
	return Guard.Finish(Out, Blueprint != nullptr || Guard.bDryRun);
}
