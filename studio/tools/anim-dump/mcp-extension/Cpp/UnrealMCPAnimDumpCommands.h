// Studio extension for chongdashu/unreal-mcp's UnrealMCP plugin (MIT).
// Written for Claude Code Game Studios, 2026-11-03. NOT BUILT: compile it with /ue-build
// in the target project before relying on it. Install: tools/anim-dump/INSTALL.md.

#pragma once

#include "CoreMinimal.h"
#include "Json.h"

class FProperty;
class UScriptStruct;
class UClass;

/**
 * Read-only reflection dumps for animation assets, exposed as UnrealMCP TCP commands.
 *
 *   dump_anim_bp       { "asset_path": "/Game/.../ABP_X", "max_chars"?: 200000 }
 *   dump_blueprint     { "asset_path": "/Game/.../BP_X",  "max_chars"?: 200000 }
 *   dump_chooser_table { "asset_path": "/Game/.../CHT_X", "recursive"?: false,
 *                        "max_rows"?: 500, "max_depth"?: 8 }
 *
 * dump_anim_bp / dump_blueprint run the BlueprintDumpTool plugin's console commands
 * (DumpAnimBP / DumpBP, tools/unreal-plugins/BlueprintDumpTool) and return the text file
 * they write, so that plugin must be enabled too. dump_chooser_table is self-contained:
 * it walks a UChooserTable by reflection only, so it compiles without the Chooser
 * plugin's headers and reports (never guesses) any property its engine version lacks.
 *
 * None of the commands modifies, saves or dirties an asset.
 */
class UNREALMCP_API FUnrealMCPAnimDumpCommands
{
public:
	FUnrealMCPAnimDumpCommands();

	/** True for the command names this handler owns (used by the bridge's dispatch). */
	static bool Handles(const FString& CommandType);

	TSharedPtr<FJsonObject> HandleCommand(const FString& CommandType, const TSharedPtr<FJsonObject>& Params);

private:
	TSharedPtr<FJsonObject> HandleDumpViaConsole(const TCHAR* ConsoleCommand, const TSharedPtr<FJsonObject>& Params);
	TSharedPtr<FJsonObject> HandleDumpChooserTable(const TSharedPtr<FJsonObject>& Params);

	/** Per-call walk state for the chooser dump. */
	struct FChooserWalk
	{
		UClass* ChooserClass = nullptr;
		UObject* Root = nullptr;
		int32 MaxDepth = 8;
		TArray<FString> NestedChooserPaths;
	};

	static TSharedPtr<FJsonObject> DumpOneChooser(UObject* Table, FChooserWalk& Walk, int32 MaxRows);
	static TSharedPtr<FJsonValue> ValueToJson(const FProperty* Prop, const void* ValuePtr, UObject* Owner, int32 Depth, FChooserWalk& Walk);
	static TSharedPtr<FJsonObject> StructToJson(const UScriptStruct* Struct, const void* Memory, UObject* Owner, int32 Depth, FChooserWalk& Walk);
	static FString ExportPropertyText(const FProperty* Prop, const void* ValuePtr, UObject* Owner);
};
