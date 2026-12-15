#include "AnimLocoMoverGasLibrary.h"

#include "AnimLocoGuardLibrary.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "Dom/JsonObject.h"
#include "Dom/JsonValue.h"
#include "EdGraph/EdGraph.h"
#include "EdGraph/EdGraphPin.h"
#include "EdGraphSchema_K2.h"
#include "Engine/Blueprint.h"
#include "Engine/BlueprintGeneratedClass.h"
#include "Engine/SCS_Node.h"
#include "Engine/SimpleConstructionScript.h"
#include "K2Node_CallFunction.h"
#include "K2Node_AddDelegate.h"
#include "K2Node_CustomEvent.h"
#include "K2Node_CustomEvent.h"
#include "K2Node_Event.h"
#include "Kismet2/BlueprintEditorUtils.h"
#include "Kismet2/KismetEditorUtilities.h"
#include "Misc/PackageName.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "UObject/Package.h"
#include "UObject/UObjectIterator.h"
#include "UObject/UnrealType.h"

namespace
{
	FString JsonToString(const TSharedRef<FJsonObject>& Object)
	{
		FString Out;
		const TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&Out);
		FJsonSerializer::Serialize(Object, Writer);
		return Out;
	}

	TSharedPtr<FJsonObject> ParseObject(const FString& Text)
	{
		TSharedPtr<FJsonObject> Object;
		if (Text.TrimStartAndEnd().IsEmpty()) return MakeShared<FJsonObject>();
		const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Text);
		FJsonSerializer::Deserialize(Reader, Object);
		return Object;
	}

	FString ObjectPath(const FString& InPath)
	{
		FString Path = InPath.TrimStartAndEnd();
		if (Path.StartsWith(TEXT("/All/"))) Path = Path.Mid(4);
		if (!Path.Contains(TEXT("."))) Path += TEXT(".") + FPackageName::GetShortName(Path);
		return Path;
	}

	UClass* ResolveClass(const FString& Candidate)
	{
		const FString Path = Candidate.TrimStartAndEnd();
		if (Path.IsEmpty()) return nullptr;
		if (UClass* Found = FindObject<UClass>(nullptr, *Path)) return Found;
		if (UClass* Loaded = LoadObject<UClass>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet)) return Loaded;
		for (TObjectIterator<UClass> It; It; ++It)
		{
			UClass* Class = *It;
			if (Class && (Class->GetName().Equals(Path, ESearchCase::IgnoreCase) || Class->GetPathName().Equals(Path, ESearchCase::IgnoreCase))) return Class;
		}
		return nullptr;
	}

	UClass* ResolveFirstClass(const TArray<FString>& Candidates)
	{
		for (const FString& Candidate : Candidates) if (UClass* Class = ResolveClass(Candidate)) return Class;
		return nullptr;
	}

	UBlueprint* LoadBlueprint(const FString& Path)
	{
		return Cast<UBlueprint>(LoadObject<UBlueprint>(nullptr, *ObjectPath(Path), nullptr, LOAD_NoWarn | LOAD_Quiet));
	}

	void SetError(const TSharedRef<FJsonObject>& Out, const FString& Error)
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), Error);
	}

	FString JsonValueAsText(const TSharedPtr<FJsonValue>& Value)
	{
		if (!Value.IsValid()) return FString();
		switch (Value->Type)
		{
		case EJson::String: return Value->AsString();
		case EJson::Boolean: return Value->AsBool() ? TEXT("true") : TEXT("false");
		case EJson::Number: return FString::SanitizeFloat(Value->AsNumber());
		default: return FString();
		}
	}

	void ApplyReflectedProperties(UObject* Target, const TSharedPtr<FJsonObject>& Properties, TArray<FString>& Applied, TArray<FString>& Failed)
	{
		if (!Target || !Properties.IsValid()) return;
		for (const auto& Pair : Properties->Values)
		{
			const FString KeyString(Pair.Key);
			FProperty* Property = FindFProperty<FProperty>(Target->GetClass(), *KeyString);
			if (!Property) { Failed.Add(KeyString + TEXT(":missing")); continue; }
			const FString Text = JsonValueAsText(Pair.Value);
			void* ValuePtr = Property->ContainerPtrToValuePtr<void>(Target);
			if (Property->ImportText_Direct(*Text, ValuePtr, Target, PPF_None) != nullptr) Applied.Add(KeyString);
			else Failed.Add(KeyString + TEXT(":invalid"));
		}
	}

	TSharedPtr<FJsonObject> TryGetObject(const TSharedPtr<FJsonObject>& Object, const TCHAR* FieldName)
	{
		if (!Object.IsValid()) return nullptr;
		const TSharedPtr<FJsonObject>* Value = nullptr;
		return Object->TryGetObjectField(FieldName, Value) && Value ? *Value : nullptr;
	}

	UObject* FindMoverComponent(UBlueprint* Blueprint)
	{
		if (!Blueprint) return nullptr;
		if (Blueprint->SimpleConstructionScript)
		{
			for (USCS_Node* Node : Blueprint->SimpleConstructionScript->GetAllNodes())
			{
				if (Node && Node->ComponentTemplate && Node->ComponentTemplate->GetClass()->GetName().Contains(TEXT("Mover"), ESearchCase::IgnoreCase)) return Node->ComponentTemplate;
			}
		}
		if (Blueprint->GeneratedClass)
		{
			UObject* CDO = Blueprint->GeneratedClass->GetDefaultObject();
			for (TFieldIterator<FObjectPropertyBase> It(CDO->GetClass()); It; ++It)
			{
				if (It->PropertyClass && It->PropertyClass->GetName().Contains(TEXT("Mover"), ESearchCase::IgnoreCase))
					if (UObject* Value = It->GetObjectPropertyValue_InContainer(CDO)) return Value;
			}
		}
		return nullptr;
	}

	bool SetMapKey(FProperty* KeyProperty, void* KeyPtr, const FString& Key)
	{
		return KeyProperty && KeyPtr && KeyProperty->ImportText_Direct(*Key, KeyPtr, nullptr, PPF_None) != nullptr;
	}

	void ConfigureMovementModes(UObject* Component, const TSharedPtr<FJsonObject>& Modes, TArray<FString>& Added, TArray<FString>& Failed)
	{
		FMapProperty* MapProperty = Component ? FindFProperty<FMapProperty>(Component->GetClass(), TEXT("MovementModes")) : nullptr;
		FObjectPropertyBase* ValueProperty = MapProperty ? CastField<FObjectPropertyBase>(MapProperty->ValueProp) : nullptr;
		if (!MapProperty || !ValueProperty || !Modes.IsValid()) { Failed.Add(TEXT("MovementModes:missing_or_not_object_map")); return; }
		FScriptMapHelper MapHelper(MapProperty, MapProperty->ContainerPtrToValuePtr<void>(Component));
	MapHelper.EmptyValues();
		for (const auto& Pair : Modes->Values)
		{
			const FString KeyString(Pair.Key);
			FString ClassPath;
			TSharedPtr<FJsonObject> ModeConfig;
			if (Pair.Value.IsValid() && Pair.Value->Type == EJson::Object)
			{
				ModeConfig = Pair.Value->AsObject();
				ModeConfig->TryGetStringField(TEXT("class"), ClassPath);
			}
			else ClassPath = JsonValueAsText(Pair.Value);
			UClass* ModeClass = ResolveClass(ClassPath);
			if (!ModeClass || !ModeClass->IsChildOf(ValueProperty->PropertyClass)) { Failed.Add(KeyString + TEXT(":invalid_class")); continue; }
			const int32 Index = MapHelper.AddDefaultValue_Invalid_NeedsRehash();
			if (!SetMapKey(MapProperty->KeyProp, MapHelper.GetKeyPtr(Index), KeyString)) { Failed.Add(KeyString + TEXT(":invalid_key")); continue; }
			UObject* ModeObject = NewObject<UObject>(Component, ModeClass, *KeyString, RF_Transactional);
			ValueProperty->SetObjectPropertyValue(MapHelper.GetValuePtr(Index), ModeObject);
			if (ModeConfig.IsValid())
			{
				TSharedPtr<FJsonObject> Properties = TryGetObject(ModeConfig, TEXT("properties"));
				ApplyReflectedProperties(ModeObject, Properties, Added, Failed);
			}
			Added.Add(KeyString);
		}
		MapHelper.Rehash();
	}

	void ConfigureSharedSettings(UObject* Component, const TArray<TSharedPtr<FJsonValue>>& Settings, TArray<FString>& Added, TArray<FString>& Failed)
	{
		FArrayProperty* ArrayProperty = Component ? FindFProperty<FArrayProperty>(Component->GetClass(), TEXT("SharedSettings")) : nullptr;
		FObjectPropertyBase* InnerObject = ArrayProperty ? CastField<FObjectPropertyBase>(ArrayProperty->Inner) : nullptr;
		if (!ArrayProperty || !InnerObject) { Failed.Add(TEXT("SharedSettings:missing_or_not_object_array")); return; }
		FScriptArrayHelper ArrayHelper(ArrayProperty, ArrayProperty->ContainerPtrToValuePtr<void>(Component));
		for (const TSharedPtr<FJsonValue>& Value : Settings)
		{
			const TSharedPtr<FJsonObject> Setting = Value.IsValid() ? Value->AsObject() : nullptr;
			FString ClassPath;
			if (!Setting.IsValid() || !Setting->TryGetStringField(TEXT("class"), ClassPath)) { Failed.Add(TEXT("SharedSettings:missing_class")); continue; }
			UClass* SettingClass = ResolveClass(ClassPath);
			if (!SettingClass || !SettingClass->IsChildOf(InnerObject->PropertyClass)) { Failed.Add(ClassPath + TEXT(":invalid_class")); continue; }
			const int32 Index = ArrayHelper.AddValue();
			UObject* SettingObject = NewObject<UObject>(Component, SettingClass, NAME_None, RF_Transactional);
			InnerObject->SetObjectPropertyValue(ArrayHelper.GetRawPtr(Index), SettingObject);
			TSharedPtr<FJsonObject> Properties = TryGetObject(Setting, TEXT("properties"));
			ApplyReflectedProperties(SettingObject, Properties, Added, Failed);
			Added.Add(ClassPath);
		}
	}

	UClass* ResolveMoverParent(bool bTransition)
	{
		return ResolveFirstClass(bTransition
			? TArray<FString>{TEXT("/Script/Mover.BaseMovementModeTransition"), TEXT("/Script/Mover.MovementModeTransition"), TEXT("BaseMovementModeTransition")}
			: TArray<FString>{TEXT("/Script/Mover.BaseMovementMode"), TEXT("/Script/Mover.MovementMode"), TEXT("BaseMovementMode")});
	}

	UClass* ResolveAbilityParent()
	{
		return ResolveFirstClass({TEXT("/Script/GameplayAbilities.GameplayAbility"), TEXT("GameplayAbility")});
	}

	UBlueprint* CreateBlueprintAsset(UClass* ParentClass, const FString& PackagePath, const FString& AssetName, FString& Error)
	{
		if (!ParentClass || PackagePath.IsEmpty() || AssetName.IsEmpty()) { Error = TEXT("parent class, package path and asset name are required"); return nullptr; }
		const FString PackageName = PackagePath.EndsWith(TEXT("/")) ? PackagePath + AssetName : PackagePath + TEXT("/") + AssetName;
		const FString ExistingPath = PackageName + TEXT(".") + AssetName;
		if (UBlueprint* Existing = Cast<UBlueprint>(LoadObject<UObject>(nullptr, *ExistingPath, nullptr, LOAD_NoWarn | LOAD_Quiet))) return Existing;
		UPackage* Package = CreatePackage(*PackageName);
		if (!Package) { Error = FString::Printf(TEXT("could not create package %s"), *PackageName); return nullptr; }
		UBlueprint* Blueprint = FKismetEditorUtilities::CreateBlueprint(ParentClass, Package, FName(*AssetName), BPTYPE_Normal, UBlueprint::StaticClass(), UBlueprintGeneratedClass::StaticClass(), FName(TEXT("AnimLocoMoverGas")));
		if (!Blueprint) { Error = FString::Printf(TEXT("could not create Blueprint %s"), *PackageName); return nullptr; }
		FAssetRegistryModule::AssetCreated(Blueprint);
		Blueprint->MarkPackageDirty();
		return Blueprint;
	}

	void AddOverrideEvents(UBlueprint* Blueprint, UClass* ParentClass, const TArray<FString>& FunctionNames)
	{
		if (!Blueprint || !ParentClass) return;
		UEdGraph* EventGraph = FBlueprintEditorUtils::FindEventGraph(Blueprint);
		if (!EventGraph) return;
		int32 Y = 0;
		for (const FString& FunctionName : FunctionNames)
		{
			const FName Name(*FunctionName);
			if (!ParentClass->FindFunctionByName(Name)) continue;
			bool bAlreadyPresent = false;
			for (UEdGraphNode* Node : EventGraph->Nodes)
			{
				if (UK2Node_Event* Event = Cast<UK2Node_Event>(Node)) bAlreadyPresent |= Event->EventReference.GetMemberName() == Name;
			}
			if (bAlreadyPresent) continue;
			UK2Node_Event* EventNode = NewObject<UK2Node_Event>(EventGraph);
			EventNode->EventReference.SetExternalMember(Name, ParentClass);
			EventNode->bOverrideFunction = true;
			EventGraph->AddNode(EventNode, true, false);
			EventNode->NodePosX = 0;
			EventNode->NodePosY = Y;
			EventNode->AllocateDefaultPins();
			Y += 220;
		}
		FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	}

	UK2Node_CallFunction* AddCallFunctionNode(UBlueprint* Blueprint, UFunction* Function, const TSharedPtr<FJsonObject>& Configuration, FString& Error)
	{
		UEdGraph* EventGraph = Blueprint ? FBlueprintEditorUtils::FindEventGraph(Blueprint) : nullptr;
		if (!EventGraph || !Function) { Error = TEXT("ability EventGraph or task function is unavailable"); return nullptr; }
		UK2Node_CallFunction* Node = NewObject<UK2Node_CallFunction>(EventGraph);
		Node->SetFromFunction(Function);
		EventGraph->AddNode(Node, true, false);
		Node->CreateNewGuid();
		Node->NodePosX = 360;
		Node->NodePosY = 0;
		Node->AllocateDefaultPins();
		if (Configuration.IsValid())
		{
			TSharedPtr<FJsonObject> Inputs = TryGetObject(Configuration, TEXT("inputs"));
			if (Inputs.IsValid())
			{
				for (const auto& Pair : Inputs->Values)
				{
					const FString KeyString(Pair.Key);
					if (UEdGraphPin* Pin = Node->FindPin(FName(*KeyString), EGPD_Input))
					{
						const FString Text = JsonValueAsText(Pair.Value);
						Pin->DefaultValue = Text;
					}
				}
			}

			TSharedPtr<FJsonObject> DelegateLinks = TryGetObject(Configuration, TEXT("delegate_links"));
			if (DelegateLinks.IsValid())
			{
				for (const auto& Pair : DelegateLinks->Values)
				{
					const FString DelegateName(Pair.Key);
					UEdGraphPin* DelegatePin = Node->FindPin(FName(*DelegateName), EGPD_Output);
					if (!DelegatePin || DelegatePin->PinType.PinCategory != UEdGraphSchema_K2::PC_Delegate) continue;

					FString EventName = FString::Printf(TEXT("Handle_%s"), *DelegateName);
					int32 EventX = Node->NodePosX + 420;
					int32 EventY = Node->NodePosY + 220 * DelegateLinks->Values.Num();
					if (Pair.Value.IsValid() && Pair.Value->Type == EJson::String)
					{
						EventName = Pair.Value->AsString();
					}
					else if (Pair.Value.IsValid() && Pair.Value->Type == EJson::Object)
					{
						const TSharedPtr<FJsonObject> Link = Pair.Value->AsObject();
						if (Link.IsValid())
						{
							Link->TryGetStringField(TEXT("event"), EventName);
							Link->TryGetNumberField(TEXT("x"), EventX);
							Link->TryGetNumberField(TEXT("y"), EventY);
						}
					}

					const UFunction* DelegateSignature = Cast<UFunction>(DelegatePin->PinType.PinSubCategoryObject.Get());
					if (!DelegateSignature) continue;
					UK2Node_CustomEvent* EventNode = UK2Node_CustomEvent::CreateFromFunction(
						FVector2D(EventX, EventY), EventGraph, EventName, DelegateSignature, false);
					if (!EventNode) continue;
					if (UEdGraphPin* EventDelegatePin = EventNode->GetDelegatePin())
					{
						DelegatePin->MakeLinkTo(EventDelegatePin);
					}
				}
			}
		}
		FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
		return Node;
	}

}

FString UAnimLocoMoverGasLibrary::ResolveReflectedClassPath(const FString& CandidateClassPath)
{
	if (UClass* Class = ResolveClass(CandidateClassPath)) return Class->GetPathName();
	return FString();
}

FString UAnimLocoMoverGasLibrary::ConfigureMoverComponent(const FString& CharacterBlueprintPath, const FString& ConfigurationJson, bool bDryRun)
{
	const TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	Out->SetStringField(TEXT("tool"), TEXT("configure_mover_component"));
	Out->SetStringField(TEXT("asset"), CharacterBlueprintPath);
	Out->SetBoolField(TEXT("dry_run"), bDryRun);
	UBlueprint* Blueprint = LoadBlueprint(CharacterBlueprintPath);
	if (!Blueprint) { SetError(Out, FString::Printf(TEXT("Could not load Character/Pawn blueprint '%s'"), *CharacterBlueprintPath)); return JsonToString(Out); }
	UObject* Component = FindMoverComponent(Blueprint);
	if (!Component) { SetError(Out, TEXT("No reflected Mover component template or CDO property found")); return JsonToString(Out); }
	const TSharedPtr<FJsonObject> Configuration = ParseObject(ConfigurationJson);
	TArray<FString> Added;
	TArray<FString> Failed;
	TSharedPtr<FJsonObject> Modes;
	if (Configuration.IsValid() && (Modes = TryGetObject(Configuration, TEXT("movement_modes"))).IsValid())
	{
		UAnimLocoGuardLibrary::PrepareObjectForTransaction(Component);
		ConfigureMovementModes(Component, Modes, Added, Failed);
	}
	else if (Configuration.IsValid())
	{
		const TSharedPtr<FJsonValue> ModesValue = Configuration->TryGetField(TEXT("movement_modes"));
		if (ModesValue.IsValid() && ModesValue->Type == EJson::Array)
		{
			TSharedRef<FJsonObject> ModesObject = MakeShared<FJsonObject>();
			for (const TSharedPtr<FJsonValue>& Value : ModesValue->AsArray())
			{
				const TSharedPtr<FJsonObject> Mode = Value.IsValid() ? Value->AsObject() : nullptr;
				if (!Mode.IsValid()) continue;
				FString Name;
				if (!Mode->TryGetStringField(TEXT("name"), Name)) Mode->TryGetStringField(TEXT("key"), Name);
				if (Name.IsEmpty()) continue;
				ModesObject->SetObjectField(Name, Mode.ToSharedRef());
			}
			UAnimLocoGuardLibrary::PrepareObjectForTransaction(Component);
			ConfigureMovementModes(Component, ModesObject, Added, Failed);
		}
	}
	const TArray<TSharedPtr<FJsonValue>>* Settings = nullptr;
	if (Configuration.IsValid() && Configuration->TryGetArrayField(TEXT("shared_settings"), Settings) && Settings)
	{
		UAnimLocoGuardLibrary::PrepareObjectForTransaction(Component);
		ConfigureSharedSettings(Component, *Settings, Added, Failed);
	}
	if (Configuration.IsValid())
	{
		FString StartingMode;
		if (Configuration->TryGetStringField(TEXT("starting_movement_mode"), StartingMode) && !StartingMode.IsEmpty())
		{
			if (FProperty* Property = FindFProperty<FProperty>(Component->GetClass(), TEXT("StartingMovementMode")))
			{
				UAnimLocoGuardLibrary::PrepareObjectForTransaction(Component);
				if (Property->ImportText_Direct(*StartingMode, Property->ContainerPtrToValuePtr<void>(Component), Component, PPF_None) != nullptr) Added.Add(TEXT("StartingMovementMode"));
				else Failed.Add(TEXT("StartingMovementMode:invalid"));
			}
		}
	}
	if (!bDryRun) { Component->MarkPackageDirty(); FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint); }
	Out->SetBoolField(TEXT("ok"), Failed.IsEmpty());
	Out->SetStringField(TEXT("component_class"), Component->GetClass()->GetPathName());
	Out->SetStringField(TEXT("component"), Component->GetPathName());
	TArray<TSharedPtr<FJsonValue>> AddedJson;
	for (const FString& Value : Added) AddedJson.Add(MakeShared<FJsonValueString>(Value));
	TArray<TSharedPtr<FJsonValue>> FailedJson;
	for (const FString& Value : Failed) FailedJson.Add(MakeShared<FJsonValueString>(Value));
	Out->SetArrayField(TEXT("applied"), AddedJson);
	Out->SetArrayField(TEXT("failed"), FailedJson);
	return JsonToString(Out);
}

FString UAnimLocoMoverGasLibrary::CreateMoverModeOrTransitionBlueprint(const FString& PackagePath, const FString& AssetName, const FString& ParentClassPath, bool bTransition, const FString& ConfigurationJson, bool bDryRun)
{
	const TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	Out->SetStringField(TEXT("tool"), TEXT("create_mover_mode_or_transition_blueprint"));
	UClass* Parent = ResolveClass(ParentClassPath);
	if (!Parent) Parent = ResolveMoverParent(bTransition);
	Out->SetBoolField(TEXT("dry_run"), bDryRun);
	if (!Parent) { SetError(Out, TEXT("Mover parent class is not loaded. Enable the Mover plugin before calling this tool.")); return JsonToString(Out); }
	FString Error;
	UBlueprint* Blueprint = CreateBlueprintAsset(Parent, PackagePath, AssetName, Error);
	if (!Blueprint) { SetError(Out, Error); return JsonToString(Out); }
	AddOverrideEvents(Blueprint, Parent, bTransition ? TArray<FString>{TEXT("OnEvaluate")} : TArray<FString>{TEXT("OnGenerateMove"), TEXT("OnSimulationTick")});
	Out->SetBoolField(TEXT("ok"), true);
	Out->SetBoolField(TEXT("created"), true);
	Out->SetStringField(TEXT("asset"), Blueprint->GetPathName());
	Out->SetStringField(TEXT("parent_class"), Parent->GetPathName());
	Out->SetBoolField(TEXT("transition"), bTransition);
	return JsonToString(Out);
}

FString UAnimLocoMoverGasLibrary::CreateGameplayAbilityBlueprint(const FString& PackagePath, const FString& AssetName, const FString& ConfigurationJson, bool bDryRun)
{
	const TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	Out->SetStringField(TEXT("tool"), TEXT("create_gameplay_ability_blueprint"));
	Out->SetBoolField(TEXT("dry_run"), bDryRun);
	const TSharedPtr<FJsonObject> Configuration = ParseObject(ConfigurationJson);
	FString RequestedParent;
	if (Configuration.IsValid()) Configuration->TryGetStringField(TEXT("parent_class_path"), RequestedParent);
	UClass* Parent = ResolveClass(RequestedParent);
	if (!Parent) Parent = ResolveAbilityParent();
	if (!Parent) { SetError(Out, TEXT("GameplayAbility class is not loaded. Enable GameplayAbilities before calling this tool.")); return JsonToString(Out); }
	FString Error;
	UBlueprint* Blueprint = CreateBlueprintAsset(Parent, PackagePath, AssetName, Error);
	if (!Blueprint) { SetError(Out, Error); return JsonToString(Out); }
	TArray<FString> Applied;
	TArray<FString> Failed;
	if (Blueprint->GeneratedClass && Configuration.IsValid())
	{
		TSharedPtr<FJsonObject> Properties = TryGetObject(Configuration, TEXT("properties"));
		if (!Properties.IsValid()) Properties = MakeShared<FJsonObject>();
		struct FAbilityMapping { const TCHAR* Source; const TCHAR* Destination; };
		const FAbilityMapping Mappings[] = {
			{TEXT("ability_tags"), TEXT("AbilityTags")},
			{TEXT("cancel_abilities_with_tag"), TEXT("CancelAbilitiesWithTag")},
			{TEXT("activation_owned_tags"), TEXT("ActivationOwnedTags")},
			{TEXT("instancing_policy"), TEXT("InstancingPolicy")},
		};
		for (const auto& Mapping : Mappings)
		{
			if (const TSharedPtr<FJsonValue>* Value = Configuration->Values.Find(Mapping.Source)) Properties->SetField(Mapping.Destination, *Value);
		}
		ApplyReflectedProperties(Blueprint->GeneratedClass->GetDefaultObject(), Properties, Applied, Failed);
		FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	}
	Out->SetBoolField(TEXT("ok"), Failed.IsEmpty());
	Out->SetBoolField(TEXT("created"), true);
	Out->SetStringField(TEXT("asset"), Blueprint->GetPathName());
	Out->SetStringField(TEXT("parent_class"), Parent->GetPathName());
	TArray<TSharedPtr<FJsonValue>> AppliedJson;
	for (const FString& Value : Applied) AppliedJson.Add(MakeShared<FJsonValueString>(Value));
	TArray<TSharedPtr<FJsonValue>> FailedJson;
	for (const FString& Value : Failed) FailedJson.Add(MakeShared<FJsonValueString>(Value));
	Out->SetArrayField(TEXT("applied"), AppliedJson);
	Out->SetArrayField(TEXT("failed"), FailedJson);
	return JsonToString(Out);
}

FString UAnimLocoMoverGasLibrary::SpawnLatentTaskNode(const FString& AbilityBlueprintPath, const FString& TaskClassPath, const FString& FunctionName, const FString& ConfigurationJson, bool bDryRun)
{
	const TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	Out->SetStringField(TEXT("tool"), TEXT("spawn_latent_task_node"));
	Out->SetBoolField(TEXT("dry_run"), bDryRun);
	UBlueprint* Blueprint = LoadBlueprint(AbilityBlueprintPath);
	if (!Blueprint) { SetError(Out, FString::Printf(TEXT("Could not load GameplayAbility blueprint '%s'"), *AbilityBlueprintPath)); return JsonToString(Out); }
	UClass* TaskClass = ResolveClass(TaskClassPath);
	if (!TaskClass) TaskClass = ResolveFirstClass({TEXT("/Script/GameplayAbilities.AbilityTask_PlayMontageAndWait"), TEXT("AbilityTask_PlayMontageAndWait")});
	const FName Function = FunctionName.IsEmpty() ? FName(TEXT("CreatePlayMontageAndWaitProxy")) : FName(*FunctionName);
	UFunction* TaskFunction = nullptr;
	if (TaskClass)
	{
		// The Python surface often supplies a display title such as
		// "PlayMontageAndWait", so do not treat an arbitrary exact match as the
		// factory.  Ability-task delegate callbacks such as OnMontageEnded are
		// also reflected UFunctions and must never become the call node.
		if (UFunction* Requested = TaskClass->FindFunctionByName(Function))
		{
			const FString RequestedName = Requested->GetName();
			if (RequestedName.StartsWith(TEXT("Create"), ESearchCase::IgnoreCase) &&
				(RequestedName.Contains(TEXT("Montage"), ESearchCase::IgnoreCase) || RequestedName.Contains(TEXT("Wait"), ESearchCase::IgnoreCase)))
			{
				TaskFunction = Requested;
			}
		}
		if (!TaskFunction)
		{
			for (TFieldIterator<UFunction> It(TaskClass, EFieldIteratorFlags::IncludeSuper); It; ++It)
			{
				const FString CandidateName = It->GetName();
				if (CandidateName.StartsWith(TEXT("Create"), ESearchCase::IgnoreCase) &&
					(CandidateName.Contains(TEXT("Montage"), ESearchCase::IgnoreCase) || CandidateName.Contains(TEXT("Wait"), ESearchCase::IgnoreCase)))
				{
					TaskFunction = *It;
					break;
				}
			}
		}
		if (!TaskFunction)
		{
			TaskFunction = TaskClass->FindFunctionByName(Function);
		}
	}
	if (!TaskFunction && TaskClass)
	{
		for (TFieldIterator<UFunction> It(TaskClass, EFieldIteratorFlags::IncludeSuper); It; ++It)
		{
			if (It->GetName().Contains(TEXT("Montage"), ESearchCase::IgnoreCase) || It->GetName().Contains(TEXT("Wait"), ESearchCase::IgnoreCase)) { TaskFunction = *It; break; }
		}
	}
	if (!TaskFunction) { SetError(Out, TEXT("No latent task factory function was found on the requested class")); return JsonToString(Out); }
	FString Error;
	UK2Node_CallFunction* Node = AddCallFunctionNode(Blueprint, TaskFunction, ParseObject(ConfigurationJson), Error);
	if (!Node) { SetError(Out, Error); return JsonToString(Out); }

	// A GAS task factory returns the task object. Its BlueprintAssignable delegates
	// are reflected properties on that returned object, so they do not appear as
	// output pins on the factory call node itself. Record both views for callers.
	TArray<TSharedPtr<FJsonValue>> NodePins;
	UEdGraphPin* TaskObjectPin = nullptr;
	for (UEdGraphPin* Pin : Node->Pins)
	{
		if (!Pin) continue;
		TSharedRef<FJsonObject> PinObject = MakeShared<FJsonObject>();
		PinObject->SetStringField(TEXT("name"), Pin->PinName.ToString());
		PinObject->SetStringField(TEXT("direction"), Pin->Direction == EGPD_Input ? TEXT("input") : TEXT("output"));
		PinObject->SetStringField(TEXT("category"), Pin->PinType.PinCategory.ToString());
		PinObject->SetStringField(TEXT("subcategory"), Pin->PinType.PinSubCategory.ToString());
		if (Pin->PinType.PinSubCategoryObject.IsValid()) PinObject->SetStringField(TEXT("subcategory_object"), Pin->PinType.PinSubCategoryObject->GetPathName());
		NodePins.Add(MakeShared<FJsonValueObject>(PinObject));
		if (Pin->Direction == EGPD_Output && Pin->PinType.PinCategory == UEdGraphSchema_K2::PC_Object &&
			Pin->PinType.PinSubCategoryObject.Get() == TaskClass)
		{
			TaskObjectPin = Pin;
		}
	}

	TArray<TSharedPtr<FJsonValue>> DelegatePins;
	TArray<TSharedPtr<FJsonValue>> BoundDelegates;
	const TSharedPtr<FJsonObject> Configuration = ParseObject(ConfigurationJson);
	const TSharedPtr<FJsonObject> DelegateLinks = TryGetObject(Configuration, TEXT("delegate_links"));
	UEdGraph* EventGraph = FBlueprintEditorUtils::FindEventGraph(Blueprint);
	int32 DelegateIndex = 0;
	if (TaskClass && EventGraph)
	{
		for (TFieldIterator<FMulticastDelegateProperty> It(TaskClass, EFieldIteratorFlags::IncludeSuper); It; ++It)
		{
			FMulticastDelegateProperty* DelegateProperty = *It;
			if (!DelegateProperty) continue;
			const FString DelegateName = DelegateProperty->GetName();
			DelegatePins.Add(MakeShared<FJsonValueString>(DelegateName));

			FString EventName = DelegateName + TEXT("_Event");
			if (DelegateLinks.IsValid()) DelegateLinks->TryGetStringField(DelegateName, EventName);
			if (EventName.IsEmpty()) EventName = DelegateName + TEXT("_Event");

			UK2Node_AddDelegate* BindNode = NewObject<UK2Node_AddDelegate>(EventGraph);
			BindNode->SetFromProperty(DelegateProperty, false, TaskClass);
			UFunction* SignatureFunction = BindNode->GetDelegateSignature(true);
			if (!SignatureFunction) continue;
			EventGraph->AddNode(BindNode, true, false);
			BindNode->CreateNewGuid();
			BindNode->NodePosX = 760;
			BindNode->NodePosY = DelegateIndex * 220;
			BindNode->AllocateDefaultPins();
			if (TaskObjectPin)
			{
				if (UEdGraphPin* SelfPin = BindNode->FindPin(UEdGraphSchema_K2::PN_Self, EGPD_Input))
				{
					EventGraph->GetSchema()->TryCreateConnection(TaskObjectPin, SelfPin);
				}
			}
			if (UK2Node_CustomEvent* EventNode = UK2Node_CustomEvent::CreateFromFunction(
				FVector2D(560, DelegateIndex * 220), EventGraph, EventName, SignatureFunction, false))
			{
				if (UEdGraphPin* OutDelegatePin = EventNode->FindPin(UK2Node_CustomEvent::DelegateOutputName))
				{
					if (UEdGraphPin* InDelegatePin = BindNode->GetDelegatePin())
					{
						EventGraph->GetSchema()->TryCreateConnection(OutDelegatePin, InDelegatePin);
					}
				}
			}
			TSharedRef<FJsonObject> Bound = MakeShared<FJsonObject>();
			Bound->SetStringField(TEXT("delegate"), DelegateName);
			Bound->SetStringField(TEXT("event"), EventName);
			BoundDelegates.Add(MakeShared<FJsonValueObject>(Bound));
			++DelegateIndex;
		}
	}
	if (DelegateIndex > 0) FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	Out->SetBoolField(TEXT("ok"), true);
	Out->SetStringField(TEXT("asset"), Blueprint->GetPathName());
	Out->SetStringField(TEXT("node_guid"), Node->NodeGuid.ToString());
	Out->SetStringField(TEXT("function"), TaskFunction->GetPathName());
	Out->SetArrayField(TEXT("delegate_pins"), DelegatePins);
	Out->SetArrayField(TEXT("node_pins"), NodePins);
	Out->SetArrayField(TEXT("bound_delegates"), BoundDelegates);
	Out->SetStringField(TEXT("delegate_binding_note"), TEXT("Factory return pins are bound to reflected BlueprintAssignable delegates, with custom events for OnCompleted, OnBlendOut, OnInterrupted and OnCancelled when those properties exist."));
	return JsonToString(Out);
}
