// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "Widgets/GameSettingListView.h"

#include "GameSetting.h"
#include "Widgets/GameSettingListEntry.h"
#include "Widgets/GameSettingVisualData.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(GameSettingListView)

UGameSettingListView::UGameSettingListView(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
}

UUserWidget& UGameSettingListView::OnGenerateEntryWidgetInternal(UObject* Item, TSubclassOf<UUserWidget> DesiredEntryClass, const TSharedRef<STableViewBase>& OwnerTable)
{
	TSubclassOf<UUserWidget> EntryClass = DesiredEntryClass;
	if (VisualData)
	{
		if (const TSubclassOf<UGameSettingListEntryBase> SettingEntryClass = VisualData->GetEntryForSetting(Cast<UGameSetting>(Item)))
		{
			EntryClass = SettingEntryClass;
		}
	}

	return GenerateTypedEntry<UUserWidget>(EntryClass, OwnerTable);
}

TSubclassOf<UGameSettingListEntryBase> UGameSettingVisualData::GetEntryForSetting(UGameSetting* InSetting) const
{
	if (InSetting == nullptr)
	{
		return nullptr;
	}

	if (const TSubclassOf<UGameSettingListEntryBase>* ByName = EntryWidgetForName.Find(InSetting->GetDevName()))
	{
		return *ByName;
	}

	// Nearest registered class wins, walking up from the setting's own class.
	for (UClass* Class = InSetting->GetClass(); Class && Class->IsChildOf(UGameSetting::StaticClass()); Class = Class->GetSuperClass())
	{
		if (const TSubclassOf<UGameSettingListEntryBase>* ByClass = EntryWidgetForClass.Find(Class))
		{
			return *ByClass;
		}
	}
	return nullptr;
}
