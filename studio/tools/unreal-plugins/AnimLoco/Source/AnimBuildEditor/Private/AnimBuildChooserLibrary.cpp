#include "AnimBuildChooserLibrary.h"

#include "AssetRegistry/AssetRegistryModule.h"
#include "BoolColumn.h"
#include "Chooser.h"
#include "ChooserPropertyAccess.h"
#include "Dom/JsonObject.h"
#include "Dom/JsonValue.h"
#include "EnumColumn.h"
#include "FloatRangeColumn.h"
#include "GameplayTagColumn.h"
#include "GameplayTagsManager.h"
#include "Misc/PackageName.h"
#include "MultiEnumColumn.h"
#include "NameColumn.h"
#include "ObjectChooser_Asset.h"
#include "ObjectColumn.h"
#include "OutputBoolColumn.h"
#include "OutputEnumColumn.h"
#include "OutputFloatColumn.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "StructUtils/InstancedStruct.h"
#include "UObject/Package.h"
#include "UObject/UnrealType.h"
#include "AnimLocoGuardLibrary.h"

namespace
{
	FChooserPropertyBinding MakeBinding(FName PropertyName)
	{
		FChooserPropertyBinding Binding;
		Binding.PropertyBindingChain = { PropertyName };
		Binding.ContextIndex = 0;
#if WITH_EDITORONLY_DATA
		Binding.DisplayName = PropertyName.ToString();
#endif
		return Binding;
	}

	int32 NumRows(const UChooserTable* Chooser)
	{
#if WITH_EDITORONLY_DATA
		return Chooser->ResultsStructs.Num();
#else
		return Chooser->CookedResults.Num();
#endif
	}

	FString ToObjectPath(const FString& InPath)
	{
		FString Path = InPath.TrimStartAndEnd();
		if (Path.StartsWith(TEXT("/All/")))
		{
			Path = Path.Mid(4);
		}
		if (!Path.Contains(TEXT(".")))
		{
			Path = Path + TEXT(".") + FPackageName::GetShortName(Path);
		}
		return Path;
	}

	FString JsonToString(const TSharedRef<FJsonObject>& Obj)
	{
		FString Out;
		TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&Out);
		FJsonSerializer::Serialize(Obj, Writer);
		return Out;
	}

	FString ExportPropertyText(const FProperty* Prop, const void* ValuePtr, UObject* Owner)
	{
		FString Value;
		if (Prop && ValuePtr)
		{
			Prop->ExportTextItem_Direct(Value, ValuePtr, nullptr, Owner, PPF_None);
		}
		return Value;
	}

	bool FindEnumByDisplayOrInternalName(const UEnum* Enum, const FString& Query, uint8& OutValue, FName& OutInternalName, FString& OutDisplayName)
	{
		if (!Enum)
		{
			return false;
		}
		const FString Clean = Query.TrimStartAndEnd();
		const int32 Count = FMath::Max(0, Enum->NumEnums() - 1);
		for (int32 i = 0; i < Count; ++i)
		{
			const FString Internal = Enum->GetNameStringByIndex(i);
			const FString Display = Enum->GetDisplayNameTextByIndex(i).ToString();
			if (Display.Equals(Clean, ESearchCase::IgnoreCase) || Internal.Equals(Clean, ESearchCase::IgnoreCase))
			{
				OutValue = static_cast<uint8>(Enum->GetValueByIndex(i));
				OutInternalName = FName(*Internal);
				OutDisplayName = Display;
				return true;
			}
		}
		return false;
	}

	FString ResolveEnumDisplayName(const UEnum* Enum, uint8 Value, FName ValueName)
	{
		if (!Enum)
		{
			return ValueName.IsNone() ? FString::FromInt(Value) : ValueName.ToString();
		}
		if (!ValueName.IsNone())
		{
			const int32 Idx = Enum->GetIndexByName(ValueName);
			if (Idx != INDEX_NONE)
			{
				return Enum->GetDisplayNameTextByIndex(Idx).ToString();
			}
		}
		const int32 ValIdx = Enum->GetIndexByValue(Value);
		if (ValIdx != INDEX_NONE)
		{
			return Enum->GetDisplayNameTextByIndex(ValIdx).ToString();
		}
		return ValueName.IsNone() ? FString::FromInt(Value) : ValueName.ToString();
	}

	FString ResolveMultiEnumBitmask(const UEnum* Enum, uint32 Mask)
	{
		if (Mask == 0)
		{
			return TEXT("Any");
		}
		if (!Enum)
		{
			return FString::Printf(TEXT("mask:%u"), Mask);
		}
		TArray<FString> Names;
		const int32 Count = FMath::Max(0, Enum->NumEnums() - 1);
		for (int32 i = 0; i < Count && i < 31; ++i)
		{
			const int64 Val = Enum->GetValueByIndex(i);
			if (Val >= 0 && Val < 31 && (Mask & (1u << static_cast<uint32>(Val))))
			{
				Names.Add(Enum->GetDisplayNameTextByIndex(i).ToString());
			}
		}
		return Names.IsEmpty() ? FString::Printf(TEXT("mask:%u"), Mask) : FString::Join(Names, TEXT(" | "));
	}

	struct FChooserWalk
	{
		UClass* ChooserClass = nullptr;
		UObject* Root = nullptr;
		int32 MaxDepth = 10;
		TArray<FString> NestedChooserPaths;
	};

	TSharedPtr<FJsonValue> ValueToJson(const FProperty* Prop, const void* ValuePtr, UObject* Owner, int32 Depth, FChooserWalk& Walk);

	TSharedPtr<FJsonObject> StructToJson(const UScriptStruct* Struct, const void* Memory, UObject* Owner, int32 Depth, FChooserWalk& Walk)
	{
		TSharedPtr<FJsonObject> Out = MakeShared<FJsonObject>();
		if (!Struct || !Memory)
		{
			return Out;
		}
		for (TFieldIterator<FProperty> It(Struct); It; ++It)
		{
			const FProperty* Prop = *It;
			if (Prop->GetName().EndsWith(TEXT("_DEPRECATED")))
			{
				continue;
			}
			if (Prop->ArrayDim == 1)
			{
				Out->SetField(Prop->GetName(), ValueToJson(Prop, Prop->ContainerPtrToValuePtr<void>(Memory), Owner, Depth + 1, Walk));
				continue;
			}
			TArray<TSharedPtr<FJsonValue>> Fixed;
			for (int32 i = 0; i < Prop->ArrayDim; ++i)
			{
				Fixed.Add(ValueToJson(Prop, Prop->ContainerPtrToValuePtr<void>(Memory, i), Owner, Depth + 1, Walk));
			}
			Out->SetArrayField(Prop->GetName(), Fixed);
		}
		return Out;
	}

	TSharedPtr<FJsonValue> ValueToJson(const FProperty* Prop, const void* ValuePtr, UObject* Owner, int32 Depth, FChooserWalk& Walk)
	{
		if (!Prop || !ValuePtr)
		{
			return MakeShared<FJsonValueNull>();
		}
		if (Depth > Walk.MaxDepth)
		{
			return MakeShared<FJsonValueString>(ExportPropertyText(Prop, ValuePtr, Owner));
		}
		if (const FBoolProperty* Bool = CastField<FBoolProperty>(Prop))
		{
			return MakeShared<FJsonValueBoolean>(Bool->GetPropertyValue(ValuePtr));
		}
		if (const FNumericProperty* Num = CastField<FNumericProperty>(Prop))
		{
			if (Num->IsEnum())
			{
				return MakeShared<FJsonValueString>(ExportPropertyText(Prop, ValuePtr, Owner));
			}
			if (Num->IsFloatingPoint())
			{
				return MakeShared<FJsonValueNumber>(Num->GetFloatingPointPropertyValue(ValuePtr));
			}
			return MakeShared<FJsonValueNumber>(static_cast<double>(Num->GetSignedIntPropertyValue(ValuePtr)));
		}
		if (const FArrayProperty* Array = CastField<FArrayProperty>(Prop))
		{
			FScriptArrayHelper Helper(Array, ValuePtr);
			TArray<TSharedPtr<FJsonValue>> Items;
			for (int32 i = 0; i < Helper.Num(); ++i)
			{
				Items.Add(ValueToJson(Array->Inner, Helper.GetRawPtr(i), Owner, Depth + 1, Walk));
			}
			return MakeShared<FJsonValueArray>(Items);
		}
		if (const FStructProperty* StructProp = CastField<FStructProperty>(Prop))
		{
			if (StructProp->Struct == FInstancedStruct::StaticStruct())
			{
				const FInstancedStruct* Instanced = static_cast<const FInstancedStruct*>(ValuePtr);
				const UScriptStruct* Inner = Instanced->GetScriptStruct();
				TSharedPtr<FJsonObject> Obj = MakeShared<FJsonObject>();
				if (!Inner)
				{
					Obj->SetField(TEXT("struct"), MakeShared<FJsonValueNull>());
					return MakeShared<FJsonValueObject>(Obj);
				}
				Obj->SetStringField(TEXT("struct"), Inner->GetName());
				Obj->SetObjectField(TEXT("value"), StructToJson(Inner, Instanced->GetMemory(), Owner, Depth + 1, Walk));
				return MakeShared<FJsonValueObject>(Obj);
			}
			return MakeShared<FJsonValueObject>(StructToJson(StructProp->Struct, ValuePtr, Owner, Depth + 1, Walk));
		}
		if (const FObjectPropertyBase* ObjProp = CastField<FObjectPropertyBase>(Prop))
		{
			if (Prop->IsA<FSoftObjectProperty>())
			{
				return MakeShared<FJsonValueString>(ExportPropertyText(Prop, ValuePtr, Owner));
			}
			UObject* Value = ObjProp->GetObjectPropertyValue(ValuePtr);
			if (!Value)
			{
				return MakeShared<FJsonValueNull>();
			}
			const FString Path = Value->GetPathName();
			if (Walk.ChooserClass && Value->IsA(Walk.ChooserClass) && Value != Walk.Root)
			{
				Walk.NestedChooserPaths.AddUnique(Path);
				return MakeShared<FJsonValueString>(Path);
			}
			return MakeShared<FJsonValueString>(Path);
		}
		return MakeShared<FJsonValueString>(ExportPropertyText(Prop, ValuePtr, Owner));
	}

	/** Strips UserDefinedStruct GUID suffixes like "ObstacleHeight_12_A1B2C3D4..." -> "ObstacleHeight". */
	FString CleanStructFieldName(const FString& RawName)
	{
		if (RawName.Len() > 34)
		{
			const int32 LastUnderscore = RawName.Find(TEXT("_"), ESearchCase::IgnoreCase, ESearchDir::FromEnd);
			if (LastUnderscore != INDEX_NONE && RawName.Len() - LastUnderscore - 1 == 32)
			{
				const FString Left = RawName.Left(LastUnderscore);
				const int32 PrevUnderscore = Left.Find(TEXT("_"), ESearchCase::IgnoreCase, ESearchDir::FromEnd);
				if (PrevUnderscore != INDEX_NONE && Left.Mid(PrevUnderscore + 1).IsNumeric())
				{
					return Left.Left(PrevUnderscore);
				}
			}
		}
		return RawName;
	}

	const FChooserPropertyBinding* ExtractColumnBindingPtr(const FInstancedStruct& Column, const UEnum*& OutEnum)
	{
		OutEnum = nullptr;
		if (const FFloatRangeColumn* Float = Column.GetPtr<FFloatRangeColumn>())
		{
			if (const FFloatContextProperty* Prop = Float->InputValue.GetPtr<FFloatContextProperty>())
			{
				return &Prop->Binding;
			}
		}
		else if (const FBoolColumn* Bool = Column.GetPtr<FBoolColumn>())
		{
			if (const FBoolContextProperty* Prop = Bool->InputValue.GetPtr<FBoolContextProperty>())
			{
				return &Prop->Binding;
			}
		}
		else if (const FEnumColumn* EnumCol = Column.GetPtr<FEnumColumn>())
		{
#if WITH_EDITOR
			OutEnum = EnumCol->GetEnum();
#endif
			if (const FEnumContextProperty* Prop = EnumCol->InputValue.GetPtr<FEnumContextProperty>())
			{
				return &Prop->Binding;
			}
		}
		else if (const FMultiEnumColumn* MultiEnumCol = Column.GetPtr<FMultiEnumColumn>())
		{
#if WITH_EDITOR
			OutEnum = MultiEnumCol->GetEnum();
#endif
			if (const FEnumContextProperty* Prop = MultiEnumCol->InputValue.GetPtr<FEnumContextProperty>())
			{
				return &Prop->Binding;
			}
		}
		else if (const FOutputEnumColumn* OutEnumCol = Column.GetPtr<FOutputEnumColumn>())
		{
#if WITH_EDITOR
			OutEnum = OutEnumCol->GetEnum();
#endif
			if (const FEnumContextProperty* Prop = OutEnumCol->InputValue.GetPtr<FEnumContextProperty>())
			{
				return &Prop->Binding;
			}
		}
		else if (const FOutputFloatColumn* OutFloatCol = Column.GetPtr<FOutputFloatColumn>())
		{
			if (const FFloatContextProperty* Prop = OutFloatCol->InputValue.GetPtr<FFloatContextProperty>())
			{
				return &Prop->Binding;
			}
		}
		else if (const FOutputBoolColumn* OutBoolCol = Column.GetPtr<FOutputBoolColumn>())
		{
			if (const FBoolContextProperty* Prop = OutBoolCol->InputValue.GetPtr<FBoolContextProperty>())
			{
				return &Prop->Binding;
			}
		}
		else if (const FGameplayTagColumn* TagCol = Column.GetPtr<FGameplayTagColumn>())
		{
			if (const FGameplayTagContextProperty* Prop = TagCol->InputValue.GetPtr<FGameplayTagContextProperty>())
			{
				return &Prop->Binding;
			}
		}
		else if (const FChooserNameColumn* NameCol = Column.GetPtr<FChooserNameColumn>())
		{
			if (const FNameContextProperty* Prop = NameCol->InputValue.GetPtr<FNameContextProperty>())
			{
				return &Prop->Binding;
			}
		}
		else if (const FObjectColumn* ObjCol = Column.GetPtr<FObjectColumn>())
		{
			if (const FObjectContextProperty* Prop = ObjCol->InputValue.GetPtr<FObjectContextProperty>())
			{
				return &Prop->Binding;
			}
		}
		else if (const UScriptStruct* ColStruct = Column.GetScriptStruct())
		{
			for (const TCHAR* PropKey : { TEXT("InputValue"), TEXT("OutputValue") })
			{
				if (const FStructProperty* InputProp = CastField<FStructProperty>(ColStruct->FindPropertyByName(PropKey)))
				{
					if (InputProp->Struct == FInstancedStruct::StaticStruct())
					{
						const FInstancedStruct* InnerIS = InputProp->ContainerPtrToValuePtr<FInstancedStruct>(Column.GetMemory());
						if (InnerIS && InnerIS->IsValid())
						{
							if (const FStructProperty* BindProp = CastField<FStructProperty>(InnerIS->GetScriptStruct()->FindPropertyByName(TEXT("Binding"))))
							{
								if (BindProp->Struct->IsChildOf(FChooserPropertyBinding::StaticStruct()))
								{
									return BindProp->ContainerPtrToValuePtr<FChooserPropertyBinding>(InnerIS->GetMemory());
								}
							}
						}
					}
				}
			}
		}
		return nullptr;
	}

	FString ExtractBindingName(const FInstancedStruct& Column, FString& OutFullChain, const UEnum*& OutEnum)
	{
		const FChooserPropertyBinding* Binding = ExtractColumnBindingPtr(Column, OutEnum);
		if (Binding && !Binding->PropertyBindingChain.IsEmpty())
		{
			OutFullChain = FString::JoinBy(Binding->PropertyBindingChain, TEXT("."), [](FName N) { return CleanStructFieldName(N.ToString()); });
			return CleanStructFieldName(Binding->PropertyBindingChain.Last().ToString());
		}
#if WITH_EDITORONLY_DATA
		if (Binding && !Binding->DisplayName.IsEmpty())
		{
			OutFullChain = CleanStructFieldName(Binding->DisplayName);
			return OutFullChain;
		}
#endif
		OutFullChain = Column.GetScriptStruct() ? Column.GetScriptStruct()->GetName() : TEXT("Unknown");
		return OutFullChain;
	}

	TSharedPtr<FJsonObject> DumpOneChooser(UChooserTable* Table, FChooserWalk& Walk, int32 MaxRows)
	{
		TSharedPtr<FJsonObject> Out = MakeShared<FJsonObject>();
		UClass* Class = Table->GetClass();
		Out->SetStringField(TEXT("asset"), Table->GetPathName());
		Out->SetStringField(TEXT("class"), Class->GetPathName());

		static const TCHAR* KnownProps[] = {
			TEXT("ContextData"), TEXT("ResultType"), TEXT("OutputObjectType"),
			TEXT("FallbackResult"), TEXT("RootChooser"), TEXT("ParentTable")
		};
		TSharedPtr<FJsonObject> Props = MakeShared<FJsonObject>();
		for (const TCHAR* Name : KnownProps)
		{
			if (const FProperty* Prop = FindFProperty<FProperty>(Class, Name))
			{
				Props->SetField(Name, ValueToJson(Prop, Prop->ContainerPtrToValuePtr<void>(Table), Table, 0, Walk));
			}
		}
		Out->SetObjectField(TEXT("properties"), Props);

		TArray<TSharedPtr<FJsonValue>> ColumnSummaries;
		TArray<const UEnum*> ColumnEnums;
		for (int32 c = 0; c < Table->ColumnsStructs.Num(); ++c)
		{
			const FInstancedStruct& Col = Table->ColumnsStructs[c];
			const UScriptStruct* ColStruct = Col.GetScriptStruct();
			FString Chain;
			const UEnum* ColEnum = nullptr;
			const FString LeafProp = ExtractBindingName(Col, Chain, ColEnum);
			ColumnEnums.Add(ColEnum);

			TSharedPtr<FJsonObject> Summary = MakeShared<FJsonObject>();
			Summary->SetNumberField(TEXT("index"), c);
			Summary->SetStringField(TEXT("struct"), ColStruct ? ColStruct->GetName() : TEXT("(empty)"));
			Summary->SetStringField(TEXT("property"), LeafProp);
			Summary->SetStringField(TEXT("row_value_property"), LeafProp);
			Summary->SetStringField(TEXT("binding_chain"), Chain);
			if (const FChooserColumnBase* BaseCol = Col.GetPtr<FChooserColumnBase>())
			{
				Summary->SetBoolField(TEXT("is_output_column"), BaseCol->HasOutputs() && !BaseCol->HasFilters());
			}
			if (ColEnum)
			{
				Summary->SetStringField(TEXT("enum"), ColEnum->GetPathName());
			}
			ColumnSummaries.Add(MakeShared<FJsonValueObject>(Summary));
		}
		Out->SetArrayField(TEXT("columns"), ColumnSummaries);

#if WITH_EDITORONLY_DATA
		const int32 RowCount = Table->ResultsStructs.Num();
		TArray<TSharedPtr<FJsonValue>> Rows;
		for (int32 r = 0; r < RowCount && r < MaxRows; ++r)
		{
			TSharedPtr<FJsonObject> Row = MakeShared<FJsonObject>();
			Row->SetNumberField(TEXT("index"), r);
			Row->SetBoolField(TEXT("disabled"), Table->IsRowDisabled(r));

			const FInstancedStruct& Res = Table->ResultsStructs[r];
			const UScriptStruct* ResStruct = Res.GetScriptStruct();
			Row->SetStringField(TEXT("result_struct"), ResStruct ? ResStruct->GetName() : TEXT("(empty)"));
			if (ResStruct)
			{
				Row->SetObjectField(TEXT("result"), StructToJson(ResStruct, Res.GetMemory(), Table, 1, Walk));
			}

			TArray<TSharedPtr<FJsonValue>> Cells;
			for (int32 c = 0; c < Table->ColumnsStructs.Num(); ++c)
			{
				const FInstancedStruct& Col = Table->ColumnsStructs[c];
				if (const FFloatRangeColumn* Float = Col.GetPtr<FFloatRangeColumn>())
				{
					if (Float->RowValues.IsValidIndex(r))
					{
						const FChooserFloatRangeRowData& Cell = Float->RowValues[r];
						TSharedPtr<FJsonObject> CellObj = MakeShared<FJsonObject>();
						CellObj->SetNumberField(TEXT("Min"), Cell.Min);
						CellObj->SetNumberField(TEXT("Max"), Cell.Max);
						CellObj->SetBoolField(TEXT("bNoMin"), Cell.bNoMin);
						CellObj->SetBoolField(TEXT("bNoMax"), Cell.bNoMax);
						const FString MinStr = Cell.bNoMin ? TEXT("*") : FString::SanitizeFloat(Cell.Min);
						const FString MaxStr = Cell.bNoMax ? TEXT("*") : FString::SanitizeFloat(Cell.Max);
						CellObj->SetStringField(TEXT("display"), FString::Printf(TEXT("[%s, %s]"), *MinStr, *MaxStr));
						Cells.Add(MakeShared<FJsonValueObject>(CellObj));
					}
					else
					{
						Cells.Add(MakeShared<FJsonValueNull>());
					}
				}
				else if (const FBoolColumn* Bool = Col.GetPtr<FBoolColumn>())
				{
					if (Bool->RowValuesWithAny.IsValidIndex(r))
					{
						const EBoolColumnCellValue V = Bool->RowValuesWithAny[r];
						const FString S = V == EBoolColumnCellValue::MatchTrue ? TEXT("True")
							: (V == EBoolColumnCellValue::MatchFalse ? TEXT("False") : TEXT("Any"));
						Cells.Add(MakeShared<FJsonValueString>(S));
					}
					else
					{
						Cells.Add(MakeShared<FJsonValueNull>());
					}
				}
				else if (const FEnumColumn* EnumCol = Col.GetPtr<FEnumColumn>())
				{
					if (EnumCol->RowValues.IsValidIndex(r))
					{
						const FChooserEnumRowData& Cell = EnumCol->RowValues[r];
						if (Cell.Comparison == EEnumColumnCellValueComparison::MatchAny)
						{
							Cells.Add(MakeShared<FJsonValueString>(TEXT("Any")));
						}
						else
						{
							const FString Disp = ResolveEnumDisplayName(ColumnEnums[c], Cell.Value, Cell.ValueName);
							const FString Prefix = Cell.Comparison == EEnumColumnCellValueComparison::MatchNotEqual ? TEXT("!= ") : TEXT("");
							Cells.Add(MakeShared<FJsonValueString>(Prefix + Disp));
						}
					}
					else
					{
						Cells.Add(MakeShared<FJsonValueNull>());
					}
				}
				else if (const FMultiEnumColumn* MultiEnumCol = Col.GetPtr<FMultiEnumColumn>())
				{
					if (MultiEnumCol->RowValues.IsValidIndex(r))
					{
						Cells.Add(MakeShared<FJsonValueString>(ResolveMultiEnumBitmask(ColumnEnums[c], MultiEnumCol->RowValues[r].Value)));
					}
					else
					{
						Cells.Add(MakeShared<FJsonValueNull>());
					}
				}
				else if (const FOutputEnumColumn* OutEnumCol = Col.GetPtr<FOutputEnumColumn>())
				{
					if (OutEnumCol->RowValues.IsValidIndex(r))
					{
						const FChooserOutputEnumRowData& Cell = OutEnumCol->RowValues[r];
						Cells.Add(MakeShared<FJsonValueString>(TEXT("-> ") + ResolveEnumDisplayName(ColumnEnums[c], Cell.Value, Cell.ValueName)));
					}
					else
					{
						Cells.Add(MakeShared<FJsonValueNull>());
					}
				}
				else if (const FOutputFloatColumn* OutFloatCol = Col.GetPtr<FOutputFloatColumn>())
				{
					if (OutFloatCol->RowValues.IsValidIndex(r))
					{
						Cells.Add(MakeShared<FJsonValueString>(FString::Printf(TEXT("-> %g"), OutFloatCol->RowValues[r])));
					}
					else
					{
						Cells.Add(MakeShared<FJsonValueNull>());
					}
				}
				else if (const FOutputBoolColumn* OutBoolCol = Col.GetPtr<FOutputBoolColumn>())
				{
					if (OutBoolCol->RowValues.IsValidIndex(r))
					{
						Cells.Add(MakeShared<FJsonValueString>(OutBoolCol->RowValues[r] ? TEXT("-> True") : TEXT("-> False")));
					}
					else
					{
						Cells.Add(MakeShared<FJsonValueNull>());
					}
				}
				else if (const FGameplayTagColumn* TagCol = Col.GetPtr<FGameplayTagColumn>())
				{
					if (TagCol->RowValues.IsValidIndex(r))
					{
						Cells.Add(MakeShared<FJsonValueString>(TagCol->RowValues[r].ToStringSimple()));
					}
					else
					{
						Cells.Add(MakeShared<FJsonValueNull>());
					}
				}
				else if (const FChooserNameColumn* NameCol = Col.GetPtr<FChooserNameColumn>())
				{
					if (NameCol->RowValues.IsValidIndex(r))
					{
						const FChooserNameRowData& Cell = NameCol->RowValues[r];
						if (Cell.Comparison == ENameColumnCellValueComparison::MatchAny)
						{
							Cells.Add(MakeShared<FJsonValueString>(TEXT("Any")));
						}
						else
						{
							const FString Prefix = Cell.Comparison == ENameColumnCellValueComparison::MatchNotEqual ? TEXT("!= ") : TEXT("");
							Cells.Add(MakeShared<FJsonValueString>(Prefix + Cell.Value.ToString()));
						}
					}
					else
					{
						Cells.Add(MakeShared<FJsonValueNull>());
					}
				}
				else if (const FObjectColumn* ObjCol = Col.GetPtr<FObjectColumn>())
				{
					if (ObjCol->RowValues.IsValidIndex(r))
					{
						const FChooserObjectRowData& Cell = ObjCol->RowValues[r];
						if (Cell.Comparison == EObjectColumnCellValueComparison::MatchAny)
						{
							Cells.Add(MakeShared<FJsonValueString>(TEXT("Any")));
						}
						else
						{
							const FString Prefix = Cell.Comparison == EObjectColumnCellValueComparison::MatchNotEqual ? TEXT("!= ") : TEXT("");
							Cells.Add(MakeShared<FJsonValueString>(Prefix + Cell.Value.ToSoftObjectPath().ToString()));
						}
					}
					else
					{
						Cells.Add(MakeShared<FJsonValueNull>());
					}
				}
				else if (const UScriptStruct* ColStruct = Col.GetScriptStruct())
				{
					const FArrayProperty* RowProp = CastField<FArrayProperty>(ColStruct->FindPropertyByName(TEXT("RowValues")));
					if (RowProp)
					{
						FScriptArrayHelper Helper(RowProp, RowProp->ContainerPtrToValuePtr<void>(Col.GetMemory()));
						if (r < Helper.Num())
						{
							Cells.Add(ValueToJson(RowProp->Inner, Helper.GetRawPtr(r), Table, 1, Walk));
						}
						else
						{
							Cells.Add(MakeShared<FJsonValueNull>());
						}
					}
					else
					{
						Cells.Add(MakeShared<FJsonValueNull>());
					}
				}
				else
				{
					Cells.Add(MakeShared<FJsonValueNull>());
				}
			}
			Row->SetArrayField(TEXT("cells"), Cells);
			Rows.Add(MakeShared<FJsonValueObject>(Row));
		}
		Out->SetNumberField(TEXT("row_count"), RowCount);
		Out->SetBoolField(TEXT("rows_truncated"), RowCount > MaxRows);
		Out->SetArrayField(TEXT("rows"), Rows);
#endif
		return Out;
	}
}

UChooserTable* UAnimBuildChooserLibrary::CreateChooserTable(const FString& PackagePath, const FString& AssetName, UClass* ContextClass)
{
	if (PackagePath.IsEmpty() || AssetName.IsEmpty() || !ContextClass)
	{
		return nullptr;
	}
	const FString LongName = PackagePath / AssetName;
	UChooserTable* Chooser = LoadObject<UChooserTable>(nullptr, *(LongName + TEXT(".") + AssetName), nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!Chooser)
	{
		UPackage* Package = CreatePackage(*LongName);
		Chooser = NewObject<UChooserTable>(Package, *AssetName, RF_Public | RF_Standalone | RF_Transactional);
		FAssetRegistryModule::AssetCreated(Chooser);
	}
	Chooser->Modify();
	Chooser->ColumnsStructs.Reset();
#if WITH_EDITORONLY_DATA
	Chooser->ResultsStructs.Reset();
	Chooser->DisabledRows.Reset();
#endif
	Chooser->ResultType = EObjectChooserResultType::ObjectResult;
	Chooser->OutputObjectType = UObject::StaticClass();
	Chooser->ContextData.Reset();
	FInstancedStruct Context;
	Context.InitializeAs<FContextObjectTypeClass>();
	Context.GetMutable<FContextObjectTypeClass>().Class = ContextClass;
	Chooser->ContextData.Add(MoveTemp(Context));
	Chooser->MarkPackageDirty();
	return Chooser;
}

UChooserTable* UAnimBuildChooserLibrary::CreateChooserTableWithStruct(const FString& PackagePath, const FString& AssetName, UScriptStruct* ContextStruct)
{
	if (PackagePath.IsEmpty() || AssetName.IsEmpty() || !ContextStruct)
	{
		return nullptr;
	}
	const FString LongName = PackagePath / AssetName;
	UChooserTable* Chooser = LoadObject<UChooserTable>(nullptr, *(LongName + TEXT(".") + AssetName), nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!Chooser)
	{
		UPackage* Package = CreatePackage(*LongName);
		Chooser = NewObject<UChooserTable>(Package, *AssetName, RF_Public | RF_Standalone | RF_Transactional);
		FAssetRegistryModule::AssetCreated(Chooser);
	}
	Chooser->Modify();
	Chooser->ColumnsStructs.Reset();
#if WITH_EDITORONLY_DATA
	Chooser->ResultsStructs.Reset();
	Chooser->DisabledRows.Reset();
#endif
	Chooser->ResultType = EObjectChooserResultType::ObjectResult;
	Chooser->OutputObjectType = UObject::StaticClass();
	Chooser->ContextData.Reset();
	FInstancedStruct Context;
	Context.InitializeAs<FContextObjectTypeStruct>();
	Context.GetMutable<FContextObjectTypeStruct>().Struct = ContextStruct;
	Chooser->ContextData.Add(MoveTemp(Context));
	Chooser->MarkPackageDirty();
	return Chooser;
}

int32 UAnimBuildChooserLibrary::AddFloatRangeColumn(UChooserTable* Chooser, FName PropertyName)
{
	if (!Chooser)
	{
		return -1;
	}
	FInstancedStruct Column;
	Column.InitializeAs<FFloatRangeColumn>();
	FFloatRangeColumn& Float = Column.GetMutable<FFloatRangeColumn>();
	Float.InputValue.InitializeAs<FFloatContextProperty>();
	Float.InputValue.GetMutable<FFloatContextProperty>().Binding = MakeBinding(PropertyName);
	Float.RowValues.SetNum(NumRows(Chooser));
	Chooser->Modify();
	return Chooser->ColumnsStructs.Add(MoveTemp(Column));
}

int32 UAnimBuildChooserLibrary::AddBoolColumn(UChooserTable* Chooser, FName PropertyName)
{
	if (!Chooser)
	{
		return -1;
	}
	FInstancedStruct Column;
	Column.InitializeAs<FBoolColumn>();
	FBoolColumn& Bool = Column.GetMutable<FBoolColumn>();
	Bool.InputValue.InitializeAs<FBoolContextProperty>();
	Bool.InputValue.GetMutable<FBoolContextProperty>().Binding = MakeBinding(PropertyName);
	Bool.RowValuesWithAny.Init(EBoolColumnCellValue::MatchAny, NumRows(Chooser));
	Chooser->Modify();
	return Chooser->ColumnsStructs.Add(MoveTemp(Column));
}

int32 UAnimBuildChooserLibrary::AddEnumColumn(UChooserTable* Chooser, FName PropertyName, UEnum* EnumAsset)
{
	if (!Chooser)
	{
		return -1;
	}
	FInstancedStruct Column;
	Column.InitializeAs<FEnumColumn>();
	FEnumColumn& EnumCol = Column.GetMutable<FEnumColumn>();
	EnumCol.InputValue.InitializeAs<FEnumContextProperty>();
	FEnumContextProperty& InputProp = EnumCol.InputValue.GetMutable<FEnumContextProperty>();
	InputProp.Binding.PropertyBindingChain = { PropertyName };
	InputProp.Binding.ContextIndex = 0;
#if WITH_EDITORONLY_DATA
	InputProp.Binding.DisplayName = PropertyName.ToString();
	InputProp.Binding.Enum = EnumAsset;
#endif
	FChooserEnumRowData DefaultCell;
	DefaultCell.Comparison = EEnumColumnCellValueComparison::MatchAny;
	EnumCol.RowValues.Init(DefaultCell, NumRows(Chooser));
	Chooser->Modify();
	return Chooser->ColumnsStructs.Add(MoveTemp(Column));
}

int32 UAnimBuildChooserLibrary::AddGameplayTagColumn(UChooserTable* Chooser, FName PropertyName)
{
	if (!Chooser)
	{
		return -1;
	}
	FInstancedStruct Column;
	Column.InitializeAs<FGameplayTagColumn>();
	FGameplayTagColumn& TagCol = Column.GetMutable<FGameplayTagColumn>();
	TagCol.InputValue.InitializeAs<FGameplayTagContextProperty>();
	TagCol.InputValue.GetMutable<FGameplayTagContextProperty>().Binding = MakeBinding(PropertyName);
	TagCol.RowValues.SetNum(NumRows(Chooser));
	Chooser->Modify();
	return Chooser->ColumnsStructs.Add(MoveTemp(Column));
}

int32 UAnimBuildChooserLibrary::AddChooserRow(UChooserTable* Chooser, UObject* Result, const TArray<FString>& Cells)
{
#if WITH_EDITORONLY_DATA
	if (!Chooser || !Result || Cells.Num() != Chooser->ColumnsStructs.Num())
	{
		return -1;
	}
	Chooser->Modify();
	const int32 OldRowCount = Chooser->ResultsStructs.Num();

	auto RollbackPartialCells = [&](int32 UpToColumn)
	{
		for (int32 c = 0; c < UpToColumn; ++c)
		{
			FInstancedStruct& Col = Chooser->ColumnsStructs[c];
			if (FFloatRangeColumn* Float = Col.GetMutablePtr<FFloatRangeColumn>())
			{
				Float->RowValues.SetNum(OldRowCount);
			}
			else if (FBoolColumn* Bool = Col.GetMutablePtr<FBoolColumn>())
			{
				Bool->RowValuesWithAny.SetNum(OldRowCount);
			}
			else if (FEnumColumn* EnumCol = Col.GetMutablePtr<FEnumColumn>())
			{
				EnumCol->RowValues.SetNum(OldRowCount);
			}
			else if (FGameplayTagColumn* TagCol = Col.GetMutablePtr<FGameplayTagColumn>())
			{
				TagCol->RowValues.SetNum(OldRowCount);
			}
		}
	};

	for (int32 ColumnIndex = 0; ColumnIndex < Cells.Num(); ++ColumnIndex)
	{
		FInstancedStruct& Column = Chooser->ColumnsStructs[ColumnIndex];
		const FString RawCell = Cells[ColumnIndex].TrimStartAndEnd();
		const FString Cell = RawCell.ToLower();
		if (FFloatRangeColumn* Float = Column.GetMutablePtr<FFloatRangeColumn>())
		{
			FChooserFloatRangeRowData Row;
			if (Cell == TEXT("*") || Cell == TEXT("any") || Cell.IsEmpty())
			{
				Row.bNoMin = true;
				Row.bNoMax = true;
				Row.Min = 0.f;
				Row.Max = 0.f;
			}
			else
			{
				FString MinText, MaxText;
				if (!Cell.Split(TEXT(","), &MinText, &MaxText))
				{
					RollbackPartialCells(ColumnIndex);
					return -1;
				}
				Row.bNoMin = MinText.TrimStartAndEnd() == TEXT("*");
				Row.bNoMax = MaxText.TrimStartAndEnd() == TEXT("*");
				Row.Min = Row.bNoMin ? 0.f : FCString::Atof(*MinText);
				Row.Max = Row.bNoMax ? 0.f : FCString::Atof(*MaxText);
			}
			Float->RowValues.Add(Row);
		}
		else if (FBoolColumn* Bool = Column.GetMutablePtr<FBoolColumn>())
		{
			Bool->RowValuesWithAny.Add(Cell == TEXT("true") ? EBoolColumnCellValue::MatchTrue
				: Cell == TEXT("false") ? EBoolColumnCellValue::MatchFalse : EBoolColumnCellValue::MatchAny);
		}
		else if (FEnumColumn* EnumCol = Column.GetMutablePtr<FEnumColumn>())
		{
			FChooserEnumRowData Row;
			if (Cell == TEXT("*") || Cell == TEXT("any") || Cell.IsEmpty())
			{
				Row.Comparison = EEnumColumnCellValueComparison::MatchAny;
			}
			else
			{
				FString Lookup = RawCell;
				if (Lookup.StartsWith(TEXT("!")))
				{
					Row.Comparison = EEnumColumnCellValueComparison::MatchNotEqual;
					Lookup = Lookup.Mid(1).TrimStartAndEnd();
				}
				else
				{
					Row.Comparison = EEnumColumnCellValueComparison::MatchEqual;
				}
				uint8 EnumVal = 0;
				FName InternalName;
				FString DispName;
				if (FindEnumByDisplayOrInternalName(EnumCol->GetEnum(), Lookup, EnumVal, InternalName, DispName))
				{
					Row.Value = EnumVal;
					Row.ValueName = InternalName;
				}
				else
				{
					Row.Value = static_cast<uint8>(FCString::Atoi(*Lookup));
					Row.ValueName = FName(*Lookup);
				}
			}
			EnumCol->RowValues.Add(Row);
		}
		else if (FGameplayTagColumn* TagCol = Column.GetMutablePtr<FGameplayTagColumn>())
		{
			FGameplayTagContainer Container;
			if (!RawCell.IsEmpty() && RawCell != TEXT("*") && !Cell.Equals(TEXT("any")))
			{
				TArray<FString> TagNames;
				RawCell.ParseIntoArray(TagNames, TEXT(","), true);
				for (FString& TName : TagNames)
				{
					TName.TrimStartAndEndInline();
					const FGameplayTag Tag = UGameplayTagsManager::Get().RequestGameplayTag(FName(*TName), false);
					if (Tag.IsValid())
					{
						Container.AddTag(Tag);
					}
				}
			}
			TagCol->RowValues.Add(Container);
		}
		else
		{
			RollbackPartialCells(ColumnIndex);
			return -1;
		}
	}

	FInstancedStruct ResultStruct;
	if (UChooserTable* NestedTable = Cast<UChooserTable>(Result))
	{
		if (NestedTable->GetOuter() == Chooser)
		{
			ResultStruct.InitializeAs<FNestedChooser>();
			ResultStruct.GetMutable<FNestedChooser>().Chooser = NestedTable;
		}
		else
		{
			ResultStruct.InitializeAs<FEvaluateChooser>();
			ResultStruct.GetMutable<FEvaluateChooser>().Chooser = NestedTable;
		}
	}
	else
	{
		ResultStruct.InitializeAs<FAssetChooser>();
		ResultStruct.GetMutable<FAssetChooser>().Asset = Result;
	}
	Chooser->DisabledRows.Add(false);
	Chooser->MarkPackageDirty();
	return Chooser->ResultsStructs.Add(MoveTemp(ResultStruct));
#else
	return -1;
#endif
}

TArray<FString> UAnimBuildChooserLibrary::CompileChooser(UChooserTable* Chooser)
{
	TArray<FString> Lines;
	if (!Chooser)
	{
		return Lines;
	}
	Chooser->Compile(true);
	for (const FInstancedStruct& Column : Chooser->ColumnsStructs)
	{
		FString Chain;
		const UEnum* ColEnum = nullptr;
		ExtractBindingName(Column, Chain, ColEnum);
		const FChooserPropertyBinding* Binding = ExtractColumnBindingPtr(Column, ColEnum);

		FString Line = Column.GetScriptStruct() ? Column.GetScriptStruct()->GetName() : TEXT("None");
		Line += TEXT(" ") + Chain;
		if (Binding)
		{
#if WITH_EDITORONLY_DATA
			if (!Binding->CompileMessage.IsEmpty())
			{
				Line += TEXT(" ") + Binding->CompileMessage.ToString();
			}
			const bool bCompiled = Binding->CompiledBinding.IsValid() && Binding->CompileMessage.IsEmpty();
#else
			const bool bCompiled = Binding->CompiledBinding.IsValid();
#endif
			Line += bCompiled ? TEXT(" compiled") : TEXT(" NOT COMPILED");
		}
		else
		{
			Line += TEXT(" unbound");
		}
		Lines.Add(Line);
	}
	return Lines;
}

FString UAnimBuildChooserLibrary::DumpChooserToJson(const FString& ChooserAssetPath, bool bRecursive, int32 MaxRows)
{
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	if (ChooserAssetPath.IsEmpty())
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), TEXT("Empty chooser_path"));
		return JsonToString(Out);
	}

	UChooserTable* Table = LoadObject<UChooserTable>(nullptr, *ToObjectPath(ChooserAssetPath), nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!Table)
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), FString::Printf(TEXT("Could not load UChooserTable at '%s'"), *ChooserAssetPath));
		return JsonToString(Out);
	}

	FChooserWalk Walk;
	Walk.ChooserClass = UChooserTable::StaticClass();
	Walk.Root = Table;
	Walk.MaxDepth = 10;

	TSharedPtr<FJsonObject> Data = DumpOneChooser(Table, Walk, FMath::Max(1, MaxRows));
	Data->SetBoolField(TEXT("ok"), true);
	Data->SetStringField(TEXT("schema"), TEXT("studio.chooser-dump/1"));

	TArray<TSharedPtr<FJsonValue>> NestedList;
	TSharedPtr<FJsonObject> NestedDumps = MakeShared<FJsonObject>();
	TSet<FString> Seen;
	Seen.Add(Table->GetPathName());

#if WITH_EDITORONLY_DATA
	for (UChooserTable* Sub : Table->NestedChoosers)
	{
		if (Sub)
		{
			Walk.NestedChooserPaths.AddUnique(Sub->GetPathName());
		}
	}
#endif

	for (int32 i = 0; i < Walk.NestedChooserPaths.Num() && i < 128; ++i)
	{
		const FString NestedPath = Walk.NestedChooserPaths[i];
		if (Seen.Contains(NestedPath))
		{
			continue;
		}
		Seen.Add(NestedPath);
		NestedList.Add(MakeShared<FJsonValueString>(NestedPath));
		if (bRecursive)
		{
			UChooserTable* Nested = FindObject<UChooserTable>(nullptr, *NestedPath);
			if (!Nested)
			{
				Nested = LoadObject<UChooserTable>(nullptr, *NestedPath, nullptr, LOAD_NoWarn | LOAD_Quiet);
			}
			if (Nested)
			{
#if WITH_EDITORONLY_DATA
				for (UChooserTable* GrandChild : Nested->NestedChoosers)
				{
					if (GrandChild)
					{
						Walk.NestedChooserPaths.AddUnique(GrandChild->GetPathName());
					}
				}
#endif
				NestedDumps->SetObjectField(NestedPath, DumpOneChooser(Nested, Walk, FMath::Max(1, MaxRows)));
			}
		}
	}
	Data->SetArrayField(TEXT("nested_choosers"), NestedList);
	if (bRecursive)
	{
		Data->SetObjectField(TEXT("nested_dumps"), NestedDumps);
	}
	return JsonToString(Data.ToSharedRef());
}

FString UAnimBuildChooserLibrary::EvaluateChooserToJson(
	const FString& ChooserAssetPath,
	const FString& ContextValuesJson,
	bool bEvaluateNested,
	bool bStopOnFirstMatch)
{
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UChooserTable* RootTable = LoadObject<UChooserTable>(nullptr, *ToObjectPath(ChooserAssetPath), nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!RootTable)
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), FString::Printf(TEXT("Could not load UChooserTable at '%s'"), *ChooserAssetPath));
		return JsonToString(Out);
	}

	TSharedPtr<FJsonObject> ContextMap = MakeShared<FJsonObject>();
	if (!ContextValuesJson.TrimStartAndEnd().IsEmpty())
	{
		TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(ContextValuesJson);
		if (!FJsonSerializer::Deserialize(Reader, ContextMap) || !ContextMap.IsValid())
		{
			Out->SetBoolField(TEXT("ok"), false);
			Out->SetStringField(TEXT("error"), TEXT("Invalid JSON in context_values_json"));
			return JsonToString(Out);
		}
	}

	auto FindContextVal = [&](const FString& PropName, const FString& Chain) -> TSharedPtr<FJsonValue>
	{
		for (const auto& Pair : ContextMap->Values)
		{
			const FString KeyStr(Pair.Key);
			if (KeyStr.Equals(PropName, ESearchCase::IgnoreCase) || KeyStr.Equals(Chain, ESearchCase::IgnoreCase))
			{
				return Pair.Value;
			}
		}
		return nullptr;
	};

	TArray<TSharedPtr<FJsonValue>> MatchedRowsJson;
	TArray<TSharedPtr<FJsonValue>> NearMissesJson;
	TSharedRef<FJsonObject> OutputValuesObj = MakeShared<FJsonObject>();
	TArray<FString> SelectedAssets;
	TArray<FString> UnevaluatedFilterWarnings;
	TSet<const UChooserTable*> ActiveTableStack;

	TFunction<int32(const UChooserTable*, const FString&)> EvalTable;
	EvalTable = [&](const UChooserTable* Table, const FString& TablePrefix) -> int32
	{
		if (!Table || ActiveTableStack.Contains(Table))
		{
			return 0;
		}
		ActiveTableStack.Add(Table);

		int32 EffectiveMatchesInTable = 0;
#if WITH_EDITORONLY_DATA
		const int32 RowCount = Table->ResultsStructs.Num();
		const int32 ColCount = Table->ColumnsStructs.Num();

		for (int32 r = 0; r < RowCount; ++r)
		{
			if (Table->IsRowDisabled(r))
			{
				continue;
			}
			TArray<FString> FailedColumns;
			TArray<FString> RowUnevaluatedCols;
			TMap<FString, TSharedPtr<FJsonValue>> RowContextUpdates;
			TMap<FString, FString> RowOutputs;

			for (int32 c = 0; c < ColCount; ++c)
			{
				const FInstancedStruct& Col = Table->ColumnsStructs[c];
				const UScriptStruct* ColStruct = Col.GetScriptStruct();
				const FString ColStructName = ColStruct ? ColStruct->GetName() : TEXT("None");
				FString Chain;
				const UEnum* ColEnum = nullptr;
				const FString PropName = ExtractBindingName(Col, Chain, ColEnum);

				// Output columns write to context on row match, they do not filter
				if (const FOutputEnumColumn* OutEnumCol = Col.GetPtr<FOutputEnumColumn>())
				{
					if (OutEnumCol->RowValues.IsValidIndex(r))
					{
						const FString Disp = ResolveEnumDisplayName(ColEnum, OutEnumCol->RowValues[r].Value, OutEnumCol->RowValues[r].ValueName);
						RowOutputs.Add(PropName, Disp);
						RowContextUpdates.Add(PropName, MakeShared<FJsonValueString>(Disp));
					}
					continue;
				}
				if (const FOutputFloatColumn* OutFloatCol = Col.GetPtr<FOutputFloatColumn>())
				{
					if (OutFloatCol->RowValues.IsValidIndex(r))
					{
						const float FVal = OutFloatCol->RowValues[r];
						RowOutputs.Add(PropName, FString::SanitizeFloat(FVal));
						RowContextUpdates.Add(PropName, MakeShared<FJsonValueNumber>(FVal));
					}
					continue;
				}
				if (const FOutputBoolColumn* OutBoolCol = Col.GetPtr<FOutputBoolColumn>())
				{
					if (OutBoolCol->RowValues.IsValidIndex(r))
					{
						const bool BVal = OutBoolCol->RowValues[r];
						RowOutputs.Add(PropName, BVal ? TEXT("true") : TEXT("false"));
						RowContextUpdates.Add(PropName, MakeShared<FJsonValueBoolean>(BVal));
					}
					continue;
				}

				TSharedPtr<FJsonValue> InputVal = FindContextVal(PropName, Chain);

				if (const FFloatRangeColumn* Float = Col.GetPtr<FFloatRangeColumn>())
				{
					if (!Float->RowValues.IsValidIndex(r)) continue;
					const FChooserFloatRangeRowData& Cell = Float->RowValues[r];
					if (Cell.bNoMin && Cell.bNoMax) continue;
					if (!InputVal.IsValid())
					{
						FailedColumns.Add(FString::Printf(TEXT("%s (missing input)"), *PropName));
						continue;
					}
					const float Val = static_cast<float>(InputVal->AsNumber());
					const bool bPassMin = Cell.bNoMin || (Val >= Cell.Min);
					const bool bPassMax = Cell.bNoMax || (Val <= Cell.Max);
					if (!bPassMin || !bPassMax)
					{
						FailedColumns.Add(FString::Printf(TEXT("%s=%g not in [%s,%s]"),
							*PropName, Val,
							Cell.bNoMin ? TEXT("*") : *FString::SanitizeFloat(Cell.Min),
							Cell.bNoMax ? TEXT("*") : *FString::SanitizeFloat(Cell.Max)));
					}
				}
				else if (const FBoolColumn* Bool = Col.GetPtr<FBoolColumn>())
				{
					if (!Bool->RowValuesWithAny.IsValidIndex(r)) continue;
					const EBoolColumnCellValue Cell = Bool->RowValuesWithAny[r];
					if (Cell == EBoolColumnCellValue::MatchAny) continue;
					if (!InputVal.IsValid())
					{
						FailedColumns.Add(FString::Printf(TEXT("%s (missing input)"), *PropName));
						continue;
					}
					bool bVal = false;
					if (InputVal->Type == EJson::Boolean) bVal = InputVal->AsBool();
					else bVal = InputVal->AsString().Equals(TEXT("true"), ESearchCase::IgnoreCase) || InputVal->AsNumber() != 0.0;
					const bool bExpected = (Cell == EBoolColumnCellValue::MatchTrue);
					if (bVal != bExpected)
					{
						FailedColumns.Add(FString::Printf(TEXT("%s=%s != %s"),
							*PropName, bVal ? TEXT("true") : TEXT("false"), bExpected ? TEXT("true") : TEXT("false")));
					}
				}
				else if (const FEnumColumn* EnumCol = Col.GetPtr<FEnumColumn>())
				{
					if (!EnumCol->RowValues.IsValidIndex(r)) continue;
					const FChooserEnumRowData& Cell = EnumCol->RowValues[r];
					if (Cell.Comparison == EEnumColumnCellValueComparison::MatchAny) continue;
					if (!InputVal.IsValid())
					{
						FailedColumns.Add(FString::Printf(TEXT("%s (missing input)"), *PropName));
						continue;
					}
					const FString CellDisp = ResolveEnumDisplayName(ColEnum, Cell.Value, Cell.ValueName);
					const FString InputStr = InputVal->AsString().TrimStartAndEnd();
					bool bEqual = InputStr.Equals(CellDisp, ESearchCase::IgnoreCase) ||
						(!Cell.ValueName.IsNone() && InputStr.Equals(Cell.ValueName.ToString(), ESearchCase::IgnoreCase));
					if (!bEqual && ColEnum)
					{
						uint8 InEnumVal = 0;
						FName InInternal;
						FString InDisp;
						if (FindEnumByDisplayOrInternalName(ColEnum, InputStr, InEnumVal, InInternal, InDisp))
						{
							bEqual = (InEnumVal == Cell.Value) || (!Cell.ValueName.IsNone() && InInternal == Cell.ValueName);
						}
					}
					const bool bPass = (Cell.Comparison == EEnumColumnCellValueComparison::MatchEqual) ? bEqual : !bEqual;
					if (!bPass)
					{
						FailedColumns.Add(FString::Printf(TEXT("%s='%s' failed %s '%s'"),
							*PropName, *InputStr,
							Cell.Comparison == EEnumColumnCellValueComparison::MatchEqual ? TEXT("==") : TEXT("!="),
							*CellDisp));
					}
				}
				else if (const FMultiEnumColumn* MultiEnumCol = Col.GetPtr<FMultiEnumColumn>())
				{
					if (!MultiEnumCol->RowValues.IsValidIndex(r)) continue;
					const uint32 Mask = MultiEnumCol->RowValues[r].Value;
					if (Mask == 0) continue; // 0 = Any
					if (!InputVal.IsValid())
					{
						FailedColumns.Add(FString::Printf(TEXT("%s (missing input)"), *PropName));
						continue;
					}
					const FString InputStr = InputVal->AsString().TrimStartAndEnd();
					uint8 InEnumVal = 0;
					FName InInternal;
					FString InDisp;
					bool bFound = FindEnumByDisplayOrInternalName(ColEnum, InputStr, InEnumVal, InInternal, InDisp);
					if (!bFound && InputStr.IsNumeric())
					{
						InEnumVal = static_cast<uint8>(FCString::Atoi(*InputStr));
						bFound = true;
					}
					if (!bFound || !MultiEnumCol->RowValues[r].Evaluate(1u << InEnumVal))
					{
						FailedColumns.Add(FString::Printf(TEXT("%s='%s' not in [%s]"),
							*PropName, *InputStr, *ResolveMultiEnumBitmask(ColEnum, Mask)));
					}
				}
				else if (const FGameplayTagColumn* TagCol = Col.GetPtr<FGameplayTagColumn>())
				{
					if (!TagCol->RowValues.IsValidIndex(r)) continue;
					const FGameplayTagContainer& RowTags = TagCol->RowValues[r];
					if (RowTags.IsEmpty()) continue;
					if (!InputVal.IsValid())
					{
						FailedColumns.Add(FString::Printf(TEXT("%s (missing tag input)"), *PropName));
						continue;
					}
					FGameplayTagContainer InputTags;
					TArray<FString> Names;
					InputVal->AsString().ParseIntoArray(Names, TEXT(","), true);
					for (FString& N : Names)
					{
						N.TrimStartAndEndInline();
						const FGameplayTag T = UGameplayTagsManager::Get().RequestGameplayTag(FName(*N), false);
						if (T.IsValid()) InputTags.AddTag(T);
					}
					if (!TagCol->TestRow(r, InputTags))
					{
						FailedColumns.Add(FString::Printf(TEXT("%s tags [%s] != [%s]"),
							*PropName, *InputVal->AsString(), *RowTags.ToStringSimple()));
					}
				}
				else if (const FChooserNameColumn* NameCol = Col.GetPtr<FChooserNameColumn>())
				{
					if (!NameCol->RowValues.IsValidIndex(r)) continue;
					const FChooserNameRowData& Cell = NameCol->RowValues[r];
					if (Cell.Comparison == ENameColumnCellValueComparison::MatchAny) continue;
					if (!InputVal.IsValid())
					{
						FailedColumns.Add(FString::Printf(TEXT("%s (missing name input)"), *PropName));
						continue;
					}
					const FString InputStr = InputVal->AsString().TrimStartAndEnd();
					const FName InputName(*InputStr);
					const bool bNameMatch = (Cell.Comparison == ENameColumnCellValueComparison::MatchEqual)
						? (InputName == Cell.Value)
						: (Cell.Comparison == ENameColumnCellValueComparison::MatchNotEqual ? (InputName != Cell.Value) : true);
					if (!bNameMatch)
					{
						FailedColumns.Add(FString::Printf(TEXT("%s='%s' failed %s '%s'"),
							*PropName, *InputStr,
							Cell.Comparison == ENameColumnCellValueComparison::MatchEqual ? TEXT("==") : TEXT("!="),
							*Cell.Value.ToString()));
					}
				}
				else if (const FObjectColumn* ObjCol = Col.GetPtr<FObjectColumn>())
				{
					if (!ObjCol->RowValues.IsValidIndex(r)) continue;
					const FChooserObjectRowData& Cell = ObjCol->RowValues[r];
					if (Cell.Comparison == EObjectColumnCellValueComparison::MatchAny) continue;
					if (!InputVal.IsValid())
					{
						FailedColumns.Add(FString::Printf(TEXT("%s (missing object input)"), *PropName));
						continue;
					}
					const FString InputStr = InputVal->AsString().TrimStartAndEnd();
					const FString CellPath = Cell.Value.ToSoftObjectPath().ToString();
					const bool bEq = InputStr.Equals(CellPath, ESearchCase::IgnoreCase) || CellPath.EndsWith(TEXT(".") + InputStr, ESearchCase::IgnoreCase);
					const bool bPass = (Cell.Comparison == EObjectColumnCellValueComparison::MatchEqual) ? bEq : !bEq;
					if (!bPass)
					{
						FailedColumns.Add(FString::Printf(TEXT("%s='%s' failed object match '%s'"), *PropName, *InputStr, *CellPath));
					}
				}
				else
				{
					const FChooserColumnBase* BaseCol = Col.GetPtr<FChooserColumnBase>();
					if (!BaseCol || BaseCol->HasFilters())
					{
						const FString Desc = FString::Printf(TEXT("%s (%s: runtime-only filter not statically evaluated)"), *ColStructName, *PropName);
						RowUnevaluatedCols.Add(Desc);
						UnevaluatedFilterWarnings.AddUnique(FString::Printf(TEXT("%s: %s"), *TablePrefix, *Desc));
					}
				}
			}

			const FInstancedStruct& Res = Table->ResultsStructs[r];
			FString ResultDesc = Res.GetScriptStruct() ? Res.GetScriptStruct()->GetName() : TEXT("None");
			UObject* ChosenAsset = nullptr;
			const UChooserTable* NestedToEval = nullptr;

			if (const FAssetChooser* AssetRes = Res.GetPtr<FAssetChooser>())
			{
				ChosenAsset = AssetRes->Asset;
				ResultDesc = ChosenAsset ? ChosenAsset->GetPathName() : TEXT("None");
			}
			else if (const FNestedChooser* NestedRes = Res.GetPtr<FNestedChooser>())
			{
				NestedToEval = NestedRes->Chooser;
				ResultDesc = NestedToEval ? FString::Printf(TEXT("NestedChooser:%s"), *NestedToEval->GetName()) : TEXT("NestedChooser:None");
			}
			else if (const FEvaluateChooser* EvalRes = Res.GetPtr<FEvaluateChooser>())
			{
				NestedToEval = EvalRes->Chooser;
				ResultDesc = NestedToEval ? FString::Printf(TEXT("EvaluateChooser:%s"), *NestedToEval->GetPathName()) : TEXT("EvaluateChooser:None");
			}

			if (FailedColumns.IsEmpty())
			{
				// Propagate OutputColumn writes into ContextMap BEFORE evaluating nested sub-tables
				for (const auto& CtxKV : RowContextUpdates)
				{
					ContextMap->SetField(CtxKV.Key, CtxKV.Value);
				}

				int32 SubMatches = 0;
				if (bEvaluateNested && NestedToEval)
				{
					SubMatches = EvalTable(NestedToEval, TablePrefix + TEXT(" -> ") + NestedToEval->GetName());
				}

				const bool bEffectiveMatch = (ChosenAsset != nullptr) || (!NestedToEval) || (!bEvaluateNested) || (SubMatches > 0);
				if (bEffectiveMatch)
				{
					++EffectiveMatchesInTable;
					TSharedRef<FJsonObject> MatchObj = MakeShared<FJsonObject>();
					MatchObj->SetStringField(TEXT("table"), TablePrefix);
					MatchObj->SetNumberField(TEXT("row_index"), r);
					MatchObj->SetStringField(TEXT("result"), ResultDesc);
					if (!RowOutputs.IsEmpty())
					{
						TSharedRef<FJsonObject> RowOutJson = MakeShared<FJsonObject>();
						for (const auto& KV : RowOutputs)
						{
							RowOutJson->SetStringField(KV.Key, KV.Value);
							OutputValuesObj->SetStringField(KV.Key, KV.Value);
						}
						MatchObj->SetObjectField(TEXT("outputs"), RowOutJson);
					}
					if (!RowUnevaluatedCols.IsEmpty())
					{
						TArray<TSharedPtr<FJsonValue>> UnevalJson;
						for (const FString& U : RowUnevaluatedCols)
						{
							UnevalJson.Add(MakeShared<FJsonValueString>(U));
						}
						MatchObj->SetArrayField(TEXT("unevaluated_filter_columns"), UnevalJson);
					}
					MatchedRowsJson.Add(MakeShared<FJsonValueObject>(MatchObj));

					if (ChosenAsset)
					{
						SelectedAssets.AddUnique(ChosenAsset->GetPathName());
					}
					if (bStopOnFirstMatch && !SelectedAssets.IsEmpty())
					{
						break;
					}
				}
			}
			else if (FailedColumns.Num() == 1 && NearMissesJson.Num() < 20)
			{
				TSharedRef<FJsonObject> MissObj = MakeShared<FJsonObject>();
				MissObj->SetStringField(TEXT("table"), TablePrefix);
				MissObj->SetNumberField(TEXT("row_index"), r);
				MissObj->SetStringField(TEXT("result"), ResultDesc);
				MissObj->SetStringField(TEXT("failed_column"), FailedColumns[0]);
				NearMissesJson.Add(MakeShared<FJsonValueObject>(MissObj));
			}
		}

		// Evaluate FallbackResult when 0 effective rows matched in this table
		if (EffectiveMatchesInTable == 0 && Table->FallbackResult.IsValid())
		{
			const FInstancedStruct& FB = Table->FallbackResult;
			if (const FAssetChooser* FBAsset = FB.GetPtr<FAssetChooser>())
			{
				if (FBAsset->Asset)
				{
					++EffectiveMatchesInTable;
					SelectedAssets.AddUnique(FBAsset->Asset->GetPathName());
					TSharedRef<FJsonObject> MatchObj = MakeShared<FJsonObject>();
					MatchObj->SetStringField(TEXT("table"), TablePrefix);
					MatchObj->SetNumberField(TEXT("row_index"), -1);
					MatchObj->SetStringField(TEXT("result"), FString::Printf(TEXT("FallbackAsset:%s"), *FBAsset->Asset->GetPathName()));
					MatchedRowsJson.Add(MakeShared<FJsonValueObject>(MatchObj));
				}
			}
			else if (const FNestedChooser* FBNested = FB.GetPtr<FNestedChooser>())
			{
				if (bEvaluateNested && FBNested->Chooser)
				{
					EffectiveMatchesInTable += EvalTable(FBNested->Chooser, TablePrefix + TEXT(" -> [Fallback] ") + FBNested->Chooser->GetName());
				}
			}
			else if (const FEvaluateChooser* FBEval = FB.GetPtr<FEvaluateChooser>())
			{
				if (bEvaluateNested && FBEval->Chooser)
				{
					EffectiveMatchesInTable += EvalTable(FBEval->Chooser, TablePrefix + TEXT(" -> [Fallback] ") + FBEval->Chooser->GetName());
				}
			}
		}
#endif
		ActiveTableStack.Remove(Table);
		return EffectiveMatchesInTable;
	};

	EvalTable(RootTable, RootTable->GetName());

	TArray<TSharedPtr<FJsonValue>> AssetsJson;
	for (const FString& A : SelectedAssets)
	{
		AssetsJson.Add(MakeShared<FJsonValueString>(A));
	}
	TArray<TSharedPtr<FJsonValue>> UnevalWarnJson;
	for (const FString& W : UnevaluatedFilterWarnings)
	{
		UnevalWarnJson.Add(MakeShared<FJsonValueString>(W));
	}

	Out->SetBoolField(TEXT("ok"), true);
	Out->SetStringField(TEXT("chooser"), RootTable->GetPathName());
	Out->SetBoolField(TEXT("stop_on_first_match"), bStopOnFirstMatch);
	Out->SetNumberField(TEXT("matched_row_count"), MatchedRowsJson.Num());
	Out->SetArrayField(TEXT("matched_rows"), MatchedRowsJson);
	Out->SetStringField(TEXT("first_selected_asset"), SelectedAssets.IsEmpty() ? TEXT("") : SelectedAssets[0]);
	Out->SetArrayField(TEXT("selected_assets"), AssetsJson);
	Out->SetObjectField(TEXT("outputs"), OutputValuesObj);
	Out->SetArrayField(TEXT("near_misses"), NearMissesJson);
	if (!UnevalWarnJson.IsEmpty())
	{
		Out->SetArrayField(TEXT("unevaluated_column_warnings"), UnevalWarnJson);
	}
	return JsonToString(Out);
}
