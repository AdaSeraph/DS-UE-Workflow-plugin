// Shared helpers for ALSAgentBridge: results, object/class resolution, JSON files, reflection-based property I/O.
// Private to the module.

#pragma once

#include "CoreMinimal.h"
#include "ALSBridgeTypes.h"
#include "Dom/JsonObject.h"

class UObject;
class UClass;
struct FEdGraphPinType;

namespace UE::ALSBridge
{
	/** Adds an issue and downgrades the status (FAIL wins over NOT_ASSESSED). */
	void AddFail(FALSBridgeResult& Result, const FString& Issue);
	void AddNotAssessed(FALSBridgeResult& Result, const FString& Issue);

	/** Serializes Json into Result.Data. */
	void SetData(FALSBridgeResult& Result, const TSharedRef<FJsonObject>& Json);

	/** Writes Json to File (creating folders). Returns false and adds a FAIL on error. */
	bool WriteJsonFile(FALSBridgeResult& Result, const FString& File, const TSharedRef<FJsonObject>& Json);

	/** Reads and parses a JSON object file. Returns nullptr and adds a FAIL on error. */
	TSharedPtr<FJsonObject> ReadJsonFile(FALSBridgeResult& Result, const FString& File);

	/** Accepts /Game/A/B, /Game/A/B.B, or a full object path. Loads the asset. */
	UObject* LoadAssetByPath(const FString& Path);

	/** Accepts /Script/Module.Class, /Game/A/BP.BP_C, /Game/A/BP (Blueprint -> generated class). */
	UClass* LoadClassByPath(const FString& Path);

	/** Package part of an object path: /Game/A/B.B:Sub -> /Game/A/B. */
	FString PackageOf(const FString& ObjectPath);

	/** Exact UE text form of a pin type, and back. */
	FString PinTypeToText(const FEdGraphPinType& Type);
	bool PinTypeFromText(const FString& Text, FEdGraphPinType& OutType, FString& OutError);
	/** Short human-readable form, e.g. "bool", "Array of object<Actor>". Not used for building. */
	FString PinTypeToShortString(const FEdGraphPinType& Type);

	/** Property names never exported or imported generically (structure is handled explicitly, or they are layout/bookkeeping). */
	bool IsSkippedProperty(const FProperty* Property);

	/**
	 * Delta of Object's properties against Defaults (usually the class default object), in UE text form.
	 * Only properties whose owner class passes OwnerFilter (when set) are considered.
	 */
	/**
	 * Float precision. UE text writes floats with 6 decimals, which does not give back every value (a key at 14/30 s
	 * becomes 0.466667). These encode, as "path=IEEE-bits;...", every float/double leaf of a value that the text does
	 * not round-trip, and write them back bit-exact after the text has been imported. Exported props carry them as a
	 * companion key "<Key>@exact" that ImportProperties applies after the value.
	 */
	FString ExactFloats(const FProperty* Property, const void* Value);
	FString ExactFloatsInStruct(const UScriptStruct* Struct, const void* Data);
	bool ApplyExactFloats(const FProperty* Property, void* Value, const FString& Encoded, FString& OutError);
	bool ApplyExactFloatsInStruct(const UScriptStruct* Struct, void* Data, const FString& Encoded, FString& OutError);

	TSharedRef<FJsonObject> ExportPropertyDelta(const UObject* Object, const UObject* Defaults, TFunctionRef<bool(const FProperty*)> Filter);

	/**
	 * The inverse of ExportPropertyDelta for one object: every property the delta export would write (it differs from the
	 * archetype) but that Props does not list is copied back from the archetype. Properties holding instanced or internal
	 * object references are left alone. Returns the reset property names.
	 */
	TArray<FString> ResetUnlistedToArchetype(UObject* Object, const TSharedPtr<FJsonObject>& Props);

	/**
	 * Binary copies of every (single, non-instanced) property value of an object, taken before an editor callback runs
	 * (PostEditChangeProperty, PostPlacedNewNode), to undo the callback's side effects. Values are copied, not exported
	 * as text: UE text export writes an empty string for default values (False, an empty array), which does not import.
	 */
	class FPropertySnapshot
	{
	public:
		explicit FPropertySnapshot(const UObject* Object);
		~FPropertySnapshot();
		FPropertySnapshot(const FPropertySnapshot&) = delete;
		FPropertySnapshot& operator=(const FPropertySnapshot&) = delete;

		/** Keeps only the properties Filter accepts. */
		void KeepOnly(TFunctionRef<bool(const FProperty*)> Filter);

		/**
		 * Properties that changed since the snapshot and that Props does not list get their snapshot value back. A changed
		 * object reference to an object the callback created inside Object is kept. Returns the restored property names.
		 */
		TArray<FString> RestoreUnlisted(UObject* Object, const TSharedPtr<FJsonObject>& Props) const;

	private:
		TArray<TPair<const FProperty*, void*>> Values;
	};

	/**
	 * Property imports that referenced objects which did not exist yet (e.g. a state alias pointing at a state node that
	 * is created later). They are retried once everything is built.
	 */
	struct FDeferredImports
	{
		struct FItem
		{
			TWeakObjectPtr<UObject> Object;
			FString Name;
			FString Text;
			FString Context;
		};
		TArray<FItem> Items;
	};

	/**
	 * Imports "Name" -> "UE text" pairs into Object. Unknown properties and parse failures are FAIL issues, except that a
	 * failing value containing an object reference is deferred when Deferred is given.
	 */
	void ImportProperties(FALSBridgeResult& Result, UObject* Object, const TSharedPtr<FJsonObject>& Props, const FString& Context, FDeferredImports* Deferred = nullptr);

	/** Creates missing subobjects (by name and class) and applies their recipes first, then imports Object's props. */
	void ApplyObjectRecipe(FALSBridgeResult& Result, UObject* Object, const TSharedPtr<FJsonObject>& Recipe, const FString& Context, FDeferredImports* Deferred = nullptr);

	/** Retries deferred imports; anything still failing is a FAIL issue. */
	void ApplyDeferredImports(FALSBridgeResult& Result, FDeferredImports& Deferred);

	/** Json helpers. */
	FString GetStringOr(const TSharedPtr<FJsonObject>& Json, const FString& Field, const FString& Default = FString());
	const TArray<TSharedPtr<FJsonValue>>& GetArrayOrEmpty(const TSharedPtr<FJsonObject>& Json, const FString& Field);
	TSharedPtr<FJsonObject> GetObjectOrNull(const TSharedPtr<FJsonObject>& Json, const FString& Field);
}
