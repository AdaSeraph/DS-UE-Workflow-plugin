// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Components/ListView.h"

#include "GameSettingListView.generated.h"

class UGameSettingVisualData;

/** A list view whose entry widget class is chosen per setting through UGameSettingVisualData. */
UCLASS(MinimalAPI, meta = (EntryInterface = "/Script/UMG.UserObjectListEntry"))
class UGameSettingListView : public UListView
{
	GENERATED_BODY()

public:
	GAMESETTINGS_API UGameSettingListView(const FObjectInitializer& ObjectInitializer);

protected:
	//~ Begin UListView interface
	GAMESETTINGS_API virtual UUserWidget& OnGenerateEntryWidgetInternal(UObject* Item, TSubclassOf<UUserWidget> DesiredEntryClass, const TSharedRef<STableViewBase>& OwnerTable) override;
	//~ End UListView interface

	UPROPERTY(EditAnywhere, Category = "Settings")
	TObjectPtr<UGameSettingVisualData> VisualData;
};
