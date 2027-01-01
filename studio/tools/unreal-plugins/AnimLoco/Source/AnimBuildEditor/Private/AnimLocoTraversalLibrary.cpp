#include "AnimLocoTraversalLibrary.h"

#include "Animation/AnimNotifies/AnimNotifyState.h"
#include "Animation/AnimNotifies/AnimNotify.h"
#include "Animation/AnimSequenceBase.h"
#include "Animation/AnimTypes.h"
#include "AnimationBlueprintLibrary.h"
#include "AnimBuildChooserLibrary.h"
#include "Chooser.h"
#include "IObjectChooser.h"
#include "EnumColumn.h"
#include "OutputEnumColumn.h"
#include "ObjectChooser_Asset.h"
#include "Dom/JsonObject.h"
#include "Dom/JsonValue.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "UObject/Package.h"
#include "UObject/SoftObjectPath.h"
#include "UObject/UnrealType.h"
#include "StructUtils/InstancedStruct.h"

namespace
{
	FString ToJson(const TSharedRef<FJsonObject>& Object)
	{
		FString Result;
		const TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&Result);
		FJsonSerializer::Serialize(Object, Writer);
		return Result;
	}

	UAnimSequenceBase* LoadAnimation(const FString& Path)
	{
		const FString PackagePath = Path.Contains(TEXT(".")) ? Path.Left(Path.Find(TEXT("."))) : Path;
		return Cast<UAnimSequenceBase>(StaticLoadObject(UAnimSequenceBase::StaticClass(), nullptr, *PackagePath));
	}

	FString ExportProperty(const FProperty* Property, const void* Value, UObject* Owner)
	{
		FString Text;
		if (Property && Value)
		{
			Property->ExportTextItem_Direct(Text, Value, nullptr, Owner, PPF_None);
		}
		return Text;
	}

	TSharedRef<FJsonObject> DumpProperties(const UStruct* Struct, const void* Memory, UObject* Owner)
	{
		const TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
		if (!Struct || !Memory)
		{
			return Out;
		}
		for (TFieldIterator<FProperty> It(Struct); It; ++It)
		{
			const FProperty* Property = *It;
			if (!Property || Property->HasAnyPropertyFlags(CPF_Transient) || Property->GetName().EndsWith(TEXT("_DEPRECATED")))
			{
				continue;
			}
			const void* Value = Property->ContainerPtrToValuePtr<void>(Memory);
			Out->SetStringField(Property->GetName(), ExportProperty(Property, Value, Owner));
		}
		return Out;
	}

	TSharedPtr<FJsonValue> JsonValueToField(const TSharedPtr<FJsonValue>& Value)
	{
		if (!Value.IsValid())
		{
			return MakeShared<FJsonValueNull>();
		}
		return Value;
	}

	FProperty* FindPropertyFlexible(const UStruct* Struct, const FString& Name)
	{
		if (!Struct || Name.IsEmpty())
		{
			return nullptr;
		}
		if (FProperty* Exact = FindFProperty<FProperty>(Struct, FName(*Name)))
		{
			return Exact;
		}
		FString CompactQuery = Name;
		CompactQuery.ReplaceInline(TEXT("_"), TEXT(""));
		for (TFieldIterator<FProperty> It(Struct); It; ++It)
		{
			FProperty* Prop = *It;
			if (!Prop)
			{
				continue;
			}
			const FString PropName = Prop->GetName();
			if (PropName.Equals(Name, ESearchCase::IgnoreCase))
			{
				return Prop;
			}
			FString CompactProp = PropName;
			CompactProp.ReplaceInline(TEXT("_"), TEXT(""));
			if (CompactProp.Equals(CompactQuery, ESearchCase::IgnoreCase))
			{
				return Prop;
			}
		}
		return nullptr;
	}

	UObject* EnsureSubobjectForProperty(UObject* Owner, const FObjectPropertyBase* ObjectProperty, const TSharedPtr<FJsonObject>& ObjectValue)
	{
		if (!Owner || !ObjectProperty)
		{
			return nullptr;
		}
		UObject* Child = ObjectProperty->GetObjectPropertyValue(ObjectProperty->ContainerPtrToValuePtr<void>(Owner));
		if (Child)
		{
			return Child;
		}
		UClass* TargetClass = nullptr;
		if (ObjectValue.IsValid())
		{
			FString ClassPath;
			if (!ObjectValue->TryGetStringField(TEXT("class_path"), ClassPath))
			{
				ObjectValue->TryGetStringField(TEXT("class"), ClassPath);
			}
			if (!ClassPath.IsEmpty())
			{
				TargetClass = StaticLoadClass(UObject::StaticClass(), nullptr, *ClassPath);
			}
		}
		if (!TargetClass && ObjectProperty->PropertyClass)
		{
			if (ObjectProperty->PropertyClass->GetName().Contains(TEXT("RootMotionModifier")))
			{
				TargetClass = StaticLoadClass(UObject::StaticClass(), nullptr, TEXT("/Script/MotionWarping.RootMotionModifier_SkewWarp"));
			}
			if (!TargetClass && !ObjectProperty->PropertyClass->HasAnyClassFlags(CLASS_Abstract))
			{
				TargetClass = ObjectProperty->PropertyClass;
			}
		}
		if (!TargetClass || !ObjectProperty->PropertyClass || !TargetClass->IsChildOf(ObjectProperty->PropertyClass))
		{
			return nullptr;
		}
		Owner->Modify();
		Child = NewObject<UObject>(Owner, TargetClass, NAME_None, RF_Transactional);
		if (Child)
		{
			ObjectProperty->SetObjectPropertyValue(ObjectProperty->ContainerPtrToValuePtr<void>(Owner), Child);
		}
		return Child;
	}

	bool SetPropertyFromJson(UObject* Object, const FString& Name, const TSharedPtr<FJsonValue>& JsonValue)
	{
		if (!Object || !JsonValue.IsValid())
		{
			return false;
		}
		FProperty* Property = FindPropertyFlexible(Object->GetClass(), Name);
		if (!Property)
		{
			// Forward top-level MotionWarping modifier fields (e.g. WarpTargetName) into RootMotionModifier if present.
			if (Object->GetClass()->GetName().Contains(TEXT("MotionWarping")))
			{
				if (const FObjectPropertyBase* ModifierProp = CastField<FObjectPropertyBase>(FindFProperty<FProperty>(Object->GetClass(), TEXT("RootMotionModifier"))))
				{
					if (UObject* Modifier = EnsureSubobjectForProperty(Object, ModifierProp, nullptr))
					{
						if (FindPropertyFlexible(Modifier->GetClass(), Name))
						{
							return SetPropertyFromJson(Modifier, Name, JsonValue);
						}
					}
				}
			}
			return false;
		}
		if (JsonValue->Type == EJson::Object)
		{
			if (const FObjectPropertyBase* ObjectProperty = CastField<FObjectPropertyBase>(Property))
			{
				const TSharedPtr<FJsonObject> ObjectValue = JsonValue->AsObject();
				if (!ObjectValue.IsValid())
				{
					return false;
				}
				UObject* Child = EnsureSubobjectForProperty(Object, ObjectProperty, ObjectValue);
				if (!Child)
				{
					return false;
				}
				Child->Modify();
				bool bAllApplied = true;
				for (const auto& Pair : ObjectValue->Values)
				{
					const FString KeyStr(Pair.Key);
					if (KeyStr.Equals(TEXT("class"), ESearchCase::IgnoreCase) || KeyStr.Equals(TEXT("class_path"), ESearchCase::IgnoreCase))
					{
						continue;
					}
					bAllApplied &= SetPropertyFromJson(Child, KeyStr, Pair.Value);
				}
				Child->PostEditChange();
				return bAllApplied;
			}
		}
		Object->Modify();
		FString Text;
		switch (JsonValue->Type)
		{
		case EJson::Boolean:
			Text = JsonValue->AsBool() ? TEXT("True") : TEXT("False");
			break;
		case EJson::Number:
			Text = FString::SanitizeFloat(JsonValue->AsNumber());
			break;
		case EJson::String:
			Text = JsonValue->AsString();
			break;
		default:
			{
				const TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&Text);
				FJsonSerializer::Serialize(JsonValue, TEXT(""), Writer);
			}
			break;
		}
		return Property->ImportText_Direct(*Text, Property->ContainerPtrToValuePtr<void>(Object), Object, PPF_None) != nullptr;
	}

	TSharedPtr<FJsonObject> ParseObject(const FString& Json)
	{
		TSharedPtr<FJsonObject> Object;
		const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Json);
		FJsonSerializer::Deserialize(Reader, Object);
		return Object;
	}

	bool ResolveEnumValue(const UEnum* Enum, const FString& Query, uint8& OutValue, FName& OutName)
	{
		if (!Enum)
		{
			return false;
		}
		const FString Clean = Query.TrimStartAndEnd();
		const int32 Count = FMath::Max(0, Enum->NumEnums() - 1);
		for (int32 Index = 0; Index < Count; ++Index)
		{
			if (Enum->GetNameStringByIndex(Index).Equals(Clean, ESearchCase::IgnoreCase) ||
				Enum->GetDisplayNameTextByIndex(Index).ToString().Equals(Clean, ESearchCase::IgnoreCase))
			{
				OutValue = static_cast<uint8>(Enum->GetValueByIndex(Index));
				OutName = Enum->GetNameByIndex(Index);
				return true;
			}
		}
		return false;
	}
}

FString UAnimLocoTraversalLibrary::DumpAnimNotifiesDetailed(const FString& AnimationAssetPath)
{
	const TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UAnimSequenceBase* Animation = LoadAnimation(AnimationAssetPath);
	if (!Animation)
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), FString::Printf(TEXT("Animation asset not found: %s"), *AnimationAssetPath));
		return ToJson(Out);
	}

	Out->SetBoolField(TEXT("ok"), true);
	Out->SetStringField(TEXT("asset"), Animation->GetPathName());
	Out->SetStringField(TEXT("class"), Animation->GetClass()->GetPathName());
	TArray<TSharedPtr<FJsonValue>> EventsJson;
	TArray<FAnimNotifyEvent> Events;
	UAnimationBlueprintLibrary::GetAnimationNotifyEvents(Animation, Events);
	for (int32 Index = 0; Index < Events.Num(); ++Index)
	{
		const FAnimNotifyEvent& Event = Events[Index];
		const TSharedRef<FJsonObject> EventJson = MakeShared<FJsonObject>();
		EventJson->SetNumberField(TEXT("index"), Index);
		EventJson->SetNumberField(TEXT("trigger_time"), UAnimationBlueprintLibrary::GetAnimNotifyEventTriggerTime(Event));
		EventJson->SetNumberField(TEXT("duration"), UAnimationBlueprintLibrary::GetAnimNotifyEventDuration(Event));
		EventJson->SetNumberField(TEXT("end_time"), UAnimationBlueprintLibrary::GetAnimNotifyEventTriggerTime(Event) + UAnimationBlueprintLibrary::GetAnimNotifyEventDuration(Event));
		EventJson->SetObjectField(TEXT("event_properties"), DumpProperties(FAnimNotifyEvent::StaticStruct(), &Event, Animation));
		if (Event.NotifyStateClass)
		{
			EventJson->SetStringField(TEXT("notify_class"), Event.NotifyStateClass->GetClass()->GetPathName());
			EventJson->SetObjectField(TEXT("notify_properties"), DumpProperties(Event.NotifyStateClass->GetClass(), Event.NotifyStateClass, Event.NotifyStateClass));
			if (Event.NotifyStateClass->GetClass()->GetName().Contains(TEXT("MotionWarping")))
			{
				if (const FObjectPropertyBase* ModifierProperty = FindFProperty<FObjectPropertyBase>(Event.NotifyStateClass->GetClass(), TEXT("RootMotionModifier")))
				{
					UObject* Modifier = ModifierProperty->GetObjectPropertyValue_InContainer(Event.NotifyStateClass);
					if (Modifier)
					{
						const TSharedRef<FJsonObject> ModifierJson = DumpProperties(Modifier->GetClass(), Modifier, Modifier);
						const TSharedRef<FJsonObject> Canonical = MakeShared<FJsonObject>();
						for (const TCHAR* Name : { TEXT("WarpTargetName"), TEXT("bWarpTranslation"), TEXT("bWarpRotation"), TEXT("bIgnoreZAxis") })
						{
							FString Value;
							if (ModifierJson->TryGetStringField(Name, Value))
							{
								Canonical->SetStringField(Name, Value);
							}
						}
						EventJson->SetObjectField(TEXT("root_motion_modifier_properties"), Canonical);
						EventJson->SetObjectField(TEXT("root_motion_modifier_all_properties"), ModifierJson);
					}
				}
			}
		}
		else if (Event.Notify)
		{
			EventJson->SetStringField(TEXT("notify_class"), Event.Notify->GetClass()->GetPathName());
			EventJson->SetObjectField(TEXT("notify_properties"), DumpProperties(Event.Notify->GetClass(), Event.Notify, Event.Notify));
		}
		EventsJson.Add(MakeShared<FJsonValueObject>(EventJson));
	}
	Out->SetNumberField(TEXT("notify_count"), Events.Num());
	Out->SetArrayField(TEXT("notifies"), EventsJson);
	return ToJson(Out);
}

FString UAnimLocoTraversalLibrary::AddTraversalNotifyStates(const FString& AnimationAssetPath, const FString& NotifySpecsJson, const FString& TrackName, bool bReplaceTrack)
{
	const TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UAnimSequenceBase* Animation = LoadAnimation(AnimationAssetPath);
	if (!Animation)
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), FString::Printf(TEXT("Animation asset not found: %s"), *AnimationAssetPath));
		return ToJson(Out);
	}
	TArray<TSharedPtr<FJsonValue>> Specs;
	const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(NotifySpecsJson);
	if (!FJsonSerializer::Deserialize(Reader, Specs))
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), TEXT("NotifySpecsJson must be a JSON array"));
		return ToJson(Out);
	}
	Animation->Modify();
	if (bReplaceTrack && UAnimationBlueprintLibrary::IsValidAnimNotifyTrackName(Animation, FName(*TrackName)))
	{
		UAnimationBlueprintLibrary::RemoveAnimationNotifyEventsByTrack(Animation, FName(*TrackName));
	}
	if (!UAnimationBlueprintLibrary::IsValidAnimNotifyTrackName(Animation, FName(*TrackName)))
	{
		UAnimationBlueprintLibrary::AddAnimationNotifyTrack(Animation, FName(*TrackName));
	}

	const float PlayLen = FMath::Max(0.02f, Animation->GetPlayLength());
	int32 Added = 0;
	TArray<TSharedPtr<FJsonValue>> Warnings;
	for (const TSharedPtr<FJsonValue>& SpecValue : Specs)
	{
		const TSharedPtr<FJsonObject> Spec = SpecValue.IsValid() ? SpecValue->AsObject() : nullptr;
		if (!Spec.IsValid())
		{
			Warnings.Add(MakeShared<FJsonValueString>(TEXT("notify spec is not an object")));
			continue;
		}
		const FString ClassPath = Spec->GetStringField(TEXT("class_path"));
		UClass* NotifyClass = ClassPath.IsEmpty() ? nullptr : LoadClass<UAnimNotifyState>(nullptr, *ClassPath);
		if (!NotifyClass)
		{
			Warnings.Add(MakeShared<FJsonValueString>(FString::Printf(TEXT("notify class could not be loaded: %s"), *ClassPath)));
			continue;
		}
		const float RawStart = static_cast<float>(Spec->GetNumberField(TEXT("start_time")));
		const float Start = FMath::Clamp(RawStart, 0.0f, FMath::Max(0.0f, PlayLen - 0.01f));
		const float RawDuration = static_cast<float>(Spec->GetNumberField(TEXT("duration")));
		const float Duration = FMath::Clamp(RawDuration, 0.01f, FMath::Max(0.01f, PlayLen - Start));
		if (UAnimationBlueprintLibrary::AddAnimationNotifyStateEvent(Animation, FName(*TrackName), Start, Duration, NotifyClass))
		{
			++Added;
		}
	}
	Animation->PostEditChange();
	Animation->MarkPackageDirty();
	Out->SetBoolField(TEXT("ok"), true);
	Out->SetStringField(TEXT("asset"), Animation->GetPathName());
	Out->SetNumberField(TEXT("added"), Added);
	Out->SetArrayField(TEXT("warnings"), Warnings);
	return ToJson(Out);
}

FString UAnimLocoTraversalLibrary::SetTraversalNotifyProperties(const FString& AnimationAssetPath, int32 NotifyIndex, const FString& PropertiesJson)
{
	const TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UAnimSequenceBase* Animation = LoadAnimation(AnimationAssetPath);
	if (!Animation)
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), FString::Printf(TEXT("Animation asset not found: %s"), *AnimationAssetPath));
		return ToJson(Out);
	}
	TArray<FAnimNotifyEvent> Events;
	UAnimationBlueprintLibrary::GetAnimationNotifyEvents(Animation, Events);
	if (!Events.IsValidIndex(NotifyIndex))
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), TEXT("NotifyIndex is out of range"));
		return ToJson(Out);
	}
	UObject* NotifyObject = Events[NotifyIndex].NotifyStateClass ? static_cast<UObject*>(Events[NotifyIndex].NotifyStateClass) : static_cast<UObject*>(Events[NotifyIndex].Notify);
	const TSharedPtr<FJsonObject> Properties = ParseObject(PropertiesJson);
	if (!NotifyObject || !Properties.IsValid())
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), TEXT("Notify object or PropertiesJson is invalid"));
		return ToJson(Out);
	}
	Animation->Modify();
	NotifyObject->Modify();
	TArray<TSharedPtr<FJsonValue>> Applied;
	TArray<TSharedPtr<FJsonValue>> Unsupported;
	for (const auto& Pair : Properties->Values)
	{
		if (SetPropertyFromJson(NotifyObject, FString(Pair.Key), JsonValueToField(Pair.Value)))
		{
			Applied.Add(MakeShared<FJsonValueString>(FString(Pair.Key)));
		}
		else
		{
			Unsupported.Add(MakeShared<FJsonValueString>(FString(Pair.Key)));
		}
	}
	NotifyObject->PostEditChange();
	Animation->PostEditChange();
	Animation->MarkPackageDirty();
	Out->SetBoolField(TEXT("ok"), Unsupported.IsEmpty());
	Out->SetArrayField(TEXT("applied"), Applied);
	Out->SetArrayField(TEXT("unsupported"), Unsupported);
	return ToJson(Out);
}

FString UAnimLocoTraversalLibrary::BuildOutputEnumChooser(const FString& PackagePath, const FString& AssetName, const FString& ContextClassPath, const FString& PropertyName, const FString& EnumPath, const FString& RowsJson)
{
	const TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UClass* ContextClass = StaticLoadClass(UObject::StaticClass(), nullptr, *ContextClassPath);
	UScriptStruct* ContextStruct = Cast<UScriptStruct>(StaticLoadObject(UScriptStruct::StaticClass(), nullptr, *ContextClassPath));
	UEnum* Enum = Cast<UEnum>(StaticLoadObject(UEnum::StaticClass(), nullptr, *EnumPath));
	if ((!ContextClass && !ContextStruct) || !Enum)
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), TEXT("ContextClassPath or EnumPath could not be loaded"));
		return ToJson(Out);
	}
	UChooserTable* Chooser = ContextClass
		? UAnimBuildChooserLibrary::CreateChooserTable(PackagePath, AssetName, ContextClass)
		: UAnimBuildChooserLibrary::CreateChooserTableWithStruct(PackagePath, AssetName, ContextStruct);
	if (!Chooser)
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), TEXT("Could not create ChooserTable"));
		return ToJson(Out);
	}
	FInstancedStruct Column;
	Column.InitializeAs<FOutputEnumColumn>();
	FOutputEnumColumn& OutputColumn = Column.GetMutable<FOutputEnumColumn>();
	OutputColumn.InputValue.InitializeAs<FEnumContextProperty>();
	FEnumContextProperty& Input = OutputColumn.InputValue.GetMutable<FEnumContextProperty>();
	Input.Binding.PropertyBindingChain = { FName(*PropertyName) };
	Input.Binding.ContextIndex = 0;
#if WITH_EDITORONLY_DATA
	Input.Binding.DisplayName = PropertyName;
	Input.Binding.Enum = Enum;
#endif
	Chooser->ColumnsStructs.Add(MoveTemp(Column));

	TArray<TSharedPtr<FJsonValue>> Rows;
	const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(RowsJson);
	if (!FJsonSerializer::Deserialize(Reader, Rows))
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), TEXT("RowsJson must be a JSON array"));
		return ToJson(Out);
	}
	for (const TSharedPtr<FJsonValue>& Value : Rows)
	{
		const TSharedPtr<FJsonObject> Row = Value.IsValid() ? Value->AsObject() : nullptr;
		if (!Row.IsValid())
		{
			continue;
		}
		const FString ResultPath = Row->GetStringField(TEXT("result"));
		UObject* Result = StaticLoadObject(UObject::StaticClass(), nullptr, *ResultPath);
		if (!Result)
		{
			continue;
		}
		uint8 EnumValue = 0;
		FName EnumName;
		if (!ResolveEnumValue(Enum, Row->GetStringField(TEXT("output")), EnumValue, EnumName))
		{
			continue;
		}
		FChooserOutputEnumRowData Cell;
		Cell.Value = EnumValue;
		Cell.ValueName = EnumName;
		FOutputEnumColumn& ColumnRef = Chooser->ColumnsStructs[0].GetMutable<FOutputEnumColumn>();
		ColumnRef.RowValues.Add(Cell);
		FInstancedStruct ResultStruct;
		ResultStruct.InitializeAs<FAssetChooser>();
		ResultStruct.GetMutable<FAssetChooser>().Asset = Result;
		Chooser->ResultsStructs.Add(MoveTemp(ResultStruct));
		Chooser->DisabledRows.Add(false);
	}
	const TArray<FString> CompileLines = UAnimBuildChooserLibrary::CompileChooser(Chooser);
	Chooser->MarkPackageDirty();
	Out->SetBoolField(TEXT("ok"), true);
	Out->SetStringField(TEXT("chooser"), Chooser->GetPathName());
	Out->SetNumberField(TEXT("row_count"), Chooser->ResultsStructs.Num());
	TArray<TSharedPtr<FJsonValue>> Lines;
	for (const FString& Line : CompileLines)
	{
		Lines.Add(MakeShared<FJsonValueString>(Line));
	}
	Out->SetArrayField(TEXT("compile_report"), Lines);
	return ToJson(Out);
}

FString UAnimLocoTraversalLibrary::BuildInputEnumChooser(const FString& PackagePath, const FString& AssetName, const FString& ContextStructPath, const FString& PropertyName, const FString& EnumPath, const FString& RowsJson)
{
	const TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UScriptStruct* ContextStruct = Cast<UScriptStruct>(StaticLoadObject(UScriptStruct::StaticClass(), nullptr, *ContextStructPath));
	UEnum* Enum = Cast<UEnum>(StaticLoadObject(UEnum::StaticClass(), nullptr, *EnumPath));
	if (!ContextStruct || !Enum)
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), TEXT("ContextStructPath or EnumPath could not be loaded"));
		return ToJson(Out);
	}

	UChooserTable* Chooser = UAnimBuildChooserLibrary::CreateChooserTableWithStruct(PackagePath, AssetName, ContextStruct);
	if (!Chooser || UAnimBuildChooserLibrary::AddEnumColumn(Chooser, FName(*PropertyName), Enum) < 0)
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), TEXT("Could not create input enum Chooser"));
		return ToJson(Out);
	}

	TArray<TSharedPtr<FJsonValue>> Rows;
	const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(RowsJson);
	if (!FJsonSerializer::Deserialize(Reader, Rows))
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), TEXT("RowsJson must be a JSON array"));
		return ToJson(Out);
	}

	int32 Added = 0;
	for (const TSharedPtr<FJsonValue>& Value : Rows)
	{
		const TSharedPtr<FJsonObject> Row = Value.IsValid() ? Value->AsObject() : nullptr;
		if (!Row.IsValid())
		{
			continue;
		}
		const FString ResultPath = Row->GetStringField(TEXT("result"));
		UObject* Result = StaticLoadObject(UObject::StaticClass(), nullptr, *ResultPath);
		const FString Cell = Row->GetStringField(TEXT("cell"));
		if (Result && UAnimBuildChooserLibrary::AddChooserRow(Chooser, Result, {Cell}) >= 0)
		{
			++Added;
		}
	}

	const TArray<FString> CompileLines = UAnimBuildChooserLibrary::CompileChooser(Chooser);
	Chooser->MarkPackageDirty();
	Out->SetBoolField(TEXT("ok"), true);
	Out->SetStringField(TEXT("chooser"), Chooser->GetPathName());
	Out->SetNumberField(TEXT("row_count"), Added);
	TArray<TSharedPtr<FJsonValue>> Lines;
	for (const FString& Line : CompileLines)
	{
		Lines.Add(MakeShared<FJsonValueString>(Line));
	}
	Out->SetArrayField(TEXT("compile_report"), Lines);
	return ToJson(Out);
}

UObject* UAnimLocoTraversalLibrary::EvaluateTraversalChooser(
	UObject* ChooserObject,
	uint8 ParkourAction,
	uint8 Gait,
	float ObstacleHeight,
	float ObstacleDepth,
	float Speed)
{
	UChooserTable* Chooser = Cast<UChooserTable>(ChooserObject);
	UScriptStruct* ContextStruct = Cast<UScriptStruct>(StaticLoadObject(
		UScriptStruct::StaticClass(), nullptr,
		TEXT("/Script/GameAnimationSample.MovementChooserParams")));
	if (!Chooser || !ContextStruct)
	{
		return nullptr;
	}

	FInstancedStruct Params;
	Params.InitializeAs(ContextStruct);
	void* Memory = Params.GetMutableMemory();
	auto SetEnumValue = [Memory, ContextStruct](const TCHAR* PropertyName, uint8 Value)
	{
		if (FProperty* Property = FindFProperty<FProperty>(ContextStruct, PropertyName))
		{
			if (FEnumProperty* EnumProperty = CastField<FEnumProperty>(Property))
			{
					EnumProperty->GetUnderlyingProperty()->SetIntPropertyValue(
						EnumProperty->ContainerPtrToValuePtr<void>(Memory), static_cast<uint64>(Value));
			}
			else if (FNumericProperty* NumericProperty = CastField<FNumericProperty>(Property))
			{
				NumericProperty->SetIntPropertyValue(
					NumericProperty->ContainerPtrToValuePtr<void>(Memory), static_cast<uint64>(Value));
			}
		}
	};
	SetEnumValue(TEXT("Gait"), Gait);
	SetEnumValue(TEXT("ParkourAction"), ParkourAction);
	if (FFloatProperty* HeightProperty = FindFProperty<FFloatProperty>(ContextStruct, TEXT("ObstacleHeight")))
	{
		HeightProperty->SetPropertyValue_InContainer(Memory, ObstacleHeight);
	}
	if (FFloatProperty* DepthProperty = FindFProperty<FFloatProperty>(ContextStruct, TEXT("ObstacleDepth")))
	{
		DepthProperty->SetPropertyValue_InContainer(Memory, ObstacleDepth);
	}
	if (FFloatProperty* SpeedProperty = FindFProperty<FFloatProperty>(ContextStruct, TEXT("Speed")))
	{
		SpeedProperty->SetPropertyValue_InContainer(Memory, Speed);
	}

	FChooserEvaluationContext EvaluationContext;
	EvaluationContext.AddStructViewParam(FStructView(Params));
	UObject* Selected = nullptr;
	UChooserTable::EvaluateChooser(
		EvaluationContext,
		Chooser,
		FObjectChooserBase::FObjectChooserIteratorCallback::CreateLambda(
			[&Selected](UObject* Result)
			{
				if (Result)
				{
					Selected = Result;
				}
				return FObjectChooserBase::EIteratorStatus::Stop;
			}));
	return Selected;
}
