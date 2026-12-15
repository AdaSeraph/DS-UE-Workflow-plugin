#include "ALSBridgeControlRig.h"

#include "ALSBridgeBuilder.h"
#include "ALSBridgeUtils.h"
#include "ControlRigBlueprintLegacy.h"
#include "Rigs/RigHierarchy.h"
#include "IPythonScriptPlugin.h"
#include "Kismet2/BlueprintEditorUtils.h"
#include "Misc/PackageName.h"
#include "PythonScriptTypes.h"
#include "RigVMModel/Nodes/RigVMLibraryNode.h"
#include "RigVMModel/Nodes/RigVMTemplateNode.h"
#include "RigVMModel/Nodes/RigVMUnitNode.h"
#include "RigVMModel/Nodes/RigVMVariableNode.h"
#include "RigVMModel/RigVMGraph.h"
#include "RigVMModel/RigVMLink.h"
#include "RigVMModel/RigVMNode.h"
#include "RigVMModel/RigVMPin.h"

namespace UE::ALSBridge::ControlRig
{
	namespace
	{
		void ExportPinsRecursive(const URigVMPin* Pin, TArray<TSharedPtr<FJsonValue>>& Out)
		{
			TSharedRef<FJsonObject> P = MakeShared<FJsonObject>();
			P->SetStringField(TEXT("path"), Pin->GetPinPath());
			P->SetStringField(TEXT("cpp_type"), Pin->GetCPPType());
			P->SetStringField(TEXT("cpp_type_object"), Pin->GetCPPTypeObject() ? Pin->GetCPPTypeObject()->GetPathName() : FString());
			P->SetStringField(TEXT("dir"), StaticEnum<ERigVMPinDirection>()->GetNameStringByValue(static_cast<int64>(Pin->GetDirection())));
			if (Pin->GetSubPins().Num() == 0)
			{
				P->SetStringField(TEXT("default"), Pin->GetDefaultValue());
			}
			// Unset = the pin keeps its type default; Override = the value was set explicitly. The compiler treats the
			// two differently (an override becomes a VM literal), so it is part of the model.
			P->SetStringField(TEXT("default_type"), StaticEnum<ERigVMPinDefaultValueType>()->GetNameStringByValue(static_cast<int64>(Pin->GetDefaultValueType())));
			if (Pin->IsBoundToVariable())
			{
				P->SetStringField(TEXT("bound_variable"), Pin->GetBoundVariablePath());
			}
			Out.Add(MakeShared<FJsonValueObject>(P));
			for (const URigVMPin* Sub : Pin->GetSubPins())
			{
				ExportPinsRecursive(Sub, Out);
			}
		}

		TSharedRef<FJsonObject> ExportGraph(const URigVMGraph* Graph)
		{
			TSharedRef<FJsonObject> G = MakeShared<FJsonObject>();
			G->SetStringField(TEXT("name"), Graph->GetGraphName());
			G->SetStringField(TEXT("path"), Graph->GetNodePath());
			TArray<TSharedPtr<FJsonValue>> Nodes;
			for (const URigVMNode* Node : Graph->GetNodes())
			{
				TSharedRef<FJsonObject> N = MakeShared<FJsonObject>();
				N->SetStringField(TEXT("name"), Node->GetName());
				N->SetStringField(TEXT("class"), Node->GetClass()->GetName());
				N->SetStringField(TEXT("title"), Node->GetNodeTitle());
				N->SetBoolField(TEXT("injected"), Node->IsInjected());
				if (const URigVMUnitNode* Unit = Cast<URigVMUnitNode>(Node))
				{
					N->SetStringField(TEXT("struct"), Unit->GetScriptStruct() ? Unit->GetScriptStruct()->GetPathName() : FString());
					N->SetStringField(TEXT("method"), Unit->GetMethodName().ToString());
				}
				if (const URigVMTemplateNode* Template = Cast<URigVMTemplateNode>(Node))
				{
					N->SetStringField(TEXT("notation"), Template->GetNotation().ToString());
				}
				if (const URigVMVariableNode* Variable = Cast<URigVMVariableNode>(Node))
				{
					N->SetStringField(TEXT("variable"), Variable->GetVariableName().ToString());
					N->SetBoolField(TEXT("getter"), Variable->IsGetter());
				}
				if (const URigVMLibraryNode* Library = Cast<URigVMLibraryNode>(Node))
				{
					if (const URigVMGraph* Contained = Library->GetContainedGraph())
					{
						N->SetStringField(TEXT("contained_graph"), Contained->GetNodePath());
					}
				}
				TArray<TSharedPtr<FJsonValue>> Pins;
				for (const URigVMPin* Pin : Node->GetPins())
				{
					ExportPinsRecursive(Pin, Pins);
				}
				N->SetArrayField(TEXT("pins"), Pins);
				Nodes.Add(MakeShared<FJsonValueObject>(N));
			}
			G->SetArrayField(TEXT("nodes"), Nodes);
			TArray<TSharedPtr<FJsonValue>> Locals;
			for (const FRigVMGraphVariableDescription& Local : Graph->GetLocalVariables(/*bIncludeInputArguments*/ false))
			{
				TSharedRef<FJsonObject> L = MakeShared<FJsonObject>();
				L->SetStringField(TEXT("name"), Local.Name.ToString());
				L->SetStringField(TEXT("cpp_type"), Local.CPPType);
				L->SetStringField(TEXT("default"), Local.DefaultValue);
				Locals.Add(MakeShared<FJsonValueObject>(L));
			}
			if (Locals.Num())
			{
				G->SetArrayField(TEXT("local_variables"), Locals);
			}
			TArray<TSharedPtr<FJsonValue>> Links;
			for (const URigVMLink* Link : Graph->GetLinks())
			{
				Links.Add(MakeShared<FJsonValueString>(Link->GetPinPathRepresentation()));
			}
			G->SetArrayField(TEXT("links"), Links);
			return G;
		}
	}

	bool IsControlRigBlueprintClass(const UClass* Class)
	{
		return Class && Class->IsChildOf(UControlRigBlueprint::StaticClass());
	}

	bool IsControlRigBlueprint(const UBlueprint* Blueprint)
	{
		return Blueprint && IsControlRigBlueprintClass(Blueprint->GetClass());
	}

	/** A transform as the bit patterns of its ten doubles (translation, rotation quaternion, scale). */
	FString TransformBits(const FTransform& T)
	{
		FString Out;
		for (const double D : {T.GetLocation().X, T.GetLocation().Y, T.GetLocation().Z, T.GetRotation().X, T.GetRotation().Y,
			T.GetRotation().Z, T.GetRotation().W, T.GetScale3D().X, T.GetScale3D().Y, T.GetScale3D().Z})
		{
			Out += FString::Printf(TEXT("%016llx "), BitCast<uint64>(D));
		}
		return Out.TrimEnd();
	}

	bool ParseTransformBits(const FString& Text, FTransform& Out)
	{
		TArray<FString> Parts;
		Text.ParseIntoArrayWS(Parts);
		if (Parts.Num() != 10)
		{
			return false;
		}
		double D[10];
		for (int32 Index = 0; Index < 10; ++Index)
		{
			D[Index] = BitCast<double>(FParse::HexNumber64(*Parts[Index]));
		}
		Out = FTransform(FQuat(D[3], D[4], D[5], D[6]), FVector(D[0], D[1], D[2]), FVector(D[7], D[8], D[9]));
		return true;
	}

	/** The element types whose transforms are recorded exactly. */
	constexpr ERigElementType HierarchyExactTypes = static_cast<ERigElementType>(
		static_cast<uint8>(ERigElementType::Bone) | static_cast<uint8>(ERigElementType::Null) | static_cast<uint8>(ERigElementType::Control));

	/** Element key as recorded: "<Type>:<Name>". */
	FString HierarchyKeyName(const FRigElementKey& Key)
	{
		return StaticEnum<ERigElementType>()->GetNameStringByValue(static_cast<int64>(Key.Type)) + TEXT(":") + Key.Name.ToString();
	}

	/**
	 * The rig hierarchy's transforms bit-exact. UE's command list (GeneratePythonCommands) writes each bone's initial
	 * transform as 6-decimal text with an Euler rotation, which does not round-trip: the rebuilt rig's initial pose (and
	 * everything the rig computes from it, such as chain lengths) then differs from the source in the last digits.
	 */
	TSharedRef<FJsonObject> ExportHierarchyExact(UBlueprint* Blueprint)
	{
		TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
		UControlRigBlueprint* Rig = Cast<UControlRigBlueprint>(Blueprint);
		URigHierarchy* Hierarchy = Rig ? Rig->GetHierarchy() : nullptr;
		if (!Hierarchy)
		{
			return Out;
		}
		for (const FRigElementKey& Key : Hierarchy->GetAllKeys(true, HierarchyExactTypes))
		{
			TSharedRef<FJsonObject> Entry = MakeShared<FJsonObject>();
			Entry->SetStringField(TEXT("initial_local"), TransformBits(Hierarchy->GetInitialLocalTransform(Key)));
			Entry->SetStringField(TEXT("local"), TransformBits(Hierarchy->GetLocalTransform(Key)));
			Out->SetObjectField(HierarchyKeyName(Key), Entry);
		}
		return Out;
	}

	/** Applies recorded exact transforms (parents first, children unaffected), see ExportHierarchyExact. */
	void ApplyHierarchyExact(FALSBridgeResult& Result, UBlueprint* Blueprint, const TSharedPtr<FJsonObject>& Exact, const TSharedRef<FJsonObject>& Report)
	{
		UControlRigBlueprint* Rig = Cast<UControlRigBlueprint>(Blueprint);
		URigHierarchy* Hierarchy = Rig ? Rig->GetHierarchy() : nullptr;
		if (!Exact.IsValid() || !Hierarchy)
		{
			return;
		}
		int32 Applied = 0;
		for (const FRigElementKey& Key : Hierarchy->GetAllKeys(true, HierarchyExactTypes))
		{
			const TSharedPtr<FJsonObject> Entry = GetObjectOrNull(Exact, HierarchyKeyName(Key));
			if (!Entry.IsValid())
			{
				AddFail(Result, TEXT("rig hierarchy element without a recorded exact transform: ") + HierarchyKeyName(Key));
				continue;
			}
			FTransform Initial, Local;
			if (!ParseTransformBits(GetStringOr(Entry, TEXT("initial_local")), Initial) || !ParseTransformBits(GetStringOr(Entry, TEXT("local")), Local))
			{
				AddFail(Result, TEXT("unreadable exact transform for ") + HierarchyKeyName(Key));
				continue;
			}
			// Forced: URigHierarchy::SetTransform skips a value "equal" within tolerance to the current one, and the
			// rounded replay is within tolerance of the exact value by construction.
			FRigTransformElement* Element = Hierarchy->Find<FRigTransformElement>(Key);
			if (!Element)
			{
				AddFail(Result, TEXT("rig hierarchy element is not a transform element: ") + HierarchyKeyName(Key));
				continue;
			}
			Hierarchy->SetTransform(Element, Initial, ERigTransformType::InitialLocal, /*bAffectChildren*/ false, /*bSetupUndo*/ false, /*bForce*/ true);
			Hierarchy->SetTransform(Element, Local, ERigTransformType::CurrentLocal, /*bAffectChildren*/ false, /*bSetupUndo*/ false, /*bForce*/ true);
			if (TransformBits(Hierarchy->GetInitialLocalTransform(Key)) != GetStringOr(Entry, TEXT("initial_local"))
				|| TransformBits(Hierarchy->GetLocalTransform(Key)) != GetStringOr(Entry, TEXT("local")))
			{
				AddFail(Result, TEXT("exact transform did not hold after setting: ") + HierarchyKeyName(Key));
				continue;
			}
			++Applied;
		}
		for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : Exact->Values)
		{
			FString Type, Name;
			Pair.Key.Split(TEXT(":"), &Type, &Name);
			const int64 TypeValue = StaticEnum<ERigElementType>()->GetValueByNameString(Type);
			if (TypeValue == INDEX_NONE || !Hierarchy->Contains(FRigElementKey(FName(*Name), static_cast<ERigElementType>(TypeValue))))
			{
				AddFail(Result, TEXT("recorded rig hierarchy element missing after replay: ") + Pair.Key);
			}
		}
		Report->SetNumberField(TEXT("hierarchy_exact_applied"), Applied);
	}

	TSharedRef<FJsonObject> ExportRigVMModel(UBlueprint* Blueprint)
	{
		TSharedRef<FJsonObject> Model = MakeShared<FJsonObject>();
		UControlRigBlueprint* Rig = Cast<UControlRigBlueprint>(Blueprint);
		if (!Rig)
		{
			return Model;
		}
		TArray<TSharedPtr<FJsonValue>> Graphs;
		TArray<URigVMGraph*> All = Rig->GetAllModels();
		All.Sort([](const URigVMGraph& A, const URigVMGraph& B) { return A.GetNodePath() < B.GetNodePath(); });
		for (const URigVMGraph* Graph : All)
		{
			Graphs.Add(MakeShared<FJsonValueObject>(ExportGraph(Graph)));
		}
		Model->SetArrayField(TEXT("graphs"), Graphs);
		return Model;
	}

	void ExportControlRig(FALSBridgeResult& Result, UBlueprint* Blueprint, const TSharedRef<FJsonObject>& Json)
	{
		UControlRigBlueprint* Rig = Cast<UControlRigBlueprint>(Blueprint);
		if (!Rig)
		{
			return;
		}
		TArray<TSharedPtr<FJsonValue>> Commands;
		for (const FString& Command : Rig->GeneratePythonCommands())
		{
			Commands.Add(MakeShared<FJsonValueString>(Command));
		}
		if (!Commands.Num())
		{
			AddNotAssessed(Result, TEXT("GeneratePythonCommands returned no commands for ") + Blueprint->GetPathName());
		}
		Json->SetArrayField(TEXT("rigvm_python"), Commands);
		Json->SetObjectField(TEXT("rigvm_model"), ExportRigVMModel(Blueprint));
		Json->SetObjectField(TEXT("hierarchy_exact"), ExportHierarchyExact(Blueprint));
	}

	UBlueprint* BuildControlRig(FALSBridgeResult& Result, const TSharedPtr<FJsonObject>& Recipe, const TSharedRef<FJsonObject>& Report)
	{
		const FString ObjectPath = GetStringOr(GetObjectOrNull(Recipe, TEXT("asset")), TEXT("path"));
		const FString PackageName = PackageOf(ObjectPath);
		if (FPackageName::DoesPackageExist(PackageName))
		{
			AddFail(Result, FString::Printf(TEXT("%s already exists; the builder never overwrites."), *PackageName));
			return nullptr;
		}
		// A deleted asset can linger in memory until garbage collection; the factory would then pick a unique name
		// (CR_Als1). Move any leftover out of the way so the rig is created at exactly the recipe path.
		if (UPackage* Existing = FindPackage(nullptr, *PackageName))
		{
			const FName AssetName(*FPackageName::GetShortName(PackageName));
			if (UObject* Old = StaticFindObjectFast(UObject::StaticClass(), Existing, AssetName))
			{
				Old->Rename(*MakeUniqueObjectName(GetTransientPackage(), Old->GetClass(), AssetName).ToString(), GetTransientPackage(),
					REN_DontCreateRedirectors | REN_NonTransactional);
			}
		}
		IPythonScriptPlugin* Python = IPythonScriptPlugin::Get();
		if (!Python || !Python->IsPythonAvailable())
		{
			AddFail(Result, TEXT("Python is not available in this editor; Control Rig reconstruction replays UE's RigVM command list through it (enable PythonScriptPlugin)."));
			return nullptr;
		}
		// Context exactly as UE writes it for a new asset, then the recorded command list.
		TArray<FString> Lines = GetMutableDefault<UControlRigBlueprint>()->GeneratePythonContextCommands(PackageName, /*bCreateAsset*/ true);
		for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Recipe, TEXT("rigvm_python")))
		{
			Lines.Add(Value->AsString());
		}
		Lines.Add(TEXT("asset.set_auto_vm_recompile(True)"));
		FPythonCommandEx Command;
		Command.ExecutionMode = EPythonCommandExecutionMode::ExecuteFile;
		Command.FileExecutionScope = EPythonFileExecutionScope::Private;
		Command.Command = FString::Join(Lines, TEXT("\n"));
		const bool bOk = Python->ExecPythonCommandEx(Command);
		TArray<TSharedPtr<FJsonValue>> Log;
		int32 Errors = 0;
		for (const FPythonLogOutputEntry& Entry : Command.LogOutput)
		{
			if (Entry.Type == EPythonLogOutputType::Error)
			{
				++Errors;
				Log.Add(MakeShared<FJsonValueString>(TEXT("error: ") + Entry.Output.Left(500)));
			}
		}
		Report->SetArrayField(TEXT("python_errors"), Log);
		Report->SetNumberField(TEXT("commands"), Lines.Num());
		if (!bOk || Errors)
		{
			AddFail(Result, FString::Printf(TEXT("RigVM command replay failed (%d errors): %s"), Errors, *Command.CommandResult.Left(500)));
		}

		UBlueprint* Blueprint = Cast<UBlueprint>(LoadAssetByPath(ObjectPath));
		if (!Blueprint || Blueprint->GetOutermost()->GetName() != PackageName)
		{
			AddFail(Result, TEXT("Control Rig asset was not created at the recipe path: ") + ObjectPath);
			return nullptr;
		}
		// The command list writes the hierarchy's transforms as rounded text; set them bit-exact from the recipe.
		ApplyHierarchyExact(Result, Blueprint, GetObjectOrNull(Recipe, TEXT("hierarchy_exact")), Report);
		// UE's command list does not carry member-variable categories/metadata or rig settings; apply them from the recipe.
		for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Recipe, TEXT("variables")))
		{
			const TSharedPtr<FJsonObject> V = Value->AsObject();
			const int32 Index = FBlueprintEditorUtils::FindNewVariableIndex(Blueprint, FName(*GetStringOr(V, TEXT("name"))));
			if (Index == INDEX_NONE)
			{
				AddFail(Result, TEXT("Control Rig member variable missing after replay: ") + GetStringOr(V, TEXT("name")));
				continue;
			}
			FBPVariableDescription& Desc = Blueprint->NewVariables[Index];
			Desc.Category = FText::FromString(GetStringOr(V, TEXT("category"), TEXT("Default")));
			Desc.FriendlyName = GetStringOr(V, TEXT("friendly_name"), Desc.FriendlyName);
			if (const TSharedPtr<FJsonObject> Meta = GetObjectOrNull(V, TEXT("metadata")))
			{
				for (const TPair<FString, TSharedPtr<FJsonValue>>& Entry : Meta->Values)
				{
					Desc.SetMetaData(FName(*Entry.Key), Entry.Value->AsString());
				}
			}
		}
		{
			static const TSet<FString> Structural = {
				TEXT("Hierarchy"), TEXT("RigVMClient"), TEXT("FunctionLibraryEdGraph"), TEXT("Validator"), TEXT("ReferencedObjectPathsStored"),
				TEXT("FunctionReferenceNodeData"), TEXT("AssetVariant"), TEXT("RequiredPlugins"), TEXT("SupportedEventNames"),
				TEXT("PreviewSkeletalMesh"), TEXT("ModularRigModel"), TEXT("bLegacyNeedToPurgeSkelRefs"), TEXT("Extensions"),
			};
			TSharedPtr<FJsonObject> Settings = MakeShared<FJsonObject>();
			if (const TSharedPtr<FJsonObject> Props = GetObjectOrNull(Recipe, TEXT("props")))
			{
				for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : Props->Values)
				{
					if (!Structural.Contains(Pair.Key))
					{
						Settings->SetField(Pair.Key, Pair.Value);
					}
				}
			}
			Blueprint->Modify();
			ImportProperties(Result, Blueprint, Settings, Blueprint->GetName() + TEXT(" settings"));
		}
		// Member variable defaults are not part of UE's command list; apply them on the class default object.
		TArray<FString> Messages;
		Build::CompileBlueprint(Result, Blueprint, Messages);
		if (UClass* Generated = Blueprint->GeneratedClass)
		{
			UObject* CDO = Generated->GetDefaultObject();
			TSharedRef<FJsonObject> Defaults = MakeShared<FJsonObject>();
			for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Recipe, TEXT("variables")))
			{
				const TSharedPtr<FJsonObject> V = Value->AsObject();
				FString Default;
				if (V->TryGetStringField(TEXT("default"), Default))
				{
					Defaults->SetStringField(GetStringOr(V, TEXT("name")), Default);
					FString Exact;
					if (V->TryGetStringField(TEXT("default_exact"), Exact))
					{
						Defaults->SetStringField(GetStringOr(V, TEXT("name")) + TEXT("@exact"), Exact);
					}
				}
			}
			CDO->Modify();
			ImportProperties(Result, CDO, GetObjectOrNull(Recipe, TEXT("class_defaults")), Blueprint->GetName() + TEXT(" class defaults"));
			ImportProperties(Result, CDO, Defaults, Blueprint->GetName() + TEXT(" variable defaults"));
			for (FBPVariableDescription& Desc : Blueprint->NewVariables)
			{
				if (const FProperty* Property = FindFProperty<FProperty>(Generated, Desc.VarName))
				{
					FString Text;
					Property->ExportText_InContainer(0, Text, CDO, CDO, CDO, PPF_None);
					Desc.DefaultValue = Text;
				}
			}
			FBlueprintEditorUtils::MarkBlueprintAsModified(Blueprint);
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
