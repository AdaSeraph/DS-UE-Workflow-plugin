#include "AnimLocoALSStateMachineLibrary.h"

#include "AnimBuildGraphLibrary.h"
#include "Animation/AnimBlueprint.h"
#include "Animation/AnimSequence.h"
#include "AnimationBlueprintLibrary.h"
#include "AnimGraphNode_StateMachine.h"
#include "AnimGraphNode_LayeredBoneBlend.h"
#include "AnimGraphNode_SequencePlayer.h"
#include "AnimGraphNode_StateResult.h"
#include "AnimStateAliasNode.h"
#include "AnimStateConduitNode.h"
#include "AnimStateNode.h"
#include "AnimStateNodeBase.h"
#include "AnimStateTransitionNode.h"
#include "AnimationStateMachineGraph.h"
#include "AnimationStateMachineSchema.h"
#include "AnimationTransitionGraph.h"
#include "AnimGraphNode_TransitionResult.h"
#include "CoreGlobals.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "Curves/CurveFloat.h"
#include "Curves/CurveVector.h"
#include "Dom/JsonObject.h"
#include "Dom/JsonValue.h"
#include "EdGraph/EdGraph.h"
#include "EdGraph/EdGraphNode.h"
#include "Engine/Blueprint.h"
#include "Editor.h"
#include "Editor/Transactor.h"
#include "FileHelpers.h"
#include "Kismet2/BlueprintEditorUtils.h"
#include "K2Node_CallFunction.h"
#include "K2Node_VariableGet.h"
#include "Kismet/KismetMathLibrary.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Misc/ScopeExit.h"
#include "Misc/PackageName.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "Subsystems/EditorAssetSubsystem.h"
#include "UObject/UObjectGlobals.h"
#include "UObject/UObjectIterator.h"
#include "UObject/UnrealType.h"

namespace
{
	FString ObjectPath(const FString& InPath)
	{
		FString Path = InPath.TrimStartAndEnd();
		if (!Path.Contains(TEXT("."))) Path += TEXT(".") + FPackageName::GetShortName(Path);
		return Path;
	}

	bool IsContentPackageName(const FString& Name)
	{
		return Name.StartsWith(TEXT("/")) && !Name.StartsWith(TEXT("/Script/")) && !Name.StartsWith(TEXT("/Engine/Transient"));
	}

	UAnimBlueprint* LoadAnimBlueprint(const FString& Path)
	{
		return LoadObject<UAnimBlueprint>(nullptr, *ObjectPath(Path));
	}

	UEdGraph* FindGraph(UBlueprint* Blueprint, const FString& Name)
	{
		if (!Blueprint) return nullptr;
		TArray<UEdGraph*> Graphs;
		Blueprint->GetAllGraphs(Graphs);
		for (UEdGraph* Graph : Graphs)
			if (Graph && (Name.IsEmpty() || Graph->GetName().Equals(Name, ESearchCase::IgnoreCase))) return Graph;
		return nullptr;
	}

	UAnimGraphNode_StateMachine* FindStateMachine(UAnimBlueprint* Blueprint, const FString& Name)
	{
		if (!Blueprint) return nullptr;
		TArray<UEdGraph*> Graphs;
		Blueprint->GetAllGraphs(Graphs);
		for (UEdGraph* Graph : Graphs)
		{
			if (!Graph) continue;
			for (UEdGraphNode* Node : Graph->Nodes)
			{
				UAnimGraphNode_StateMachine* Machine = Cast<UAnimGraphNode_StateMachine>(Node);
				if (Machine && Machine->GetStateMachineName().Equals(Name, ESearchCase::IgnoreCase)) return Machine;
			}
		}
		return nullptr;
	}

	UAnimStateNodeBase* FindState(UAnimGraphNode_StateMachine* Machine, const FString& Name)
	{
		if (!Machine || !Machine->EditorStateMachineGraph) return nullptr;
		for (UEdGraphNode* Node : Machine->EditorStateMachineGraph->Nodes)
		{
			UAnimStateNodeBase* State = Cast<UAnimStateNodeBase>(Node);
			if (!State) continue;
			if (State->GetStateName().Equals(Name, ESearchCase::IgnoreCase)
				|| State->GetName().Equals(Name, ESearchCase::IgnoreCase)
				|| State->NodeComment.Equals(Name, ESearchCase::IgnoreCase))
			{
				return State;
			}
		}
		return nullptr;
	}

	TSharedRef<FJsonObject> Result(const FString& Operation, bool bOk = false)
	{
		TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
		Out->SetBoolField(TEXT("ok"), bOk);
		Out->SetStringField(TEXT("operation"), Operation);
		return Out;
	}

	FString SerializeJson(const TSharedRef<FJsonObject>& Object)
	{
		FString Out;
		const TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&Out);
		FJsonSerializer::Serialize(Object, Writer);
		return Out;
	}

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

	bool SetReflectedValue(UObject* Object, const FName PropertyName, const FString& Text)
	{
		if (!Object) return false;
		if (FProperty* Property = Object->GetClass()->FindPropertyByName(PropertyName))
		{
			return Property->ImportText_Direct(*Text, Property->ContainerPtrToValuePtr<void>(Object), Object, PPF_None) != nullptr;
		}
		// AnimGraph nodes expose their FAnimNode_* settings through the nested Node struct.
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

	UEdGraphNode* FindGraphNodeById(UBlueprint* Blueprint, const FString& GraphName, const FString& NodeId)
	{
		if (!Blueprint || NodeId.IsEmpty()) return nullptr;
		if (UObject* Found = UAnimBuildGraphLibrary::FindGraphNode(Blueprint, GraphName, NodeId))
		{
			return Cast<UEdGraphNode>(Found);
		}
		// Accept the editor-visible comment or node title as a convenience for generated specs.
		TArray<UEdGraph*> Graphs;
		Blueprint->GetAllGraphs(Graphs);
		for (UEdGraph* Graph : Graphs)
		{
			if (!Graph || (!GraphName.IsEmpty() && !Graph->GetName().Equals(GraphName, ESearchCase::IgnoreCase))) continue;
			for (UEdGraphNode* Node : Graph->Nodes)
			{
				if (Node && (Node->NodeComment.Equals(NodeId, ESearchCase::IgnoreCase) ||
					Node->GetNodeTitle(ENodeTitleType::ListView).ToString().Equals(NodeId, ESearchCase::IgnoreCase))) return Node;
			}
		}
		return nullptr;
	}

	bool SetPinDefault(UEdGraphNode* Node, const FName PinName, const FString& Text)
	{
		if (!Node) return false;
		UEdGraphPin* Pin = Node->FindPin(PinName, EGPD_MAX);
		if (!Pin) return false;
		Pin->Modify();
		Pin->DefaultValue = Text;
		return true;
	}

	FName NormalizeNodePropertyName(const FString& InName)
	{
		FString Name = InName;
		if (Name.StartsWith(TEXT("Node."), ESearchCase::IgnoreCase)) Name.RightChopInline(5);
		static const TMap<FString, FString> Aliases = {
			{TEXT("bone_to_modify"), TEXT("BoneToModify")}, {TEXT("translation_mode"), TEXT("TranslationMode")},
			{TEXT("translation_space"), TEXT("TranslationSpace")}, {TEXT("rotation_mode"), TEXT("RotationMode")},
			{TEXT("rotation_space"), TEXT("RotationSpace")}, {TEXT("scale_mode"), TEXT("ScaleMode")},
			{TEXT("scale_space"), TEXT("ScaleSpace")}, {TEXT("ik_bone"), TEXT("IKBone")},
			{TEXT("effector_location_space"), TEXT("EffectorLocationSpace")}, {TEXT("effector_target"), TEXT("EffectorTarget")},
			{TEXT("joint_target_location_space"), TEXT("JointTargetLocationSpace")}, {TEXT("joint_target"), TEXT("JointTarget")},
			{TEXT("take_rotation_from_effector_space"), TEXT("bTakeRotationFromEffectorSpace")},
			{TEXT("allow_stretching"), TEXT("bAllowStretching")}, {TEXT("start_stretch_ratio"), TEXT("StartStretchRatio")},
			{TEXT("max_stretch_scale"), TEXT("MaxStretchScale")}, {TEXT("source_bone"), TEXT("SourceBone")},
			{TEXT("target_bone"), TEXT("TargetBone")}, {TEXT("control_space"), TEXT("ControlSpace")},
			{TEXT("slot_name"), TEXT("SlotName")}, {TEXT("group_name"), TEXT("GroupName")},
			{TEXT("curve_name"), TEXT("Curve")}, {TEXT("apply_mode"), TEXT("ApplyMode")},
			{TEXT("alpha"), TEXT("Alpha")}, {TEXT("translation"), TEXT("Translation")},
			{TEXT("rotation"), TEXT("Rotation")}, {TEXT("scale"), TEXT("Scale")},
			{TEXT("copy_translation"), TEXT("bCopyTranslation")}, {TEXT("copy_rotation"), TEXT("bCopyRotation")},
			{TEXT("copy_scale"), TEXT("bCopyScale")}
		};
		const FString Lower = Name.ToLower();
		if (const FString* Alias = Aliases.Find(Lower)) return FName(**Alias);
		return FName(*Name);
	}

	FString JsonImportText(const TSharedPtr<FJsonValue>& Value)
	{
		if (!Value.IsValid()) return FString();
		if (Value->Type != EJson::Object && Value->Type != EJson::Array) return JsonValueText(Value);
		if (Value->Type == EJson::Array)
		{
			const TArray<TSharedPtr<FJsonValue>>& Values = Value->AsArray();
			if (Values.Num() == 3)
			{
				return FString::Printf(TEXT("(X=%s,Y=%s,Z=%s)"), *JsonValueText(Values[0]), *JsonValueText(Values[1]), *JsonValueText(Values[2]));
			}
			return JsonValueText(Value);
		}
		const TSharedPtr<FJsonObject> Object = Value->AsObject();
		if (!Object.IsValid()) return JsonValueText(Value);
		FString Text(TEXT("("));
		bool bFirst = true;
		for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : Object->Values)
		{
			if (!bFirst) Text += TEXT(",");
			bFirst = false;
			FString Key = Pair.Key;
			if (Key.Equals(TEXT("bone_name"), ESearchCase::IgnoreCase)) Key = TEXT("BoneName");
			else if (Key.Equals(TEXT("use_socket"), ESearchCase::IgnoreCase)) Key = TEXT("bUseSocket");
			else if (Key.Equals(TEXT("socket_name"), ESearchCase::IgnoreCase)) Key = TEXT("SocketName");
			Text += Key + TEXT("=") + JsonImportText(Pair.Value);
		}
		Text += TEXT(")");
		return Text;
	}

	TSharedPtr<FJsonObject> Parse(const FString& Text)
	{
		TSharedPtr<FJsonObject> Object;
		const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Text.IsEmpty() ? TEXT("{}") : Text);
		FJsonSerializer::Deserialize(Reader, Object);
		return Object;
	}

	void SetNodeIdentity(UEdGraphNode* Node, const FString& Name, int32 X = 0, int32 Y = 0)
	{
		if (!Node) return;
		Node->Rename(*Name);
		Node->NodeComment = Name;
		Node->NodePosX = X;
		Node->NodePosY = Y;
		Node->SetFlags(RF_Transactional);
	}

	FString Capability(const FString& Operation, const FString& Status, const FString& Target = TEXT(""))
	{
		TSharedRef<FJsonObject> Out = Result(Operation, false);
		Out->SetStringField(TEXT("status"), Status);
		if (!Target.IsEmpty()) Out->SetStringField(TEXT("target"), Target);
		return SerializeJson(Out);
	}

	void ReadCurveSpecs(const TSharedPtr<FJsonObject>& Root, TArray<TSharedPtr<FJsonObject>>& OutSpecs)
	{
		if (!Root.IsValid()) return;
		if (Root->HasTypedField<EJson::Array>(TEXT("curves")))
		{
			for (const TSharedPtr<FJsonValue>& Value : Root->GetArrayField(TEXT("curves")))
			{
				if (Value.IsValid() && Value->Type == EJson::Object) OutSpecs.Add(Value->AsObject());
			}
		}
		else if (Root->HasTypedField<EJson::Array>(TEXT("keys")))
		{
			OutSpecs.Add(Root);
		}
	}

	void ReadCurveKeys(const TSharedPtr<FJsonObject>& Spec, TArray<float>& Times, TArray<float>& FloatValues, TArray<FVector>& VectorValues, bool& bVector)
	{
		bVector = false;
		if (!Spec.IsValid() || !Spec->HasTypedField<EJson::Array>(TEXT("keys"))) return;
		for (const TSharedPtr<FJsonValue>& Value : Spec->GetArrayField(TEXT("keys")))
		{
			if (!Value.IsValid() || Value->Type != EJson::Object) continue;
			const TSharedPtr<FJsonObject> Key = Value->AsObject();
			Times.Add(static_cast<float>(Key->GetNumberField(TEXT("time"))));
			const TSharedPtr<FJsonValue>* Raw = Key->Values.Find(TEXT("value"));
			if (Raw && Raw->IsValid() && (*Raw)->Type == EJson::Array)
			{
				const TArray<TSharedPtr<FJsonValue>> Values = (*Raw)->AsArray();
				if (Values.Num() >= 3)
				{
					bVector = true;
					VectorValues.Add(FVector(static_cast<float>(Values[0]->AsNumber()), static_cast<float>(Values[1]->AsNumber()), static_cast<float>(Values[2]->AsNumber())));
				}
			}
			else if (Raw && Raw->IsValid())
			{
				FloatValues.Add(static_cast<float>((*Raw)->AsNumber()));
			}
		}
	}

	struct FRuleBuildResult
	{
		UEdGraphPin* Output = nullptr;
		int32 NodeCount = 0;
		FString Error;
	};

	FString RuleKind(const TSharedPtr<FJsonObject>& Spec)
	{
		if (!Spec.IsValid()) return TEXT("");
		FString Kind;
		if (Spec->TryGetStringField(TEXT("type"), Kind))
		{
			Kind = Kind.ToLower();
			if (Kind == TEXT("comparison")) return TEXT("compare");
			if (Kind == TEXT("boolean")) return TEXT("bool");
			return Kind;
		}
		if (Spec->TryGetStringField(TEXT("kind"), Kind) || Spec->TryGetStringField(TEXT("op"), Kind)) return Kind.ToLower();
		if (Spec->HasField(TEXT("and"))) return TEXT("and");
		if (Spec->HasField(TEXT("or"))) return TEXT("or");
		if (Spec->HasField(TEXT("not"))) return TEXT("not");
		if (Spec->HasField(TEXT("operator")) || Spec->HasField(TEXT("comparison"))) return TEXT("compare");
		if (Spec->HasField(TEXT("property")) || Spec->HasField(TEXT("variable"))) return TEXT("bool");
		if (Spec->HasField(TEXT("value"))) return TEXT("constant");
		return TEXT("");
	}

	UK2Node_CallFunction* MakeRuleCall(UEdGraph* Graph, const FName FunctionName, int32 X, int32 Y)
	{
		if (!Graph) return nullptr;
		const UFunction* Function = UKismetMathLibrary::StaticClass()->FindFunctionByName(FunctionName);
		if (!Function) return nullptr;
		FGraphNodeCreator<UK2Node_CallFunction> Creator(*Graph);
		UK2Node_CallFunction* Node = Creator.CreateNode();
		Node->SetFromFunction(Function);
		Node->AllocateDefaultPins();
		Node->NodePosX = X;
		Node->NodePosY = Y;
		Creator.Finalize();
		return Node;
	}

	UEdGraphPin* MakeRuleLiteral(UEdGraph* Graph, const TSharedPtr<FJsonValue>& Value, int32 X, int32 Y, int32& NodeCount, const FProperty* ExpectedProperty = nullptr)
	{
		if (!Graph || !Value.IsValid()) return nullptr;
		FName FunctionName;
		FString DefaultValue;
		if (Value->Type == EJson::Boolean)
		{
			FunctionName = GET_FUNCTION_NAME_CHECKED(UKismetSystemLibrary, MakeLiteralBool);
			DefaultValue = Value->AsBool() ? TEXT("true") : TEXT("false");
		}
		else if (Value->Type == EJson::Number && ExpectedProperty && (ExpectedProperty->IsA<FIntProperty>() || ExpectedProperty->IsA<FInt64Property>()))
		{
			FunctionName = GET_FUNCTION_NAME_CHECKED(UKismetSystemLibrary, MakeLiteralInt);
			DefaultValue = LexToString(static_cast<int32>(Value->AsNumber()));
		}
		else if (Value->Type == EJson::Number)
		{
			FunctionName = GET_FUNCTION_NAME_CHECKED(UKismetSystemLibrary, MakeLiteralFloat);
			DefaultValue = LexToString(static_cast<float>(Value->AsNumber()));
		}
		else
		{
			return nullptr;
		}
		const UFunction* Function = UKismetSystemLibrary::StaticClass()->FindFunctionByName(FunctionName);
		if (!Function) return nullptr;
		FGraphNodeCreator<UK2Node_CallFunction> Creator(*Graph);
		UK2Node_CallFunction* Node = Creator.CreateNode();
		Node->SetFromFunction(Function);
		Node->AllocateDefaultPins();
		Node->NodePosX = X;
		Node->NodePosY = Y;
		if (UEdGraphPin* Input = Node->FindPin(TEXT("Value"), EGPD_Input)) Input->DefaultValue = DefaultValue;
		Creator.Finalize();
		++NodeCount;
		return Node->GetReturnValuePin();
	}

	FRuleBuildResult BuildRuleAST(UEdGraph* Graph, UBlueprint* Blueprint, const TSharedPtr<FJsonObject>& Spec, int32 X, int32 Y)
	{
		FRuleBuildResult Result;
		if (!Graph || !Blueprint || !Spec.IsValid())
		{
			Result.Error = TEXT("rule AST node must be an object");
			return Result;
		}
		const FString Kind = RuleKind(Spec);
		if (Kind == TEXT("constant"))
		{
			const TSharedPtr<FJsonValue>* Value = Spec->Values.Find(TEXT("value"));
			Result.Output = MakeRuleLiteral(Graph, Value ? *Value : nullptr, X, Y, Result.NodeCount);
			if (!Result.Output) Result.Error = TEXT("constant rule requires a boolean or numeric value");
			return Result;
		}
		if (Kind == TEXT("bool"))
		{
			FString PropertyName;
			Spec->TryGetStringField(TEXT("property"), PropertyName);
			if (PropertyName.IsEmpty()) Spec->TryGetStringField(TEXT("variable"), PropertyName);
			UClass* Class = Blueprint->GeneratedClass ? Blueprint->GeneratedClass : Blueprint->SkeletonGeneratedClass;
			if ((!Class || !Class->FindPropertyByName(*PropertyName)) && Blueprint->SkeletonGeneratedClass)
			{
				Class = Blueprint->SkeletonGeneratedClass;
			}
			if (PropertyName.IsEmpty() || !Class || !Class->FindPropertyByName(*PropertyName))
			{
				Result.Error = FString::Printf(TEXT("bool rule property not found: %s"), *PropertyName);
				return Result;
			}
			FGraphNodeCreator<UK2Node_VariableGet> Creator(*Graph);
			UK2Node_VariableGet* Getter = Creator.CreateNode();
			Getter->VariableReference.SetSelfMember(*PropertyName);
			Getter->NodePosX = X;
			Getter->NodePosY = Y;
			Creator.Finalize();
			Result.Output = Getter->FindPin(*PropertyName, EGPD_Output);
			Result.NodeCount = 1;
			if (!Result.Output) Result.Error = FString::Printf(TEXT("getter has no output pin: %s"), *PropertyName);
			return Result;
		}
		if (Kind == TEXT("not"))
		{
			TSharedPtr<FJsonObject> Child;
			if (Spec->HasTypedField<EJson::Object>(TEXT("child"))) Child = Spec->GetObjectField(TEXT("child"));
			else if (Spec->HasTypedField<EJson::Object>(TEXT("not"))) Child = Spec->GetObjectField(TEXT("not"));
			FRuleBuildResult Inner = BuildRuleAST(Graph, Blueprint, Child, X - 260, Y);
			if (!Inner.Output) return Inner;
			UK2Node_CallFunction* Node = MakeRuleCall(Graph, GET_FUNCTION_NAME_CHECKED(UKismetMathLibrary, Not_PreBool), X, Y);
			if (!Node) { Inner.Error = TEXT("could not create boolean NOT node"); return Inner; }
			UEdGraphPin* Input = Node->FindPin(TEXT("A"), EGPD_Input);
			if (!Input || !Graph->GetSchema()->TryCreateConnection(Inner.Output, Input)) { Inner.Error = TEXT("could not connect boolean NOT node"); return Inner; }
			Inner.Output = Node->GetReturnValuePin();
			Inner.NodeCount += 1;
			return Inner;
		}
		if (Kind == TEXT("and") || Kind == TEXT("or"))
		{
			TArray<TSharedPtr<FJsonValue>> Values;
			if (Spec->HasTypedField<EJson::Array>(TEXT("children"))) Values = Spec->GetArrayField(TEXT("children"));
			else if (Spec->HasTypedField<EJson::Array>(Kind)) Values = Spec->GetArrayField(Kind);
			if (Values.Num() < 2) { Result.Error = FString::Printf(TEXT("%s rule requires at least two children"), *Kind); return Result; }
			FRuleBuildResult Acc = BuildRuleAST(Graph, Blueprint, Values[0]->AsObject(), X - 260, Y);
			if (!Acc.Output) return Acc;
			for (int32 Index = 1; Index < Values.Num(); ++Index)
			{
				FRuleBuildResult Right = BuildRuleAST(Graph, Blueprint, Values[Index]->AsObject(), X - 260, Y + Index * 150);
				if (!Right.Output) return Right;
				const FName FunctionName = Kind == TEXT("and")
					? GET_FUNCTION_NAME_CHECKED(UKismetMathLibrary, BooleanAND)
					: GET_FUNCTION_NAME_CHECKED(UKismetMathLibrary, BooleanOR);
				UK2Node_CallFunction* Node = MakeRuleCall(Graph, FunctionName, X, Y + Index * 150);
				if (!Node) { Result.Error = TEXT("could not create boolean combine node"); return Result; }
				UEdGraphPin* A = Node->FindPin(TEXT("A"), EGPD_Input);
				UEdGraphPin* B = Node->FindPin(TEXT("B"), EGPD_Input);
				if (!A || !B || !Graph->GetSchema()->TryCreateConnection(Acc.Output, A) || !Graph->GetSchema()->TryCreateConnection(Right.Output, B))
				{
					Result.Error = TEXT("could not connect boolean combine node");
					return Result;
				}
				Acc.Output = Node->GetReturnValuePin();
				Acc.NodeCount += Right.NodeCount + 1;
			}
			return Acc;
		}
		if (Kind == TEXT("compare"))
		{
			FString PropertyName;
			Spec->TryGetStringField(TEXT("property"), PropertyName);
			if (PropertyName.IsEmpty()) Spec->TryGetStringField(TEXT("variable"), PropertyName);
			FString Operator;
			Spec->TryGetStringField(TEXT("operator"), Operator);
			if (Operator.IsEmpty()) Spec->TryGetStringField(TEXT("comparison"), Operator);
			if (Operator.IsEmpty()) Spec->TryGetStringField(TEXT("op"), Operator);
			UClass* Class = Blueprint->GeneratedClass ? Blueprint->GeneratedClass : Blueprint->SkeletonGeneratedClass;
			if ((!Class || !Class->FindPropertyByName(*PropertyName)) && Blueprint->SkeletonGeneratedClass)
			{
				Class = Blueprint->SkeletonGeneratedClass;
			}
			FProperty* Property = Class ? Class->FindPropertyByName(*PropertyName) : nullptr;
			if (!Property || Operator.IsEmpty()) { Result.Error = TEXT("compare rule requires property and operator"); return Result; }
			FName FunctionName;
			if (Property->IsA<FBoolProperty>())
			{
				if (Operator == TEXT("==")) FunctionName = GET_FUNCTION_NAME_CHECKED(UKismetMathLibrary, EqualEqual_BoolBool);
				else if (Operator == TEXT("!=")) FunctionName = GET_FUNCTION_NAME_CHECKED(UKismetMathLibrary, NotEqual_BoolBool);
			}
			else if (Property->IsA<FIntProperty>() || Property->IsA<FInt64Property>())
			{
				if (Operator == TEXT("<")) FunctionName = GET_FUNCTION_NAME_CHECKED(UKismetMathLibrary, Less_IntInt);
				else if (Operator == TEXT("<=")) FunctionName = GET_FUNCTION_NAME_CHECKED(UKismetMathLibrary, LessEqual_IntInt);
				else if (Operator == TEXT(">")) FunctionName = GET_FUNCTION_NAME_CHECKED(UKismetMathLibrary, Greater_IntInt);
				else if (Operator == TEXT(">=")) FunctionName = GET_FUNCTION_NAME_CHECKED(UKismetMathLibrary, GreaterEqual_IntInt);
				else if (Operator == TEXT("==")) FunctionName = GET_FUNCTION_NAME_CHECKED(UKismetMathLibrary, EqualEqual_IntInt);
			}
			else
			{
				if (Operator == TEXT("<")) FunctionName = GET_FUNCTION_NAME_CHECKED(UKismetMathLibrary, Less_DoubleDouble);
				else if (Operator == TEXT("<=")) FunctionName = GET_FUNCTION_NAME_CHECKED(UKismetMathLibrary, LessEqual_DoubleDouble);
				else if (Operator == TEXT(">")) FunctionName = GET_FUNCTION_NAME_CHECKED(UKismetMathLibrary, Greater_DoubleDouble);
				else if (Operator == TEXT(">=")) FunctionName = GET_FUNCTION_NAME_CHECKED(UKismetMathLibrary, GreaterEqual_DoubleDouble);
				else if (Operator == TEXT("==")) FunctionName = GET_FUNCTION_NAME_CHECKED(UKismetMathLibrary, EqualEqual_DoubleDouble);
			}
			if (FunctionName.IsNone()) { Result.Error = FString::Printf(TEXT("unsupported comparison operator or property type: %s %s"), *PropertyName, *Operator); return Result; }
			FGraphNodeCreator<UK2Node_VariableGet> GetterCreator(*Graph);
			UK2Node_VariableGet* Getter = GetterCreator.CreateNode();
			Getter->VariableReference.SetSelfMember(*PropertyName);
			Getter->NodePosX = X - 300;
			Getter->NodePosY = Y;
			GetterCreator.Finalize();
			UEdGraphPin* GetterOutput = Getter->FindPin(*PropertyName, EGPD_Output);
			UK2Node_CallFunction* Compare = MakeRuleCall(Graph, FunctionName, X, Y);
			if (!GetterOutput) { Result.Error = FString::Printf(TEXT("getter has no output pin: %s"), *PropertyName); return Result; }
			if (!Compare) { Result.Error = FString::Printf(TEXT("could not create comparison function node: %s"), *FunctionName.ToString()); return Result; }
			UEdGraphPin* A = Compare->FindPin(TEXT("A"), EGPD_Input);
			UEdGraphPin* B = Compare->FindPin(TEXT("B"), EGPD_Input);
			const TSharedPtr<FJsonValue>* RawValue = Spec->Values.Find(TEXT("value"));
			if (!RawValue || !RawValue->IsValid() || !B)
			{
				Result.Error = FString::Printf(TEXT("compare rule requires a value for: %s"), *PropertyName);
				return Result;
			}
			if ((*RawValue)->Type == EJson::Boolean) B->DefaultValue = (*RawValue)->AsBool() ? TEXT("true") : TEXT("false");
			else if ((*RawValue)->Type == EJson::Number) B->DefaultValue = LexToString((*RawValue)->AsNumber());
			else
			{
				Result.Error = FString::Printf(TEXT("compare rule value must be boolean or numeric: %s"), *PropertyName);
				return Result;
			}
			if (!A || !Graph->GetSchema()->TryCreateConnection(GetterOutput, A))
			{
				Result.Error = TEXT("could not connect compare nodes");
				return Result;
			}
			Result.Output = Compare->GetReturnValuePin();
			Result.NodeCount = 2;
			return Result;
		}
		Result.Error = FString::Printf(TEXT("unsupported rule AST kind: %s"), *Kind);
		return Result;
	}

	UObject* CreateOrUpdateCurveAsset(const FString& PackagePath, const FString& AssetName, const TSharedPtr<FJsonObject>& Spec)
	{
		if (PackagePath.IsEmpty() || AssetName.IsEmpty()) return nullptr;
		const FString PackageName = PackagePath / AssetName;
		const FString AssetPath = PackageName + TEXT(".") + AssetName;
		TArray<float> Times;
		TArray<float> FloatValues;
		TArray<FVector> VectorValues;
		bool bVector = false;
		ReadCurveKeys(Spec, Times, FloatValues, VectorValues, bVector);
		FString Type;
		if (Spec.IsValid()) Spec->TryGetStringField(TEXT("type"), Type);
		bVector = bVector || Type.Equals(TEXT("vector"), ESearchCase::IgnoreCase);
		UCurveBase* Existing = LoadObject<UCurveBase>(nullptr, *AssetPath);
		UCurveBase* Curve = Existing;
		if (!Curve)
		{
			UPackage* Package = CreatePackage(*PackageName);
			Curve = bVector
				? static_cast<UCurveBase*>(NewObject<UCurveVector>(Package, *AssetName, RF_Public | RF_Standalone | RF_Transactional))
				: static_cast<UCurveBase*>(NewObject<UCurveFloat>(Package, *AssetName, RF_Public | RF_Standalone | RF_Transactional));
			if (Curve) FAssetRegistryModule::AssetCreated(Curve);
		}
		if (UCurveFloat* FloatCurve = Cast<UCurveFloat>(Curve))
		{
			FloatCurve->Modify();
			FloatCurve->FloatCurve.Reset();
			for (int32 Index = 0; Index < Times.Num() && Index < FloatValues.Num(); ++Index) FloatCurve->FloatCurve.AddKey(Times[Index], FloatValues[Index]);
		}
		else if (UCurveVector* VectorCurve = Cast<UCurveVector>(Curve))
		{
			VectorCurve->Modify();
			for (FRichCurve& RichCurve : VectorCurve->FloatCurves) RichCurve.Reset();
			for (int32 Index = 0; Index < Times.Num() && Index < VectorValues.Num(); ++Index)
			{
				VectorCurve->FloatCurves[0].AddKey(Times[Index], VectorValues[Index].X);
				VectorCurve->FloatCurves[1].AddKey(Times[Index], VectorValues[Index].Y);
				VectorCurve->FloatCurves[2].AddKey(Times[Index], VectorValues[Index].Z);
			}
		}
		if (Curve)
		{
			Curve->PostEditChange();
			Curve->MarkPackageDirty();
		}
		return Curve;
	}
}

FString UAnimLocoALSStateMachineLibrary::CreateStateMachineToJson(const FString& AnimBlueprintPath, const FString& StateMachineName, int32 PosX, int32 PosY, const FString& GraphName)
{
	TSharedRef<FJsonObject> Out = Result(TEXT("create_state_machine"));
	UAnimBlueprint* Blueprint = LoadAnimBlueprint(AnimBlueprintPath);
	UEdGraph* Graph = FindGraph(Blueprint, GraphName);
	if (!Blueprint || !Graph)
	{
		Out->SetStringField(TEXT("error"), TEXT("AnimBlueprint or graph not found"));
		return SerializeJson(Out);
	}
	Graph->Modify();
	FGraphNodeCreator<UAnimGraphNode_StateMachine> Creator(*Graph);
	UAnimGraphNode_StateMachine* Node = Creator.CreateNode();
	SetNodeIdentity(Node, StateMachineName, PosX, PosY);
	Creator.Finalize();
	if (Node->EditorStateMachineGraph && !StateMachineName.IsEmpty()) Node->EditorStateMachineGraph->Rename(*StateMachineName);
	FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	Out->SetBoolField(TEXT("ok"), true);
	Out->SetStringField(TEXT("state_machine"), Node->GetStateMachineName());
	Out->SetStringField(TEXT("graph"), Graph->GetName());
	Out->SetStringField(TEXT("node_id"), Node->NodeGuid.ToString(EGuidFormats::DigitsWithHyphens));
	return SerializeJson(Out);
}

FString UAnimLocoALSStateMachineLibrary::AddStateOrConduitOrAliasToJson(const FString& AnimBlueprintPath, const FString& StateMachineName, const FString& NodeType, const FString& NodeName, const FString& SpecJson)
{
	TSharedRef<FJsonObject> Out = Result(TEXT("add_state_or_conduit_or_alias"));
	UAnimBlueprint* Blueprint = LoadAnimBlueprint(AnimBlueprintPath);
	UAnimGraphNode_StateMachine* Machine = FindStateMachine(Blueprint, StateMachineName);
	if (!Machine || !Machine->EditorStateMachineGraph)
	{
		Out->SetStringField(TEXT("error"), TEXT("state machine not found"));
		return SerializeJson(Out);
	}
	UEdGraph* Graph = Machine->EditorStateMachineGraph;
	Graph->Modify();
	UEdGraphNode* NewNode = nullptr;
	const FString Kind = NodeType.ToLower();
	if (Kind == TEXT("state"))
	{
		UAnimStateNode* Node = FEdGraphSchemaAction_NewStateNode::SpawnNodeFromTemplate<UAnimStateNode>(Graph, NewObject<UAnimStateNode>(), FVector2f(0.0f, 0.0f), false);
		SetNodeIdentity(Node, NodeName);
		NewNode = Node;
	}
	else if (Kind == TEXT("conduit"))
	{
		UAnimStateConduitNode* Node = FEdGraphSchemaAction_NewStateNode::SpawnNodeFromTemplate<UAnimStateConduitNode>(Graph, NewObject<UAnimStateConduitNode>(), FVector2f(0.0f, 0.0f), false);
		SetNodeIdentity(Node, NodeName);
		NewNode = Node;
	}
	else if (Kind == TEXT("alias") || Kind == TEXT("state_alias"))
	{
		UAnimStateAliasNode* Node = FEdGraphSchemaAction_NewStateNode::SpawnNodeFromTemplate<UAnimStateAliasNode>(Graph, NewObject<UAnimStateAliasNode>(), FVector2f(0.0f, 0.0f), false);
		SetNodeIdentity(Node, NodeName);
		Node->StateAliasName = NodeName;
		if (const TSharedPtr<FJsonObject> Spec = Parse(SpecJson)) Node->bGlobalAlias = Spec->GetBoolField(TEXT("global_alias"));
		NewNode = Node;
	}
	else
	{
		Out->SetStringField(TEXT("error"), TEXT("node_type must be state, conduit, or alias"));
		return SerializeJson(Out);
	}
	FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	Out->SetBoolField(TEXT("ok"), true);
	Out->SetStringField(TEXT("node"), NewNode->GetName());
	Out->SetStringField(TEXT("node_id"), NewNode->NodeGuid.ToString(EGuidFormats::DigitsWithHyphens));
	return SerializeJson(Out);
}

FString UAnimLocoALSStateMachineLibrary::AddStateTransitionAndRuleToJson(const FString& AnimBlueprintPath, const FString& StateMachineName, const FString& SourceState, const FString& DestinationState, const FString& TransitionJson)
{
	TSharedRef<FJsonObject> Out = Result(TEXT("add_state_transition_and_rule"));
	UAnimBlueprint* Blueprint = LoadAnimBlueprint(AnimBlueprintPath);
	UAnimGraphNode_StateMachine* Machine = FindStateMachine(Blueprint, StateMachineName);
	UAnimStateNodeBase* Source = FindState(Machine, SourceState);
	UAnimStateNodeBase* Destination = FindState(Machine, DestinationState);
	if (!Blueprint || !Machine || !Source || !Destination)
	{
		Out->SetStringField(TEXT("error"), TEXT("state machine or source/destination state not found"));
		return SerializeJson(Out);
	}
	UEdGraph* Graph = Machine->EditorStateMachineGraph;
	const FVector2f Location(static_cast<float>((Source->NodePosX + Destination->NodePosX) / 2), static_cast<float>((Source->NodePosY + Destination->NodePosY) / 2));
	UAnimStateTransitionNode* Transition = FEdGraphSchemaAction_NewStateNode::SpawnNodeFromTemplate<UAnimStateTransitionNode>(Graph, NewObject<UAnimStateTransitionNode>(), Location, false);
	Transition->CreateConnections(Source, Destination);
	if (const TSharedPtr<FJsonObject> Spec = Parse(TransitionJson))
	{
		Transition->CrossfadeDuration = static_cast<float>(Spec->GetNumberField(TEXT("crossfade_duration")));
		Transition->PriorityOrder = static_cast<int32>(Spec->GetNumberField(TEXT("priority_order")));
		Transition->Bidirectional = Spec->GetBoolField(TEXT("bidirectional"));
		Transition->bAutomaticRuleBasedOnSequencePlayerInState = Spec->GetBoolField(TEXT("automatic_rule"));
		Transition->AutomaticRuleTriggerTime = static_cast<float>(Spec->GetNumberField(TEXT("automatic_trigger_time")));
		TSharedPtr<FJsonObject> RuleSpec;
		if (Spec->HasTypedField<EJson::Object>(TEXT("rule"))) RuleSpec = Spec->GetObjectField(TEXT("rule"));
		else if (Spec->HasField(TEXT("kind")) || Spec->HasField(TEXT("op")) || Spec->HasField(TEXT("and")) || Spec->HasField(TEXT("or")) || Spec->HasField(TEXT("not"))) RuleSpec = Spec;
		const FString RuleType = RuleKind(RuleSpec);
		if (RuleSpec.IsValid() && RuleType != TEXT("automatic") && RuleType != TEXT("always"))
		{
			UAnimationTransitionGraph* TransitionGraph = Cast<UAnimationTransitionGraph>(Transition->BoundGraph);
			UAnimGraphNode_TransitionResult* ResultNode = TransitionGraph ? TransitionGraph->GetResultNode() : nullptr;
			UEdGraphPin* ResultPin = ResultNode ? ResultNode->FindPin(TEXT("bCanEnterTransition"), EGPD_Input) : nullptr;
			FRuleBuildResult RuleResult = BuildRuleAST(Transition->BoundGraph, Blueprint, RuleSpec, -120, 0);
			if (!RuleResult.Output || !ResultPin || !Transition->BoundGraph->GetSchema()->TryCreateConnection(RuleResult.Output, ResultPin))
			{
				FBlueprintEditorUtils::RemoveNode(Blueprint, Transition, true);
				Out->SetStringField(TEXT("error"), RuleResult.Error.IsEmpty() ? TEXT("could not connect rule AST to bCanEnterTransition") : RuleResult.Error);
				return SerializeJson(Out);
			}
			Out->SetNumberField(TEXT("rule_node_count"), RuleResult.NodeCount);
			Out->SetStringField(TEXT("rule_result_pin"), TEXT("bCanEnterTransition"));
			Out->SetStringField(TEXT("rule_status"), TEXT("composite boolean AST connected to TransitionResult.bCanEnterTransition"));
		}
	}
	FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	Out->SetBoolField(TEXT("ok"), true);
	Out->SetStringField(TEXT("source"), SourceState);
	Out->SetStringField(TEXT("destination"), DestinationState);
	Out->SetStringField(TEXT("node_id"), Transition->NodeGuid.ToString(EGuidFormats::DigitsWithHyphens));
	if (!Out->HasField(TEXT("rule_status"))) Out->SetStringField(TEXT("rule_status"), TEXT("transition graph created without a rule AST"));
	return SerializeJson(Out);
}

FString UAnimLocoALSStateMachineLibrary::PopulateStatePoseGraphToJson(const FString& AnimBlueprintPath, const FString& StateMachineName, const FString& StateName, const FString& PoseGraphJson)
{
	UAnimBlueprint* Blueprint = LoadAnimBlueprint(AnimBlueprintPath);
	UAnimStateNode* State = Cast<UAnimStateNode>(FindState(FindStateMachine(Blueprint, StateMachineName), StateName));
	const TSharedPtr<FJsonObject> Spec = Parse(PoseGraphJson);
	if (!Blueprint || !State || !State->BoundGraph || !Spec.IsValid()) return Capability(TEXT("populate_state_pose_graph"), TEXT("state or bound pose graph not found"));
	const TArray<TSharedPtr<FJsonValue>>* Nodes = nullptr;
	int32 Created = 0;
	if (Spec->TryGetArrayField(TEXT("nodes"), Nodes) && Nodes)
	{
		for (const TSharedPtr<FJsonValue>& Value : *Nodes)
		{
			const TSharedPtr<FJsonObject> NodeSpec = Value->AsObject();
			if (!NodeSpec.IsValid() || !NodeSpec->GetStringField(TEXT("type")).Equals(TEXT("sequence_player"), ESearchCase::IgnoreCase)) continue;
			const FString SequencePath = NodeSpec->GetStringField(TEXT("sequence"));
			UAnimSequence* Sequence = LoadObject<UAnimSequence>(nullptr, *ObjectPath(SequencePath));
			if (!Sequence) continue;
			FGraphNodeCreator<UAnimGraphNode_SequencePlayer> Creator(*State->BoundGraph);
			UAnimGraphNode_SequencePlayer* Player = Creator.CreateNode();
			Player->SetAnimationAsset(Sequence);
			Player->NodePosX = NodeSpec->HasField(TEXT("pos_x")) ? static_cast<int32>(NodeSpec->GetNumberField(TEXT("pos_x"))) : Created * 300;
			Player->NodePosY = NodeSpec->HasField(TEXT("pos_y")) ? static_cast<int32>(NodeSpec->GetNumberField(TEXT("pos_y"))) : 0;
			Creator.Finalize();
			++Created;
		}
	}
	if (Created > 0)
	{
		UAnimGraphNode_StateResult* ResultNode = State->GetResultNodeInsideState();
		if (ResultNode && ResultNode->FindPin(TEXT("Result"), EGPD_Input))
		{
			for (UEdGraphNode* Node : State->BoundGraph->Nodes)
			{
				UAnimGraphNode_SequencePlayer* Player = Cast<UAnimGraphNode_SequencePlayer>(Node);
				if (!Player) continue;
				UEdGraphPin* Pose = Player->FindPin(TEXT("Pose"), EGPD_Output);
				if (Pose && State->BoundGraph->GetSchema()->TryCreateConnection(Pose, ResultNode->FindPin(TEXT("Result"), EGPD_Input))) break;
			}
		}
	}
	FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	TSharedRef<FJsonObject> Out = Result(TEXT("populate_state_pose_graph"), Created > 0);
	Out->SetStringField(TEXT("state"), State->GetStateName());
	Out->SetNumberField(TEXT("sequence_player_count"), Created);
	Out->SetStringField(TEXT("status"), Created > 0 ? TEXT("state pose graph populated") : TEXT("no supported pose nodes supplied"));
	return SerializeJson(Out);
}

FString UAnimLocoALSStateMachineLibrary::ConfigureLayeredBoneBlendToJson(const FString& AnimBlueprintPath, const FString& GraphName, const FString& NodeId, const FString& ConfigJson)
{
	UAnimBlueprint* Blueprint = LoadAnimBlueprint(AnimBlueprintPath);
	UAnimGraphNode_LayeredBoneBlend* Node = Cast<UAnimGraphNode_LayeredBoneBlend>(UAnimBuildGraphLibrary::FindGraphNode(Blueprint, GraphName, NodeId));
	const TSharedPtr<FJsonObject> Spec = Parse(ConfigJson);
	if (!Blueprint || !Node || !Spec.IsValid()) return Capability(TEXT("configure_layered_bone_blend"), TEXT("layered bone blend node or configuration not found"));
	Node->Modify();
	if (Spec->HasField(TEXT("mesh_space_rotation_blend"))) Node->Node.bMeshSpaceRotationBlend = Spec->GetBoolField(TEXT("mesh_space_rotation_blend"));
	if (Spec->HasField(TEXT("root_space_rotation_blend"))) Node->Node.bRootSpaceRotationBlend = Spec->GetBoolField(TEXT("root_space_rotation_blend"));
	if (Spec->HasField(TEXT("mesh_space_scale_blend"))) Node->Node.bMeshSpaceScaleBlend = Spec->GetBoolField(TEXT("mesh_space_scale_blend"));
	if (Spec->HasField(TEXT("blend_root_motion"))) Node->Node.bBlendRootMotionBasedOnRootBone = Spec->GetBoolField(TEXT("blend_root_motion"));
	if (Spec->HasField(TEXT("curve_blend_option")))
	{
		const TSharedPtr<FJsonValue> Option = Spec->TryGetField(TEXT("curve_blend_option"));
		if (Option.IsValid() && Option->Type == EJson::Number) Node->Node.CurveBlendOption = static_cast<ECurveBlendOption::Type>(static_cast<int32>(Option->AsNumber()));
		else if (Option.IsValid() && Option->Type == EJson::String)
		{
			const FString Name = Option->AsString();
			static const TMap<FString, ECurveBlendOption::Type> Names = {
				{TEXT("override"), ECurveBlendOption::Override}, {TEXT("donotoverride"), ECurveBlendOption::DoNotOverride},
				{TEXT("normalizebyweight"), ECurveBlendOption::NormalizeByWeight}, {TEXT("blendbyweight"), ECurveBlendOption::BlendByWeight},
				{TEXT("usebasepose"), ECurveBlendOption::UseBasePose}, {TEXT("usemaxvalue"), ECurveBlendOption::UseMaxValue},
				{TEXT("useminvalue"), ECurveBlendOption::UseMinValue}};
			if (const ECurveBlendOption::Type* Found = Names.Find(Name.ToLower().Replace(TEXT("_"), TEXT("")))) Node->Node.CurveBlendOption = *Found;
		}
	}
	const TArray<TSharedPtr<FJsonValue>>* Layers = nullptr;
	if (Spec->TryGetArrayField(TEXT("layers"), Layers) && Layers)
	{
		for (int32 LayerIndex = 0; LayerIndex < Layers->Num(); ++LayerIndex)
		{
			const TSharedPtr<FJsonObject> Layer = (*Layers)[LayerIndex]->AsObject();
			if (!Layer.IsValid()) continue;
			const int32 Index = Layer->HasField(TEXT("layer_index")) ? static_cast<int32>(Layer->GetNumberField(TEXT("layer_index"))) : LayerIndex;
			while (Node->Node.LayerSetup.Num() <= Index) Node->Node.AddPose();
			FInputBlendPose& Pose = Node->Node.LayerSetup[Index];
			Pose.BranchFilters.Reset();
			const TArray<TSharedPtr<FJsonValue>>* Filters = nullptr;
			if (Layer->TryGetArrayField(TEXT("branch_filters"), Filters) && Filters)
			{
				for (const TSharedPtr<FJsonValue>& FilterValue : *Filters)
				{
					const TSharedPtr<FJsonObject> Filter = FilterValue->AsObject();
					if (!Filter.IsValid() || !Filter->HasField(TEXT("bone_name"))) continue;
					FBranchFilter& Branch = Pose.BranchFilters.AddDefaulted_GetRef();
					Branch.BoneName = FName(*Filter->GetStringField(TEXT("bone_name")));
					Branch.BlendDepth = Filter->HasField(TEXT("blend_depth")) ? static_cast<int32>(Filter->GetNumberField(TEXT("blend_depth"))) : 0;
				}
			}
		}
	}
	Node->ReconstructNode();
	FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	TSharedRef<FJsonObject> Out = Result(TEXT("configure_layered_bone_blend"), true);
	Out->SetStringField(TEXT("node"), Node->GetName());
	Out->SetNumberField(TEXT("layer_count"), Node->Node.LayerSetup.Num());
	Out->SetStringField(TEXT("status"), TEXT("layered bone blend configured"));
	return SerializeJson(Out);
}

FString UAnimLocoALSStateMachineLibrary::ConfigureSkeletalControlAndCurveNodesToJson(const FString& AnimBlueprintPath, const FString& GraphName, const FString& ConfigJson)
{
	UAnimBlueprint* Blueprint = LoadAnimBlueprint(AnimBlueprintPath);
	UEdGraph* Graph = FindGraph(Blueprint, GraphName);
	const TSharedPtr<FJsonObject> Config = Parse(ConfigJson);
	if (!Blueprint || !Graph || !Config.IsValid())
	{
		return Capability(TEXT("configure_skeletal_control_and_curve_nodes"), TEXT("animation graph or configuration not found"), GraphName);
	}

	// The request accepts either {"nodes":[...]} or one node object with node_id/id.
	TArray<TSharedPtr<FJsonObject>> Specs;
	if (Config->HasTypedField<EJson::Array>(TEXT("nodes")))
	{
		for (const TSharedPtr<FJsonValue>& Value : Config->GetArrayField(TEXT("nodes")))
		{
			if (Value.IsValid() && Value->Type == EJson::Object) Specs.Add(Value->AsObject());
		}
	}
	if (Specs.Num() == 0 && (Config->HasField(TEXT("node_id")) || Config->HasField(TEXT("id")) || Config->HasField(TEXT("class"))))
	{
		Specs.Add(Config);
	}
	if (Specs.Num() == 0)
	{
		return Capability(TEXT("configure_skeletal_control_and_curve_nodes"), TEXT("configuration requires a node or nodes array"), GraphName);
	}

	TSharedRef<FJsonObject> Out = Result(TEXT("configure_skeletal_control_and_curve_nodes"));
	TArray<TSharedPtr<FJsonValue>> Reports;
	int32 Configured = 0;
	int32 PropertyCount = 0;
	int32 PinCount = 0;
	TArray<FString> Errors;

	for (const TSharedPtr<FJsonObject>& Spec : Specs)
	{
		if (!Spec.IsValid()) continue;
		FString NodeId;
		Spec->TryGetStringField(TEXT("node_id"), NodeId);
		if (NodeId.IsEmpty()) Spec->TryGetStringField(TEXT("id"), NodeId);
		UEdGraphNode* Node = FindGraphNodeById(Blueprint, GraphName, NodeId);
		if (!Node && Spec->HasField(TEXT("class")))
		{
			FString WantedClass;
			Spec->TryGetStringField(TEXT("class"), WantedClass);
			for (UEdGraphNode* Candidate : Graph->Nodes)
			{
				if (Candidate && (Candidate->GetClass()->GetName().Equals(WantedClass, ESearchCase::IgnoreCase) ||
					Candidate->GetClass()->GetName().Contains(WantedClass, ESearchCase::IgnoreCase)))
				{
					Node = Candidate;
					break;
				}
			}
		}
		if (!Node)
		{
			Errors.Add(FString::Printf(TEXT("node not found: %s"), *NodeId));
			continue;
		}

		TSharedRef<FJsonObject> NodeReport = MakeShared<FJsonObject>();
		NodeReport->SetStringField(TEXT("node_id"), Node->NodeGuid.ToString(EGuidFormats::DigitsWithHyphens));
		NodeReport->SetStringField(TEXT("node"), Node->GetName());
		NodeReport->SetStringField(TEXT("class"), Node->GetClass()->GetName());
		int32 NodeProperties = 0;
		int32 NodePins = 0;
		Node->Modify();

		const TSharedPtr<FJsonObject>* Properties = nullptr;
		if (Spec->TryGetObjectField(TEXT("properties"), Properties) && Properties)
		{
			for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : (*Properties)->Values)
			{
				const FName PropertyName = NormalizeNodePropertyName(Pair.Key);
				if (SetReflectedValue(Node, PropertyName, JsonImportText(Pair.Value)))
				{
					++NodeProperties;
				}
				else
				{
					Errors.Add(FString::Printf(TEXT("%s: property not found or invalid: %s"), *Node->GetName(), *Pair.Key));
				}
			}
		}

		// A LayeredBoneBlend is the one skeletal node whose branch filters are an array of structs.
		// ImportText cannot consume JSON arrays, so materialize this part explicitly.
		if (UAnimGraphNode_LayeredBoneBlend* Layered = Cast<UAnimGraphNode_LayeredBoneBlend>(Node))
		{
			const TSharedPtr<FJsonObject>* LayerConfig = nullptr;
			if (Spec->TryGetObjectField(TEXT("layered_bone_blend"), LayerConfig) && LayerConfig)
			{
				if ((*LayerConfig)->HasField(TEXT("mesh_space_rotation_blend"))) Layered->Node.bMeshSpaceRotationBlend = (*LayerConfig)->GetBoolField(TEXT("mesh_space_rotation_blend"));
				if ((*LayerConfig)->HasField(TEXT("root_space_rotation_blend"))) Layered->Node.bRootSpaceRotationBlend = (*LayerConfig)->GetBoolField(TEXT("root_space_rotation_blend"));
				if ((*LayerConfig)->HasField(TEXT("mesh_space_scale_blend"))) Layered->Node.bMeshSpaceScaleBlend = (*LayerConfig)->GetBoolField(TEXT("mesh_space_scale_blend"));
				if ((*LayerConfig)->HasField(TEXT("blend_root_motion"))) Layered->Node.bBlendRootMotionBasedOnRootBone = (*LayerConfig)->GetBoolField(TEXT("blend_root_motion"));
				const TArray<TSharedPtr<FJsonValue>>* Layers = nullptr;
				if ((*LayerConfig)->TryGetArrayField(TEXT("layers"), Layers) && Layers)
				{
					for (int32 LayerIndex = 0; LayerIndex < Layers->Num(); ++LayerIndex)
					{
						const TSharedPtr<FJsonObject> Layer = (*Layers)[LayerIndex]->AsObject();
						if (!Layer.IsValid()) continue;
						const int32 Index = Layer->HasField(TEXT("layer_index")) ? static_cast<int32>(Layer->GetNumberField(TEXT("layer_index"))) : LayerIndex;
						while (Layered->Node.LayerSetup.Num() <= Index) Layered->Node.AddPose();
						FInputBlendPose& Pose = Layered->Node.LayerSetup[Index];
						Pose.BranchFilters.Reset();
						const TArray<TSharedPtr<FJsonValue>>* Filters = nullptr;
						if (Layer->TryGetArrayField(TEXT("branch_filters"), Filters) && Filters)
						{
							for (const TSharedPtr<FJsonValue>& FilterValue : *Filters)
							{
								const TSharedPtr<FJsonObject> Filter = FilterValue->AsObject();
								if (!Filter.IsValid() || !Filter->HasField(TEXT("bone_name"))) continue;
								FBranchFilter& Branch = Pose.BranchFilters.AddDefaulted_GetRef();
								Branch.BoneName = FName(*Filter->GetStringField(TEXT("bone_name")));
								Branch.BlendDepth = Filter->HasField(TEXT("blend_depth")) ? static_cast<int32>(Filter->GetNumberField(TEXT("blend_depth"))) : 0;
							}
						}
					}
				}
				++NodeProperties;
			}
		}

		const TSharedPtr<FJsonObject>* PinDefaults = nullptr;
		if (!Spec->TryGetObjectField(TEXT("pin_defaults"), PinDefaults) || !PinDefaults) Spec->TryGetObjectField(TEXT("pins"), PinDefaults);
		if (PinDefaults && *PinDefaults)
		{
			for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : (*PinDefaults)->Values)
			{
				if (SetPinDefault(Node, FName(*Pair.Key), JsonImportText(Pair.Value))) ++NodePins;
				else Errors.Add(FString::Printf(TEXT("%s: pin not found: %s"), *Node->GetName(), *Pair.Key));
			}
		}

		const TSharedPtr<FJsonValue>* DynamicValue = Spec->Values.Find(TEXT("always_dynamic_properties"));
		if (DynamicValue && DynamicValue->IsValid() && (*DynamicValue)->Type == EJson::Array)
		{
			TArray<FName> Names;
			for (const TSharedPtr<FJsonValue>& Value : (*DynamicValue)->AsArray()) if (Value.IsValid() && Value->Type == EJson::String) Names.Add(FName(*Value->AsString()));
			if (Names.Num() > 0) UAnimBuildGraphLibrary::SetAlwaysDynamicProperties(Node, Names);
		}
		const bool bReconstruct = !Spec->HasField(TEXT("reconstruct")) || Spec->GetBoolField(TEXT("reconstruct"));
		if (bReconstruct) Node->ReconstructNode();
		++Configured;
		PropertyCount += NodeProperties;
		PinCount += NodePins;
		NodeReport->SetNumberField(TEXT("properties_set"), NodeProperties);
		NodeReport->SetNumberField(TEXT("pins_set"), NodePins);
		Reports.Add(MakeShared<FJsonValueObject>(NodeReport));
	}

	FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	Out->SetBoolField(TEXT("ok"), Configured > 0 && Errors.Num() == 0);
	Out->SetStringField(TEXT("graph"), Graph->GetName());
	Out->SetNumberField(TEXT("configured_nodes"), Configured);
	Out->SetNumberField(TEXT("properties_set"), PropertyCount);
	Out->SetNumberField(TEXT("pins_set"), PinCount);
	Out->SetArrayField(TEXT("nodes"), Reports);
	TArray<TSharedPtr<FJsonValue>> ErrorValues;
	for (const FString& Error : Errors) ErrorValues.Add(MakeShared<FJsonValueString>(Error));
	Out->SetArrayField(TEXT("errors"), ErrorValues);
	return SerializeJson(Out);
}

FString UAnimLocoALSStateMachineLibrary::DuplicateAndAuthorAnimSequenceToJson(const FString& SourceSequencePath, const FString& TargetPath, const FString& RecipeJson)
{
	TSharedRef<FJsonObject> Out = Result(TEXT("duplicate_and_author_anim_sequence"));
	UAnimSequence* Source = LoadObject<UAnimSequence>(nullptr, *ObjectPath(SourceSequencePath));
	if (!Source)
	{
		Out->SetStringField(TEXT("error"), TEXT("source animation sequence not found"));
		return SerializeJson(Out);
	}
	TSet<FString> InitiallyDirtyPackageNames;
	for (TObjectIterator<UPackage> It; It; ++It)
	{
		UPackage* Package = *It;
		if (Package && IsContentPackageName(Package->GetName()) && Package->IsDirty()) InitiallyDirtyPackageNames.Add(Package->GetName());
	}
	const FString TargetObjectPath = ObjectPath(TargetPath);
	const FString TargetPackageName = FPackageName::ObjectPathToPackageName(TargetObjectPath);
	const FString TargetAsset = FPackageName::GetShortName(TargetObjectPath);
	UAnimSequence* Target = LoadObject<UAnimSequence>(nullptr, *TargetObjectPath);
	if (!Target)
	{
		if (GEditor)
		{
			if (UEditorAssetSubsystem* AssetSubsystem = GEditor->GetEditorSubsystem<UEditorAssetSubsystem>())
			{
				// AssetTools calls Modify on the source sequence and skeletal dependencies.
				// Keep those editor-only mutations out of the guarded transaction.
				ITransaction* SavedUndo = GUndo;
				const bool SavedIsTransacting = GIsTransacting;
				GUndo = nullptr;
				GIsTransacting = false;
				if (GEditor->Trans)
				{
					GEditor->Trans->DisableObjectSerialization();
				}
				ON_SCOPE_EXIT
				{
					if (GEditor && GEditor->Trans)
					{
						GEditor->Trans->EnableObjectSerialization();
					}
					GUndo = SavedUndo;
					GIsTransacting = SavedIsTransacting;
				};
				Target = Cast<UAnimSequence>(AssetSubsystem->DuplicateLoadedAsset(Source, TargetObjectPath));
			}
		}
	}
	if (!Target)
	{
		Out->SetStringField(TEXT("error"), TEXT("could not duplicate animation sequence"));
		return SerializeJson(Out);
	}
	Target->Modify();
	const TSharedPtr<FJsonObject> Recipe = Parse(RecipeJson);
	TArray<TSharedPtr<FJsonObject>> Specs;
	ReadCurveSpecs(Recipe, Specs);
	int32 CurveCount = 0;
	for (const TSharedPtr<FJsonObject>& Spec : Specs)
	{
		FString CurveName;
		Spec->TryGetStringField(TEXT("name"), CurveName);
		if (CurveName.IsEmpty()) continue;
		TArray<float> Times;
		TArray<float> FloatValues;
		TArray<FVector> VectorValues;
		bool bVector = false;
		ReadCurveKeys(Spec, Times, FloatValues, VectorValues, bVector);
		FString Type;
		Spec->TryGetStringField(TEXT("type"), Type);
		bVector = bVector || Type.Equals(TEXT("vector"), ESearchCase::IgnoreCase);
		UAnimationBlueprintLibrary::RemoveCurve(Target, *CurveName, false);
		UAnimationBlueprintLibrary::AddCurve(Target, *CurveName, bVector ? ERawCurveTrackTypes::RCT_Vector : ERawCurveTrackTypes::RCT_Float, false);
		if (bVector) UAnimationBlueprintLibrary::AddVectorCurveKeys(Target, *CurveName, Times, VectorValues);
		else UAnimationBlueprintLibrary::AddFloatCurveKeys(Target, *CurveName, Times, FloatValues);
		++CurveCount;
	}
	if (Recipe.IsValid() && Recipe->HasTypedField<EJson::Array>(TEXT("sync_markers")))
	{
		for (const TSharedPtr<FJsonValue>& Value : Recipe->GetArrayField(TEXT("sync_markers")))
		{
			if (Value.IsValid() && Value->Type == EJson::Object)
			{
				const TSharedPtr<FJsonObject> Marker = Value->AsObject();
				const FString Name = Marker->GetStringField(TEXT("name"));
				const FString Track = Marker->GetStringField(TEXT("track"));
				if (!Name.IsEmpty()) UAnimationBlueprintLibrary::AddAnimationSyncMarker(Target, *Name, static_cast<float>(Marker->GetNumberField(TEXT("time"))), *Track);
			}
		}
	}
	bool BoolValue = false;
	if (Recipe.IsValid() && Recipe->TryGetBoolField(TEXT("enable_root_motion"), BoolValue)) Target->bEnableRootMotion = BoolValue;
	if (Recipe.IsValid() && Recipe->TryGetBoolField(TEXT("force_root_lock"), BoolValue)) Target->bForceRootLock = BoolValue;
	Target->PostEditChange();
	Target->MarkPackageDirty();
	// Static duplication must never leave the source sequence or its dependency packages dirty.
	// The guarded-write audit remains authoritative, but restoring the pre-call dirty state here
	// prevents editor-only duplication bookkeeping from leaking into the host project.
	for (TObjectIterator<UPackage> It; It; ++It)
	{
		UPackage* Package = *It;
		if (Package && IsContentPackageName(Package->GetName()) && Package->IsDirty() &&
			!InitiallyDirtyPackageNames.Contains(Package->GetName()) && Package != Target->GetOutermost())
		{
			Package->SetDirtyFlag(false);
		}
	}
	for (const FString& PackageName : InitiallyDirtyPackageNames)
		if (UPackage* Package = FindPackage(nullptr, *PackageName)) Package->SetDirtyFlag(true);
	Out->SetBoolField(TEXT("ok"), true);
	Out->SetStringField(TEXT("target"), Target->GetPathName());
	Out->SetNumberField(TEXT("curve_count"), CurveCount);
	Out->SetStringField(TEXT("package"), TargetPackageName);
	Out->SetStringField(TEXT("asset"), TargetAsset);
	return SerializeJson(Out);
}

FString UAnimLocoALSStateMachineLibrary::CreateOrUpdateCurveAndDatatableToJson(const FString& PackagePath, const FString& AssetName, const FString& CurvesJson, const FString& DataTableJson)
{
	TSharedRef<FJsonObject> Out = Result(TEXT("create_or_update_curve_and_datatable"));
	const TSharedPtr<FJsonObject> Curves = Parse(CurvesJson);
	TArray<TSharedPtr<FJsonObject>> Specs;
	ReadCurveSpecs(Curves, Specs);
	int32 CurveCount = 0;
	for (const TSharedPtr<FJsonObject>& Spec : Specs)
	{
		FString SpecName;
		Spec->TryGetStringField(TEXT("name"), SpecName);
		const FString Name = SpecName.IsEmpty() ? AssetName : SpecName;
		if (CreateOrUpdateCurveAsset(PackagePath, Name, Spec)) ++CurveCount;
	}
	Out->SetBoolField(TEXT("ok"), CurveCount > 0);
	Out->SetNumberField(TEXT("curve_count"), CurveCount);
	if (!DataTableJson.IsEmpty() && DataTableJson != TEXT("{}"))
	{
		Out->SetStringField(TEXT("datatable_status"), TEXT("skipped: provide a registered row_struct path for DataTable authoring"));
	}
	return SerializeJson(Out);
}

FString UAnimLocoALSStateMachineLibrary::DescribeAnimBlueprintToJson(const FString& AnimBlueprintPath)
{
	TSharedRef<FJsonObject> Out = Result(TEXT("describe_anim_blueprint"));
	UAnimBlueprint* Blueprint = LoadAnimBlueprint(AnimBlueprintPath);
	if (!Blueprint)
	{
		Out->SetStringField(TEXT("error"), TEXT("animation blueprint not found"));
		return SerializeJson(Out);
	}
	TArray<UEdGraph*> Graphs;
	Blueprint->GetAllGraphs(Graphs);
	Out->SetBoolField(TEXT("ok"), true);
	Out->SetNumberField(TEXT("graph_count"), Graphs.Num());
	TArray<TSharedPtr<FJsonValue>> Names;
	for (UEdGraph* Graph : Graphs) if (Graph) Names.Add(MakeShared<FJsonValueString>(Graph->GetName()));
	Out->SetArrayField(TEXT("graphs"), Names);
	return SerializeJson(Out);
}

FString UAnimLocoALSStateMachineLibrary::ProbeStateMachineToJson(const FString& AnimBlueprintPath, const FString& StateMachineName)
{
	TSharedRef<FJsonObject> Out = Result(TEXT("probe_state_machine"));
	UAnimGraphNode_StateMachine* Machine = FindStateMachine(LoadAnimBlueprint(AnimBlueprintPath), StateMachineName);
	if (!Machine || !Machine->EditorStateMachineGraph)
	{
		Out->SetStringField(TEXT("error"), TEXT("state machine not found"));
		return SerializeJson(Out);
	}
	Out->SetBoolField(TEXT("ok"), true);
	Out->SetStringField(TEXT("name"), Machine->GetStateMachineName());
	Out->SetNumberField(TEXT("node_count"), Machine->EditorStateMachineGraph->Nodes.Num());
	return SerializeJson(Out);
}

FString UAnimLocoALSStateMachineLibrary::SampleSequenceCurvesToJson(const FString& SequencePath, const FString& CurvePrefix)
{
	UAnimSequenceBase* Sequence = LoadObject<UAnimSequenceBase>(nullptr, *ObjectPath(SequencePath));
	if (!Sequence) return Capability(TEXT("sample_sequence_curves"), TEXT("animation sequence not found"));
	TArray<FName> Names;
	UAnimationBlueprintLibrary::GetAnimationCurveNames(Sequence, ERawCurveTrackTypes::RCT_Float, Names);
	TArray<FString> Requested;
	if (CurvePrefix.StartsWith(TEXT("[")))
	{
		const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(CurvePrefix);
		TSharedPtr<FJsonValue> Parsed;
		if (FJsonSerializer::Deserialize(Reader, Parsed) && Parsed.IsValid() && Parsed->Type == EJson::Array)
		{
			for (const TSharedPtr<FJsonValue>& Item : Parsed->AsArray()) if (Item.IsValid() && Item->Type == EJson::String) Requested.Add(Item->AsString());
		}
	}
	TSharedRef<FJsonObject> Out = Result(TEXT("sample_sequence_curves"), true);
	TArray<TSharedPtr<FJsonValue>> Curves;
	const float Length = Sequence->GetPlayLength();
	const TArray<float> Times = {0.0f, Length * 0.5f, Length};
	for (const FName& Name : Names)
	{
		const FString NameText = Name.ToString();
		const bool bSelected = Requested.Num() > 0
			? Requested.Contains(NameText)
			: (CurvePrefix.IsEmpty() || CurvePrefix == TEXT("[]") || NameText.StartsWith(CurvePrefix, ESearchCase::IgnoreCase));
		if (!bSelected) continue;
		TSharedRef<FJsonObject> Curve = MakeShared<FJsonObject>();
		Curve->SetStringField(TEXT("name"), NameText);
		TArray<TSharedPtr<FJsonValue>> Samples;
		for (const float Time : Times) Samples.Add(MakeShared<FJsonValueNumber>(UAnimationBlueprintLibrary::GetFloatValueAtTime(Sequence, Name, Time)));
		Curve->SetArrayField(TEXT("samples"), Samples);
		Curves.Add(MakeShared<FJsonValueObject>(Curve));
	}
	Out->SetArrayField(TEXT("curves"), Curves);
	Out->SetNumberField(TEXT("curve_count"), Curves.Num());
	Out->SetStringField(TEXT("status"), TEXT("float curves sampled"));
	return SerializeJson(Out);
}
