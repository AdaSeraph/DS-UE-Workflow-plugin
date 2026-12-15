// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "Widgets/GameSettingPanel.h"

#include "GameSettingCollection.h"
#include "GameSettingRegistry.h"
#include "Widgets/GameSettingListView.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(GameSettingPanel)

void UGameSettingPanel::SetRegistry(UGameSettingRegistry* InRegistry)
{
	if (Registry)
	{
		Registry->OnSettingEditConditionChangedEvent.RemoveAll(this);
	}

	Registry = InRegistry;
	PageStack.Reset();

	if (Registry)
	{
		Registry->OnSettingEditConditionChangedEvent.AddUObject(this, &ThisClass::HandleEditConditionChanged);
		BindNavigation();
	}
}

void UGameSettingPanel::BindNavigation()
{
	for (UGameSetting* Setting : Registry->GetAllSettings())
	{
		if (UGameSettingCollectionPage* Page = Cast<UGameSettingCollectionPage>(Setting))
		{
			Page->OnExecuteNavigationEvent.RemoveAll(this);
			Page->OnExecuteNavigationEvent.AddUObject(this, &ThisClass::HandleNavigation);
		}
	}
}

void UGameSettingPanel::ShowCollection(UGameSettingCollection* Collection)
{
	PageStack.Reset();
	if (Collection)
	{
		PageStack.Add(Collection);
	}
	RefreshSettingsList();
}

bool UGameSettingPanel::NavigateBack()
{
	if (PageStack.Num() > 1)
	{
		PageStack.Pop();
		RefreshSettingsList();
		return true;
	}
	return false;
}

void UGameSettingPanel::RefreshSettingsList()
{
	if (ListView_Settings == nullptr)
	{
		return;
	}

	TArray<UObject*> VisibleSettings;
	if (PageStack.Num() > 0)
	{
		for (UGameSetting* Setting : PageStack.Last()->GetChildSettings())
		{
			if (Setting == nullptr)
			{
				continue;
			}
			Setting->RefreshEditableState(false);
			if (Setting->GetEditState().IsVisible())
			{
				VisibleSettings.Add(Setting);
			}
		}
	}
	ListView_Settings->SetListItems(VisibleSettings);
}

void UGameSettingPanel::HandleEditConditionChanged(UGameSetting* Setting)
{
	RefreshSettingsList();
}

void UGameSettingPanel::HandleNavigation(UGameSetting* Setting)
{
	if (UGameSettingCollection* Page = Cast<UGameSettingCollection>(Setting))
	{
		PageStack.Add(Page);
		RefreshSettingsList();
	}
}

void UGameSettingPanel::NativeDestruct()
{
	SetRegistry(nullptr);
	Super::NativeDestruct();
}
