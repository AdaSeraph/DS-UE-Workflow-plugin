#include "AnimBuildChooserLibrary.h"

#include "AssetRegistry/AssetRegistryModule.h"
#include "BoolColumn.h"
#include "Chooser.h"
#include "ChooserPropertyAccess.h"
#include "FloatRangeColumn.h"
#include "ObjectChooser_Asset.h"
#include "UObject/Package.h"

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
		return Chooser->ResultsStructs.Num();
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
	Chooser->ResultsStructs.Reset();
	Chooser->DisabledRows.Reset();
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

int32 UAnimBuildChooserLibrary::AddChooserRow(UChooserTable* Chooser, UObject* Result, const TArray<FString>& Cells)
{
	if (!Chooser || !Result || Cells.Num() != Chooser->ColumnsStructs.Num())
	{
		return -1;
	}
	Chooser->Modify();
	for (int32 ColumnIndex = 0; ColumnIndex < Cells.Num(); ++ColumnIndex)
	{
		FInstancedStruct& Column = Chooser->ColumnsStructs[ColumnIndex];
		const FString Cell = Cells[ColumnIndex].TrimStartAndEnd().ToLower();
		if (FFloatRangeColumn* Float = Column.GetMutablePtr<FFloatRangeColumn>())
		{
			FString MinText, MaxText;
			if (!Cell.Split(TEXT(","), &MinText, &MaxText))
			{
				return -1;
			}
			FChooserFloatRangeRowData Row;
			Row.bNoMin = MinText.TrimStartAndEnd() == TEXT("*");
			Row.bNoMax = MaxText.TrimStartAndEnd() == TEXT("*");
			Row.Min = Row.bNoMin ? 0.f : FCString::Atof(*MinText);
			Row.Max = Row.bNoMax ? 0.f : FCString::Atof(*MaxText);
			Float->RowValues.Add(Row);
		}
		else if (FBoolColumn* Bool = Column.GetMutablePtr<FBoolColumn>())
		{
			Bool->RowValuesWithAny.Add(Cell == TEXT("true") ? EBoolColumnCellValue::MatchTrue
				: Cell == TEXT("false") ? EBoolColumnCellValue::MatchFalse : EBoolColumnCellValue::MatchAny);
		}
		else
		{
			return -1;
		}
	}
	FInstancedStruct ResultStruct;
	ResultStruct.InitializeAs<FAssetChooser>();
	ResultStruct.GetMutable<FAssetChooser>().Asset = Result;
	Chooser->DisabledRows.Add(false);
	return Chooser->ResultsStructs.Add(MoveTemp(ResultStruct));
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
		const FChooserPropertyBinding* Binding = nullptr;
		if (const FFloatRangeColumn* Float = Column.GetPtr<FFloatRangeColumn>())
		{
			Binding = &Float->InputValue.Get<FFloatContextProperty>().Binding;
		}
		else if (const FBoolColumn* Bool = Column.GetPtr<FBoolColumn>())
		{
			Binding = &Bool->InputValue.Get<FBoolContextProperty>().Binding;
		}
		FString Line = Column.GetScriptStruct() ? Column.GetScriptStruct()->GetName() : TEXT("None");
		if (Binding)
		{
			Line += TEXT(" ") + FString::JoinBy(Binding->PropertyBindingChain, TEXT("."), [](FName N) { return N.ToString(); });
#if WITH_EDITORONLY_DATA
			Line += TEXT(" ") + Binding->CompileMessage.ToString();
#endif
			Line += Binding->CompiledBinding.IsValid() ? TEXT(" compiled") : TEXT(" NOT COMPILED");
		}
		Lines.Add(Line);
	}
	return Lines;
}
