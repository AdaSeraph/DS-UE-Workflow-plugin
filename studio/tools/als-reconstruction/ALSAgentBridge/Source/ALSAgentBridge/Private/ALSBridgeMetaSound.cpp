#include "ALSBridgeMetaSound.h"

#include "ALSBridgeTypes.h"
#include "ALSBridgeUtils.h"

#include "AssetToolsModule.h"
#include "IAssetTools.h"
#include "Misc/OutputDeviceNull.h"
#include "Misc/PackageName.h"
#include "Metasound.h"
#include "MetasoundAssetManager.h"
#include "MetasoundDocumentInterface.h"
#include "MetasoundEditorSubsystem.h"
#include "MetasoundFactory.h"
#include "MetasoundFrontendDocument.h"
#include "MetasoundFrontendDocumentBuilder.h"
#include "MetasoundFrontendDocumentBuilderRegistry.h"
#include "MetasoundFrontendDocumentModifyDelegates.h"
#include "MetasoundFrontendNodeTemplateRegistry.h"
#include "MetasoundSource.h"
#include "UObject/StrongObjectPtr.h"

namespace UE::ALSBridge::MetaSound
{
	namespace
	{
		/** Collects ImportText errors instead of logging them as warnings nobody reads. */
		class FImportErrors : public FOutputDevice
		{
		public:
			TArray<FString> Lines;
			virtual void Serialize(const TCHAR* V, ELogVerbosity::Type Verbosity, const FName& Category) override
			{
				Lines.Add(V);
			}
		};

		/** A recorded struct value from its recorded UE text (the property-value path; nothing binary). */
		template <typename TStruct>
		bool ImportStruct(FALSBridgeResult& Result, const FString& Text, TStruct& Out, const FString& Context)
		{
			FImportErrors Errors;
			const TCHAR* End = TStruct::StaticStruct()->ImportText(*Text, &Out, nullptr, PPF_None, &Errors, Context);
			if (!End || Errors.Lines.Num())
			{
				AddFail(Result, FString::Printf(TEXT("%s: cannot import %s from '%s'%s%s"), *Context, *TStruct::StaticStruct()->GetName(),
					*Text.Left(200), Errors.Lines.Num() ? TEXT(": ") : TEXT(""), Errors.Lines.Num() ? *Errors.Lines[0] : TEXT("")));
				return false;
			}
			return true;
		}

		FGuid GuidField(const TSharedPtr<FJsonObject>& Json, const FString& Field)
		{
			FGuid Guid;
			FGuid::Parse(GetStringOr(Json, Field), Guid);
			return Guid;
		}

		FName NameField(const TSharedPtr<FJsonObject>& Json, const FString& Field)
		{
			return FName(*GetStringOr(Json, Field));
		}

		TArray<FName> NameArray(const TSharedPtr<FJsonObject>& Json, const FString& Field)
		{
			TArray<FName> Out;
			for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Json, Field))
			{
				Out.Add(FName(*Value->AsString()));
			}
			return Out;
		}
	}

	bool IsMetaSoundClass(const UClass* Class)
	{
		return Class && Class->ImplementsInterface(UMetaSoundDocumentInterface::StaticClass());
	}

	UObject* BuildMetaSound(FALSBridgeResult& Result, const TSharedPtr<FJsonObject>& Recipe, const TSharedRef<FJsonObject>& Report)
	{
		using namespace Metasound::Frontend;

		const TSharedPtr<FJsonObject> AssetInfo = GetObjectOrNull(Recipe, TEXT("asset"));
		const FString ObjectPath = GetStringOr(AssetInfo, TEXT("path"));
		UClass* Class = LoadClassByPath(GetStringOr(AssetInfo, TEXT("class")));
		const TSharedPtr<FJsonObject> Spec = GetObjectOrNull(Recipe, TEXT("metasound"));
		if (!IsMetaSoundClass(Class) || !Spec.IsValid())
		{
			AddFail(Result, ObjectPath + TEXT(": not a MetaSound recipe (class or \"metasound\" section missing)."));
			return nullptr;
		}
		const FString PackageName = PackageOf(ObjectPath);
		if (FindPackage(nullptr, *PackageName) || FPackageName::DoesPackageExist(PackageName))
		{
			AddFail(Result, ObjectPath + TEXT(": asset already exists; create mode does not overwrite."));
			return nullptr;
		}

		// 1. The asset, created the way the editor's "New MetaSound Source / Patch" creates it.
		UFactory* Factory = Class->IsChildOf(UMetaSoundSource::StaticClass())
			? static_cast<UFactory*>(NewObject<UMetaSoundSourceFactory>())
			: static_cast<UFactory*>(NewObject<UMetaSoundFactory>());
		TStrongObjectPtr<UFactory> FactoryRef(Factory);
		IAssetTools& AssetTools = FModuleManager::LoadModuleChecked<FAssetToolsModule>(TEXT("AssetTools")).Get();
		UObject* Asset = AssetTools.CreateAsset(FPackageName::GetShortName(PackageName), FPackageName::GetLongPackagePath(PackageName), Class, Factory);
		if (!Asset)
		{
			AddFail(Result, ObjectPath + TEXT(": the MetaSound factory did not create the asset."));
			return nullptr;
		}

		const TScriptInterface<IMetaSoundDocumentInterface> DocInterface(Asset);

		// MetaSounds this one references (patches used as nodes) are registered before nodes are added: as node classes
		// (in a new editor session a patch on disk is not registered until loaded and registered), and with the asset
		// manager (the builder names a node that references an asset-defined graph after that asset only when it finds
		// it there).
		TMap<FName, UObject*> AssetGraphs;  // class name of a referenced asset-defined graph -> that asset
		{
			FString Referenced = GetStringOr(GetObjectOrNull(Recipe, TEXT("props")), TEXT("ReferencedAssetClassObjects"));
			int32 Start = 0;
			while ((Start = Referenced.Find(TEXT("'"), ESearchCase::CaseSensitive, ESearchDir::FromStart, Start)) != INDEX_NONE)
			{
				const int32 End = Referenced.Find(TEXT("'"), ESearchCase::CaseSensitive, ESearchDir::FromStart, Start + 1);
				if (End == INDEX_NONE)
				{
					break;
				}
				const FString Path = Referenced.Mid(Start + 1, End - Start - 1);
				Start = End + 1;
				if (UObject* Dependency = LoadAssetByPath(Path))
				{
					// Registered as a node class (AddNodeByClassName finds it) and known to the asset manager (node name).
					UMetaSoundEditorSubsystem::GetChecked().RegisterGraphWithFrontend(*Dependency);
					IMetaSoundAssetManager::GetChecked().AddOrUpdateFromObject(*Dependency);
					const TScriptInterface<IMetaSoundDocumentInterface> DependencyDoc(Dependency);
					AssetGraphs.Add(DependencyDoc->GetConstDocument().RootGraph.Metadata.GetClassName().Name, Dependency);
				}
				else
				{
					AddFail(Result, FString::Printf(TEXT("%s: referenced MetaSound %s not found (build it first)."), *ObjectPath, *Path));
				}
			}
		}

		// 2. A blank document carrying the recorded class name (the asset class ID other MetaSounds reference it by).
		// As the editor's own InitAsset does: the asset's registered builder is finished first and the document is
		// re-initialized with a local builder (renaming the class through a registered builder leaves a stale registry
		// entry; the engine asserts on it).
		FMetasoundFrontendClassName ClassName;
		if (!ImportStruct(Result, GetStringOr(Spec, TEXT("class_name")), ClassName, ObjectPath + TEXT(" class name")))
		{
			return Asset;
		}
		{
			const FMetasoundFrontendClassName InitClassName = DocInterface->GetConstDocument().RootGraph.Metadata.GetClassName();
			IDocumentBuilderRegistry::GetChecked().FinishBuilding(InitClassName, DocInterface->GetAssetPathChecked());
			FMetaSoundFrontendDocumentBuilder InitBuilder(DocInterface);
			InitBuilder.ClearDocument(MakeShared<FDocumentModifyDelegates>(InitBuilder.GetConstDocumentChecked()));
			InitBuilder.InitDocument(nullptr, &ClassName, /*bResetVersion*/ true);
		}
		FMetaSoundFrontendDocumentBuilder& Builder = IDocumentBuilderRegistry::GetChecked().FindOrBeginBuilding(DocInterface);

		// 3. Interfaces: exactly the recorded set (their members become graph inputs/outputs).
		TArray<FMetasoundFrontendVersion> Wanted;
		for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Spec, TEXT("interfaces")))
		{
			FMetasoundFrontendVersion Version;
			if (ImportStruct(Result, Value->AsString(), Version, ObjectPath + TEXT(" interface")))
			{
				Wanted.Add(Version);
			}
		}
		TArray<FMetasoundFrontendVersion> ToRemove;
		for (const FMetasoundFrontendVersion& Declared : Builder.GetConstDocumentChecked().Interfaces)
		{
			if (!Wanted.Contains(Declared))
			{
				ToRemove.Add(Declared);
			}
		}
		TArray<FMetasoundFrontendVersion> ToAdd;
		for (const FMetasoundFrontendVersion& Version : Wanted)
		{
			if (!Builder.GetConstDocumentChecked().Interfaces.Contains(Version))
			{
				ToAdd.Add(Version);
			}
		}
		if (ToRemove.Num() || ToAdd.Num())
		{
			Builder.ModifyInterfaces(FModifyInterfaceOptions(ToRemove, ToAdd));
		}
		for (const FMetasoundFrontendVersion& Version : Wanted)
		{
			if (!Builder.IsInterfaceDeclared(Version))
			{
				AddFail(Result, FString::Printf(TEXT("%s: interface %s %d.%d not declared after ModifyInterfaces."), *ObjectPath,
					*Version.Name.ToString(), Version.Number.Major, Version.Number.Minor));
			}
		}

		// Recorded node ID -> node ID in the built document. Graph inputs/outputs and variable nodes are created by the
		// interface / member calls and identified by member name; every other node keeps its recorded ID.
		TMap<FGuid, FGuid> NodeIds;
		int32 Created = 0;

		// 4. Graph inputs and outputs (recorded class vertex: name, type, access, defaults, sort order, metadata).
		for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Spec, TEXT("inputs")))
		{
			const TSharedPtr<FJsonObject> In = Value->AsObject();
			FMetasoundFrontendClassInput ClassInput;
			if (!ImportStruct(Result, GetStringOr(In, TEXT("text")), ClassInput, ObjectPath + TEXT(" input ") + GetStringOr(In, TEXT("name"))))
			{
				continue;
			}
			const FGuid Recorded = ClassInput.NodeID;
			if (Builder.FindGraphInput(ClassInput.Name))
			{
				// Interface member: it exists; set what the recipe records for it.
				Builder.SetGraphInputDefaults(ClassInput.Name, ClassInput.GetDefaults());
				Builder.SetGraphInputSortOrderIndex(ClassInput.Name, ClassInput.Metadata.SortOrderIndex);
				Builder.SetGraphInputAdvancedDisplay(ClassInput.Name, ClassInput.GetIsAdvancedDisplay());
			}
			else if (!Builder.AddGraphInput(ClassInput))
			{
				AddFail(Result, FString::Printf(TEXT("%s: AddGraphInput %s failed."), *ObjectPath, *ClassInput.Name.ToString()));
				continue;
			}
			if (const FMetasoundFrontendNode* Node = Builder.FindGraphInputNode(ClassInput.Name))
			{
				NodeIds.Add(Recorded, Node->GetID());
				++Created;
			}
		}
		for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Spec, TEXT("outputs")))
		{
			const TSharedPtr<FJsonObject> Out = Value->AsObject();
			FMetasoundFrontendClassOutput ClassOutput;
			if (!ImportStruct(Result, GetStringOr(Out, TEXT("text")), ClassOutput, ObjectPath + TEXT(" output ") + GetStringOr(Out, TEXT("name"))))
			{
				continue;
			}
			const FGuid Recorded = ClassOutput.NodeID;
			if (Builder.FindGraphOutput(ClassOutput.Name))
			{
				Builder.SetGraphOutputSortOrderIndex(ClassOutput.Name, ClassOutput.Metadata.SortOrderIndex);
			}
			else if (!Builder.AddGraphOutput(ClassOutput))
			{
				AddFail(Result, FString::Printf(TEXT("%s: AddGraphOutput %s failed."), *ObjectPath, *ClassOutput.Name.ToString()));
				continue;
			}
			if (const FMetasoundFrontendNode* Node = Builder.FindGraphOutputNode(ClassOutput.Name))
			{
				NodeIds.Add(Recorded, Node->GetID());
				++Created;
			}
		}

		// 5. Variables: the variable (with its init node), then its accessor / mutator nodes under their recorded IDs.
		for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Spec, TEXT("variables")))
		{
			const TSharedPtr<FJsonObject> Var = Value->AsObject();
			const FName Name = NameField(Var, TEXT("name"));
			FMetasoundFrontendLiteral Literal;
			if (!ImportStruct(Result, GetStringOr(Var, TEXT("literal")), Literal, ObjectPath + TEXT(" variable ") + Name.ToString()))
			{
				continue;
			}
			const FMetasoundFrontendVariable* Variable = Builder.AddGraphVariable(Name, NameField(Var, TEXT("type")), &Literal);
			if (!Variable)
			{
				AddFail(Result, FString::Printf(TEXT("%s: AddGraphVariable %s failed."), *ObjectPath, *Name.ToString()));
				continue;
			}
			NodeIds.Add(GuidField(Var, TEXT("variable_node")), Variable->VariableNodeID);
			++Created;
			for (const TSharedPtr<FJsonValue>& Id : GetArrayOrEmpty(Var, TEXT("accessors")))
			{
				FGuid Recorded;
				FGuid::Parse(Id->AsString(), Recorded);
				if (const FMetasoundFrontendNode* Node = Builder.AddGraphVariableAccessorNode(Name, Recorded))
				{
					NodeIds.Add(Recorded, Node->GetID());
					++Created;
				}
				else
				{
					AddFail(Result, FString::Printf(TEXT("%s: accessor node for %s failed."), *ObjectPath, *Name.ToString()));
				}
			}
			for (const TSharedPtr<FJsonValue>& Id : GetArrayOrEmpty(Var, TEXT("deferred_accessors")))
			{
				FGuid Recorded;
				FGuid::Parse(Id->AsString(), Recorded);
				if (const FMetasoundFrontendNode* Node = Builder.AddGraphVariableDeferredAccessorNode(Name, Recorded))
				{
					NodeIds.Add(Recorded, Node->GetID());
					++Created;
				}
				else
				{
					AddFail(Result, FString::Printf(TEXT("%s: deferred accessor node for %s failed."), *ObjectPath, *Name.ToString()));
				}
			}
			const FGuid Mutator = GuidField(Var, TEXT("mutator"));
			if (Mutator.IsValid())
			{
				if (const FMetasoundFrontendNode* Node = Builder.AddGraphVariableMutatorNode(Name, Mutator))
				{
					NodeIds.Add(Mutator, Node->GetID());
					++Created;
				}
				else
				{
					AddFail(Result, FString::Printf(TEXT("%s: mutator node for %s failed."), *ObjectPath, *Name.ToString()));
				}
			}
		}

		// 6. External and template nodes, by class name and version, under their recorded IDs.
		for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Spec, TEXT("nodes")))
		{
			const TSharedPtr<FJsonObject> N = Value->AsObject();
			const FString Kind = GetStringOr(N, TEXT("kind"));
			const FGuid Recorded = GuidField(N, TEXT("id"));
			if (Kind != TEXT("External") && Kind != TEXT("Template"))
			{
				if (!NodeIds.Contains(Recorded))
				{
					AddFail(Result, FString::Printf(TEXT("%s: %s node %s (%s) was not created by its member."), *ObjectPath, *Kind,
						*GetStringOr(N, TEXT("name")), *Recorded.ToString()));
				}
				continue;
			}
			FMetasoundFrontendClassName NodeClass;
			if (!ImportStruct(Result, GetStringOr(N, TEXT("class")), NodeClass, ObjectPath + TEXT(" node class")))
			{
				continue;
			}
			const FMetasoundFrontendNode* Node = nullptr;
			if (Kind == TEXT("Template"))
			{
				const INodeTemplate* Template = INodeTemplateRegistry::Get().FindTemplate(NodeClass);
				if (!Template)
				{
					AddFail(Result, FString::Printf(TEXT("%s: no node template %s."), *ObjectPath, *NodeClass.ToString()));
					continue;
				}
				FNodeTemplateGenerateInterfaceParams Params;
				Params.InputsToConnect = NameArray(N, TEXT("template_inputs"));
				Params.OutputsToConnect = NameArray(N, TEXT("template_outputs"));
				Node = Builder.AddNodeByTemplate(*Template, MoveTemp(Params), Recorded);
			}
			else if (UObject* const* GraphAsset = AssetGraphs.Find(NodeClass.Name))
			{
				// A node that references an asset-defined graph (a patch), added the way the MetaSound editor adds a
				// dropped patch: from the patch's graph class (the node takes the patch asset's name).
				const TScriptInterface<IMetaSoundDocumentInterface> GraphDoc(*GraphAsset);
				Node = Builder.AddGraphNode(GraphDoc->GetConstDocument().RootGraph, Recorded);
			}
			else
			{
				double Major = 1;
				N->TryGetNumberField(TEXT("major"), Major);
				Node = Builder.AddNodeByClassName(NodeClass, static_cast<int32>(Major), Recorded);
			}
			if (!Node)
			{
				AddFail(Result, FString::Printf(TEXT("%s: node %s (%s) could not be added."), *ObjectPath, *GetStringOr(N, TEXT("name")), *NodeClass.ToString()));
				continue;
			}
			NodeIds.Add(Recorded, Node->GetID());
			++Created;
		}

		// 7. Node input defaults (recorded literals per named input) and editor locations.
		int32 Literals = 0;
		for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Spec, TEXT("nodes")))
		{
			const TSharedPtr<FJsonObject> N = Value->AsObject();
			const FGuid* Id = NodeIds.Find(GuidField(N, TEXT("id")));
			if (!Id)
			{
				continue;
			}
			for (const TSharedPtr<FJsonValue>& L : GetArrayOrEmpty(N, TEXT("literals")))
			{
				const TSharedPtr<FJsonObject> Lit = L->AsObject();
				const FName Vertex = NameField(Lit, TEXT("vertex"));
				const FMetasoundFrontendVertex* Input = Builder.FindNodeInput(*Id, Vertex);
				FMetasoundFrontendLiteral Literal;
				if (!Input)
				{
					AddFail(Result, FString::Printf(TEXT("%s: node %s has no input %s."), *ObjectPath, *GetStringOr(N, TEXT("name")), *Vertex.ToString()));
				}
				else if (ImportStruct(Result, GetStringOr(Lit, TEXT("literal")), Literal, ObjectPath + TEXT(" literal")))
				{
					Builder.SetNodeInputDefault(*Id, Input->VertexID, Literal);
					++Literals;
				}
			}
			const TArray<TSharedPtr<FJsonValue>>& Location = GetArrayOrEmpty(N, TEXT("location"));
			if (Location.Num() == 2)
			{
				Builder.SetNodeLocation(*Id, FVector2D(Location[0]->AsNumber(), Location[1]->AsNumber()));
			}
		}

		// 8. Edges by node and vertex name.
		TSet<FNamedEdge> Edges;
		for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Spec, TEXT("edges")))
		{
			const TSharedPtr<FJsonObject> E = Value->AsObject();
			const FGuid* From = NodeIds.Find(GuidField(E, TEXT("from")));
			const FGuid* To = NodeIds.Find(GuidField(E, TEXT("to")));
			if (!From || !To)
			{
				AddFail(Result, FString::Printf(TEXT("%s: edge %s.%s -> %s.%s refers to a node that was not built."), *ObjectPath,
					*GetStringOr(E, TEXT("from")), *GetStringOr(E, TEXT("out")), *GetStringOr(E, TEXT("to")), *GetStringOr(E, TEXT("in"))));
				continue;
			}
			Edges.Add(FNamedEdge{*From, NameField(E, TEXT("out")), *To, NameField(E, TEXT("in"))});
		}
		TArray<const FMetasoundFrontendEdge*> EdgesCreated;
		Builder.AddNamedEdges(Edges, &EdgesCreated, /*bReplaceExistingConnections*/ false);
		// Every recorded edge must exist afterwards (some exist already: a variable accessor is connected to its variable
		// when it is added).
		int32 EdgesPresent = 0;
		for (const FNamedEdge& Edge : Edges)
		{
			const FMetasoundFrontendVertex* Input = Builder.FindNodeInput(Edge.InputNodeID, Edge.InputName);
			const FMetasoundFrontendNode* OutputNode = nullptr;
			const FMetasoundFrontendVertex* Output = Input ? Builder.FindNodeOutputConnectedToNodeInput(Edge.InputNodeID, Input->VertexID, &OutputNode) : nullptr;
			if (Output && OutputNode && OutputNode->GetID() == Edge.OutputNodeID && Output->Name == Edge.OutputName)
			{
				++EdgesPresent;
			}
			else
			{
				AddFail(Result, FString::Printf(TEXT("%s: edge %s.%s -> %s.%s missing after AddNamedEdges."), *ObjectPath,
					*Edge.OutputNodeID.ToString(), *Edge.OutputName.ToString(), *Edge.InputNodeID.ToString(), *Edge.InputName.ToString()));
			}
		}

		// 9. Asset object follows the document (output format, channel count, looping), then the recorded asset values.
		Builder.ConformObjectToDocument();
		ImportProperties(Result, Asset, GetObjectOrNull(Recipe, TEXT("props")), ObjectPath);
		UMetaSoundEditorSubsystem::GetChecked().RegisterGraphWithFrontend(*Asset);
		IMetaSoundAssetManager::GetChecked().AddOrUpdateFromObject(*Asset);
		Asset->MarkPackageDirty();

		Report->SetNumberField(TEXT("metasound_nodes"), Created);
		Report->SetNumberField(TEXT("metasound_edges"), EdgesPresent);
		Report->SetNumberField(TEXT("metasound_edges_added"), EdgesCreated.Num());
		Report->SetNumberField(TEXT("metasound_literals"), Literals);
		Report->SetNumberField(TEXT("metasound_interfaces"), Wanted.Num());
		return Asset;
	}
}
