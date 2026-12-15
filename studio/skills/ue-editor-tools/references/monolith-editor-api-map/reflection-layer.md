# Reflection-driven property writes from editor tools / 用反射写任意 UPROPERTY

> **Provenance.** Restated 2026-11-02 from `tumourlove/monolith` 0.24.x @ `4548266` (MIT, © 2026 tumourlove):
> `Source/MonolithCore/Private/Reflection/MonolithReflectionWalker.cpp`, `MonolithDryRunGuard.h`,
> `Source/MonolithBlueprint/Private/MonolithBlueprintEditCradle.h` and the `set_cdo_property` /
> `set_property_at_path` handlers. Patterns and pitfalls only; no code copied. Record:
> `<STUDIO>/engine-reference/unreal/ue-knowledge-distillation-merge.md`.
>
> **Engine: UNVERIFIED here.** Monolith's comments cite UE 5.7 engine line numbers; signatures
> (`ImportText_Direct`, `FScriptArrayHelper`, `FScriptMapHelper`) are stable across 5.x but confirm them in the
> pinned headers. Parent: `README.md` §1 (the edit cradle) in this folder; property basics: `/ue-cpp-foundations`.

The job: take a name (or a path like `Standing.Gaits[Jog].Starts.Forward`) and a value from a tool,
an AI call or a JSON file, and write it into any `UPROPERTY` of any asset — CDO, DataAsset, component
template, material expression — so that it **persists, undoes, and shows up in the editor**.

## 1. Find the property

- `UStruct::FindPropertyByName(FName)` is exact. Fall back to a case-insensitive
  `TFieldIterator<FProperty>` scan, the way tools users type names; use one lookup everywhere so
  two tools never resolve the same name differently.
- **Refuse `CPF_Deprecated` members.** They still resolve but address storage the engine no longer
  reads; a write lands somewhere nothing uses (Monolith issue #148). Point at the replacement
  (e.g. the deprecated `UInputMappingContext::Mappings` on 5.7).
- Value pointer: `Prop->ContainerPtrToValuePtr<void>(ContainerPtr)` — the container is the
  `UObject*` at the root, the struct instance below it.

## 2. Walk a nested path (dotted + bracket)

Tokenise `A.B[key].C`, `Grid[2][3]` into segments (member, optional bracket). Keep a cursor
`(UStruct* CurStruct, void* CurPtr)` and per segment:

| Property kind | Descend by |
|---|---|
| `FStructProperty` | `CurStruct = StructProp->Struct`, `CurPtr = value ptr` |
| `FObjectProperty` | dereference to the pointed-at `UObject`; `CurStruct = Obj->GetClass()` |
| `FArrayProperty` + `[n]` | `FScriptArrayHelper H(ArrayProp, Ptr); H.GetRawPtr(n)` (check `IsValidIndex`) |
| `FMapProperty` + `[key]` | build a scratch key buffer, `KeyProp->ImportText_Direct(KeyStr, KeyBuf, …)` (so enum names, ints, `FName` keys all work), then `FScriptMapHelper::FindValueFromHash` / add a default value if writing |

Navigation and value coercion stay separate: the walker returns the leaf `(FProperty*, void*)`, one
writer coerces the value. Then the same coercion serves bulk tree writes and surgical path writes.

## 3. Write the value — dispatch on the property type, most-derived first

| Property | Write with | Pitfall |
|---|---|---|
| `FEnumProperty`, `FByteProperty` with `Enum` | `UEnum::GetValueByNameString` → `INDEX_NONE` on a miss (report the valid names) | Test the enum before the generic numeric path |
| enum field of a **UserDefinedStruct** | it compiled to a plain numeric `FProperty` (`GetCPPType()` says `int32`); recover the `UUserDefinedEnum` from the struct's editor metadata (`FStructureEditorUtils::GetVarDescByGuid` → `SubCategoryObject`), then map display name → value | A display-name token fails the numeric `ImportText` otherwise |
| enum enumeration | skip index *i* only if it is the real `_MAX` sentinel (`ContainsExistingMax()` and name ends `_MAX`) | `NumEnums() - 1` drops the last real value of a UserDefinedEnum, which usually has no sentinel |
| scalars, `FName`, `FString`, `FText`, structs as text | `Prop->ImportText_Direct(Str, ValuePtr, OwnerObject, PPF_None, &ErrorOutputDevice)` — returns `nullptr` on failure | Struct text is `(X=1.0,Y=2.0,Z=3.0)`; map text is **positional** `((K,V),(K,V))`, not `((Key=…,Value=…))` |
| `FSoftObjectProperty` | `ImportText_Direct` with the path string | |
| `FObjectProperty` (hard ref) | `StaticLoadObject` → `SetObjectPropertyValue(ValuePtr, Obj)` (you hold the value pointer, not a container offset) | |
| `FArrayProperty` | `FScriptArrayHelper`: `EmptyValues`, `AddValues(n)` (initialised elements, so `ImportText` has a sane start), dispatch per element | |
| `FMapProperty` / `FSetProperty` | `FScriptMapHelper::AddPair` (clones key and value) / `FScriptSetHelper` | |

Read back with `Prop->ExportText_Direct(OutStr, ValuePtr, ValuePtr, Owner, PPF_None)` before and
after, and return both: a write a tool cannot read back is not verified.

## 4. Make it stick — the cradle around a reflected write

1. `FScopedTransaction`, `Obj->Modify()` (set `RF_Transactional` on a fresh CDO first).
2. Write (§3). On a rejected `ImportText`, `Tx.Cancel()` and report — do not leave a half write.
3. **Instanced sub-objects written via `FJsonObjectConverter`** inside a `USTRUCT` container are
   outered to `/Engine/Transient` (the converter falls back to the transient package when the
   immediate container is not a `UObject`); `FLinkerSave` then nulls the reference on save.
   Re-outer them to the owning object before the change events.
4. Fire `PreEditChange` / `PostEditChangeChainProperty` (`FEditPropertyChain` from the root
   property down) for the property — and, for nested object-valued leaves, for each of them, or
   per-property override tracking misses the inner `TObjectPtr`s.
5. `FBlueprintEditorUtils::MarkBlueprintAsModified(BP)` when the object is a Blueprint CDO, else
   `Obj->MarkPackageDirty()`; save per `README.md` §1.

## 5. Describe before you write / dry run

- **Schema descriptor** — for each target, list the writable properties with type name, an
  `ImportText` example, enum values, clamp ranges (`ClampMin`/`ClampMax` metadata) and children.
  A tool caller that can ask for the schema stops guessing literal formats.
- **Dry run** — validate everything (resolve paths, parse every value) and return the report
  without committing when `dry_run: true`; commit only on the second call. One guard object at the
  top of each write handler keeps it uniform.
- **`EditDefaultsOnly` fields on saved DataAsset instances** are blocked in the Details panel but
  writable through the path writer — a tool that does this should say so in its result.

## 6. Where this applies in the studio

- Editor modules and Editor Utilities (`/ue-editor-tools`), `AICallable` toolsets
  (`/ue-toolset-authoring`), data import pipelines (`/ue-data-assets-tables`).
- Runtime code never needs it: gameplay reads typed members. If gameplay code reaches for
  `FindPropertyByName`, the data model is wrong.
