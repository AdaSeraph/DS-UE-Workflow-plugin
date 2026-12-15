#include "ALSBridgeWidgets.h"

#include "ALSBridgeUtils.h"
#include "Blueprint/WidgetTree.h"
#include "Components/PanelSlot.h"
#include "Components/PanelWidget.h"
#include "Components/Widget.h"

namespace UE::ALSBridge::Widgets
{
	namespace
	{
		/** Last path element of an object path text: .../Pkg.Asset:WidgetTree.TextBlock' -> TextBlock */
		FString ObjectNameFromText(const FString& Text)
		{
			FString Path = Text;
			Path.TrimQuotesInline();
			Path.RemoveFromEnd(TEXT("'"));
			int32 Index;
			if (Path.FindLastChar(TEXT('.'), Index))
			{
				Path = Path.Mid(Index + 1);
			}
			if (Path.FindLastChar(TEXT(':'), Index))
			{
				Path = Path.Mid(Index + 1);
			}
			return Path.TrimQuotes();
		}

		TSharedPtr<FJsonObject> WithoutKeys(const TSharedPtr<FJsonObject>& Props, std::initializer_list<const TCHAR*> Keys)
		{
			TSharedPtr<FJsonObject> Copy = MakeShared<FJsonObject>(Props.IsValid() ? *Props : FJsonObject());
			for (const TCHAR* Key : Keys)
			{
				Copy->RemoveField(Key);
			}
			return Copy;
		}
	}

	void BuildWidgetTree(FALSBridgeResult& Result, UObject* TreeObject, const TSharedPtr<FJsonObject>& TreeRecipe, const FString& Context)
	{
		UWidgetTree* Tree = Cast<UWidgetTree>(TreeObject);
		if (!Tree)
		{
			AddFail(Result, Context + TEXT(": not a WidgetTree."));
			return;
		}
		Tree->Modify();
		const TArray<TSharedPtr<FJsonValue>>& WidgetRecipes = GetArrayOrEmpty(TreeRecipe, TEXT("subobjects"));

		// 1. Widgets (outer: the tree), created the way the designer creates them.
		TMap<FString, UWidget*> Widgets;
		TMap<FString, TSharedPtr<FJsonObject>> RecipeByName;
		for (const TSharedPtr<FJsonValue>& Value : WidgetRecipes)
		{
			const TSharedPtr<FJsonObject> W = Value->AsObject();
			const FString Name = GetStringOr(W, TEXT("name"));
			UClass* WidgetClass = LoadClassByPath(GetStringOr(W, TEXT("class")));
			if (!WidgetClass || !WidgetClass->IsChildOf(UWidget::StaticClass()))
			{
				AddFail(Result, FString::Printf(TEXT("%s: widget %s has unknown class %s."), *Context, *Name, *GetStringOr(W, TEXT("class"))));
				continue;
			}
			UWidget* Widget = Tree->FindWidget(FName(*Name));
			if (!Widget)
			{
				Widget = Tree->ConstructWidget<UWidget>(WidgetClass, FName(*Name));
			}
			Widgets.Add(Name, Widget);
			RecipeByName.Add(Name, W);
		}

		// 2. Root.
		const FString RootName = ObjectNameFromText(GetStringOr(GetObjectOrNull(TreeRecipe, TEXT("props")), TEXT("RootWidget")));
		if (UWidget** Root = Widgets.Find(RootName))
		{
			Tree->RootWidget = *Root;
		}
		else if (!RootName.IsEmpty() && RootName != TEXT("None"))
		{
			AddFail(Result, FString::Printf(TEXT("%s: root widget %s not built."), *Context, *RootName));
		}

		// 3. Parent/child links through AddChild (creates the slot), then the slot's own properties.
		for (const TPair<FString, TSharedPtr<FJsonObject>>& Pair : RecipeByName)
		{
			UPanelWidget* Panel = Cast<UPanelWidget>(Widgets.FindRef(Pair.Key));
			if (!Panel)
			{
				continue;
			}
			// Children are added in the panel's Slots order (the display order); subobject order is only creation order.
			TArray<FString> SlotOrder;
			{
				TArray<FString> Parts;
				GetStringOr(GetObjectOrNull(Pair.Value, TEXT("props")), TEXT("Slots")).ParseIntoArray(Parts, TEXT("\""));
				for (int32 Index = 1; Index < Parts.Num(); Index += 2)
				{
					SlotOrder.Add(ObjectNameFromText(Parts[Index]));
				}
			}
			TArray<TSharedPtr<FJsonValue>> SlotRecipes = GetArrayOrEmpty(Pair.Value, TEXT("subobjects"));
			SlotRecipes.StableSort([&SlotOrder](const TSharedPtr<FJsonValue>& A, const TSharedPtr<FJsonValue>& B)
			{
				auto Rank = [&SlotOrder](const TSharedPtr<FJsonValue>& V)
				{
					const int32 Index = SlotOrder.IndexOfByKey(GetStringOr(V->AsObject(), TEXT("name")));
					return Index == INDEX_NONE ? MAX_int32 : Index;
				};
				return Rank(A) < Rank(B);
			});
			for (const TSharedPtr<FJsonValue>& SlotValue : SlotRecipes)
			{
				const TSharedPtr<FJsonObject> SlotRecipe = SlotValue->AsObject();
				const FString ContentName = ObjectNameFromText(GetStringOr(GetObjectOrNull(SlotRecipe, TEXT("props")), TEXT("Content")));
				UWidget* Content = Widgets.FindRef(ContentName);
				if (!Content)
				{
					AddFail(Result, FString::Printf(TEXT("%s: slot %s content %s not built."), *Context, *GetStringOr(SlotRecipe, TEXT("name")), *ContentName));
					continue;
				}
				UPanelSlot* Slot = Content->Slot && Content->Slot->Parent == Panel ? Content->Slot.Get() : Panel->AddChild(Content);
				if (!Slot)
				{
					AddFail(Result, FString::Printf(TEXT("%s: %s refused child %s."), *Context, *Pair.Key, *ContentName));
					continue;
				}
				const FString SlotName = GetStringOr(SlotRecipe, TEXT("name"));
				if (Slot->GetName() != SlotName && !StaticFindObjectFast(UObject::StaticClass(), Slot->GetOuter(), FName(*SlotName)))
				{
					Slot->Rename(*SlotName, nullptr, REN_DontCreateRedirectors | REN_NonTransactional);
				}
				if (Slot->GetName() != SlotName)
				{
					AddFail(Result, FString::Printf(TEXT("%s: slot of %s is named %s, recipe %s (name taken)."), *Context, *ContentName, *Slot->GetName(), *SlotName));
				}
				TSharedPtr<FJsonObject> SlotOnly = MakeShared<FJsonObject>();
				SlotOnly->SetObjectField(TEXT("props"), WithoutKeys(GetObjectOrNull(SlotRecipe, TEXT("props")), {TEXT("Parent"), TEXT("Content")}));
				ApplyObjectRecipe(Result, Slot, SlotOnly, Context + TEXT(".") + SlotName);
				Slot->SynchronizeProperties();
			}
		}

		// 4. Widget properties (pointers to slots/children were set by AddChild).
		for (const TPair<FString, TSharedPtr<FJsonObject>>& Pair : RecipeByName)
		{
			UWidget* Widget = Widgets.FindRef(Pair.Key);
			TSharedPtr<FJsonObject> WidgetOnly = MakeShared<FJsonObject>();
			WidgetOnly->SetObjectField(TEXT("props"), WithoutKeys(GetObjectOrNull(Pair.Value, TEXT("props")), {TEXT("Slot"), TEXT("Slots")}));
			ApplyObjectRecipe(Result, Widget, WidgetOnly, Context + TEXT(".") + Pair.Key);
		}
	}
}
