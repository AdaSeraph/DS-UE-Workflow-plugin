#include "AnimLocoGaspCoreLibrary.h"

#include "AnimBuildGraphLibrary.h"
#include "AnimBuildPoseSearchLibrary.h"
#include "AnimLocoGuardLibrary.h"
#include "Animation/AnimBlueprint.h"
#include "Animation/AnimBlueprintGeneratedClass.h"
#include "Animation/AnimInstance.h"
#include "Animation/Skeleton.h"
#include "AnimGraphNode_Base.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "Components/ActorComponent.h"
#include "Components/SceneComponent.h"
#include "Components/SkeletalMeshComponent.h"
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
#include "GameFramework/Actor.h"
#include "GameFramework/Character.h"
#include "InputCoreTypes.h"
#include "K2Node_BreakStruct.h"
#include "K2Node_CallFunction.h"
#include "K2Node_FunctionEntry.h"
#include "K2Node_InputKey.h"
#include "K2Node_VariableGet.h"
#include "K2Node_VariableSet.h"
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

	void CollectAllGraphsRecursive(UEdGraph* Graph, TArray<UEdGraph*>& OutGraphs, TSet<UEdGraph*>& Visited)
	{
		if (!Graph || Visited.Contains(Graph))
		{
			return;
		}
		Visited.Add(Graph);
		OutGraphs.Add(Graph);
		for (UEdGraph* Sub : Graph->SubGraphs)
		{
			CollectAllGraphsRecursive(Sub, OutGraphs, Visited);
		}
		for (UEdGraphNode* Node : Graph->Nodes)
		{
			if (!Node) continue;
			if (FObjectPropertyBase* BoundProp = FindFProperty<FObjectPropertyBase>(Node->GetClass(), TEXT("BoundGraph")))
			{
				if (UEdGraph* Bound = Cast<UEdGraph>(BoundProp->GetObjectPropertyValue_InContainer(Node)))
				{
					CollectAllGraphsRecursive(Bound, OutGraphs, Visited);
				}
			}
			for (UEdGraph* NodeSub : Node->GetSubGraphs())
			{
				CollectAllGraphsRecursive(NodeSub, OutGraphs, Visited);
			}
		}
	}

	UEdGraph* FindGraph(UBlueprint* Blueprint, const FString& Name)
	{
		if (!Blueprint)
		{
			return nullptr;
		}
		TArray<UEdGraph*> RootGraphs;
		Blueprint->GetAllGraphs(RootGraphs);
		TArray<UEdGraph*> Graphs;
		TSet<UEdGraph*> Visited;
		for (UEdGraph* Root : RootGraphs)
		{
			CollectAllGraphsRecursive(Root, Graphs, Visited);
		}
		for (UEdGraph* Graph : Graphs)
		{
			if (Graph && (Graph->GetName().Equals(Name, ESearchCase::IgnoreCase) || Graph->GetPathName().Equals(Name, ESearchCase::IgnoreCase) || Graph->GetPathName().EndsWith(TEXT(".") + Name)))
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

	FEdGraphPinType PinTypeFromString(const FString& TypeName, const FString& Container = FString())
	{
		FEdGraphPinType PinType;
		const FString Raw = TypeName.TrimStartAndEnd();
		const FString Type = Raw.ToLower();
		if (Type == TEXT("bool") || Type == TEXT("boolean")) PinType.PinCategory = UEdGraphSchema_K2::PC_Boolean;
		else if (Type == TEXT("byte")) PinType.PinCategory = UEdGraphSchema_K2::PC_Byte;
		else if (Type == TEXT("int") || Type == TEXT("int32")) PinType.PinCategory = UEdGraphSchema_K2::PC_Int;
		else if (Type == TEXT("int64")) PinType.PinCategory = UEdGraphSchema_K2::PC_Int64;
		else if (Type == TEXT("float")) { PinType.PinCategory = UEdGraphSchema_K2::PC_Real; PinType.PinSubCategory = UEdGraphSchema_K2::PC_Float; }
		else if (Type == TEXT("double") || Type == TEXT("real")) { PinType.PinCategory = UEdGraphSchema_K2::PC_Real; PinType.PinSubCategory = UEdGraphSchema_K2::PC_Double; }
		else if (Type == TEXT("string") || Type == TEXT("fstring")) PinType.PinCategory = UEdGraphSchema_K2::PC_String;
		else if (Type == TEXT("name") || Type == TEXT("fname")) PinType.PinCategory = UEdGraphSchema_K2::PC_Name;
		else if (Type == TEXT("text") || Type == TEXT("ftext")) PinType.PinCategory = UEdGraphSchema_K2::PC_Text;
		else if (Type == TEXT("vector")) { PinType.PinCategory = UEdGraphSchema_K2::PC_Struct; PinType.PinSubCategoryObject = TBaseStructure<FVector>::Get(); }
		else if (Type == TEXT("rotator")) { PinType.PinCategory = UEdGraphSchema_K2::PC_Struct; PinType.PinSubCategoryObject = TBaseStructure<FRotator>::Get(); }
		else if (Type == TEXT("transform")) { PinType.PinCategory = UEdGraphSchema_K2::PC_Struct; PinType.PinSubCategoryObject = TBaseStructure<FTransform>::Get(); }
		else if (Type == TEXT("quat")) { PinType.PinCategory = UEdGraphSchema_K2::PC_Struct; PinType.PinSubCategoryObject = TBaseStructure<FQuat>::Get(); }
		else if (Type == TEXT("vector2d")) { PinType.PinCategory = UEdGraphSchema_K2::PC_Struct; PinType.PinSubCategoryObject = TBaseStructure<FVector2D>::Get(); }
		else
		{
			if (UScriptStruct* StructObj = LoadObject<UScriptStruct>(nullptr, *Raw, nullptr, LOAD_NoWarn | LOAD_Quiet))
			{
				PinType.PinCategory = UEdGraphSchema_K2::PC_Struct;
				PinType.PinSubCategoryObject = StructObj;
			}
			else if (UEnum* EnumObj = LoadObject<UEnum>(nullptr, *Raw, nullptr, LOAD_NoWarn | LOAD_Quiet))
			{
				PinType.PinCategory = UEdGraphSchema_K2::PC_Byte;
				PinType.PinSubCategoryObject = EnumObj;
			}
			else if (UEnum* EnumObj2 = LoadObject<UEnum>(nullptr, *ObjectPath(Raw), nullptr, LOAD_NoWarn | LOAD_Quiet))
			{
				PinType.PinCategory = UEdGraphSchema_K2::PC_Byte;
				PinType.PinSubCategoryObject = EnumObj2;
			}
			else if (UScriptStruct* StructObj2 = LoadObject<UScriptStruct>(nullptr, *ObjectPath(Raw), nullptr, LOAD_NoWarn | LOAD_Quiet))
			{
				PinType.PinCategory = UEdGraphSchema_K2::PC_Struct;
				PinType.PinSubCategoryObject = StructObj2;
			}
			else
			{
				PinType.PinCategory = UEdGraphSchema_K2::PC_Object;
				PinType.PinSubCategoryObject = ResolveClass(Raw);
			}
		}
		if (Container.Equals(TEXT("array"), ESearchCase::IgnoreCase))
		{
			PinType.ContainerType = EPinContainerType::Array;
		}
		else if (Container.Equals(TEXT("set"), ESearchCase::IgnoreCase))
		{
			PinType.ContainerType = EPinContainerType::Set;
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
				Node->PostPlacedNewNode();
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
	if (!Blueprint) return Guard.Finish(Out, false);
	const bool bRemove = ReadBool(*Request, TEXT("remove"), false);
	TArray<TSharedPtr<FJsonValue>> Batch;
	const TArray<TSharedPtr<FJsonValue>>* VarArray = nullptr;
	if (Request->TryGetArrayField(TEXT("variables"), VarArray) && VarArray && !VarArray->IsEmpty())
	{
		Batch = *VarArray;
	}
	else
	{
		const FString SingleName = ReadString(*Request, TEXT("name"));
		if (!SingleName.IsEmpty())
		{
			TSharedRef<FJsonObject> Item = MakeShared<FJsonObject>();
			Item->SetStringField(TEXT("name"), SingleName);
			Item->SetStringField(TEXT("type"), ReadString(*Request, TEXT("type")));
			Item->SetStringField(TEXT("default"), ReadString(*Request, TEXT("default")));
			Item->SetStringField(TEXT("container"), ReadString(*Request, TEXT("container")));
			Batch.Add(MakeShared<FJsonValueObject>(Item));
		}
	}
	if (Batch.IsEmpty()) return Guard.Finish(Out, false);
	if (Guard.bDryRun)
	{
		Out->SetNumberField(TEXT("planned_count"), Batch.Num());
		Out->SetBoolField(TEXT("planned"), true);
		return Guard.Finish(Out, true);
	}
	int32 AppliedCount = 0;
	if (bRemove)
	{
		const TArray<TSharedPtr<FJsonValue>>* RemoveArr = nullptr;
		if (Request->TryGetArrayField(TEXT("remove_names"), RemoveArr) && RemoveArr)
		{
			for (const TSharedPtr<FJsonValue>& RVal : *RemoveArr)
			{
				if (RVal.IsValid() && RVal->Type == EJson::String)
				{
					FBlueprintEditorUtils::RemoveMemberVariable(Blueprint, FName(*RVal->AsString()));
					++AppliedCount;
				}
			}
		}
		else
		{
			const FString SingleName = ReadString(*Request, TEXT("name"));
			if (!SingleName.IsEmpty())
			{
				FBlueprintEditorUtils::RemoveMemberVariable(Blueprint, FName(*SingleName));
				++AppliedCount;
			}
		}
	}
	else
	{
		for (const TSharedPtr<FJsonValue>& Entry : Batch)
		{
			FString VarNameStr, TypeStr, DefaultStr, ContainerStr;
			bool bExpose = false;
			FString CategoryStr;
			if (Entry.IsValid() && Entry->Type == EJson::Object)
			{
				const TSharedPtr<FJsonObject> Obj = Entry->AsObject();
				VarNameStr = ReadString(*Obj, TEXT("name"));
				TypeStr = ReadString(*Obj, TEXT("type"));
				DefaultStr = ReadString(*Obj, TEXT("default"));
				ContainerStr = ReadString(*Obj, TEXT("container"));
				CategoryStr = ReadString(*Obj, TEXT("category"));
				bExpose = ReadBool(*Obj, TEXT("instance_editable"), false);
			}
			else if (Entry.IsValid() && Entry->Type == EJson::String)
			{
				VarNameStr = Entry->AsString();
			}
			if (VarNameStr.IsEmpty()) continue;
			const FName VarName(*VarNameStr);
			const int32 ExistingIdx = FBlueprintEditorUtils::FindNewVariableIndex(Blueprint, VarName);
			if (ExistingIdx == INDEX_NONE)
			{
				const FEdGraphPinType PinType = PinTypeFromString(TypeStr.IsEmpty() ? TEXT("bool") : TypeStr, ContainerStr);
				FBlueprintEditorUtils::AddMemberVariable(Blueprint, VarName, PinType, DefaultStr);
				++AppliedCount;
			}
			if (bExpose)
			{
				FBlueprintEditorUtils::SetBlueprintOnlyEditableFlag(Blueprint, VarName, false);
			}
			if (!CategoryStr.IsEmpty())
			{
				FBlueprintEditorUtils::SetBlueprintVariableCategory(Blueprint, VarName, nullptr, FText::FromString(CategoryStr), true);
			}
		}
	}
	FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	Out->SetStringField(TEXT("blueprint"), Blueprint->GetPathName());
	Out->SetNumberField(TEXT("applied_count"), AppliedCount);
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
	const FString ParentNameRaw = ReadString(*Request, TEXT("parent"));
	const FString ParentName = ParentNameRaw.IsEmpty() ? ReadString(*Request, TEXT("parent_name")) : ParentNameRaw;
	USCS_Node* Parent = nullptr;
	USceneComponent* NativeParentComp = nullptr;
	if (!ParentName.IsEmpty())
	{
		for (USCS_Node* Cand : Blueprint->SimpleConstructionScript->GetAllNodes())
		{
			if (Cand && Cand->GetVariableName() == FName(*ParentName))
			{
				Parent = Cand;
				break;
			}
		}
		if (!Parent)
		{
			UClass* TargetClass = Blueprint->GeneratedClass ? Blueprint->GeneratedClass.Get() : Blueprint->ParentClass.Get();
			if (TargetClass)
			{
				if (AActor* CDO = Cast<AActor>(TargetClass->GetDefaultObject()))
				{
					const FName ParentFName(*ParentName);
					for (UActorComponent* ActorComp : CDO->GetComponents())
					{
						if (USceneComponent* SceneComp = Cast<USceneComponent>(ActorComp))
						{
							if (SceneComp->GetFName() == ParentFName)
							{
								NativeParentComp = SceneComp;
								break;
							}
						}
					}
					if (!NativeParentComp && (ParentName.Equals(TEXT("Mesh"), ESearchCase::IgnoreCase) || ParentFName == ACharacter::MeshComponentName))
					{
						if (ACharacter* CharCDO = Cast<ACharacter>(CDO))
						{
							NativeParentComp = CharCDO->GetMesh();
						}
					}
					if (!NativeParentComp)
					{
						if (FObjectPropertyBase* CompProp = FindFProperty<FObjectPropertyBase>(TargetClass, ParentFName))
						{
							NativeParentComp = Cast<USceneComponent>(CompProp->GetObjectPropertyValue_InContainer(CDO));
						}
					}
				}
			}
			if (!NativeParentComp)
			{
				Guard.Error = FString::Printf(TEXT("parent component not found: %s"), *ParentName);
				return Guard.Finish(Out, false);
			}
		}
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
		if (!Node) return Guard.Finish(Out, false);
		if (Parent)
		{
			Parent->AddChildNode(Node, true);
		}
		else if (NativeParentComp)
		{
			Blueprint->SimpleConstructionScript->AddNode(Node);
			Node->SetParent(NativeParentComp);
			Blueprint->SimpleConstructionScript->ValidateSceneRootNodes();
		}
		else
		{
			Blueprint->SimpleConstructionScript->AddNode(Node);
		}
	}
	else if (Parent && Parent != Node)
	{
		if (Blueprint->SimpleConstructionScript->GetRootNodes().Contains(Node))
		{
			Blueprint->SimpleConstructionScript->RemoveNode(Node, false);
			Parent->AddChildNode(Node, true);
		}
		else if (USCS_Node* OldParent = Blueprint->SimpleConstructionScript->FindParentNode(Node))
		{
			if (OldParent != Parent)
			{
				OldParent->RemoveChildNode(Node, true);
				Parent->AddChildNode(Node, true);
			}
		}
		else
		{
			Parent->AddChildNode(Node, true);
		}
		Blueprint->SimpleConstructionScript->ValidateSceneRootNodes();
	}
	else if (NativeParentComp)
	{
		// Native-parented SCS nodes MUST stay in RootNodes with bIsParentComponentNative = true.
		if (!Blueprint->SimpleConstructionScript->GetRootNodes().Contains(Node))
		{
			if (USCS_Node* OldParent = Blueprint->SimpleConstructionScript->FindParentNode(Node))
			{
				OldParent->RemoveChildNode(Node, true);
			}
			Blueprint->SimpleConstructionScript->AddNode(Node);
		}
		Node->SetParent(NativeParentComp);
		Blueprint->SimpleConstructionScript->ValidateSceneRootNodes();
	}

	if (Request->HasField(TEXT("attach_socket")))
	{
		const FString AttachSocket = ReadString(*Request, TEXT("attach_socket"));
		Node->Modify();
		Node->AttachToName = AttachSocket.IsEmpty() ? NAME_None : FName(*AttachSocket);
	}

	FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	Out->SetStringField(TEXT("component"), Node->GetVariableName().ToString());
	Out->SetStringField(TEXT("internal_variable_name"), Node->GetVariableName().ToString());
	Out->SetBoolField(TEXT("is_root_node"), Blueprint->SimpleConstructionScript->GetRootNodes().Contains(Node));
	if (Parent)
	{
		Out->SetStringField(TEXT("parent"), Parent->GetVariableName().ToString());
	}
	else if (NativeParentComp)
	{
		Out->SetStringField(TEXT("parent"), NativeParentComp->GetFName().ToString());
		Out->SetBoolField(TEXT("is_parent_component_native"), Node->bIsParentComponentNative);
	}
	if (Node->AttachToName != NAME_None)
	{
		Out->SetStringField(TEXT("attach_socket"), Node->AttachToName.ToString());
	}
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
	int32 AddedDbCount = 0;
	if (Set && !Guard.bDryRun)
	{
		const TArray<TSharedPtr<FJsonValue>>* DbArray = nullptr;
		if (Request->TryGetArrayField(TEXT("databases"), DbArray) && DbArray)
		{
			Set->Modify();
			Set->Databases.Reset();
			for (const TSharedPtr<FJsonValue>& Entry : *DbArray)
			{
				if (!Entry.IsValid() || Entry->Type != EJson::String) continue;
				if (UPoseSearchDatabase* Db = Cast<UPoseSearchDatabase>(LoadAsset(Entry->AsString())))
				{
					Set->Databases.Add(Db);
					++AddedDbCount;
				}
			}
			Set->MarkPackageDirty();
		}
	}
	Out->SetStringField(TEXT("asset"), Set ? Set->GetPathName() : AssetPath);
	Out->SetNumberField(TEXT("database_count"), AddedDbCount);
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

FString UAnimLocoGaspCoreLibrary::SetAnimNodeFunctionBinding(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	FWriteScope Guard(TEXT("AnimLoco.SetAnimNodeFunctionBinding"), Request.ToSharedRef());
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UBlueprint* Blueprint = LoadBlueprint(ReadString(*Request, TEXT("blueprint")));
	UEdGraphNode* Node = Blueprint ? FindNode(Blueprint, ReadString(*Request, TEXT("graph")), ReadString(*Request, TEXT("node_id"))) : nullptr;
	const FString SlotName = ReadString(*Request, TEXT("binding_slot"));
	const FString FuncName = ReadString(*Request, TEXT("function_name"));
	if (!Node || SlotName.IsEmpty() || FuncName.IsEmpty())
	{
		Guard.Error = TEXT("blueprint, graph, node_id, binding_slot, and function_name are required");
		return Guard.Finish(Out, false);
	}
	FStructProperty* RefProp = FindFProperty<FStructProperty>(Node->GetClass(), FName(*SlotName));
	if (!RefProp || RefProp->Struct != TBaseStructure<FMemberReference>::Get())
	{
		Guard.Error = FString::Printf(TEXT("FMemberReference property not found: %s"), *SlotName);
		return Guard.Finish(Out, false);
	}
	if (!Guard.bDryRun)
	{
		Node->Modify();
		FMemberReference* MemRef = RefProp->ContainerPtrToValuePtr<FMemberReference>(Node);
		FGuid FuncGuid;
		for (UEdGraph* G : Blueprint->FunctionGraphs)
		{
			if (G && G->GetFName() == FName(*FuncName))
			{
				FuncGuid = G->GraphGuid;
				break;
			}
		}
		MemRef->SetSelfMember(FName(*FuncName), FuncGuid);
		Node->ReconstructNode();
		FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	}
	Out->SetStringField(TEXT("node"), Node->GetName());
	Out->SetStringField(TEXT("binding_slot"), SlotName);
	Out->SetStringField(TEXT("function_name"), FuncName);
	return Guard.Finish(Out, true);
}

FString UAnimLocoGaspCoreLibrary::BindPropertyAccessPath(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	FWriteScope Guard(TEXT("AnimLoco.BindPropertyAccessPath"), Request.ToSharedRef());
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UBlueprint* Blueprint = LoadBlueprint(ReadString(*Request, TEXT("blueprint")));
	UAnimGraphNode_Base* Node = Blueprint ? Cast<UAnimGraphNode_Base>(FindNode(Blueprint, ReadString(*Request, TEXT("graph")), ReadString(*Request, TEXT("node_id")))) : nullptr;
	const FString PropertyNameStr = ReadString(*Request, TEXT("property_name"));
	const FString PropertyPathStr = ReadString(*Request, TEXT("property_path"));
	const bool bIsFunction = ReadBool(*Request, TEXT("is_function"), false);
	const bool bIsPromotion = ReadBool(*Request, TEXT("is_promotion"), false);
	if (!Node || PropertyNameStr.IsEmpty() || PropertyPathStr.IsEmpty())
	{
		Guard.Error = TEXT("blueprint, graph, node_id, property_name, and property_path are required");
		return Guard.Finish(Out, false);
	}
	if (!Guard.bDryRun)
	{
		Node->Modify();
		const FName PropFName(*PropertyNameStr);
		for (FOptionalPinFromProperty& Opt : Node->ShowPinForProperties)
		{
			if (Opt.PropertyName == PropFName)
			{
				Opt.bShowPin = true;
				break;
			}
		}
		Node->ReconstructNode();
		UEdGraphPin* Pin = FindPinByName(Node, PropertyNameStr, EGPD_Input);
		if (!Pin)
		{
			Guard.Error = FString::Printf(TEXT("input pin not found after exposing: %s"), *PropertyNameStr);
			return Guard.Finish(Out, false);
		}
		FObjectPropertyBase* BindingObjProp = FindFProperty<FObjectPropertyBase>(UAnimGraphNode_Base::StaticClass(), TEXT("Binding"));
		if (!BindingObjProp)
		{
			Guard.Error = TEXT("UAnimGraphNode_Base::Binding property not found");
			return Guard.Finish(Out, false);
		}
		UObject* BindingObj = BindingObjProp->GetObjectPropertyValue_InContainer(Node);
		if (!BindingObj)
		{
			UClass* DefaultBindingClass = LoadObject<UClass>(nullptr, TEXT("/Script/AnimGraph.AnimGraphNodeBinding_Base"));
			if (!DefaultBindingClass)
			{
				Guard.Error = TEXT("AnimGraphNodeBinding_Base class not found");
				return Guard.Finish(Out, false);
			}
			BindingObj = NewObject<UObject>(Node, DefaultBindingClass, NAME_None, RF_Transactional);
			BindingObjProp->SetObjectPropertyValue_InContainer(Node, BindingObj);
		}
		FMapProperty* MapProp = FindFProperty<FMapProperty>(BindingObj->GetClass(), TEXT("PropertyBindings"));
		if (!MapProp)
		{
			Guard.Error = TEXT("PropertyBindings map not found on Binding object");
			return Guard.Finish(Out, false);
		}
		BindingObj->Modify();
		FScriptMapHelper MapHelper(MapProp, MapProp->ContainerPtrToValuePtr<void>(BindingObj));
		MapHelper.RemovePair(&PropFName);
		const int32 NewIdx = MapHelper.AddDefaultValue_Invalid_NeedsRehash();
		*reinterpret_cast<FName*>(MapHelper.GetKeyPtr(NewIdx)) = PropFName;
		FAnimGraphNodePropertyBinding* Entry = reinterpret_cast<FAnimGraphNodePropertyBinding*>(MapHelper.GetValuePtr(NewIdx));
		Entry->PinType = Pin->PinType;
		Entry->PromotedPinType = Pin->PinType;
		Entry->PropertyName = PropFName;
		Entry->ArrayIndex = INDEX_NONE;
		Entry->PathAsText = FText::FromString(PropertyPathStr);
		Entry->PropertyPath.Reset();
		PropertyPathStr.ParseIntoArray(Entry->PropertyPath, TEXT("."), true);
		Entry->Type = bIsFunction ? EAnimGraphNodePropertyBindingType::Function : EAnimGraphNodePropertyBindingType::Property;
		Entry->bIsBound = true;
		Entry->bIsPromotion = bIsPromotion;
		MapHelper.Rehash();
		Pin->BreakAllPinLinks();
		Node->ReconstructNode();
		FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	}
	Out->SetStringField(TEXT("node"), Node->GetName());
	Out->SetStringField(TEXT("property_name"), PropertyNameStr);
	Out->SetStringField(TEXT("property_path"), PropertyPathStr);
	return Guard.Finish(Out, true);
}

FString UAnimLocoGaspCoreLibrary::AddInputKeyEventNode(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	FWriteScope Guard(TEXT("AnimLoco.AddInputKeyEventNode"), Request.ToSharedRef());
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UBlueprint* Blueprint = LoadBlueprint(ReadString(*Request, TEXT("blueprint")));
	const FString GraphName = ReadString(*Request, TEXT("graph"));
	UEdGraph* Graph = Blueprint ? FindGraph(Blueprint, GraphName.IsEmpty() ? TEXT("EventGraph") : GraphName) : nullptr;
	const FString KeyName = ReadString(*Request, TEXT("key"));
	if (!Graph || KeyName.IsEmpty())
	{
		Guard.Error = TEXT("blueprint, graph, and key are required");
		return Guard.Finish(Out, false);
	}
	// Hard ban on UE Editor conflicting keys (AGENTS.md Section 5).
	const FString KeyLower = KeyName.ToLower();
	if (KeyLower == TEXT("tilde") || KeyLower == TEXT("escape") ||
		(KeyLower.StartsWith(TEXT("f")) && KeyLower.Len() <= 3 && FCString::IsNumeric(*KeyLower.Mid(1)) &&
			FCString::Atoi(*KeyLower.Mid(1)) >= 1 && FCString::Atoi(*KeyLower.Mid(1)) <= 12))
	{
		Guard.Error = FString::Printf(TEXT("forbidden editor-conflicting key: %s"), *KeyName);
		return Guard.Finish(Out, false);
	}
	if (!Guard.bDryRun)
	{
		FGraphNodeCreator<UK2Node_InputKey> Creator(*Graph);
		UK2Node_InputKey* KeyNode = Creator.CreateNode();
		KeyNode->InputKey = FKey(*KeyName);
		KeyNode->bConsumeInput = ReadBool(*Request, TEXT("consume_input"), false);
		KeyNode->bOverrideParentBinding = ReadBool(*Request, TEXT("override_parent"), true);
		KeyNode->NodePosX = ReadInt(*Request, TEXT("x"), 0);
		KeyNode->NodePosY = ReadInt(*Request, TEXT("y"), 0);
		Creator.Finalize();
		FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
		FillNodeJson(KeyNode, Out);
	}
	Out->SetStringField(TEXT("key"), KeyName);
	return Guard.Finish(Out, true);
}

FString UAnimLocoGaspCoreLibrary::GetNodeBoundGraphInfo(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	UBlueprint* Blueprint = LoadBlueprint(ReadString(*Request, TEXT("blueprint")));
	UEdGraphNode* Node = Blueprint ? FindNode(Blueprint, ReadString(*Request, TEXT("graph")), ReadString(*Request, TEXT("node_id"))) : nullptr;
	if (!Node) return ErrorJson(TEXT("node not found"));
	UEdGraph* Bound = nullptr;
	if (FObjectPropertyBase* BoundProp = FindFProperty<FObjectPropertyBase>(Node->GetClass(), TEXT("BoundGraph")))
	{
		Bound = Cast<UEdGraph>(BoundProp->GetObjectPropertyValue_InContainer(Node));
	}
	if (!Bound)
	{
		const TArray<UEdGraph*> Subs = Node->GetSubGraphs();
		if (!Subs.IsEmpty()) Bound = Subs[0];
	}
	if (!Bound) return ErrorJson(TEXT("node has no BoundGraph"));
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	Out->SetBoolField(TEXT("ok"), true);
	Out->SetStringField(TEXT("bound_graph_name"), Bound->GetName());
	Out->SetStringField(TEXT("bound_graph_path"), Bound->GetPathName());
	TArray<TSharedPtr<FJsonValue>> NodesJson;
	for (UEdGraphNode* SubNode : Bound->Nodes)
	{
		if (!SubNode) continue;
		TSharedRef<FJsonObject> NObj = MakeShared<FJsonObject>();
		FillNodeJson(SubNode, NObj);
		NodesJson.Add(MakeShared<FJsonValueObject>(NObj));
	}
	Out->SetArrayField(TEXT("nodes"), NodesJson);
	return JsonToString(Out);
}

FString UAnimLocoGaspCoreLibrary::AddK2CallFunctionNode(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	FWriteScope Guard(TEXT("AnimLoco.AddK2CallFunctionNode"), Request.ToSharedRef());
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UBlueprint* Blueprint = LoadBlueprint(ReadString(*Request, TEXT("blueprint")));
	const FString GraphName = ReadString(*Request, TEXT("graph"));
	UEdGraph* Graph = Blueprint ? FindGraph(Blueprint, GraphName) : nullptr;
	const FString ClassPath = ReadString(*Request, TEXT("class_path"));
	const FString FunctionName = ReadString(*Request, TEXT("function_name"));
	UClass* OwnerClass = nullptr;
	if (!ClassPath.IsEmpty())
	{
		OwnerClass = ResolveClass(ClassPath);
	}
	else if (Blueprint)
	{
		OwnerClass = Blueprint->SkeletonGeneratedClass ? Blueprint->SkeletonGeneratedClass.Get() : Blueprint->GeneratedClass.Get();
	}
	UFunction* Func = OwnerClass ? OwnerClass->FindFunctionByName(FName(*FunctionName)) : nullptr;
	if (!Graph || !Func)
	{
		Guard.Error = FString::Printf(TEXT("graph or UFunction not found: %s :: %s"), *ClassPath, *FunctionName);
		return Guard.Finish(Out, false);
	}
	if (!Guard.bDryRun)
	{
		FGraphNodeCreator<UK2Node_CallFunction> Creator(*Graph);
		UK2Node_CallFunction* CallNode = Creator.CreateNode();
		CallNode->SetFromFunction(Func);
		CallNode->NodePosX = ReadInt(*Request, TEXT("x"), 0);
		CallNode->NodePosY = ReadInt(*Request, TEXT("y"), 0);
		Creator.Finalize();
		FString PinErr;
		ApplyPinDefaults(Request.ToSharedRef(), CallNode, PinErr);
		if (!PinErr.IsEmpty())
		{
			Out->SetStringField(TEXT("pin_warnings"), PinErr);
		}
		FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
		FillNodeJson(CallNode, Out);
	}
	Out->SetStringField(TEXT("function_name"), FunctionName);
	return Guard.Finish(Out, true);
}

FString UAnimLocoGaspCoreLibrary::AddK2VariableNode(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	FWriteScope Guard(TEXT("AnimLoco.AddK2VariableNode"), Request.ToSharedRef());
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UBlueprint* Blueprint = LoadBlueprint(ReadString(*Request, TEXT("blueprint")));
	UEdGraph* Graph = Blueprint ? FindGraph(Blueprint, ReadString(*Request, TEXT("graph"))) : nullptr;
	const FString VarName = ReadString(*Request, TEXT("variable"));
	const FString ClassPath = ReadString(*Request, TEXT("class_path"));
	const bool bIsSet = ReadBool(*Request, TEXT("is_set"), false);
	if (!Graph || VarName.IsEmpty())
	{
		Guard.Error = TEXT("blueprint, graph, and variable are required");
		return Guard.Finish(Out, false);
	}
	UClass* OwnerClass = ClassPath.IsEmpty() ? nullptr : ResolveClass(ClassPath);
	if (!ClassPath.IsEmpty() && !OwnerClass)
	{
		Guard.Error = FString::Printf(TEXT("class_path not found: %s"), *ClassPath);
		return Guard.Finish(Out, false);
	}
	if (!Guard.bDryRun)
	{
		UEdGraphNode* VarNode = nullptr;
		if (bIsSet)
		{
			FGraphNodeCreator<UK2Node_VariableSet> Creator(*Graph);
			UK2Node_VariableSet* Node = Creator.CreateNode();
			if (OwnerClass)
			{
				Node->VariableReference.SetExternalMember(FName(*VarName), OwnerClass);
			}
			else
			{
				Node->VariableReference.SetSelfMember(FName(*VarName));
			}
			Node->NodePosX = ReadInt(*Request, TEXT("x"), 0);
			Node->NodePosY = ReadInt(*Request, TEXT("y"), 0);
			Creator.Finalize();
			VarNode = Node;
		}
		else
		{
			FGraphNodeCreator<UK2Node_VariableGet> Creator(*Graph);
			UK2Node_VariableGet* Node = Creator.CreateNode();
			if (OwnerClass)
			{
				Node->VariableReference.SetExternalMember(FName(*VarName), OwnerClass);
			}
			else
			{
				Node->VariableReference.SetSelfMember(FName(*VarName));
			}
			Node->NodePosX = ReadInt(*Request, TEXT("x"), 0);
			Node->NodePosY = ReadInt(*Request, TEXT("y"), 0);
			Creator.Finalize();
			VarNode = Node;
		}
		FString PinErr;
		ApplyPinDefaults(Request.ToSharedRef(), VarNode, PinErr);
		FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
		FillNodeJson(VarNode, Out);
	}
	Out->SetStringField(TEXT("variable"), VarName);
	Out->SetBoolField(TEXT("is_set"), bIsSet);
	return Guard.Finish(Out, true);
}

FString UAnimLocoGaspCoreLibrary::SplitK2Pin(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	FWriteScope Guard(TEXT("AnimLoco.SplitK2Pin"), Request.ToSharedRef());
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UBlueprint* Blueprint = LoadBlueprint(ReadString(*Request, TEXT("blueprint")));
	UEdGraphNode* Node = Blueprint ? FindNode(Blueprint, ReadString(*Request, TEXT("graph")), ReadString(*Request, TEXT("node_id"))) : nullptr;
	const FString PinName = ReadString(*Request, TEXT("pin_name"));
	if (!Node || PinName.IsEmpty())
	{
		Guard.Error = TEXT("blueprint, graph, node_id, and pin_name are required");
		return Guard.Finish(Out, false);
	}
	UEdGraphPin* Pin = nullptr;
	for (UEdGraphPin* Candidate : Node->Pins)
	{
		if (Candidate && Candidate->PinName.ToString().Equals(PinName, ESearchCase::IgnoreCase))
		{
			Pin = Candidate;
			break;
		}
	}
	if (!Pin)
	{
		Guard.Error = FString::Printf(TEXT("pin not found: %s"), *PinName);
		return Guard.Finish(Out, false);
	}
	if (!Guard.bDryRun)
	{
		const UEdGraphSchema_K2* Schema = GetDefault<UEdGraphSchema_K2>();
		if (!Schema->CanSplitStructPin(*Pin))
		{
			Guard.Error = FString::Printf(TEXT("pin cannot be split: %s"), *PinName);
			return Guard.Finish(Out, false);
		}
		Schema->SplitPin(Pin);
		FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
		FillNodeJson(Node, Out);
	}
	Out->SetStringField(TEXT("pin_name"), PinName);
	return Guard.Finish(Out, true);
}

FString UAnimLocoGaspCoreLibrary::AddK2BreakStructNode(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	FWriteScope Guard(TEXT("AnimLoco.AddK2BreakStructNode"), Request.ToSharedRef());
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UBlueprint* Blueprint = LoadBlueprint(ReadString(*Request, TEXT("blueprint")));
	UEdGraph* Graph = Blueprint ? FindGraph(Blueprint, ReadString(*Request, TEXT("graph"))) : nullptr;
	const FString StructPath = ReadString(*Request, TEXT("struct_path"));
	UScriptStruct* StructType = StructPath.IsEmpty() ? nullptr : LoadObject<UScriptStruct>(nullptr, *StructPath);
	if (!Graph || !StructType)
	{
		Guard.Error = FString::Printf(TEXT("graph or UScriptStruct not found: %s"), *StructPath);
		return Guard.Finish(Out, false);
	}
	if (!Guard.bDryRun)
	{
		FGraphNodeCreator<UK2Node_BreakStruct> Creator(*Graph);
		UK2Node_BreakStruct* BreakNode = Creator.CreateNode();
		BreakNode->StructType = StructType;
		BreakNode->bMadeAfterOverridePinRemoval = true;
		BreakNode->NodePosX = ReadInt(*Request, TEXT("x"), 0);
		BreakNode->NodePosY = ReadInt(*Request, TEXT("y"), 0);
		Creator.Finalize();
		FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
		FillNodeJson(BreakNode, Out);
	}
	Out->SetStringField(TEXT("struct_path"), StructPath);
	return Guard.Finish(Out, true);
}

FString UAnimLocoGaspCoreLibrary::ConfigureK2FunctionSignature(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	FWriteScope Guard(TEXT("AnimLoco.ConfigureK2FunctionSignature"), Request.ToSharedRef());
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UBlueprint* Blueprint = LoadBlueprint(ReadString(*Request, TEXT("blueprint")));
	const FString GraphName = ReadString(*Request, TEXT("graph"));
	UEdGraph* Graph = Blueprint ? FindGraph(Blueprint, GraphName) : nullptr;
	if (!Graph)
	{
		Guard.Error = FString::Printf(TEXT("function graph not found: %s"), *GraphName);
		return Guard.Finish(Out, false);
	}
	UK2Node_FunctionEntry* Entry = nullptr;
	for (UEdGraphNode* N : Graph->Nodes)
	{
		if (UK2Node_FunctionEntry* Cand = Cast<UK2Node_FunctionEntry>(N))
		{
			Entry = Cand;
			break;
		}
	}
	if (!Entry)
	{
		Guard.Error = TEXT("UK2Node_FunctionEntry not found in graph");
		return Guard.Finish(Out, false);
	}
	if (!Guard.bDryRun)
	{
		Entry->Modify();
		if (Request->HasField(TEXT("thread_safe")))
		{
			Entry->MetaData.bThreadSafe = ReadBool(*Request, TEXT("thread_safe"), false);
		}
		if (Request->HasField(TEXT("pure")))
		{
			if (ReadBool(*Request, TEXT("pure"), false))
			{
				Entry->AddExtraFlags(FUNC_BlueprintPure);
			}
			else
			{
				Entry->ClearExtraFlags(FUNC_BlueprintPure);
			}
		}
		if (Request->HasField(TEXT("const_function")))
		{
			if (ReadBool(*Request, TEXT("const_function"), false))
			{
				Entry->AddExtraFlags(FUNC_Const);
			}
			else
			{
				Entry->ClearExtraFlags(FUNC_Const);
			}
		}
		const TSharedPtr<FJsonObject>* PinFlags = nullptr;
		const bool bHasPinFlags = Request->TryGetObjectField(TEXT("param_flags"), PinFlags) && PinFlags && PinFlags->IsValid();
		const bool bPruneUnspecified = ReadBool(*Request, TEXT("prune_extra"), false);

		// Deduplicate UserDefinedPins and prune numbered/stale duplicates before ReconstructNode()
		TSet<FName> SeenUserPinNames;
		for (int32 Idx = Entry->UserDefinedPins.Num() - 1; Idx >= 0; --Idx)
		{
			const TSharedPtr<FUserPinInfo>& PinInfo = Entry->UserDefinedPins[Idx];
			if (!PinInfo.IsValid() || PinInfo->PinName.IsNone())
			{
				Entry->UserDefinedPins.RemoveAt(Idx);
				continue;
			}
			const FString PinStr = PinInfo->PinName.ToString();
			bool bShouldPrune = false;
			if (bHasPinFlags)
			{
				const bool bInSpec = (*PinFlags)->HasField(PinStr);
				if (!bInSpec)
				{
					if (bPruneUnspecified)
					{
						bShouldPrune = true;
					}
					else
					{
						// Prune numbered duplicates like Context1, Node1, Context_1 of any specified param
						for (const auto& Pair : (*PinFlags)->Values)
						{
							if (PinStr.StartsWith(Pair.Key) && PinStr.Len() > Pair.Key.Len())
							{
								FString Suffix = PinStr.Mid(Pair.Key.Len());
								if (Suffix.StartsWith(TEXT("_")))
								{
									Suffix.RightChopInline(1);
								}
								if (!Suffix.IsEmpty() && Suffix.IsNumeric())
								{
									bShouldPrune = true;
									break;
								}
							}
						}
					}
				}
			}
			if (bShouldPrune)
			{
				Entry->UserDefinedPins.RemoveAt(Idx);
			}
		}

		// Keep first occurrence if duplicate PinNames exist in UserDefinedPins
		TArray<TSharedPtr<FUserPinInfo>> UniqueUserPins;
		UniqueUserPins.Reserve(Entry->UserDefinedPins.Num());
		for (const TSharedPtr<FUserPinInfo>& PinInfo : Entry->UserDefinedPins)
		{
			if (PinInfo.IsValid() && !SeenUserPinNames.Contains(PinInfo->PinName))
			{
				SeenUserPinNames.Add(PinInfo->PinName);
				UniqueUserPins.Add(PinInfo);
			}
		}
		Entry->UserDefinedPins = MoveTemp(UniqueUserPins);

		if (bHasPinFlags)
		{
			for (TSharedPtr<FUserPinInfo>& PinInfo : Entry->UserDefinedPins)
			{
				if (!PinInfo.IsValid()) continue;
				const TSharedPtr<FJsonObject>* Spec = nullptr;
				if ((*PinFlags)->TryGetObjectField(PinInfo->PinName.ToString(), Spec) && Spec && Spec->IsValid())
				{
					if ((*Spec)->HasField(TEXT("const")))
					{
						PinInfo->PinType.bIsConst = ReadBool(**Spec, TEXT("const"), false);
					}
					if ((*Spec)->HasField(TEXT("reference")))
					{
						PinInfo->PinType.bIsReference = ReadBool(**Spec, TEXT("reference"), false);
					}
				}
			}
		}

		Entry->ReconstructNode();

		// Synchronize Entry->Pins strictly with Entry->UserDefinedPins so stale UFunction
		// parameters (non-const/non-ref from an earlier compile) or duplicate pins never persist.
		UEdGraphPin* AutoWorldCtxPin = Entry->GetAutoWorldContextPin();
		TMap<FName, TSharedPtr<FUserPinInfo>> UserPinByName;
		for (const TSharedPtr<FUserPinInfo>& PinInfo : Entry->UserDefinedPins)
		{
			if (PinInfo.IsValid())
			{
				UserPinByName.Add(PinInfo->PinName, PinInfo);
			}
		}
		TSet<FName> SeenGraphPins;
		for (int32 Idx = Entry->Pins.Num() - 1; Idx >= 0; --Idx)
		{
			UEdGraphPin* Pin = Entry->Pins[Idx];
			if (!Pin)
			{
				Entry->Pins.RemoveAt(Idx);
				continue;
			}
			if (Pin->Direction != EGPD_Output || Pin->PinName == UEdGraphSchema_K2::PN_Then || Pin == AutoWorldCtxPin)
			{
				continue;
			}
			const TSharedPtr<FUserPinInfo>* MatchedInfo = UserPinByName.Find(Pin->PinName);
			if (!MatchedInfo || !(*MatchedInfo).IsValid() || SeenGraphPins.Contains(Pin->PinName))
			{
				Pin->BreakAllPinLinks();
				Entry->Pins.RemoveAt(Idx);
				Pin->MarkAsGarbage();
				continue;
			}
			SeenGraphPins.Add(Pin->PinName);
			Pin->PinType.bIsConst = (*MatchedInfo)->PinType.bIsConst;
			Pin->PinType.bIsReference = (*MatchedInfo)->PinType.bIsReference;
		}
		for (const TSharedPtr<FUserPinInfo>& PinInfo : Entry->UserDefinedPins)
		{
			if (PinInfo.IsValid() && !SeenGraphPins.Contains(PinInfo->PinName))
			{
				Entry->CreatePinFromUserDefinition(PinInfo);
			}
		}

		FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	}
	TArray<TSharedPtr<FJsonValue>> ParamsOut;
	for (const TSharedPtr<FUserPinInfo>& PinInfo : Entry->UserDefinedPins)
	{
		if (!PinInfo.IsValid()) continue;
		TSharedRef<FJsonObject> PObj = MakeShared<FJsonObject>();
		PObj->SetStringField(TEXT("name"), PinInfo->PinName.ToString());
		PObj->SetBoolField(TEXT("const"), PinInfo->PinType.bIsConst);
		PObj->SetBoolField(TEXT("reference"), PinInfo->PinType.bIsReference);
		ParamsOut.Add(MakeShared<FJsonValueObject>(PObj));
	}
	Out->SetStringField(TEXT("graph"), GraphName);
	Out->SetBoolField(TEXT("thread_safe"), Entry->MetaData.bThreadSafe);
	Out->SetNumberField(TEXT("param_count"), ParamsOut.Num());
	Out->SetArrayField(TEXT("params"), ParamsOut);
	return Guard.Finish(Out, true);
}

FString UAnimLocoGaspCoreLibrary::SetAnimNodeTag(const FString& RequestJson)
{
	FString Error;
	const TSharedPtr<FJsonObject> Request = ParseRequest(RequestJson, Error);
	if (!Request.IsValid()) return ErrorJson(Error);
	FWriteScope Guard(TEXT("AnimLoco.SetAnimNodeTag"), Request.ToSharedRef());
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UBlueprint* Blueprint = LoadBlueprint(ReadString(*Request, TEXT("blueprint")));
	UEdGraphNode* Node = Blueprint ? FindNode(Blueprint, ReadString(*Request, TEXT("graph")), ReadString(*Request, TEXT("node_id"))) : nullptr;
	const FString TagStr = ReadString(*Request, TEXT("tag"));
	if (!Node || TagStr.IsEmpty())
	{
		Guard.Error = TEXT("blueprint, graph, node_id, and tag are required");
		return Guard.Finish(Out, false);
	}
	FNameProperty* TagProp = FindFProperty<FNameProperty>(UAnimGraphNode_Base::StaticClass(), TEXT("Tag"));
	if (!TagProp)
	{
		Guard.Error = TEXT("UAnimGraphNode_Base::Tag property not found");
		return Guard.Finish(Out, false);
	}
	if (!Guard.bDryRun)
	{
		Node->Modify();
		Node->PreEditChange(TagProp);
		TagProp->SetPropertyValue_InContainer(Node, FName(*TagStr));
		FPropertyChangedEvent Event(TagProp);
		Node->PostEditChangeProperty(Event);
		FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	}
	Out->SetStringField(TEXT("node"), Node->GetName());
	Out->SetStringField(TEXT("tag"), TagStr);
	return Guard.Finish(Out, true);
}
