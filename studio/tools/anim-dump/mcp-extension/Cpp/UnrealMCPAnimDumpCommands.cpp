// Studio extension for chongdashu/unreal-mcp's UnrealMCP plugin (MIT).
// Written for Claude Code Game Studios, 2026-11-03. NOT BUILT: compile it with /ue-build
// in the target project before relying on it. Install: tools/anim-dump/INSTALL.md.
//
// Read-only by construction: nothing here calls Modify, MarkPackageDirty, SavePackage or
// compiles an asset. The one file it deletes is the BlueprintDumpTool output it is about
// to regenerate, so a failed dump can never return a stale file.

#include "Commands/UnrealMCPAnimDumpCommands.h"
#include "Commands/UnrealMCPCommonUtils.h"

#include "HAL/FileManager.h"
#include "HAL/IConsoleManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Misc/PackageName.h"
#include "UObject/UnrealType.h"
#include "UObject/UObjectGlobals.h"
#include "Runtime/Launch/Resources/Version.h"

// FInstancedStruct moved from the StructUtils plugin into CoreUObject in UE 5.5.
#if ENGINE_MAJOR_VERSION > 5 || (ENGINE_MAJOR_VERSION == 5 && ENGINE_MINOR_VERSION >= 5)
#include "StructUtils/InstancedStruct.h"
#else
#include "InstancedStruct.h"
#endif

namespace StudioAnimDump
{
	// UChooserTable is looked up by name so this file needs no Chooser headers.
	static const TCHAR* ChooserTableClassPath = TEXT("/Script/Chooser.ChooserTable");

	// The UChooserTable members a reader needs, in reading order. Any that the pinned
	// engine does not declare are listed under "missing_properties", never invented.
	static const TCHAR* KnownChooserProperties[] = {
		TEXT("ContextData"),
		TEXT("ResultType"),
		TEXT("OutputObjectType"),
		TEXT("ColumnsStructs"),
		TEXT("ResultsStructs"),
		TEXT("DisabledRows"),
		TEXT("FallbackResult"),
		TEXT("NestedChoosers"),
		TEXT("RootChooser"),
		TEXT("ParentTable"),
	};

	static constexpr int32 DefaultMaxChars = 200000;
	static constexpr int32 MaxNestedTables = 64;

	/** "/Game/A/X.X" and "/Game/A/X" both become "/Game/A/X.X" for LoadObject. */
	static FString ToObjectPath(const FString& InPath)
	{
		FString Path = InPath;
		Path.TrimStartAndEndInline();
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

	static int32 GetIntParam(const TSharedPtr<FJsonObject>& Params, const TCHAR* Name, int32 Default)
	{
		double Value = 0.0;
		return (Params.IsValid() && Params->TryGetNumberField(Name, Value)) ? static_cast<int32>(Value) : Default;
	}

	static bool GetBoolParam(const TSharedPtr<FJsonObject>& Params, const TCHAR* Name, bool Default)
	{
		bool Value = Default;
		return (Params.IsValid() && Params->TryGetBoolField(Name, Value)) ? Value : Default;
	}
}

FUnrealMCPAnimDumpCommands::FUnrealMCPAnimDumpCommands()
{
}

bool FUnrealMCPAnimDumpCommands::Handles(const FString& CommandType)
{
	return CommandType == TEXT("dump_anim_bp")
		|| CommandType == TEXT("dump_blueprint")
		|| CommandType == TEXT("dump_chooser_table");
}

TSharedPtr<FJsonObject> FUnrealMCPAnimDumpCommands::HandleCommand(const FString& CommandType, const TSharedPtr<FJsonObject>& Params)
{
	if (CommandType == TEXT("dump_anim_bp"))
	{
		return HandleDumpViaConsole(TEXT("DumpAnimBP"), Params);
	}
	if (CommandType == TEXT("dump_blueprint"))
	{
		return HandleDumpViaConsole(TEXT("DumpBP"), Params);
	}
	if (CommandType == TEXT("dump_chooser_table"))
	{
		return HandleDumpChooserTable(Params);
	}
	return FUnrealMCPCommonUtils::CreateErrorResponse(FString::Printf(TEXT("Unknown anim dump command: %s"), *CommandType));
}

// ── dump_anim_bp / dump_blueprint ────────────────────────────────────────────
// BlueprintDumpTool's dumper classes are not exported from its module, so the bridge
// drives its console commands and reads the file they write:
//   {ProjectDir}/Saved/AnimBPDumps/{AssetName}_Dump.txt   (both DumpAnimBP and DumpBP)

TSharedPtr<FJsonObject> FUnrealMCPAnimDumpCommands::HandleDumpViaConsole(const TCHAR* ConsoleCommand, const TSharedPtr<FJsonObject>& Params)
{
	FString AssetPath;
	if (!Params.IsValid() || !Params->TryGetStringField(TEXT("asset_path"), AssetPath) || AssetPath.IsEmpty())
	{
		return FUnrealMCPCommonUtils::CreateErrorResponse(TEXT("Missing 'asset_path' parameter"));
	}

	IConsoleObject* Object = IConsoleManager::Get().FindConsoleObject(ConsoleCommand);
	IConsoleCommand* Command = Object ? Object->AsCommand() : nullptr;
	if (!Command)
	{
		return FUnrealMCPCommonUtils::CreateErrorResponse(FString::Printf(
			TEXT("Console command '%s' is not registered: enable the BlueprintDumpTool plugin (tools/unreal-plugins/BlueprintDumpTool)"),
			ConsoleCommand));
	}

	// Same name rule as the plugin: base filename of the path, any ".Asset" suffix dropped.
	const FString AssetName = FPaths::GetBaseFilename(AssetPath.TrimStartAndEnd());
	const FString DumpFile = FPaths::ConvertRelativePathToFull(
		FPaths::Combine(FPaths::ProjectDir(), TEXT("Saved"), TEXT("AnimBPDumps"), AssetName + TEXT("_Dump.txt")));

	IFileManager::Get().Delete(*DumpFile, /*RequireExists=*/false, /*EvenReadOnly=*/true, /*Quiet=*/true);

	TArray<FString> Args;
	Args.Add(AssetPath.TrimStartAndEnd());
	Command->Execute(Args, nullptr, *GLog);

	FString Text;
	if (!FFileHelper::LoadFileToString(Text, *DumpFile))
	{
		return FUnrealMCPCommonUtils::CreateErrorResponse(FString::Printf(
			TEXT("%s wrote no file at %s: the asset was not found or is the wrong type (the Output Log has the dumper's reason)"),
			ConsoleCommand, *DumpFile));
	}

	const int32 MaxChars = FMath::Max(1000, StudioAnimDump::GetIntParam(Params, TEXT("max_chars"), StudioAnimDump::DefaultMaxChars));
	TArray<FString> Lines;
	Text.ParseIntoArrayLines(Lines, /*bCullEmpty=*/false);

	TSharedPtr<FJsonObject> Data = MakeShared<FJsonObject>();
	Data->SetStringField(TEXT("asset_path"), AssetPath);
	Data->SetStringField(TEXT("console_command"), ConsoleCommand);
	Data->SetStringField(TEXT("dump_file"), DumpFile);
	Data->SetNumberField(TEXT("line_count"), Lines.Num());
	Data->SetNumberField(TEXT("char_count"), Text.Len());
	Data->SetBoolField(TEXT("truncated"), Text.Len() > MaxChars);
	Data->SetStringField(TEXT("text"), Text.Len() > MaxChars ? Text.Left(MaxChars) : Text);
	return FUnrealMCPCommonUtils::CreateSuccessResponse(Data);
}

// ── dump_chooser_table ───────────────────────────────────────────────────────

TSharedPtr<FJsonObject> FUnrealMCPAnimDumpCommands::HandleDumpChooserTable(const TSharedPtr<FJsonObject>& Params)
{
	FString AssetPath;
	if (!Params.IsValid() || !Params->TryGetStringField(TEXT("asset_path"), AssetPath) || AssetPath.IsEmpty())
	{
		return FUnrealMCPCommonUtils::CreateErrorResponse(TEXT("Missing 'asset_path' parameter"));
	}

	UClass* ChooserClass = FindObject<UClass>(nullptr, StudioAnimDump::ChooserTableClassPath);
	if (!ChooserClass)
	{
		return FUnrealMCPCommonUtils::CreateErrorResponse(TEXT("Class /Script/Chooser.ChooserTable is not loaded: enable the Chooser plugin"));
	}

	UObject* Table = LoadObject<UObject>(nullptr, *StudioAnimDump::ToObjectPath(AssetPath));
	if (!Table)
	{
		return FUnrealMCPCommonUtils::CreateErrorResponse(FString::Printf(TEXT("No asset at '%s'"), *AssetPath));
	}
	if (!Table->IsA(ChooserClass))
	{
		return FUnrealMCPCommonUtils::CreateErrorResponse(FString::Printf(
			TEXT("'%s' is a %s, not a ChooserTable"), *AssetPath, *Table->GetClass()->GetName()));
	}

	const bool bRecursive = StudioAnimDump::GetBoolParam(Params, TEXT("recursive"), false);
	const int32 MaxRows = FMath::Max(1, StudioAnimDump::GetIntParam(Params, TEXT("max_rows"), 500));

	FChooserWalk Walk;
	Walk.ChooserClass = ChooserClass;
	Walk.Root = Table;
	Walk.MaxDepth = FMath::Clamp(StudioAnimDump::GetIntParam(Params, TEXT("max_depth"), 8), 2, 32);

	TSharedPtr<FJsonObject> Data = DumpOneChooser(Table, Walk, MaxRows);
	Data->SetStringField(TEXT("schema"), TEXT("studio.chooser-dump/1"));

	// Nested tables: listed always, dumped only on request (each is its own asset or sub-object).
	TArray<TSharedPtr<FJsonValue>> NestedList;
	TSharedPtr<FJsonObject> NestedDumps = MakeShared<FJsonObject>();
	TSet<FString> Seen;
	Seen.Add(Table->GetPathName());
	for (int32 i = 0; i < Walk.NestedChooserPaths.Num() && i < StudioAnimDump::MaxNestedTables; ++i)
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
			if (UObject* Nested = FindObject<UObject>(nullptr, *NestedPath))
			{
				// DumpOneChooser appends further nested paths to the same walk, so the loop
				// reaches grandchildren too (bounded by MaxNestedTables).
				NestedDumps->SetObjectField(NestedPath, DumpOneChooser(Nested, Walk, MaxRows));
			}
		}
	}
	Data->SetArrayField(TEXT("nested_choosers"), NestedList);
	if (bRecursive)
	{
		Data->SetObjectField(TEXT("nested_dumps"), NestedDumps);
	}
	return FUnrealMCPCommonUtils::CreateSuccessResponse(Data);
}

TSharedPtr<FJsonObject> FUnrealMCPAnimDumpCommands::DumpOneChooser(UObject* Table, FChooserWalk& Walk, int32 MaxRows)
{
	TSharedPtr<FJsonObject> Out = MakeShared<FJsonObject>();
	UClass* Class = Table->GetClass();
	Out->SetStringField(TEXT("asset"), Table->GetPathName());
	Out->SetStringField(TEXT("class"), Class->GetPathName());

	TSharedPtr<FJsonObject> Props = MakeShared<FJsonObject>();
	TArray<TSharedPtr<FJsonValue>> Missing;
	for (const TCHAR* Name : StudioAnimDump::KnownChooserProperties)
	{
		const FProperty* Prop = FindFProperty<FProperty>(Class, Name);
		if (!Prop)
		{
			Missing.Add(MakeShared<FJsonValueString>(Name));
			continue;
		}
		Props->SetField(Name, ValueToJson(Prop, Prop->ContainerPtrToValuePtr<void>(Table), Table, 0, Walk));
	}
	Out->SetObjectField(TEXT("properties"), Props);
	Out->SetArrayField(TEXT("missing_properties"), Missing);

	// Row-aligned view: one entry per result row, one cell per column, read from the
	// column's row-value array (named RowValues where the engine declares it, else the
	// column struct's first array property — the name used is reported per column).
	const FArrayProperty* ResultsProp = CastField<FArrayProperty>(FindFProperty<FProperty>(Class, TEXT("ResultsStructs")));
	const FArrayProperty* ColumnsProp = CastField<FArrayProperty>(FindFProperty<FProperty>(Class, TEXT("ColumnsStructs")));
	const FArrayProperty* DisabledProp = CastField<FArrayProperty>(FindFProperty<FProperty>(Class, TEXT("DisabledRows")));
	if (!ResultsProp || !ColumnsProp)
	{
		Out->SetStringField(TEXT("rows_note"), TEXT("ResultsStructs or ColumnsStructs is not an array on this engine version; no row view"));
		return Out;
	}

	FScriptArrayHelper Results(ResultsProp, ResultsProp->ContainerPtrToValuePtr<void>(Table));
	FScriptArrayHelper Columns(ColumnsProp, ColumnsProp->ContainerPtrToValuePtr<void>(Table));

	struct FColumnRows
	{
		FString StructName;
		const FArrayProperty* RowValuesProp = nullptr;
		const void* RowValuesPtr = nullptr;
	};
	TArray<FColumnRows> ColumnRows;
	TArray<TSharedPtr<FJsonValue>> ColumnSummaries;
	for (int32 c = 0; c < Columns.Num(); ++c)
	{
		FColumnRows Entry;
		TSharedPtr<FJsonObject> Summary = MakeShared<FJsonObject>();
		Summary->SetNumberField(TEXT("index"), c);
		const FInstancedStruct* Column = reinterpret_cast<const FInstancedStruct*>(Columns.GetRawPtr(c));
		const UScriptStruct* ColumnStruct = Column ? Column->GetScriptStruct() : nullptr;
		if (ColumnStruct)
		{
			Entry.StructName = ColumnStruct->GetName();
			// UE 5.8.4 Chooser headers: FBoolColumn keeps its live cells in RowValuesWithAny and the old
			// bool array as RowValues_DEPRECATED (declared first); every other column uses RowValues.
			// So try the live names first, and never fall back to a *_DEPRECATED array.
			const FArrayProperty* Chosen = CastField<FArrayProperty>(ColumnStruct->FindPropertyByName(TEXT("RowValuesWithAny")));
			if (!Chosen)
			{
				Chosen = CastField<FArrayProperty>(ColumnStruct->FindPropertyByName(TEXT("RowValues")));
			}
			for (TFieldIterator<FProperty> It(ColumnStruct); It && !Chosen; ++It)
			{
				if (!It->GetName().EndsWith(TEXT("_DEPRECATED")))
				{
					Chosen = CastField<FArrayProperty>(*It);
				}
			}
			if (Chosen)
			{
				Entry.RowValuesProp = Chosen;
				Entry.RowValuesPtr = Chosen->ContainerPtrToValuePtr<void>(Column->GetMemory());
				FScriptArrayHelper RowValues(Chosen, Entry.RowValuesPtr);
				Summary->SetStringField(TEXT("row_value_property"), Chosen->GetName());
				Summary->SetNumberField(TEXT("row_value_count"), RowValues.Num());
			}
		}
		Summary->SetStringField(TEXT("struct"), Entry.StructName.IsEmpty() ? TEXT("(empty)") : Entry.StructName);
		ColumnSummaries.Add(MakeShared<FJsonValueObject>(Summary));
		ColumnRows.Add(Entry);
	}
	Out->SetArrayField(TEXT("columns"), ColumnSummaries);

	TArray<TSharedPtr<FJsonValue>> Rows;
	const int32 RowCount = Results.Num();
	for (int32 r = 0; r < RowCount && r < MaxRows; ++r)
	{
		TSharedPtr<FJsonObject> Row = MakeShared<FJsonObject>();
		Row->SetNumberField(TEXT("index"), r);
		if (DisabledProp)
		{
			FScriptArrayHelper Disabled(DisabledProp, DisabledProp->ContainerPtrToValuePtr<void>(Table));
			if (r < Disabled.Num())
			{
				Row->SetStringField(TEXT("disabled"), ExportPropertyText(DisabledProp->Inner, Disabled.GetRawPtr(r), Table));
			}
		}
		const FInstancedStruct* Result = reinterpret_cast<const FInstancedStruct*>(Results.GetRawPtr(r));
		const UScriptStruct* ResultStruct = Result ? Result->GetScriptStruct() : nullptr;
		Row->SetStringField(TEXT("result_struct"), ResultStruct ? ResultStruct->GetName() : TEXT("(empty)"));
		if (ResultStruct)
		{
			Row->SetObjectField(TEXT("result"), StructToJson(ResultStruct, Result->GetMemory(), Table, 1, Walk));
		}

		TArray<TSharedPtr<FJsonValue>> Cells;
		for (const FColumnRows& Column : ColumnRows)
		{
			if (!Column.RowValuesProp)
			{
				Cells.Add(MakeShared<FJsonValueNull>());
				continue;
			}
			FScriptArrayHelper RowValues(Column.RowValuesProp, Column.RowValuesPtr);
			Cells.Add(r < RowValues.Num()
				? ValueToJson(Column.RowValuesProp->Inner, RowValues.GetRawPtr(r), Table, 1, Walk)
				: MakeShared<FJsonValueString>(TEXT("(no cell: column has fewer row values than the table has rows)")));
		}
		Row->SetArrayField(TEXT("cells"), Cells);
		Rows.Add(MakeShared<FJsonValueObject>(Row));
	}
	Out->SetNumberField(TEXT("row_count"), RowCount);
	Out->SetBoolField(TEXT("rows_truncated"), RowCount > MaxRows);
	Out->SetArrayField(TEXT("rows"), Rows);
	return Out;
}

TSharedPtr<FJsonObject> FUnrealMCPAnimDumpCommands::StructToJson(const UScriptStruct* Struct, const void* Memory, UObject* Owner, int32 Depth, FChooserWalk& Walk)
{
	TSharedPtr<FJsonObject> Out = MakeShared<FJsonObject>();
	if (!Struct || !Memory)
	{
		return Out;
	}
	for (TFieldIterator<FProperty> It(Struct); It; ++It)
	{
		const FProperty* Prop = *It;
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

TSharedPtr<FJsonValue> FUnrealMCPAnimDumpCommands::ValueToJson(const FProperty* Prop, const void* ValuePtr, UObject* Owner, int32 Depth, FChooserWalk& Walk)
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
		// Soft references export as their path; hard ones are resolved here.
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
		// Instanced sub-objects owned by the table carry authored data: expand them.
		if (Prop->HasAnyPropertyFlags(CPF_InstancedReference) && Value->IsIn(Owner))
		{
			TSharedPtr<FJsonObject> Obj = MakeShared<FJsonObject>();
			Obj->SetStringField(TEXT("class"), Value->GetClass()->GetName());
			Obj->SetStringField(TEXT("path"), Path);
			TSharedPtr<FJsonObject> Fields = MakeShared<FJsonObject>();
			for (TFieldIterator<FProperty> It(Value->GetClass()); It; ++It)
			{
				if (It->HasAnyPropertyFlags(CPF_Transient | CPF_DuplicateTransient))
				{
					continue;
				}
				Fields->SetField(It->GetName(), ValueToJson(*It, It->ContainerPtrToValuePtr<void>(Value), Value, Depth + 1, Walk));
			}
			Obj->SetObjectField(TEXT("value"), Fields);
			return MakeShared<FJsonValueObject>(Obj);
		}
		return MakeShared<FJsonValueString>(Path);
	}

	// Enums, names, strings, text, maps, sets, gameplay tags' inner fields and anything
	// else: the engine's own export text, which round-trips through ImportText.
	return MakeShared<FJsonValueString>(ExportPropertyText(Prop, ValuePtr, Owner));
}

FString FUnrealMCPAnimDumpCommands::ExportPropertyText(const FProperty* Prop, const void* ValuePtr, UObject* Owner)
{
	FString Value;
	if (Prop && ValuePtr)
	{
		Prop->ExportTextItem_Direct(Value, ValuePtr, nullptr, Owner, PPF_None);
	}
	return Value;
}
