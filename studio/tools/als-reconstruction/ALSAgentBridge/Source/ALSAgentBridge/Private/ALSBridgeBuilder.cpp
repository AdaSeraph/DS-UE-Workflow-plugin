#include "ALSBridgeBuilder.h"

#include "ALSBridgeUtils.h"
#include "ALSBridgeWidgets.h"
#include "AnimStateNodeBase.h"
#include "AnimStateTransitionNode.h"
#include "AnimGraphNode_StateMachineBase.h"
#include "AnimationGraphSchema.h"
#include "Animation/AnimBlueprint.h"
#include "Animation/AnimInstance.h"
#include "Animation/AnimLayerInterface.h"
#include "Animation/Skeleton.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "AssetToolsModule.h"
#include "EdGraph/EdGraph.h"
#include "EdGraph/EdGraphNode.h"
#include "EdGraph/EdGraphPin.h"
#include "EdGraph/EdGraphSchema.h"
#include "EdGraphSchema_K2.h"
#include "Engine/Blueprint.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/InheritableComponentHandler.h"
#include "Engine/SCS_Node.h"
#include "Engine/SimpleConstructionScript.h"
#include "Components/ActorComponent.h"
#include "Components/SceneComponent.h"
#include "Factories/AnimBlueprintFactory.h"
#include "IAssetTools.h"
#include "K2Node_AddPinInterface.h"
#include "K2Node_Composite.h"
#include "K2Node_EditablePinBase.h"
#include "K2Node_MacroInstance.h"
#include "Kismet2/BlueprintEditorUtils.h"
#include "Kismet2/CompilerResultsLog.h"
#include "Kismet2/KismetEditorUtilities.h"
#include "KismetCompilerModule.h"
#include "Engine/BlueprintGeneratedClass.h"
#include "Misc/PackageName.h"
#include "UObject/UObjectHash.h"

namespace UE::ALSBridge::Build
{
	namespace
	{
		struct FGraphBuildState
		{
			TMap<FString, UEdGraphNode*> NodesById;
		};

		EEdGraphPinDirection ParseDir(const FString& Dir)
		{
			return Dir == TEXT("out") ? EGPD_Output : EGPD_Input;
		}

		UEdGraphPin* FindPin(UEdGraphNode* Node, const FString& Name, TOptional<EEdGraphPinDirection> Direction)
		{
			for (UEdGraphPin* Pin : Node->Pins)
			{
				if (Pin && Pin->PinName.ToString() == Name && (!Direction.IsSet() || Pin->Direction == Direction.GetValue()))
				{
					return Pin;
				}
			}
			return nullptr;
		}

		void BuildGraphContentsFwd(FALSBridgeResult& Result, UEdGraph* Graph, const TSharedPtr<FJsonObject>& RecipeGraph, const TSharedRef<FJsonObject>& Report);

		/** Imports that must wait until every node of the Blueprint exists (set for the duration of BuildBlueprint). */
		FDeferredImports* GDeferred = nullptr;

		/** Every node built for the current Blueprint, with its recipe and graph state, for the final verification pass. */
		struct FBuiltNode
		{
			UEdGraphNode* Node = nullptr;
			TSharedPtr<FJsonObject> Recipe;
			TSharedPtr<FGraphBuildState> State;
		};
		TArray<FBuiltNode>* GBuiltNodes = nullptr;

		/** False while graphs are still being built (pins/links may appear later); true in the final pass. */
		bool GReportMissing = true;

		/** Nodes created by a graph's schema or a node's PostPlacedNewNode (result/entry nodes). Matched by class, not created. */
		bool IsAutoNodeClass(const UClass* Class)
		{
			static const TSet<FName> AutoClasses = {
				TEXT("AnimGraphNode_Root"), TEXT("AnimGraphNode_StateResult"), TEXT("AnimGraphNode_TransitionResult"),
				TEXT("AnimStateEntryNode"), TEXT("K2Node_FunctionEntry"), TEXT("K2Node_FunctionResult"), TEXT("K2Node_Tunnel"),
				TEXT("AnimGraphNode_CustomTransitionResult"), TEXT("AnimGraphNode_TransitionPoseEvaluator"),
				TEXT("BehaviorTreeGraphNode_Root"),
			};
			for (const UClass* It = Class; It; It = It->GetSuperClass())
			{
				if (AutoClasses.Contains(It->GetFName()))
				{
					return true;
				}
			}
			return false;
		}

		void BuildNestedGraphs(FALSBridgeResult& Result, UEdGraphNode* Node, const TSharedPtr<FJsonObject>& NodeRecipe, const TSharedRef<FJsonObject>& Report)
		{
			TArray<TSharedPtr<FJsonValue>> RecipeGraphs = GetArrayOrEmpty(NodeRecipe, TEXT("graphs"));
			if (Node->IsA<UAnimStateTransitionNode>())
			{
				RecipeGraphs.Append(GetArrayOrEmpty(NodeRecipe, TEXT("inner_graphs")));
			}
			if (!RecipeGraphs.Num())
			{
				return;
			}
			TArray<UEdGraph*> SubGraphs = Node->GetSubGraphs();
			if (const UAnimStateTransitionNode* Transition = Cast<UAnimStateTransitionNode>(Node))
			{
				if (Transition->BoundGraph && Transition->BoundGraph->GetOuter() == Node)
				{
					SubGraphs.AddUnique(Transition->BoundGraph);
				}
			}
			SubGraphs.RemoveAll([](const UEdGraph* G) { return G == nullptr; });
			TSet<UEdGraph*> Used;
			for (const TSharedPtr<FJsonValue>& Value : RecipeGraphs)
			{
				const TSharedPtr<FJsonObject> RecipeGraph = Value->AsObject();
				const FString GraphClass = GetStringOr(RecipeGraph, TEXT("class"));
				UEdGraph* Match = nullptr;
				for (UEdGraph* Candidate : SubGraphs)
				{
					if (!Used.Contains(Candidate) && Candidate->GetClass()->GetPathName() == GraphClass)
					{
						Match = Candidate;
						break;
					}
				}
				if (!Match)
				{
					AddFail(Result, FString::Printf(TEXT("%s: nested graph %s (%s) was not created by the node."), *Node->GetName(), *GetStringOr(RecipeGraph, TEXT("name")), *GraphClass));
					continue;
				}
				Used.Add(Match);
				const FString WantedName = GetStringOr(RecipeGraph, TEXT("name"));
				if (!WantedName.IsEmpty() && Match->GetName() != WantedName)
				{
					FBlueprintEditorUtils::RenameGraph(Match, WantedName);
					if (Match->GetName() != WantedName)
					{
						AddFail(Result, FString::Printf(TEXT("%s: could not rename nested graph to '%s' (got '%s')."), *Node->GetName(), *WantedName, *Match->GetName()));
					}
				}
				BuildGraphContents(Result, Match, RecipeGraph, Report);
			}
		}

		void ApplyPinRecipes(FALSBridgeResult& Result, UEdGraphNode* Node, const TSharedPtr<FJsonObject>& NodeRecipe)
		{
			const UEdGraphSchema* Schema = Node->GetSchema();
			const TArray<TSharedPtr<FJsonValue>>& Pins = GetArrayOrEmpty(NodeRecipe, TEXT("pins"));

			// Split struct pins first (sub-pins only exist after SplitPin on the parent).
			for (const TSharedPtr<FJsonValue>& Value : Pins)
			{
				const TSharedPtr<FJsonObject> P = Value->AsObject();
				const FString Parent = GetStringOr(P, TEXT("parent"));
				if (!Parent.IsEmpty() && !FindPin(Node, GetStringOr(P, TEXT("name")), ParseDir(GetStringOr(P, TEXT("dir")))))
				{
					if (UEdGraphPin* ParentPin = FindPin(Node, Parent, ParseDir(GetStringOr(P, TEXT("dir")))))
					{
						if (ParentPin->SubPins.Num() == 0 && Schema)
						{
							Schema->SplitPin(ParentPin, false);
						}
					}
				}
			}

			// Grow dynamic-pin nodes (sequence, make array, select, commutative operators) until the recipe's pins exist.
			if (IK2Node_AddPinInterface* AddPin = Cast<IK2Node_AddPinInterface>(Node))
			{
				for (int32 Guard = 0; Guard < 64; ++Guard)
				{
					bool bMissing = false;
					for (const TSharedPtr<FJsonValue>& Value : Pins)
					{
						const TSharedPtr<FJsonObject> P = Value->AsObject();
						if (GetStringOr(P, TEXT("parent")).IsEmpty() && !FindPin(Node, GetStringOr(P, TEXT("name")), ParseDir(GetStringOr(P, TEXT("dir")))))
						{
							bMissing = true;
							break;
						}
					}
					if (!bMissing || !AddPin->CanAddPin())
					{
						break;
					}
					AddPin->AddInputPin();
				}
			}

			for (const TSharedPtr<FJsonValue>& Value : Pins)
			{
				const TSharedPtr<FJsonObject> P = Value->AsObject();
				const FString Name = GetStringOr(P, TEXT("name"));
				bool bOrphan = false;
				P->TryGetBoolField(TEXT("orphan"), bOrphan);
				UEdGraphPin* Pin = FindPin(Node, Name, ParseDir(GetStringOr(P, TEXT("dir"))));
				if (!Pin)
				{
					if (bOrphan)
					{
						AddNotAssessed(Result, FString::Printf(TEXT("%s: orphaned pin %s in the recipe was not recreated."), *Node->GetName(), *Name));
					}
					else
					{
						if (GReportMissing)
						{
							AddFail(Result, FString::Printf(TEXT("%s: pin %s (%s) does not exist after construction."), *Node->GetName(), *Name, *GetStringOr(P, TEXT("dir"))));
						}
					}
					continue;
				}
				// Wildcard pins take their type from the recipe (the connection would resolve them the same way).
				const FString TypeText = GetStringOr(P, TEXT("type_text"));
				if (!TypeText.IsEmpty() && Pin->PinType.PinCategory == UEdGraphSchema_K2::PC_Wildcard)
				{
					FEdGraphPinType Type;
					FString Error;
					if (PinTypeFromText(TypeText, Type, Error) && Type.PinCategory != UEdGraphSchema_K2::PC_Wildcard)
					{
						Pin->PinType = Type;
					}
				}
				bool bChanged = false;
				FString Default;
				if (P->TryGetStringField(TEXT("default"), Default) && Pin->DefaultValue != Default)
				{
					Pin->DefaultValue = Default;
					bChanged = true;
				}
				FString DefaultObject;
				if (P->TryGetStringField(TEXT("default_object"), DefaultObject))
				{
					UObject* Object = LoadAssetByPath(DefaultObject);
					if (!Object)
					{
						Object = LoadClassByPath(DefaultObject);
					}
					if (!Object)
					{
						AddFail(Result, FString::Printf(TEXT("%s.%s: default object %s not found."), *Node->GetName(), *Name, *DefaultObject));
					}
					else if (Pin->DefaultObject != Object)
					{
						Pin->DefaultObject = Object;
						bChanged = true;
					}
				}
				FString DefaultText;
				if (P->TryGetStringField(TEXT("default_text"), DefaultText))
				{
					FText Text;
					if (FTextStringHelper::ReadFromBuffer(*DefaultText, Text))
					{
						Pin->DefaultTextValue = Text;
						bChanged = true;
					}
				}
				if (bChanged)
				{
					Node->PinDefaultValueChanged(Pin);
				}
			}
		}

		void ApplyLinks(FALSBridgeResult& Result, FGraphBuildState& State, UEdGraphNode* Node, const TSharedPtr<FJsonObject>& NodeRecipe)
		{
			for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(NodeRecipe, TEXT("pins")))
			{
				const TSharedPtr<FJsonObject> P = Value->AsObject();
				if (GetStringOr(P, TEXT("dir")) != TEXT("out"))
				{
					continue; // every link is listed on both ends; make it once, from the output side
				}
				UEdGraphPin* Pin = FindPin(Node, GetStringOr(P, TEXT("name")), EGPD_Output);
				for (const TSharedPtr<FJsonValue>& LinkValue : GetArrayOrEmpty(P, TEXT("links")))
				{
					const FString Link = LinkValue->AsString();
					FString TargetId, TargetPinName;
					if (!Link.Split(TEXT("."), &TargetId, &TargetPinName, ESearchCase::CaseSensitive, ESearchDir::FromStart))
					{
						AddFail(Result, FString::Printf(TEXT("%s: malformed link '%s'."), *Node->GetName(), *Link));
						continue;
					}
					UEdGraphNode** Target = State.NodesById.Find(TargetId);
					if (!Pin || !Target)
					{
						if (GReportMissing)
						{
							AddFail(Result, FString::Printf(TEXT("%s: link %s -> %s has a missing end."), *Node->GetName(), *GetStringOr(P, TEXT("name")), *Link));
						}
						continue;
					}
					// State-machine transitions are wired by CreateConnections; skip their raw pin links.
					if (Node->IsA<UAnimStateTransitionNode>() || (*Target)->IsA<UAnimStateTransitionNode>())
					{
						continue;
					}
					UEdGraphPin* TargetPin = FindPin(*Target, TargetPinName, EGPD_Input);
					if (!TargetPin)
					{
						if (GReportMissing)
						{
							AddFail(Result, FString::Printf(TEXT("%s: link target pin %s not found."), *Node->GetName(), *Link));
						}
						continue;
					}
					if (!Pin->LinkedTo.Contains(TargetPin))
					{
						Pin->MakeLinkTo(TargetPin);
						Node->PinConnectionListChanged(Pin);
						(*Target)->PinConnectionListChanged(TargetPin);
					}
				}
			}
		}

		/**
		 * Components keep caches of some properties (a static mesh component's KnownStaticMesh, a skinned mesh's known
		 * asset) that the details panel refreshes through PostEditChangeProperty. Imported values get the same notification.
		 */
		void NotifyComponentEdits(UObject* Object, const TSharedPtr<FJsonObject>& ObjectRecipe)
		{
			const TSharedPtr<FJsonObject> Props = GetObjectOrNull(ObjectRecipe, TEXT("props"));
			if (!Object || !Object->IsA<UActorComponent>() || !Props.IsValid())
			{
				return;
			}
			// Other side effects of the notification on values the recipe does not set are undone (5.8 sizes a static mesh
			// component's MaterialSlotsOverlayMaterial to its material slots).
			const FPropertySnapshot BeforeNotify(Object);
			for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : Props->Values)
			{
				FString Name = Pair.Key;
				int32 Bracket;
				if (Name.FindChar(TEXT('['), Bracket))
				{
					Name.LeftInline(Bracket);
				}
				if (FProperty* Property = FindFProperty<FProperty>(Object->GetClass(), *Name))
				{
					FPropertyChangedEvent Event(Property, EPropertyChangeType::ValueSet);
					Object->PostEditChangeProperty(Event);
				}
			}
			BeforeNotify.RestoreUnlisted(Object, Props);
		}

		/** Node position/size from the recipe's layout (see the exporter: behaviour in behavior trees, readability elsewhere). */
		void ApplyLayout(UEdGraphNode* Node, const TSharedPtr<FJsonObject>& NodeRecipe)
		{
			const TSharedPtr<FJsonObject> Layout = GetObjectOrNull(NodeRecipe, TEXT("layout"));
			if (!Layout.IsValid())
			{
				return;
			}
			double Value = 0;
			if (Layout->TryGetNumberField(TEXT("x"), Value)) { Node->NodePosX = static_cast<int32>(Value); }
			if (Layout->TryGetNumberField(TEXT("y"), Value)) { Node->NodePosY = static_cast<int32>(Value); }
			if (Layout->TryGetNumberField(TEXT("w"), Value)) { Node->NodeWidth = static_cast<int32>(Value); }
			if (Layout->TryGetNumberField(TEXT("h"), Value)) { Node->NodeHeight = static_cast<int32>(Value); }
		}

		UEdGraphNode* CreateNode(FALSBridgeResult& Result, UEdGraph* Graph, const TSharedPtr<FJsonObject>& NodeRecipe)
		{
			const FString Id = GetStringOr(NodeRecipe, TEXT("id"));
			const FString ClassPath = GetStringOr(NodeRecipe, TEXT("class"));
			UClass* Class = LoadClassByPath(ClassPath);
			if (!Class || !Class->IsChildOf(UEdGraphNode::StaticClass()))
			{
				AddFail(Result, FString::Printf(TEXT("Graph %s: node %s has unknown node class %s."), *Graph->GetName(), *Id, *ClassPath));
				return nullptr;
			}
			if (StaticFindObjectFast(UObject::StaticClass(), Graph, FName(*Id), EFindObjectFlags::None))
			{
				AddFail(Result, FString::Printf(TEXT("Graph %s: an object named %s already exists."), *Graph->GetName(), *Id));
				return nullptr;
			}
			UEdGraphNode* Node = NewObject<UEdGraphNode>(Graph, Class, FName(*Id), RF_Transactional);
			// Private inner graphs first: the node's properties reference them and its pins are derived from them.
			for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(NodeRecipe, TEXT("inner_graphs")))
			{
				if (Class->IsChildOf(UAnimStateTransitionNode::StaticClass()))
				{
					break; // a transition's (shared) rule graph is its BoundGraph, created by PostPlacedNewNode
				}
				const TSharedPtr<FJsonObject> InnerRecipe = Value->AsObject();
				UClass* InnerClass = LoadClassByPath(GetStringOr(InnerRecipe, TEXT("class")));
				UClass* InnerSchema = LoadClassByPath(GetStringOr(InnerRecipe, TEXT("schema")));
				if (!InnerClass || !InnerSchema)
				{
					AddFail(Result, FString::Printf(TEXT("%s: inner graph class/schema not found."), *Id));
					continue;
				}
				UEdGraph* Inner = FBlueprintEditorUtils::CreateNewGraph(Node, FName(*GetStringOr(InnerRecipe, TEXT("name"))), InnerClass, InnerSchema);
				BuildGraphContentsFwd(Result, Inner, InnerRecipe, MakeShared<FJsonObject>());
			}
			ApplyObjectRecipe(Result, Node, NodeRecipe, Graph->GetName() + TEXT(".") + Id, GDeferred);
			ApplyLayout(Node, NodeRecipe);
			Graph->AddNode(Node, /*bFromUI*/ false, /*bSelectNewNode*/ false);
			Node->CreateNewGuid();
			// PostPlacedNewNode is the editor's "newly placed" path; it can set values a loaded node does not have (5.8 sets
			// a transition's bAllowInertializationForSelfTransitions = true for new nodes only, and the compiler bakes it
			// into the runtime transition). Scalar values it changes that the recipe does not set are put back.
			FPropertySnapshot BeforePlacement(Node);
			// Only scalar values: the placement legitimately creates owned objects and pins (bound graphs, tunnels).
			BeforePlacement.KeepOnly([](const FProperty* Property)
			{
				return Property->IsA<FBoolProperty>() || Property->IsA<FNumericProperty>() || Property->IsA<FEnumProperty>()
					|| Property->IsA<FNameProperty>() || Property->IsA<FStrProperty>();
			});
			Node->PostPlacedNewNode();
			BeforePlacement.RestoreUnlisted(Node, GetObjectOrNull(NodeRecipe, TEXT("props")));
			if (Node->Pins.Num() == 0)
			{
				// Some nodes already reconstruct (allocate pins) in PostPlacedNewNode; allocating again duplicates pins.
				Node->AllocateDefaultPins();
			}
			// PostPlacedNewNode can overwrite recipe values (a linked input pose picks a unique "InPose_N" name);
			// the recipe wins, and pins are rebuilt from the final values.
			if (GetObjectOrNull(NodeRecipe, TEXT("props")).IsValid() && GetObjectOrNull(NodeRecipe, TEXT("props"))->Values.Num())
			{
				FALSBridgeResult Second;
				ImportProperties(Second, Node, GetObjectOrNull(NodeRecipe, TEXT("props")), Graph->GetName() + TEXT(".") + Id, GDeferred);
				Node->ReconstructNode();
			}
			return Node;
		}

		/**
		 * A collapsed graph's node points at the entry/exit tunnels of its bound graph (InputSinkNode/OutputSourceNode) and
		 * derives its pins from them. Its PostPlacedNewNode made fresh tunnels; the recipe's tunnels replaced them when the
		 * bound graph was built, so re-point the node the way the engine does after a paste/undo, then rebuild its pins.
		 */
		void RelinkComposite(UEdGraphNode* Node)
		{
			UK2Node_Composite* Composite = Cast<UK2Node_Composite>(Node);
			if (!Composite || !Composite->BoundGraph)
			{
				return;
			}
			// Same rule as UK2Node_Composite::FixupInputAndOutputSink (protected): the exact-tunnel node that only has
			// outputs is the entry, the one that only has inputs is the exit.
			for (UEdGraphNode* Inner : Composite->BoundGraph->Nodes)
			{
				if (Inner && Inner->GetClass() == UK2Node_Tunnel::StaticClass())
				{
					UK2Node_Tunnel* Tunnel = CastChecked<UK2Node_Tunnel>(Inner);
					if (Tunnel->bCanHaveInputs && !Tunnel->bCanHaveOutputs)
					{
						Composite->OutputSourceNode = Tunnel;
						Tunnel->InputSinkNode = Composite;
					}
					else if (Tunnel->bCanHaveOutputs && !Tunnel->bCanHaveInputs)
					{
						Composite->InputSinkNode = Tunnel;
						Tunnel->OutputSourceNode = Composite;
					}
				}
			}
			Composite->ReconstructNode();
		}

		/**
		 * A macro instance records the type its wildcard pins resolved to when they were linked. The builder types wildcard
		 * pins from the recipe before linking, so the link no longer resolves anything; the recorded type comes from the recipe.
		 */
		void RestoreResolvedWildcardType(FALSBridgeResult& Result, UEdGraphNode* Node, const TSharedPtr<FJsonObject>& NodeRecipe)
		{
			UK2Node_MacroInstance* Macro = Cast<UK2Node_MacroInstance>(Node);
			const TSharedPtr<FJsonObject> Props = GetObjectOrNull(NodeRecipe, TEXT("props"));
			FString Text;
			if (Macro && Props.IsValid() && Props->TryGetStringField(TEXT("ResolvedWildcardType"), Text))
			{
				TSharedRef<FJsonObject> Only = MakeShared<FJsonObject>();
				Only->SetStringField(TEXT("ResolvedWildcardType"), Text);
				ImportProperties(Result, Macro, Only, Node->GetGraph()->GetName() + TEXT(".") + Node->GetName());
			}
		}

		void ApplyUserPins(FALSBridgeResult& Result, UEdGraphNode* Node, const TSharedPtr<FJsonObject>& NodeRecipe)
		{
			UK2Node_EditablePinBase* Editable = Cast<UK2Node_EditablePinBase>(Node);
			if (!Editable)
			{
				return;
			}
			for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(NodeRecipe, TEXT("user_pins")))
			{
				const TSharedPtr<FJsonObject> P = Value->AsObject();
				const FName Name(*GetStringOr(P, TEXT("name")));
				const bool bExists = Editable->UserDefinedPins.ContainsByPredicate([&](const TSharedPtr<FUserPinInfo>& Info) { return Info.IsValid() && Info->PinName == Name; });
				if (bExists)
				{
					continue;
				}
				FEdGraphPinType Type;
				FString Error;
				if (!PinTypeFromText(GetStringOr(P, TEXT("type_text")), Type, Error))
				{
					AddFail(Result, FString::Printf(TEXT("%s: user pin %s type: %s"), *Node->GetName(), *Name.ToString(), *Error));
					continue;
				}
				UEdGraphPin* Pin = Editable->CreateUserDefinedPin(Name, Type, ParseDir(GetStringOr(P, TEXT("dir"))), /*bUseUniqueName*/ false);
				if (!Pin)
				{
					AddFail(Result, FString::Printf(TEXT("%s: could not create user pin %s."), *Node->GetName(), *Name.ToString()));
					continue;
				}
				const FString Default = GetStringOr(P, TEXT("default"));
				if (!Default.IsEmpty())
				{
					Editable->UserDefinedPins.Last()->PinDefaultValue = Default;
					Pin->DefaultValue = Default;
				}
			}
		}
	}

	void BuildGraphContents(FALSBridgeResult& Result, UEdGraph* Graph, const TSharedPtr<FJsonObject>& RecipeGraph, const TSharedRef<FJsonObject>& Report)
	{
		Graph->Modify();
		ImportProperties(Result, Graph, GetObjectOrNull(RecipeGraph, TEXT("props")), Graph->GetName());

		TSharedRef<FGraphBuildState> StatePtr = MakeShared<FGraphBuildState>();
		FGraphBuildState& State = *StatePtr;
		const TArray<TSharedPtr<FJsonValue>>& Nodes = GetArrayOrEmpty(RecipeGraph, TEXT("nodes"));
		TArray<TPair<UEdGraphNode*, TSharedPtr<FJsonObject>>> Built;

		// Match nodes that already exist (schema defaults, nodes created by a parent's PostPlacedNewNode, factory defaults):
		// first by name + class, then auto-created result/entry nodes by class. Everything left over is a default the
		// recipe does not contain, and is removed so the graph holds exactly the recipe.
		TArray<UEdGraphNode*> Existing;
		for (UEdGraphNode* Node : Graph->Nodes)
		{
			if (Node)
			{
				Existing.Add(Node);
			}
		}
		TMap<const FJsonObject*, UEdGraphNode*> Adopted;
		for (const TSharedPtr<FJsonValue>& Value : Nodes)
		{
			const TSharedPtr<FJsonObject> NodeRecipe = Value->AsObject();
			const FString Id = GetStringOr(NodeRecipe, TEXT("id"));
			const FString ClassPath = GetStringOr(NodeRecipe, TEXT("class"));
			// Adopting by name is only safe for schema auto-nodes; a factory-default node keeps non-recipe values
			// (e.g. a default BlueprintUpdateAnimation event's bOverrideFunction) that the recipe would not reset.
			const int32 Index = Existing.IndexOfByPredicate([&](const UEdGraphNode* N) { return N->GetName() == Id && N->GetClass()->GetPathName() == ClassPath && IsAutoNodeClass(N->GetClass()); });
			if (Index != INDEX_NONE)
			{
				Adopted.Add(NodeRecipe.Get(), Existing[Index]);
				Existing.RemoveAt(Index);
			}
		}
		for (const TSharedPtr<FJsonValue>& Value : Nodes)
		{
			const TSharedPtr<FJsonObject> NodeRecipe = Value->AsObject();
			if (Adopted.Contains(NodeRecipe.Get()))
			{
				continue;
			}
			UClass* Class = LoadClassByPath(GetStringOr(NodeRecipe, TEXT("class")));
			if (!Class || !IsAutoNodeClass(Class))
			{
				continue;
			}
			const int32 Index = Existing.IndexOfByPredicate([&](const UEdGraphNode* N) { return N->GetClass() == Class; });
			if (Index != INDEX_NONE)
			{
				Adopted.Add(NodeRecipe.Get(), Existing[Index]);
				Existing.RemoveAt(Index);
			}
		}
		if (Existing.Num())
		{
			UBlueprint* Blueprint = FBlueprintEditorUtils::FindBlueprintForGraph(Graph);
			TArray<TSharedPtr<FJsonValue>> Removed;
			for (UEdGraphNode* Leftover : Existing)
			{
				Removed.Add(MakeShared<FJsonValueString>(Leftover->GetName() + TEXT(" (") + Leftover->GetClass()->GetName() + TEXT(")")));
				FBlueprintEditorUtils::RemoveNode(Blueprint, Leftover, /*bDontRecompile*/ true);
				// Free the name: a removed node stays in its outer until garbage collection.
				Leftover->Rename(*MakeUniqueObjectName(GetTransientPackage(), Leftover->GetClass(), TEXT("ALSR_Removed")).ToString(),
					GetTransientPackage(), REN_DontCreateRedirectors | REN_NonTransactional);
			}
			Report->SetArrayField(Graph->GetPathName() + TEXT(" removed_defaults"), Removed);
		}

		auto AdoptOrCreate = [&](const TSharedPtr<FJsonObject>& NodeRecipe) -> UEdGraphNode*
		{
			const FString Id = GetStringOr(NodeRecipe, TEXT("id"));
			if (UEdGraphNode** Found = Adopted.Find(NodeRecipe.Get()))
			{
				UEdGraphNode* Node = *Found;
				if (Node->GetName() != Id)
				{
					if (StaticFindObjectFast(UObject::StaticClass(), Graph, FName(*Id), EFindObjectFlags::None))
					{
						AddFail(Result, FString::Printf(TEXT("Graph %s: cannot rename %s to %s (name taken)."), *Graph->GetName(), *Node->GetName(), *Id));
					}
					else
					{
						Node->Rename(*Id, nullptr, REN_DontCreateRedirectors | REN_NonTransactional);
					}
				}
				ApplyObjectRecipe(Result, Node, NodeRecipe, Graph->GetName() + TEXT(".") + Id, GDeferred);
				ApplyLayout(Node, NodeRecipe);
				// Default nodes come with default wiring (a new function links entry.then -> result.execute); the recipe
				// provides every link, so start from none.
				Node->BreakAllNodeLinks();
				Node->ReconstructNode();
				return Node;
			}
			return CreateNode(Result, Graph, NodeRecipe);
		};

		// Pass 0: adopted nodes first. Function entry/result nodes carry the parameters and local variables that
		// variable nodes created in pass 1 must resolve when they allocate their pins.
		TSet<const FJsonObject*> Done;
		for (const TSharedPtr<FJsonValue>& Value : Nodes)
		{
			const TSharedPtr<FJsonObject> NodeRecipe = Value->AsObject();
			if (!Adopted.Contains(NodeRecipe.Get()) || GetObjectOrNull(NodeRecipe, TEXT("transition")).IsValid())
			{
				continue;
			}
			UEdGraphNode* Node = AdoptOrCreate(NodeRecipe);
			ApplyUserPins(Result, Node, NodeRecipe);
			Node->ReconstructNode();
			State.NodesById.Add(Node->GetName(), Node);
			Built.Add({Node, NodeRecipe});
			Done.Add(NodeRecipe.Get());
		}

		// Pass 1: every other node except transitions (their ends must exist first).
		for (const TSharedPtr<FJsonValue>& Value : Nodes)
		{
			const TSharedPtr<FJsonObject> NodeRecipe = Value->AsObject();
			if (Done.Contains(NodeRecipe.Get()) || GetObjectOrNull(NodeRecipe, TEXT("transition")).IsValid())
			{
				continue;
			}
			if (UEdGraphNode* Node = AdoptOrCreate(NodeRecipe))
			{
				State.NodesById.Add(Node->GetName(), Node);
				Built.Add({Node, NodeRecipe});
			}
		}
		// Pass 2: transitions.
		for (const TSharedPtr<FJsonValue>& Value : Nodes)
		{
			const TSharedPtr<FJsonObject> NodeRecipe = Value->AsObject();
			const TSharedPtr<FJsonObject> Ends = GetObjectOrNull(NodeRecipe, TEXT("transition"));
			if (!Ends.IsValid())
			{
				continue;
			}
			UEdGraphNode* Node = AdoptOrCreate(NodeRecipe);
			UAnimStateTransitionNode* Transition = Cast<UAnimStateTransitionNode>(Node);
			if (!Transition)
			{
				continue;
			}
			UEdGraphNode** From = State.NodesById.Find(GetStringOr(Ends, TEXT("from")));
			UEdGraphNode** To = State.NodesById.Find(GetStringOr(Ends, TEXT("to")));
			UAnimStateNodeBase* FromState = From ? Cast<UAnimStateNodeBase>(*From) : nullptr;
			UAnimStateNodeBase* ToState = To ? Cast<UAnimStateNodeBase>(*To) : nullptr;
			if (!FromState || !ToState)
			{
				AddFail(Result, FString::Printf(TEXT("Transition %s: endpoint %s -> %s not found."), *Node->GetName(), *GetStringOr(Ends, TEXT("from")), *GetStringOr(Ends, TEXT("to"))));
				continue;
			}
			Transition->CreateConnections(FromState, ToState);
			// A custom-blend transition graph is created by the node when LogicType becomes Custom.
			if (Transition->LogicType == ETransitionLogicType::TLT_Custom && !Transition->GetCustomTransitionGraph())
			{
				FProperty* LogicTypeProperty = FindFProperty<FProperty>(UAnimStateTransitionNode::StaticClass(), GET_MEMBER_NAME_CHECKED(UAnimStateTransitionNode, LogicType));
				FPropertyChangedEvent Event(LogicTypeProperty);
				Transition->PostEditChangeProperty(Event);
			}
			State.NodesById.Add(Node->GetName(), Node);
			Built.Add({Node, NodeRecipe});
		}

		// Shared transition rules / crossfades: the transition whose recipe carries the rule graph owns it; the others
		// in the same share group (same SharedRulesGuid / SharedCrossfadeGuid) use it.
		{
			TMap<FGuid, UAnimStateTransitionNode*> RuleOwners;
			TMap<FGuid, UAnimStateTransitionNode*> CrossfadeOwners;
			for (const TPair<UEdGraphNode*, TSharedPtr<FJsonObject>>& Pair : Built)
			{
				UAnimStateTransitionNode* Transition = Cast<UAnimStateTransitionNode>(Pair.Key);
				if (!Transition)
				{
					continue;
				}
				const bool bOwnsGraph = GetArrayOrEmpty(Pair.Value, TEXT("graphs")).Num() + GetArrayOrEmpty(Pair.Value, TEXT("inner_graphs")).Num() > 0;
				if (Transition->bSharedRules && bOwnsGraph)
				{
					RuleOwners.FindOrAdd(Transition->SharedRulesGuid, Transition);
				}
				if (Transition->bSharedCrossfade)
				{
					CrossfadeOwners.FindOrAdd(Transition->SharedCrossfadeGuid, Transition);
				}
			}
			for (const TPair<UEdGraphNode*, TSharedPtr<FJsonObject>>& Pair : Built)
			{
				UAnimStateTransitionNode* Transition = Cast<UAnimStateTransitionNode>(Pair.Key);
				if (!Transition)
				{
					continue;
				}
				if (Transition->bSharedRules)
				{
					UAnimStateTransitionNode** Owner = RuleOwners.Find(Transition->SharedRulesGuid);
					if (Owner && *Owner != Transition)
					{
						Transition->UseSharedRules(*Owner);
					}
				}
				if (Transition->bSharedCrossfade)
				{
					UAnimStateTransitionNode** Owner = CrossfadeOwners.Find(Transition->SharedCrossfadeGuid);
					if (Owner && *Owner != Transition)
					{
						Transition->UseSharedCrossfade(*Owner);
					}
				}
			}
		}

		for (const TPair<UEdGraphNode*, TSharedPtr<FJsonObject>>& Pair : Built)
		{
			ApplyUserPins(Result, Pair.Key, Pair.Value);
		}
		for (const TPair<UEdGraphNode*, TSharedPtr<FJsonObject>>& Pair : Built)
		{
			BuildNestedGraphs(Result, Pair.Key, Pair.Value, Report);
			RelinkComposite(Pair.Key);
		}
		for (const TPair<UEdGraphNode*, TSharedPtr<FJsonObject>>& Pair : Built)
		{
			ApplyPinRecipes(Result, Pair.Key, Pair.Value);
		}
		for (const TPair<UEdGraphNode*, TSharedPtr<FJsonObject>>& Pair : Built)
		{
			ApplyLinks(Result, State, Pair.Key, Pair.Value);
		}
		for (const TPair<UEdGraphNode*, TSharedPtr<FJsonObject>>& Pair : Built)
		{
			RestoreResolvedWildcardType(Result, Pair.Key, Pair.Value);
		}
		if (GBuiltNodes)
		{
			for (const TPair<UEdGraphNode*, TSharedPtr<FJsonObject>>& Pair : Built)
			{
				GBuiltNodes->Add({Pair.Key, Pair.Value, StatePtr});
			}
		}
		Report->SetNumberField(Graph->GetPathName(), Built.Num());
	}

	/**
	 * Animation layer graphs (AnimationGraphSchema) are added the way the Blueprint editor adds a new animation layer
	 * (AddDomainSpecificGraph; the schema creates the root node). AddFunctionGraph would create a second root and assert.
	 */
	static void AddFunctionOrLayerGraph(UBlueprint* Blueprint, UEdGraph* Graph)
	{
		if (Graph->GetSchema() && Graph->GetSchema()->IsA<UAnimationGraphSchema>())
		{
			FBlueprintEditorUtils::AddDomainSpecificGraph(Blueprint, Graph);
		}
		else
		{
			FBlueprintEditorUtils::AddFunctionGraph<UClass>(Blueprint, Graph, /*bIsUserCreated*/ true, nullptr);
		}
	}

	namespace
	{
		void BuildGraphContentsFwd(FALSBridgeResult& Result, UEdGraph* Graph, const TSharedPtr<FJsonObject>& RecipeGraph, const TSharedRef<FJsonObject>& Report)
		{
			BuildGraphContents(Result, Graph, RecipeGraph, Report);
		}

		/**
		 * A Widget Blueprint identifies each widget variable by a GUID (WidgetVariableNameToGuidMap, mirrored into
		 * GeneratedVariables); other assets reference widget variables through it. The designer mints a new GUID per
		 * widget and the compiler mints deterministic ones when the map is empty, so the recipe's identity is (re)applied
		 * once the widgets exist. Stage says when; the report records any stage that had to change the map.
		 */
		bool ImportWidgetVariableIdentity(FALSBridgeResult& Result, UBlueprint* Blueprint, const TSharedPtr<FJsonObject>& Recipe, const TSharedRef<FJsonObject>& Report, const TCHAR* Stage)
		{
			const TSharedPtr<FJsonObject> Props = GetObjectOrNull(Recipe, TEXT("props"));
			TSharedRef<FJsonObject> Only = MakeShared<FJsonObject>();
			for (const TCHAR* Key : {TEXT("WidgetVariableNameToGuidMap"), TEXT("GeneratedVariables")})
			{
				FString Text;
				if (!Props.IsValid() || !Props->TryGetStringField(Key, Text))
				{
					continue;
				}
				if (const FProperty* Property = FindFProperty<FProperty>(Blueprint->GetClass(), Key))
				{
					FString Current;
					Property->ExportText_InContainer(0, Current, Blueprint, nullptr, Blueprint, PPF_None);
					if (Current != Text)
					{
						Report->SetStringField(FString::Printf(TEXT("widget_identity_reapplied_%s_%s"), Stage, Key), Current.Left(200));
						Only->SetStringField(Key, Text);
					}
				}
			}
			if (Only->Values.Num())
			{
				Blueprint->Modify();
				ImportProperties(Result, Blueprint, Only, Blueprint->GetName() + TEXT(" widget variable identity"));
				return true;
			}
			return false;
		}
	}

	/** Configures a graph's entry/result/tunnel nodes (signature, local variables) without building its body. */
	static void PrepareSignature(FALSBridgeResult& Result, UEdGraph* Graph, const TSharedPtr<FJsonObject>& RecipeGraph)
	{
		for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(RecipeGraph, TEXT("nodes")))
		{
			const TSharedPtr<FJsonObject> NodeRecipe = Value->AsObject();
			const FString ClassName = GetStringOr(NodeRecipe, TEXT("class"));
			if (!ClassName.EndsWith(TEXT(".K2Node_FunctionEntry")) && !ClassName.EndsWith(TEXT(".K2Node_FunctionResult")) && !ClassName.EndsWith(TEXT(".K2Node_Tunnel")))
			{
				continue;
			}
			UClass* Class = LoadClassByPath(ClassName);
			UEdGraphNode* Node = nullptr;
			for (UEdGraphNode* Candidate : Graph->Nodes)
			{
				if (Candidate && Candidate->GetClass() == Class && (Candidate->GetName() == GetStringOr(NodeRecipe, TEXT("id")) || !Node))
				{
					Node = Candidate;
				}
			}
			if (!Node)
			{
				continue; // created later by the graph pass (e.g. a result node the schema did not add)
			}
			const FString Id = GetStringOr(NodeRecipe, TEXT("id"));
			if (Node->GetName() != Id && !StaticFindObjectFast(UObject::StaticClass(), Graph, FName(*Id), EFindObjectFlags::None))
			{
				Node->Rename(*Id, nullptr, REN_DontCreateRedirectors | REN_NonTransactional);
			}
			ApplyObjectRecipe(Result, Node, NodeRecipe, Graph->GetName() + TEXT(".") + Id, GDeferred);
			ApplyUserPins(Result, Node, NodeRecipe);
			Node->ReconstructNode();
		}
	}

	bool CompileBlueprint(FALSBridgeResult& Result, UBlueprint* Blueprint, TArray<FString>& OutMessages)
	{
		FCompilerResultsLog Log;
		Log.SetSourcePath(Blueprint->GetPathName());
		Log.bSilentMode = true;
		FKismetEditorUtilities::CompileBlueprint(Blueprint, EBlueprintCompileOptions::SkipGarbageCollection, &Log);
		for (const TSharedRef<FTokenizedMessage>& Message : Log.Messages)
		{
			const EMessageSeverity::Type Severity = Message->GetSeverity();
			const FString Line = Message->ToText().ToString();
			if (Severity == EMessageSeverity::Error)
			{
				OutMessages.Add(TEXT("error: ") + Line);
				AddFail(Result, TEXT("compile error: ") + Line);
			}
			else if (Severity == EMessageSeverity::Warning || Severity == EMessageSeverity::PerformanceWarning)
			{
				OutMessages.Add(TEXT("warning: ") + Line);
			}
		}
		const bool bOk = Blueprint->Status != BS_Error && Log.NumErrors == 0;
		if (!bOk && Log.NumErrors == 0)
		{
			AddFail(Result, FString::Printf(TEXT("%s compiled with status BS_Error."), *Blueprint->GetPathName()));
		}
		return bOk;
	}

	UBlueprint* BuildBlueprint(FALSBridgeResult& Result, const TSharedPtr<FJsonObject>& Recipe, const TSharedRef<FJsonObject>& Report)
	{
		const TSharedPtr<FJsonObject> Asset = GetObjectOrNull(Recipe, TEXT("asset"));
		const TSharedPtr<FJsonObject> Create = GetObjectOrNull(Recipe, TEXT("create"));
		const FString ObjectPath = GetStringOr(Asset, TEXT("path"));
		const FString PackageName = PackageOf(ObjectPath);
		const FString AssetName = FPackageName::GetShortName(PackageName);
		const FString AssetClass = GetStringOr(Asset, TEXT("class"));
		if (PackageName.IsEmpty() || !PackageName.StartsWith(TEXT("/")))
		{
			AddFail(Result, FString::Printf(TEXT("Recipe asset.path '%s' is not a content path."), *ObjectPath));
			return nullptr;
		}
		UPackage* InMemory = FindPackage(nullptr, *PackageName);
		if (FPackageName::DoesPackageExist(PackageName) || (InMemory && StaticFindObjectFast(UObject::StaticClass(), InMemory, FName(*AssetName), EFindObjectFlags::None, RF_NoFlags, EInternalObjectFlags::Garbage)))
		{
			AddFail(Result, FString::Printf(TEXT("%s already exists; the builder never overwrites (delete it or skip the item)."), *PackageName));
			return nullptr;
		}

		UClass* ParentClass = LoadClassByPath(GetStringOr(Create, TEXT("parent_class")));
		if (!ParentClass)
		{
			AddFail(Result, FString::Printf(TEXT("Parent class %s not found."), *GetStringOr(Create, TEXT("parent_class"))));
			return nullptr;
		}
		IAssetTools& AssetTools = FModuleManager::LoadModuleChecked<FAssetToolsModule>("AssetTools").Get();
		const FString Folder = FPackageName::GetLongPackagePath(PackageName);

		UBlueprint* Blueprint = nullptr;
		if (AssetClass == UAnimBlueprint::StaticClass()->GetPathName())
		{
			const bool bInterface = ParentClass->IsChildOf(UAnimLayerInterface::StaticClass());
			UAnimBlueprintFactory* Factory = bInterface ? NewObject<UAnimLayerInterfaceFactory>() : NewObject<UAnimBlueprintFactory>();
			Factory->ParentClass = ParentClass;
			Factory->BlueprintType = bInterface ? BPTYPE_Interface : BPTYPE_Normal;
			bool bTemplate = false;
			Create->TryGetBoolField(TEXT("is_template"), bTemplate);
			Factory->bTemplate = bTemplate;
			const FString SkeletonPath = GetStringOr(Create, TEXT("target_skeleton"), TEXT("None"));
			if (SkeletonPath != TEXT("None"))
			{
				Factory->TargetSkeleton = Cast<USkeleton>(LoadAssetByPath(SkeletonPath));
				if (!Factory->TargetSkeleton)
				{
					AddFail(Result, FString::Printf(TEXT("Target skeleton %s not found."), *SkeletonPath));
					return nullptr;
				}
			}
			const FString PreviewPath = GetStringOr(Create, TEXT("preview_mesh"), TEXT("None"));
			if (PreviewPath != TEXT("None"))
			{
				Factory->PreviewSkeletalMesh = Cast<USkeletalMesh>(LoadAssetByPath(PreviewPath));
			}
			Blueprint = Cast<UBlueprint>(AssetTools.CreateAsset(AssetName, Folder, UAnimBlueprint::StaticClass(), Factory));
		}
		else
		{
			const FString TypeName = GetStringOr(Create, TEXT("blueprint_type"), TEXT("BPTYPE_Normal"));
			const int64 TypeValue = StaticEnum<EBlueprintType>()->GetValueByNameString(TypeName);
			UPackage* Package = CreatePackage(*PackageName);
			// The Blueprint subclass (EditorUtilityBlueprint, WidgetBlueprint, ...) comes from the recipe; the generated
			// class type is the one the compiler registers for the parent class, as the asset factories do.
			UClass* BlueprintClass = LoadClassByPath(AssetClass);
			UClass* CompilerBlueprintClass = nullptr;
			UClass* GeneratedClassType = nullptr;
			FModuleManager::LoadModuleChecked<IKismetCompilerInterface>("KismetCompiler").GetBlueprintTypesForClass(ParentClass, CompilerBlueprintClass, GeneratedClassType);
			if (!BlueprintClass || !BlueprintClass->IsChildOf(UBlueprint::StaticClass()))
			{
				BlueprintClass = CompilerBlueprintClass ? CompilerBlueprintClass : UBlueprint::StaticClass();
			}
			Blueprint = FKismetEditorUtilities::CreateBlueprint(ParentClass, Package, FName(*AssetName),
				TypeValue == INDEX_NONE ? BPTYPE_Normal : static_cast<EBlueprintType>(TypeValue),
				BlueprintClass, GeneratedClassType ? GeneratedClassType : UBlueprintGeneratedClass::StaticClass());
			if (Blueprint)
			{
				FAssetRegistryModule::AssetCreated(Blueprint);
				Package->MarkPackageDirty();
			}
		}
		if (!Blueprint)
		{
			AddFail(Result, FString::Printf(TEXT("Could not create %s (%s)."), *PackageName, *AssetClass));
			return nullptr;
		}
		return PopulateBlueprint(Result, Blueprint, Recipe, Report);
	}

	UBlueprint* PopulateBlueprint(FALSBridgeResult& Result, UBlueprint* Blueprint, const TSharedPtr<FJsonObject>& Recipe, const TSharedRef<FJsonObject>& Report)
	{
		const FString AssetName = Blueprint->GetName();
		Blueprint->Modify();
		FDeferredImports Deferred;
		GDeferred = &Deferred;
		{
			// Widget variable identity waits for the widgets (ImportWidgetVariableIdentity): imported now, the first
			// structural compile would find GUIDs for widgets that do not exist yet and discard them.
			TSharedPtr<FJsonObject> Props = GetObjectOrNull(Recipe, TEXT("props"));
			if (Props.IsValid() && GetObjectOrNull(Recipe, TEXT("widget_tree")).IsValid())
			{
				Props = MakeShared<FJsonObject>(*Props);
				Props->RemoveField(TEXT("WidgetVariableNameToGuidMap"));
				Props->RemoveField(TEXT("GeneratedVariables"));
			}
			ImportProperties(Result, Blueprint, Props, AssetName, GDeferred);
		}

		// Interfaces first: they create their graphs, which the graph pass then fills.
		for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Recipe, TEXT("interfaces")))
		{
			const TSharedPtr<FJsonObject> Interface = Value->AsObject();
			const FString InterfacePath = GetStringOr(Interface, TEXT("class"));
			UClass* InterfaceClass = LoadClassByPath(InterfacePath);
			if (!InterfaceClass || !FBlueprintEditorUtils::ImplementNewInterface(Blueprint, InterfaceClass->GetClassPathName()))
			{
				AddFail(Result, FString::Printf(TEXT("Could not implement interface %s."), *InterfacePath));
			}
		}

		// Variables.
		for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Recipe, TEXT("variables")))
		{
			const TSharedPtr<FJsonObject> V = Value->AsObject();
			const FName Name(*GetStringOr(V, TEXT("name")));
			FEdGraphPinType Type;
			FString Error;
			if (!PinTypeFromText(GetStringOr(V, TEXT("type_text")), Type, Error))
			{
				AddFail(Result, FString::Printf(TEXT("Variable %s type: %s"), *Name.ToString(), *Error));
				continue;
			}
			if (!FBlueprintEditorUtils::AddMemberVariable(Blueprint, Name, Type, GetStringOr(V, TEXT("default"))))
			{
				AddFail(Result, FString::Printf(TEXT("Could not add variable %s."), *Name.ToString()));
				continue;
			}
			const int32 Index = FBlueprintEditorUtils::FindNewVariableIndex(Blueprint, Name);
			FBPVariableDescription& Desc = Blueprint->NewVariables[Index];
			Desc.PropertyFlags = FCString::Strtoui64(*GetStringOr(V, TEXT("property_flags"), TEXT("0")), nullptr, 10);
			Desc.Category = FText::FromString(GetStringOr(V, TEXT("category"), TEXT("Default")));
			Desc.FriendlyName = GetStringOr(V, TEXT("friendly_name"), Name.ToString());
			Desc.RepNotifyFunc = FName(*GetStringOr(V, TEXT("rep_notify"), TEXT("None")));
			const int64 Condition = StaticEnum<ELifetimeCondition>()->GetValueByNameString(GetStringOr(V, TEXT("replication_condition"), TEXT("COND_None")));
			Desc.ReplicationCondition = Condition == INDEX_NONE ? COND_None : static_cast<ELifetimeCondition>(Condition);
			Desc.MetaDataArray.Reset();
			if (const TSharedPtr<FJsonObject> Meta = GetObjectOrNull(V, TEXT("metadata")))
			{
				for (const TPair<FString, TSharedPtr<FJsonValue>>& Entry : Meta->Values)
				{
					Desc.SetMetaData(FName(*Entry.Key), Entry.Value->AsString());
				}
			}
		}

		// Components of Actor Blueprints (construction script nodes), parents before children.
		if (USimpleConstructionScript* SCS = Blueprint->SimpleConstructionScript)
		{
			TMap<FString, USCS_Node*> ByName;
			const TArray<TSharedPtr<FJsonValue>>& Components = GetArrayOrEmpty(Recipe, TEXT("components"));
			for (const TSharedPtr<FJsonValue>& Value : Components)
			{
				const TSharedPtr<FJsonObject> C = Value->AsObject();
				UClass* ComponentClass = LoadClassByPath(GetStringOr(C, TEXT("class")));
				const FString Variable = GetStringOr(C, TEXT("variable"));
				if (!ComponentClass)
				{
					AddFail(Result, FString::Printf(TEXT("Component %s: class %s not found."), *Variable, *GetStringOr(C, TEXT("class"))));
					continue;
				}
				USCS_Node* SCSNode = SCS->FindSCSNode(FName(*Variable));
				if (!SCSNode || SCSNode->ComponentClass != ComponentClass)
				{
					SCSNode = SCS->CreateNode(ComponentClass, FName(*Variable));
				}
				ByName.Add(Variable, SCSNode);
			}
			// The hierarchy inside this construction script is the recipe's "children"; "parent_component" names a parent
			// that lives outside it (a native component of the parent class, or a node of a parent Blueprint).
			TMap<FString, FString> ParentInThisScript;
			for (const TSharedPtr<FJsonValue>& Value : Components)
			{
				const TSharedPtr<FJsonObject> C = Value->AsObject();
				for (const TSharedPtr<FJsonValue>& ChildValue : GetArrayOrEmpty(C, TEXT("children")))
				{
					ParentInThisScript.Add(ChildValue->AsString(), GetStringOr(C, TEXT("variable")));
				}
			}
			for (const TSharedPtr<FJsonValue>& Value : Components)
			{
				const TSharedPtr<FJsonObject> C = Value->AsObject();
				const FString Variable = GetStringOr(C, TEXT("variable"));
				USCS_Node** SCSNode = ByName.Find(Variable);
				if (!SCSNode)
				{
					continue;
				}
				const FString Parent = GetStringOr(C, TEXT("parent_component"), TEXT("None"));
				bool bNativeParent = false;
				C->TryGetBoolField(TEXT("parent_is_native"), bNativeParent);
				if (const FString* LocalParent = ParentInThisScript.Find(Variable))
				{
					USCS_Node** ParentNode = ByName.Find(*LocalParent);
					if (!ParentNode)
					{
						AddFail(Result, FString::Printf(TEXT("Component %s: parent %s was not built."), *Variable, **LocalParent));
					}
					else if (!(*ParentNode)->GetChildNodes().Contains(*SCSNode))
					{
						if (SCS->GetRootNodes().Contains(*SCSNode))
						{
							SCS->RemoveNode(*SCSNode, /*bValidateSceneRootNodes*/ false);
						}
						(*ParentNode)->AddChildNode(*SCSNode);
					}
				}
				else
				{
					if (!SCS->GetRootNodes().Contains(*SCSNode))
					{
						SCS->AddNode(*SCSNode);
					}
					if (Parent != TEXT("None") && bNativeParent)
					{
						const UObject* ParentCDO = Blueprint->ParentClass->GetDefaultObject();
						const USceneComponent* NativeParent = Cast<USceneComponent>(StaticFindObjectFast(UObject::StaticClass(), const_cast<UObject*>(ParentCDO), FName(*Parent)));
						if (NativeParent)
						{
							(*SCSNode)->SetParent(NativeParent);
						}
						else
						{
							AddFail(Result, FString::Printf(TEXT("Component %s: native parent %s not found on %s."), *Variable, *Parent, *Blueprint->ParentClass->GetName()));
						}
					}
					else if (Parent != TEXT("None"))
					{
						// Parent is a component node of a parent Blueprint (e.g. B_Als_StaticObject's DefaultSceneRoot).
						USCS_Node* InheritedParent = nullptr;
						for (UBlueprintGeneratedClass* Class = Cast<UBlueprintGeneratedClass>(Blueprint->ParentClass); Class && !InheritedParent;
							 Class = Cast<UBlueprintGeneratedClass>(Class->GetSuperClass()))
						{
							if (Class->SimpleConstructionScript && Class->GetName() == GetStringOr(C, TEXT("parent_owner_class")))
							{
								InheritedParent = Class->SimpleConstructionScript->FindSCSNode(FName(*Parent));
							}
						}
						if (InheritedParent)
						{
							(*SCSNode)->SetParent(InheritedParent);
						}
						else
						{
							AddFail(Result, FString::Printf(TEXT("Component %s: inherited parent %s (%s) not found."), *Variable, *Parent, *GetStringOr(C, TEXT("parent_owner_class"))));
						}
					}
				}
				const FString Socket = GetStringOr(C, TEXT("attach_to_name"), TEXT("None"));
				(*SCSNode)->AttachToName = Socket == TEXT("None") ? NAME_None : FName(*Socket);
				ApplyObjectRecipe(Result, (*SCSNode)->ComponentTemplate, GetObjectOrNull(C, TEXT("template")), Blueprint->GetName() + TEXT(".") + GetStringOr(C, TEXT("variable")), GDeferred);
				NotifyComponentEdits((*SCSNode)->ComponentTemplate, GetObjectOrNull(C, TEXT("template")));
			}
		}

		if (USimpleConstructionScript* SCS = Blueprint->SimpleConstructionScript)
		{
			TSet<FString> Wanted;
			for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Recipe, TEXT("components")))
			{
				Wanted.Add(GetStringOr(Value->AsObject(), TEXT("variable")));
			}
			for (USCS_Node* Existing : TArray<USCS_Node*>(SCS->GetAllNodes()))
			{
				if (Existing && !Wanted.Contains(Existing->GetVariableName().ToString()))
				{
					SCS->RemoveNode(Existing);
				}
			}
		}

		// Overrides of components inherited from a parent Blueprint (what the details panel of a child Blueprint edits):
		// the override template is created by the inheritable component handler for the parent's construction-script node.
		const TArray<TSharedPtr<FJsonValue>>& InheritedOverrides = GetArrayOrEmpty(Recipe, TEXT("inherited_component_overrides"));
		if (InheritedOverrides.Num())
		{
			UInheritableComponentHandler* Handler = Blueprint->GetInheritableComponentHandler(/*bCreateIfNecessary*/ true);
			for (const TSharedPtr<FJsonValue>& Value : InheritedOverrides)
			{
				const TSharedPtr<FJsonObject> Override = Value->AsObject();
				FString Variable = GetStringOr(Override, TEXT("template_name"));
				Variable.RemoveFromEnd(TEXT("_GEN_VARIABLE"));
				USCS_Node* Inherited = nullptr;
				for (UBlueprintGeneratedClass* Class = Cast<UBlueprintGeneratedClass>(Blueprint->ParentClass); Class && !Inherited;
					 Class = Cast<UBlueprintGeneratedClass>(Class->GetSuperClass()))
				{
					if (Class->SimpleConstructionScript)
					{
						Inherited = Class->SimpleConstructionScript->FindSCSNode(FName(*Variable));
					}
				}
				UActorComponent* Template = Inherited && Handler ? Handler->CreateOverridenComponentTemplate(FComponentKey(Inherited)) : nullptr;
				if (!Template)
				{
					AddFail(Result, FString::Printf(TEXT("Inherited component %s: no parent construction-script node or override template."), *Variable));
					continue;
				}
				ApplyObjectRecipe(Result, Template, Override, Blueprint->GetName() + TEXT(".") + Variable + TEXT(" (inherited override)"), GDeferred);
				NotifyComponentEdits(Template, Override);
			}
		}

		// Widget Blueprints: the widget hierarchy (widgets, slots, their properties).
		if (const TSharedPtr<FJsonObject> TreeRecipe = GetObjectOrNull(Recipe, TEXT("widget_tree")))
		{
			const FObjectProperty* TreeProperty = FindFProperty<FObjectProperty>(Blueprint->GetClass(), TEXT("WidgetTree"));
			UObject* Tree = TreeProperty ? TreeProperty->GetObjectPropertyValue_InContainer(Blueprint) : nullptr;
			if (!Tree)
			{
				AddFail(Result, TEXT("Recipe has a widget tree but the Blueprint has no WidgetTree object."));
			}
			else
			{
				Widgets::BuildWidgetTree(Result, Tree, TreeRecipe, Blueprint->GetName() + TEXT(".WidgetTree"));
				ImportWidgetVariableIdentity(Result, Blueprint, Recipe, Report, TEXT("after_widget_tree"));
			}
		}

		TArray<FBuiltNode> BuiltNodes;
		GBuiltNodes = &BuiltNodes;
		GReportMissing = false;

		// Graphs.
		auto FindGraph = [](const TArray<TObjectPtr<UEdGraph>>& List, const FString& Name) -> UEdGraph*
		{
			for (UEdGraph* Graph : List)
			{
				if (Graph && Graph->GetName() == Name)
				{
					return Graph;
				}
			}
			return nullptr;
		};
		for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Recipe, TEXT("interfaces")))
		{
			for (const TSharedPtr<FJsonValue>& GraphValue : GetArrayOrEmpty(Value->AsObject(), TEXT("graphs")))
			{
				const TSharedPtr<FJsonObject> RecipeGraph = GraphValue->AsObject();
				UEdGraph* Graph = nullptr;
				for (FBPInterfaceDescription& Desc : Blueprint->ImplementedInterfaces)
				{
					Graph = Graph ? Graph : FindGraph(Desc.Graphs, GetStringOr(RecipeGraph, TEXT("name")));
				}
				if (!Graph)
				{
					AddFail(Result, FString::Printf(TEXT("Interface graph %s was not created by ImplementNewInterface."), *GetStringOr(RecipeGraph, TEXT("name"))));
					continue;
				}
				BuildGraphContents(Result, Graph, RecipeGraph, Report);
			}
		}
		// Signature phase: create every function/macro graph and configure its entry/result nodes, then regenerate the
		// skeleton class so calls to the Blueprint's own functions resolve when the bodies are built.
		TArray<TPair<UEdGraph*, TSharedPtr<FJsonObject>>> Prepared;
		for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Recipe, TEXT("graphs")))
		{
			const TSharedPtr<FJsonObject> RecipeGraph = Value->AsObject();
			const FString Role = GetStringOr(RecipeGraph, TEXT("role"));
			if (Role != TEXT("function") && Role != TEXT("macro"))
			{
				continue;
			}
			const FString Name = GetStringOr(RecipeGraph, TEXT("name"));
			UClass* GraphClass = LoadClassByPath(GetStringOr(RecipeGraph, TEXT("class")));
			UClass* SchemaClass = LoadClassByPath(GetStringOr(RecipeGraph, TEXT("schema")));
			TArray<TObjectPtr<UEdGraph>>& List = Role == TEXT("function") ? Blueprint->FunctionGraphs : Blueprint->MacroGraphs;
			UEdGraph* Graph = FindGraph(List, Name);
			if (!Graph && GraphClass && SchemaClass)
			{
				Graph = FBlueprintEditorUtils::CreateNewGraph(Blueprint, FName(*Name), GraphClass, SchemaClass);
				if (Role == TEXT("function") && Blueprint->ParentClass && Blueprint->ParentClass->FindFunctionByName(FName(*Name)))
				{
					// Override of a parent function (e.g. ReceiveExecuteAI): signature and access come from the parent.
					FBlueprintEditorUtils::AddFunctionGraph<UClass>(Blueprint, Graph, /*bIsUserCreated*/ false, Blueprint->ParentClass);
				}
				else if (Role == TEXT("function"))
				{
					AddFunctionOrLayerGraph(Blueprint, Graph);
				}
				else
				{
					FBlueprintEditorUtils::AddMacroGraph(Blueprint, Graph, /*bIsUserCreated*/ true, nullptr);
				}
			}
			if (Graph)
			{
				PrepareSignature(Result, Graph, RecipeGraph);
			}
		}
		FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);

		for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Recipe, TEXT("graphs")))
		{
			const TSharedPtr<FJsonObject> RecipeGraph = Value->AsObject();
			const FString Name = GetStringOr(RecipeGraph, TEXT("name"));
			const FString Role = GetStringOr(RecipeGraph, TEXT("role"));
			UClass* GraphClass = LoadClassByPath(GetStringOr(RecipeGraph, TEXT("class")));
			UClass* SchemaClass = LoadClassByPath(GetStringOr(RecipeGraph, TEXT("schema")));
			UEdGraph* Graph = nullptr;
			if (Role == TEXT("ubergraph"))
			{
				Graph = FindGraph(Blueprint->UbergraphPages, Name);
				if (!Graph && GraphClass && SchemaClass)
				{
					Graph = FBlueprintEditorUtils::CreateNewGraph(Blueprint, FName(*Name), GraphClass, SchemaClass);
					FBlueprintEditorUtils::AddUbergraphPage(Blueprint, Graph);
				}
			}
			else if (Role == TEXT("function"))
			{
				Graph = FindGraph(Blueprint->FunctionGraphs, Name);
				if (!Graph && GraphClass && SchemaClass)
				{
					Graph = FBlueprintEditorUtils::CreateNewGraph(Blueprint, FName(*Name), GraphClass, SchemaClass);
					AddFunctionOrLayerGraph(Blueprint, Graph);
				}
			}
			else if (Role == TEXT("macro"))
			{
				Graph = FindGraph(Blueprint->MacroGraphs, Name);
				if (!Graph && GraphClass && SchemaClass)
				{
					Graph = FBlueprintEditorUtils::CreateNewGraph(Blueprint, FName(*Name), GraphClass, SchemaClass);
					FBlueprintEditorUtils::AddMacroGraph(Blueprint, Graph, /*bIsUserCreated*/ true, nullptr);
				}
			}
			else
			{
				AddFail(Result, FString::Printf(TEXT("Graph %s: role '%s' is not supported by this builder version."), *Name, *Role));
				continue;
			}
			if (!Graph)
			{
				AddFail(Result, FString::Printf(TEXT("Graph %s (%s) could not be found or created."), *Name, *Role));
				continue;
			}
			BuildGraphContents(Result, Graph, RecipeGraph, Report);
		}

		ApplyDeferredImports(Result, Deferred);
		GDeferred = nullptr;

		// Final pass: regenerate the skeleton class (custom events, functions and variables all exist now), rebuild any
		// node whose recipe pins are still missing, then apply pin defaults and links again and report what remains.
		FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
		GReportMissing = true;
		int32 Reconstructed = 0;
		for (FBuiltNode& Built : BuiltNodes)
		{
			bool bMissing = false;
			for (const TSharedPtr<FJsonValue>& PinValue : GetArrayOrEmpty(Built.Recipe, TEXT("pins")))
			{
				const TSharedPtr<FJsonObject> P = PinValue->AsObject();
				bool bOrphan = false;
				P->TryGetBoolField(TEXT("orphan"), bOrphan);
				if (!bOrphan && !FindPin(Built.Node, GetStringOr(P, TEXT("name")), ParseDir(GetStringOr(P, TEXT("dir")))))
				{
					bMissing = true;
					break;
				}
			}
			if (bMissing)
			{
				Built.Node->ReconstructNode();
				++Reconstructed;
			}
		}
		for (FBuiltNode& Built : BuiltNodes)
		{
			ApplyPinRecipes(Result, Built.Node, Built.Recipe);
		}
		for (FBuiltNode& Built : BuiltNodes)
		{
			ApplyLinks(Result, *Built.State, Built.Node, Built.Recipe);
		}
		for (FBuiltNode& Built : BuiltNodes)
		{
			RestoreResolvedWildcardType(Result, Built.Node, Built.Recipe);
		}
		GBuiltNodes = nullptr;
		Report->SetNumberField(TEXT("nodes_reconstructed_in_final_pass"), Reconstructed);

		FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
		if (GetObjectOrNull(Recipe, TEXT("widget_tree")).IsValid())
		{
			ImportWidgetVariableIdentity(Result, Blueprint, Recipe, Report, TEXT("before_compile"));
		}
		TArray<FString> Messages;
		CompileBlueprint(Result, Blueprint, Messages);
		if (GetObjectOrNull(Recipe, TEXT("widget_tree")).IsValid() && ImportWidgetVariableIdentity(Result, Blueprint, Recipe, Report, TEXT("after_compile")))
		{
			// The generated class carries the variable GUIDs; compile again with the recipe's identity in place.
			CompileBlueprint(Result, Blueprint, Messages);
			if (ImportWidgetVariableIdentity(Result, Blueprint, Recipe, Report, TEXT("after_second_compile")))
			{
				AddFail(Result, TEXT("The compiler replaces the recipe's widget variable GUIDs (see widget_identity_reapplied_* in the report)."));
			}
		}

		// Class defaults and variable defaults live on the CDO; apply them after the class exists.
		bool bResetToArchetype = false;
		if (UClass* Generated = Blueprint->GeneratedClass)
		{
			UObject* CDO = Generated->GetDefaultObject();
			CDO->Modify();
			for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Recipe, TEXT("class_default_subobjects")))
			{
				const TSharedPtr<FJsonObject> Sub = Value->AsObject();
				const FString SubName = GetStringOr(Sub, TEXT("name"));
				UObject* Child = StaticFindObjectFast(UObject::StaticClass(), CDO, FName(*SubName), EFindObjectFlags::None, RF_NoFlags, EInternalObjectFlags::Garbage);
				if (!Child)
				{
					UClass* SubClass = LoadClassByPath(GetStringOr(Sub, TEXT("class")));
					if (!SubClass)
					{
						AddFail(Result, FString::Printf(TEXT("class default subobject %s: class %s not found."), *SubName, *GetStringOr(Sub, TEXT("class"))));
						continue;
					}
					Child = NewObject<UObject>(CDO, SubClass, FName(*SubName), RF_Public | RF_ArchetypeObject | RF_Transactional);
				}
				ApplyObjectRecipe(Result, Child, Sub, AssetName + TEXT(" CDO.") + SubName);
				// The recipe lists every value of this subobject that differs from its archetype (the reference export is a
				// delta). Anything else the target holds came from construction history: a component class override
				// (ComponentClassOverrides) applied after the first compile makes reinstancing copy the native component's
				// values (Camera Settings = None) over the overriding class's defaults. Those are reset to the archetype.
				const TArray<FString> Reset = ResetUnlistedToArchetype(Child, GetObjectOrNull(Sub, TEXT("props")));
				if (Reset.Num())
				{
					bResetToArchetype = true;
					TArray<TSharedPtr<FJsonValue>> Names;
					for (const FString& Name : Reset)
					{
						Names.Add(MakeShared<FJsonValueString>(Name));
					}
					Report->SetArrayField(AssetName + TEXT(" CDO.") + SubName + TEXT(" reset_to_archetype"), Names);
				}
				NotifyComponentEdits(Child, Sub);
			}
			ImportProperties(Result, CDO, GetObjectOrNull(Recipe, TEXT("class_defaults")), AssetName + TEXT(" class defaults"));
			TSharedRef<FJsonObject> VariableDefaults = MakeShared<FJsonObject>();
			for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Recipe, TEXT("variables")))
			{
				const TSharedPtr<FJsonObject> V = Value->AsObject();
				FString Default;
				if (V->TryGetStringField(TEXT("default"), Default))
				{
					VariableDefaults->SetStringField(GetStringOr(V, TEXT("name")), Default);
					FString Exact;
					if (V->TryGetStringField(TEXT("default_exact"), Exact))
					{
						VariableDefaults->SetStringField(GetStringOr(V, TEXT("name")) + TEXT("@exact"), Exact);
					}
				}
			}
			ImportProperties(Result, CDO, VariableDefaults, AssetName + TEXT(" variable defaults"));
			FBlueprintEditorUtils::MarkBlueprintAsModified(Blueprint);
		}
		if (bResetToArchetype)
		{
			// The first compile validated subobjects that still held the history values; the messages kept are the final
			// compile's.
			Messages.Reset();
			CompileBlueprint(Result, Blueprint, Messages);
		}

		TArray<TSharedPtr<FJsonValue>> MessageValues;
		for (const FString& Message : Messages)
		{
			MessageValues.Add(MakeShared<FJsonValueString>(Message));
		}
		Report->SetArrayField(TEXT("compile_messages"), MessageValues);
		Report->SetStringField(TEXT("blueprint"), Blueprint->GetPathName());
		return Blueprint;
	}
}
