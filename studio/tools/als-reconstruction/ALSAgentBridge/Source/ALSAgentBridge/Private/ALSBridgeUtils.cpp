#include "ALSBridgeUtils.h"

#include "EdGraph/EdGraphPin.h"
#include "Engine/Blueprint.h"
#include "HAL/FileManager.h"
#include "Misc/FileHelper.h"
#include "Misc/OutputDeviceNull.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "UObject/UObjectGlobals.h"

namespace UE::ALSBridge
{
	namespace
	{
		/** Collects import errors from FProperty::ImportText. */
		class FImportErrorCatcher : public FOutputDevice
		{
		public:
			TArray<FString> Errors;
			virtual void Serialize(const TCHAR* V, ELogVerbosity::Type Verbosity, const FName& Category) override
			{
				if (Verbosity <= ELogVerbosity::Warning)
				{
					Errors.Add(V);
				}
			}
		};

		const TSet<FName>& SkippedNames()
		{
			static const TSet<FName> Names = {
				// Layout and editor bookkeeping.
				TEXT("NodePosX"), TEXT("NodePosY"), TEXT("NodeWidth"), TEXT("NodeHeight"), TEXT("NodeGuid"),
				TEXT("bCommentBubblePinned"), TEXT("bCommentBubbleVisible"), TEXT("bCommentBubbleMakeVisible"),
				TEXT("bHasCompilerMessage"), TEXT("ErrorType"), TEXT("ErrorMsg"), TEXT("NodeUpgradeMessage"),
				TEXT("DeprecatedPins"), TEXT("AdvancedPinDisplay"), TEXT("bDisplayAsDisabled"), TEXT("BlueprintUsage"),
				TEXT("GraphGuid"), TEXT("InterfaceGuid"), TEXT("LastEditedDocuments"), TEXT("ThumbnailInfo"),
				TEXT("Breakpoints"), TEXT("WatchedPins"), TEXT("DeprecatedPinWatches"), TEXT("Bookmarks"), TEXT("BookmarkNodes"),
				TEXT("PoseWatches"), TEXT("PoseWatchFolders"), TEXT("BlueprintGuid"), TEXT("BlueprintSystemVersion"),
				TEXT("CategorySorting"), TEXT("SearchGuid"),
				// Structure handled explicitly by the exporter/builder.
				TEXT("Nodes"), TEXT("SubGraphs"), TEXT("Schema"), TEXT("BoundGraph"), TEXT("EditorStateMachineGraph"),
				TEXT("CustomTransitionGraph"), TEXT("UbergraphPages"), TEXT("FunctionGraphs"), TEXT("DelegateSignatureGraphs"),
				TEXT("MacroGraphs"), TEXT("IntermediateGeneratedGraphs"), TEXT("EventGraphs"), TEXT("NewVariables"),
				TEXT("ImplementedInterfaces"), TEXT("GeneratedClass"), TEXT("SkeletonGeneratedClass"), TEXT("ParentClass"),
				TEXT("SimpleConstructionScript"), TEXT("InheritableComponentHandler"), TEXT("ComponentTemplates"),
				TEXT("Timelines"), TEXT("TargetSkeleton"), TEXT("AnimBlueprintExtensions"), TEXT("OwnerAnimGraphNode"),
				TEXT("MyResultNode"), TEXT("EntryNode"),
				// Compiler output.
				TEXT("UberGraphFrame"), TEXT("UberGraphFramePointerProperty"), TEXT("bRecompileOnLoad"), TEXT("Status"),
				TEXT("bHasBeenRegenerated"), TEXT("bIsRegeneratingOnLoad"), TEXT("CrcLastCompiledCDO"), TEXT("CrcLastCompiledSignature"),
			};
			return Names;
		}
	}

	void AddFail(FALSBridgeResult& Result, const FString& Issue)
	{
		Result.Status = TEXT("FAIL");
		Result.Issues.Add(Issue);
	}

	void AddNotAssessed(FALSBridgeResult& Result, const FString& Issue)
	{
		if (Result.Status != TEXT("FAIL"))
		{
			Result.Status = TEXT("NOT_ASSESSED");
		}
		Result.Issues.Add(Issue);
	}

	void SetData(FALSBridgeResult& Result, const TSharedRef<FJsonObject>& Json)
	{
		FString Text;
		const TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&Text);
		FJsonSerializer::Serialize(Json, Writer);
		Result.Data = MoveTemp(Text);
	}

	bool WriteJsonFile(FALSBridgeResult& Result, const FString& File, const TSharedRef<FJsonObject>& Json)
	{
		FString Text;
		const TSharedRef<TJsonWriter<TCHAR, TPrettyJsonPrintPolicy<TCHAR>>> Writer = TJsonWriterFactory<TCHAR, TPrettyJsonPrintPolicy<TCHAR>>::Create(&Text);
		if (!FJsonSerializer::Serialize(Json, Writer))
		{
			AddFail(Result, FString::Printf(TEXT("Could not serialize JSON for %s."), *File));
			return false;
		}
		IFileManager::Get().MakeDirectory(*FPaths::GetPath(File), true);
		if (!FFileHelper::SaveStringToFile(Text, *File, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM))
		{
			AddFail(Result, FString::Printf(TEXT("Could not write %s."), *File));
			return false;
		}
		Result.OutputFile = FPaths::ConvertRelativePathToFull(File);
		return true;
	}

	TSharedPtr<FJsonObject> ReadJsonFile(FALSBridgeResult& Result, const FString& File)
	{
		FString Text;
		if (!FFileHelper::LoadFileToString(Text, *File))
		{
			AddFail(Result, FString::Printf(TEXT("Could not read %s."), *File));
			return nullptr;
		}
		TSharedPtr<FJsonObject> Json;
		const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Text);
		if (!FJsonSerializer::Deserialize(Reader, Json) || !Json.IsValid())
		{
			AddFail(Result, FString::Printf(TEXT("%s is not a JSON object: %s"), *File, *Reader->GetErrorMessage()));
			return nullptr;
		}
		return Json;
	}

	FString PackageOf(const FString& ObjectPath)
	{
		FString Path = ObjectPath;
		int32 Index;
		if (Path.FindChar(TEXT('.'), Index))
		{
			Path.LeftInline(Index);
		}
		if (Path.FindChar(TEXT(':'), Index))
		{
			Path.LeftInline(Index);
		}
		return Path;
	}

	UObject* LoadAssetByPath(const FString& InPath)
	{
		FString Path = InPath.TrimStartAndEnd();
		if (Path.IsEmpty() || Path == TEXT("None"))
		{
			return nullptr;
		}
		// Strip Class'...' wrappers.
		int32 Quote;
		if (Path.FindChar(TEXT('\''), Quote) && Path.EndsWith(TEXT("'")))
		{
			Path = Path.Mid(Quote + 1, Path.Len() - Quote - 2);
		}
		if (!Path.Contains(TEXT(".")))
		{
			Path = Path + TEXT(".") + FPackageName::GetShortName(Path);
		}
		UObject* Object = StaticFindObject(UObject::StaticClass(), nullptr, *Path);
		if (!Object && (Path.StartsWith(TEXT("/Script/")) || FPackageName::DoesPackageExist(PackageOf(Path))))
		{
			// Only load what exists on disk: loading a missing path leaves an empty package in memory.
			Object = StaticLoadObject(UObject::StaticClass(), nullptr, *Path);
		}
		return Object;
	}

	UClass* LoadClassByPath(const FString& InPath)
	{
		FString Path = InPath.TrimStartAndEnd();
		if (Path.IsEmpty() || Path == TEXT("None"))
		{
			return nullptr;
		}
		if (UClass* Found = FindObject<UClass>(nullptr, *Path))
		{
			return Found;
		}
		if (Path.StartsWith(TEXT("/Script/")))
		{
			return LoadObject<UClass>(nullptr, *Path);
		}
		UObject* Object = LoadAssetByPath(Path);
		if (UClass* AsClass = Cast<UClass>(Object))
		{
			return AsClass;
		}
		if (const UBlueprint* Blueprint = Cast<UBlueprint>(Object))
		{
			return Blueprint->GeneratedClass;
		}
		if (!Path.EndsWith(TEXT("_C")))
		{
			return LoadClassByPath(Path + TEXT("_C"));
		}
		return nullptr;
	}

	FString PinTypeToText(const FEdGraphPinType& Type)
	{
		FString Text;
		FEdGraphPinType::StaticStruct()->ExportText(Text, &Type, nullptr, nullptr, PPF_None, nullptr);
		return Text;
	}

	bool PinTypeFromText(const FString& Text, FEdGraphPinType& OutType, FString& OutError)
	{
		FImportErrorCatcher Catcher;
		const TCHAR* End = FEdGraphPinType::StaticStruct()->ImportText(*Text, &OutType, nullptr, PPF_None, &Catcher, TEXT("FEdGraphPinType"));
		if (!End || Catcher.Errors.Num())
		{
			OutError = Catcher.Errors.Num() ? FString::Join(Catcher.Errors, TEXT("; ")) : TEXT("ImportText returned null");
			return false;
		}
		return true;
	}

	FString PinTypeToShortString(const FEdGraphPinType& Type)
	{
		FString Result = Type.PinCategory.ToString();
		if (!Type.PinSubCategory.IsNone())
		{
			Result += TEXT(":") + Type.PinSubCategory.ToString();
		}
		if (const UObject* SubObject = Type.PinSubCategoryObject.Get())
		{
			Result += TEXT("<") + SubObject->GetName() + TEXT(">");
		}
		switch (Type.ContainerType)
		{
		case EPinContainerType::Array: Result = TEXT("Array of ") + Result; break;
		case EPinContainerType::Set: Result = TEXT("Set of ") + Result; break;
		case EPinContainerType::Map: Result = TEXT("Map of ") + Result + TEXT(" to ") + Type.PinValueType.TerminalCategory.ToString(); break;
		default: break;
		}
		if (Type.bIsReference)
		{
			Result += TEXT("&");
		}
		return Result;
	}

	bool IsSkippedProperty(const FProperty* Property)
	{
		return Property->HasAnyPropertyFlags(CPF_Transient | CPF_Deprecated | CPF_DuplicateTransient | CPF_NonPIEDuplicateTransient)
			|| SkippedNames().Contains(Property->GetFName());
	}

	namespace
	{
		using FLeafVisitor = TFunctionRef<void(const FString& /*Path*/, const FNumericProperty* /*Leaf*/, void* /*Value*/)>;

		void ForEachFloatLeaf(const FProperty* Property, void* Value, const FString& Path, FLeafVisitor Visit);

		void ForEachFloatLeafInStruct(const UScriptStruct* Struct, void* Data, const FString& Path, FLeafVisitor Visit)
		{
			for (TFieldIterator<FProperty> It(Struct); It; ++It)
			{
				for (int32 Index = 0; Index < It->ArrayDim; ++Index)
				{
					const FString Field = Path + TEXT(".") + It->GetName() + (It->ArrayDim > 1 ? FString::Printf(TEXT("[%d]"), Index) : FString());
					ForEachFloatLeaf(*It, It->ContainerPtrToValuePtr<void>(Data, Index), Field, Visit);
				}
			}
		}

		/** Every float/double leaf under a property value, with a path relative to it ("", ".Field", "[i]", "{i}" set
		 *  element, "<i>k" / "<i>v" map key/value, in logical order). */
		void ForEachFloatLeaf(const FProperty* Property, void* Value, const FString& Path, FLeafVisitor Visit)
		{
			if (const FNumericProperty* Numeric = CastField<FNumericProperty>(Property); Numeric && Numeric->IsFloatingPoint())
			{
				Visit(Path, Numeric, Value);
			}
			else if (const FStructProperty* Struct = CastField<FStructProperty>(Property))
			{
				ForEachFloatLeafInStruct(Struct->Struct, Value, Path, Visit);
			}
			else if (const FArrayProperty* Array = CastField<FArrayProperty>(Property))
			{
				FScriptArrayHelper Helper(Array, Value);
				for (int32 Index = 0; Index < Helper.Num(); ++Index)
				{
					ForEachFloatLeaf(Array->Inner, Helper.GetRawPtr(Index), FString::Printf(TEXT("%s[%d]"), *Path, Index), Visit);
				}
			}
			else if (const FSetProperty* Set = CastField<FSetProperty>(Property))
			{
				FScriptSetHelper Helper(Set, Value);
				int32 Logical = 0;
				for (int32 Index = 0; Index < Helper.GetMaxIndex(); ++Index)
				{
					if (Helper.IsValidIndex(Index))
					{
						ForEachFloatLeaf(Set->ElementProp, Helper.GetElementPtr(Index), FString::Printf(TEXT("%s{%d}"), *Path, Logical++), Visit);
					}
				}
			}
			else if (const FMapProperty* Map = CastField<FMapProperty>(Property))
			{
				FScriptMapHelper Helper(Map, Value);
				int32 Logical = 0;
				for (int32 Index = 0; Index < Helper.GetMaxIndex(); ++Index)
				{
					if (Helper.IsValidIndex(Index))
					{
						ForEachFloatLeaf(Map->KeyProp, Helper.GetKeyPtr(Index), FString::Printf(TEXT("%s<%d>k"), *Path, Logical), Visit);
						ForEachFloatLeaf(Map->ValueProp, Helper.GetValuePtr(Index), FString::Printf(TEXT("%s<%d>v"), *Path, Logical), Visit);
						++Logical;
					}
				}
			}
		}

		/** The text form UE writes ("%f") does not give this value back. */
		FString LossyBits(const FNumericProperty* Leaf, const void* Value)
		{
			if (Leaf->IsA<FFloatProperty>())
			{
				const float V = *static_cast<const float*>(Value);
				const float Back = FCString::Atof(*LexToString(V));
				uint32 A, B;
				FMemory::Memcpy(&A, &V, 4);
				FMemory::Memcpy(&B, &Back, 4);
				return A == B ? FString() : FString::Printf(TEXT("%08X"), A);
			}
			// Doubles (UE5 transforms) carry ~1e-14 noise from quaternion round trips the editor itself makes; only a loss
			// at the scale of the 6-decimal text (beyond 1e-9 relative) is recorded.
			const double V = *static_cast<const double*>(Value);
			const double Back = FCString::Atod(*LexToString(V));
			if (FMath::Abs(Back - V) <= 1e-9 * FMath::Max(1.0, FMath::Abs(V)))
			{
				return FString();
			}
			uint64 A;
			FMemory::Memcpy(&A, &V, 8);
			return FString::Printf(TEXT("%016llX"), A);
		}

		FString EncodeExact(TFunctionRef<void(FLeafVisitor)> Walk)
		{
			TArray<FString> Parts;
			Walk([&Parts](const FString& Path, const FNumericProperty* Leaf, void* Value)
			{
				const FString Bits = LossyBits(Leaf, Value);
				if (!Bits.IsEmpty())
				{
					Parts.Add(Path + TEXT("=") + Bits);
				}
			});
			return FString::Join(Parts, TEXT(";"));
		}

		bool DecodeExact(const FString& Encoded, TFunctionRef<void(FLeafVisitor)> Walk, FString& OutError)
		{
			TMap<FString, FString> Wanted;
			TArray<FString> Parts;
			Encoded.ParseIntoArray(Parts, TEXT(";"));
			for (const FString& Part : Parts)
			{
				FString Path, Bits;
				if (Part.Split(TEXT("="), &Path, &Bits, ESearchCase::CaseSensitive, ESearchDir::FromEnd))
				{
					Wanted.Add(Path, Bits);
				}
			}
			int32 Applied = 0;
			Walk([&Wanted, &Applied](const FString& Path, const FNumericProperty* Leaf, void* Value)
			{
				const FString* Bits = Wanted.Find(Path);
				if (!Bits)
				{
					return;
				}
				if (Leaf->IsA<FFloatProperty>() && Bits->Len() == 8)
				{
					const uint32 Raw = static_cast<uint32>(FCString::Strtoui64(**Bits, nullptr, 16));
					FMemory::Memcpy(Value, &Raw, 4);
					++Applied;
				}
				else if (Leaf->IsA<FDoubleProperty>() && Bits->Len() == 16)
				{
					const uint64 Raw = FCString::Strtoui64(**Bits, nullptr, 16);
					FMemory::Memcpy(Value, &Raw, 8);
					++Applied;
				}
			});
			if (Applied != Wanted.Num())
			{
				OutError = FString::Printf(TEXT("%d of %d exact float values found no matching leaf"), Wanted.Num() - Applied, Wanted.Num());
				return false;
			}
			return true;
		}
	}

	FString ExactFloats(const FProperty* Property, const void* Value)
	{
		return EncodeExact([&](FLeafVisitor Visit) { ForEachFloatLeaf(Property, const_cast<void*>(Value), FString(), Visit); });
	}

	FString ExactFloatsInStruct(const UScriptStruct* Struct, const void* Data)
	{
		return EncodeExact([&](FLeafVisitor Visit) { ForEachFloatLeafInStruct(Struct, const_cast<void*>(Data), FString(), Visit); });
	}

	bool ApplyExactFloats(const FProperty* Property, void* Value, const FString& Encoded, FString& OutError)
	{
		return DecodeExact(Encoded, [&](FLeafVisitor Visit) { ForEachFloatLeaf(Property, Value, FString(), Visit); }, OutError);
	}

	bool ApplyExactFloatsInStruct(const UScriptStruct* Struct, void* Data, const FString& Encoded, FString& OutError)
	{
		return DecodeExact(Encoded, [&](FLeafVisitor Visit) { ForEachFloatLeafInStruct(Struct, Data, FString(), Visit); }, OutError);
	}

	TSharedRef<FJsonObject> ExportPropertyDelta(const UObject* Object, const UObject* Defaults, TFunctionRef<bool(const FProperty*)> Filter)
	{
		TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
		if (!Object)
		{
			return Out;
		}
		for (TFieldIterator<FProperty> It(Object->GetClass()); It; ++It)
		{
			const FProperty* Property = *It;
			if (IsSkippedProperty(Property) || !Filter(Property))
			{
				continue;
			}
			const bool bDefaultsHaveProperty = Defaults && Defaults->GetClass()->IsChildOf(Property->GetOwnerClass());
			for (int32 Index = 0; Index < Property->ArrayDim; ++Index)
			{
				if (bDefaultsHaveProperty && Property->Identical_InContainer(Object, Defaults, Index, PPF_None))
				{
					continue;
				}
				FString Text;
				Property->ExportText_InContainer(Index, Text, Object, bDefaultsHaveProperty ? Defaults : nullptr, const_cast<UObject*>(Object), PPF_None);
				const FString Key = Property->ArrayDim > 1 ? FString::Printf(TEXT("%s[%d]"), *Property->GetName(), Index) : Property->GetName();
				Out->SetStringField(Key, Text);
				// UE text keeps 6 decimals; values it does not give back travel bit-exact in a companion "<Key>@exact".
				const FString Exact = ExactFloats(Property, Property->ContainerPtrToValuePtr<void>(Object, Index));
				if (!Exact.IsEmpty())
				{
					Out->SetStringField(Key + TEXT("@exact"), Exact);
				}
			}
		}
		return Out;
	}

	TArray<FString> ResetUnlistedToArchetype(UObject* Object, const TSharedPtr<FJsonObject>& Props)
	{
		TArray<FString> Reset;
		const UObject* Archetype = Object ? Object->GetArchetype() : nullptr;
		if (!Archetype)
		{
			return Reset;
		}
		TSet<FString> Listed;
		if (Props.IsValid())
		{
			for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : Props->Values)
			{
				FString Name = Pair.Key;
				int32 Cut;
				if (Name.FindChar(TEXT('@'), Cut) || Name.FindChar(TEXT('['), Cut))
				{
					Name.LeftInline(Cut);
				}
				Listed.Add(Name);
			}
		}
		for (TFieldIterator<FProperty> It(Object->GetClass()); It; ++It)
		{
			FProperty* Property = *It;
			if (IsSkippedProperty(Property) || Listed.Contains(Property->GetName()) || !Archetype->GetClass()->IsChildOf(Property->GetOwnerClass())
				|| Property->HasAnyPropertyFlags(CPF_InstancedReference | CPF_ContainsInstancedReference))
			{
				continue;
			}
			if (Property->Identical_InContainer(Object, Archetype, 0, PPF_None) && (Property->ArrayDim == 1 || [&]
				{
					for (int32 Index = 1; Index < Property->ArrayDim; ++Index)
					{
						if (!Property->Identical_InContainer(Object, Archetype, Index, PPF_None))
						{
							return false;
						}
					}
					return true;
				}()))
			{
				continue;
			}
			// An object reference into the archetype's own subobjects would point the copy at the archetype's internals.
			if (const FObjectPropertyBase* ObjectProperty = CastField<FObjectPropertyBase>(Property))
			{
				const UObject* Value = ObjectProperty->GetObjectPropertyValue_InContainer(Archetype);
				if (Value && Value->IsIn(Archetype))
				{
					continue;
				}
			}
			Property->CopyCompleteValue_InContainer(Object, Archetype);
			Reset.Add(Property->GetName());
		}
		return Reset;
	}

	FPropertySnapshot::FPropertySnapshot(const UObject* Object)
	{
		for (TFieldIterator<FProperty> It(Object->GetClass()); It; ++It)
		{
			const FProperty* Property = *It;
			if (Property->ArrayDim != 1 || IsSkippedProperty(Property) || Property->HasAnyPropertyFlags(CPF_InstancedReference | CPF_ContainsInstancedReference))
			{
				continue;
			}
			void* Copy = Property->AllocateAndInitializeValue();
			Property->CopyCompleteValue(Copy, Property->ContainerPtrToValuePtr<void>(Object));
			Values.Emplace(Property, Copy);
		}
	}

	FPropertySnapshot::~FPropertySnapshot()
	{
		for (const TPair<const FProperty*, void*>& Pair : Values)
		{
			Pair.Key->DestroyAndFreeValue(Pair.Value);
		}
	}

	void FPropertySnapshot::KeepOnly(TFunctionRef<bool(const FProperty*)> Filter)
	{
		for (int32 Index = Values.Num() - 1; Index >= 0; --Index)
		{
			if (!Filter(Values[Index].Key))
			{
				Values[Index].Key->DestroyAndFreeValue(Values[Index].Value);
				Values.RemoveAt(Index);
			}
		}
	}

	TArray<FString> FPropertySnapshot::RestoreUnlisted(UObject* Object, const TSharedPtr<FJsonObject>& Props) const
	{
		TArray<FString> Restored;
		for (const TPair<const FProperty*, void*>& Pair : Values)
		{
			const FProperty* Property = Pair.Key;
			if (Props.IsValid() && (Props->HasField(Property->GetName()) || Props->HasField(Property->GetName() + TEXT("@exact"))))
			{
				continue;
			}
			void* Current = Property->ContainerPtrToValuePtr<void>(Object);
			if (Property->Identical(Current, Pair.Value, PPF_None))
			{
				continue;
			}
			if (const FObjectPropertyBase* ObjectProperty = CastField<FObjectPropertyBase>(Property))
			{
				const UObject* Value = ObjectProperty->GetObjectPropertyValue(Current);
				if (Value && Value->IsIn(Object))
				{
					continue; // created by the callback as part of the object (a body setup, a bound graph)
				}
			}
			Property->CopyCompleteValue(Current, Pair.Value);
			Restored.Add(Property->GetName());
		}
		return Restored;
	}

	namespace
	{
		/** Hard object references in UE text form: Class'/Path/To.Object' (the quote opens the path). */
		int32 CountObjectReferences(const FString& Text)
		{
			int32 Count = 0;
			for (int32 Index = Text.Find(TEXT("'/")); Index != INDEX_NONE; Index = Text.Find(TEXT("'/"), ESearchCase::CaseSensitive, ESearchDir::FromStart, Index + 2))
			{
				++Count;
			}
			return Count;
		}

		bool ImportOne(UObject* Object, const FString& Key, const FString& Text, FString& OutError)
		{
			const bool bExact = Key.EndsWith(TEXT("@exact"));
			FString Name = bExact ? Key.LeftChop(6) : Key;
			int32 Index = 0;
			int32 Bracket;
			if (Name.FindChar(TEXT('['), Bracket) && Name.EndsWith(TEXT("]")))
			{
				Index = FCString::Atoi(*Name.Mid(Bracket + 1, Name.Len() - Bracket - 2));
				Name.LeftInline(Bracket);
			}
			FProperty* Property = FindFProperty<FProperty>(Object->GetClass(), *Name);
			if (!Property)
			{
				OutError = FString::Printf(TEXT("no property '%s' on %s"), *Name, *Object->GetClass()->GetName());
				return false;
			}
			if (Index < 0 || Index >= Property->ArrayDim)
			{
				OutError = FString::Printf(TEXT("index %d out of range for '%s'"), Index, *Name);
				return false;
			}
			if (bExact)
			{
				return ApplyExactFloats(Property, Property->ContainerPtrToValuePtr<void>(Object, Index), Text, OutError);
			}
			FImportErrorCatcher Catcher;
			const TCHAR* End = Property->ImportText_Direct(*Text, Property->ContainerPtrToValuePtr<void>(Object, Index), Object, PPF_None, &Catcher);
			if (!End || Catcher.Errors.Num())
			{
				OutError = Catcher.Errors.Num() ? FString::Join(Catcher.Errors, TEXT("; ")) : TEXT("ImportText returned null");
				return false;
			}
			// An object reference that does not resolve yet (a sibling created later, a graph renamed later) can import as
			// None without an error; that must count as a failure so it is deferred or reported, never silently dropped.
			const int32 WantedRefs = CountObjectReferences(Text);
			if (WantedRefs > 0)
			{
				FString Exported;
				Property->ExportText_InContainer(Index, Exported, Object, nullptr, Object, PPF_None);
				const int32 GotRefs = CountObjectReferences(Exported);
				if (GotRefs < WantedRefs)
				{
					OutError = FString::Printf(TEXT("%d of %d object reference(s) did not resolve"), WantedRefs - GotRefs, WantedRefs);
					return false;
				}
			}
			return true;
		}
	}

	void ImportProperties(FALSBridgeResult& Result, UObject* Object, const TSharedPtr<FJsonObject>& Props, const FString& Context, FDeferredImports* Deferred)
	{
		if (!Object || !Props.IsValid())
		{
			return;
		}
		// Values first, then their exact-float companions ("<Key>@exact"); a companion follows its value into deferral.
		TSet<FString> DeferredKeys;
		for (const bool bExactPass : {false, true})
		{
			for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : Props->Values)
			{
				const bool bExact = Pair.Key.EndsWith(TEXT("@exact"));
				if (bExact != bExactPass)
				{
					continue;
				}
				FString Text;
				if (!Pair.Value->TryGetString(Text))
				{
					AddFail(Result, FString::Printf(TEXT("%s: value of '%s' must be UE text (string)."), *Context, *Pair.Key));
					continue;
				}
				if (bExact && Deferred && DeferredKeys.Contains(Pair.Key.LeftChop(6)))
				{
					Deferred->Items.Add({Object, Pair.Key, Text, Context});
					continue;
				}
				if (bExact && !Props->HasField(Pair.Key.LeftChop(6)))
				{
					continue; // the value itself is not imported here (e.g. filtered out); its companion has nothing to refine
				}
				FString Error;
				if (ImportOne(Object, Pair.Key, Text, Error))
				{
					continue;
				}
				if (!bExact && Deferred && Text.Contains(TEXT("'")) && !Error.StartsWith(TEXT("no property")))
				{
					Deferred->Items.Add({Object, Pair.Key, Text, Context});
					DeferredKeys.Add(Pair.Key);
					continue;
				}
				AddFail(Result, FString::Printf(TEXT("%s: could not import '%s' = %s (%s)."), *Context, *Pair.Key, *Text.Left(300), *Error));
			}
		}
	}

	void ApplyObjectRecipe(FALSBridgeResult& Result, UObject* Object, const TSharedPtr<FJsonObject>& Recipe, const FString& Context, FDeferredImports* Deferred)
	{
		if (!Object || !Recipe.IsValid())
		{
			return;
		}
		for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Recipe, TEXT("subobjects")))
		{
			const TSharedPtr<FJsonObject> Sub = Value->AsObject();
			const FString Name = GetStringOr(Sub, TEXT("name"));
			UObject* Child = StaticFindObjectFast(UObject::StaticClass(), Object, FName(*Name), EFindObjectFlags::None, RF_NoFlags, EInternalObjectFlags::Garbage);
			if (!Child)
			{
				UClass* Class = LoadClassByPath(GetStringOr(Sub, TEXT("class")));
				if (!Class)
				{
					AddFail(Result, FString::Printf(TEXT("%s: subobject %s has unknown class %s."), *Context, *Name, *GetStringOr(Sub, TEXT("class"))));
					continue;
				}
				Child = NewObject<UObject>(Object, Class, FName(*Name), RF_Transactional);
			}
			ApplyObjectRecipe(Result, Child, Sub, Context + TEXT(".") + Name, Deferred);
		}
		ImportProperties(Result, Object, GetObjectOrNull(Recipe, TEXT("props")), Context, Deferred);
	}

	void ApplyDeferredImports(FALSBridgeResult& Result, FDeferredImports& Deferred)
	{
		for (const FDeferredImports::FItem& Item : Deferred.Items)
		{
			UObject* Object = Item.Object.Get();
			FString Error;
			if (!Object)
			{
				AddFail(Result, FString::Printf(TEXT("%s: object was destroyed before deferred import of '%s'."), *Item.Context, *Item.Name));
			}
			else if (!ImportOne(Object, Item.Name, Item.Text, Error))
			{
				AddFail(Result, FString::Printf(TEXT("%s: could not import '%s' = %s (%s)."), *Item.Context, *Item.Name, *Item.Text.Left(300), *Error));
			}
			else
			{
				Object->PostEditChange();
			}
		}
		Deferred.Items.Reset();
	}

	FString GetStringOr(const TSharedPtr<FJsonObject>& Json, const FString& Field, const FString& Default)
	{
		FString Value;
		return Json.IsValid() && Json->TryGetStringField(Field, Value) ? Value : Default;
	}

	const TArray<TSharedPtr<FJsonValue>>& GetArrayOrEmpty(const TSharedPtr<FJsonObject>& Json, const FString& Field)
	{
		static const TArray<TSharedPtr<FJsonValue>> Empty;
		const TArray<TSharedPtr<FJsonValue>>* Array = nullptr;
		return Json.IsValid() && Json->TryGetArrayField(Field, Array) ? *Array : Empty;
	}

	TSharedPtr<FJsonObject> GetObjectOrNull(const TSharedPtr<FJsonObject>& Json, const FString& Field)
	{
		const TSharedPtr<FJsonObject>* Object = nullptr;
		return Json.IsValid() && Json->TryGetObjectField(Field, Object) ? *Object : nullptr;
	}
}
