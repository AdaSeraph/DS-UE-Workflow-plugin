// AnimGraph node for FAnimNode_AnimBuildSampleDriver (GASP's per-sample warping bindings).
#pragma once

#include "CoreMinimal.h"
#include "AnimGraphNode_Base.h"
#include "AnimNode_AnimBuildSampleDriver.h"
#include "AnimGraphNode_AnimBuildSampleDriver.generated.h"

UCLASS()
class ANIMBUILDEDITOR_API UAnimGraphNode_AnimBuildSampleDriver : public UAnimGraphNode_Base
{
	GENERATED_BODY()

public:
	UPROPERTY(EditAnywhere, Category = Settings)
	FAnimNode_AnimBuildSampleDriver Node;

	virtual FText GetNodeTitle(ENodeTitleType::Type TitleType) const override;
	virtual FText GetTooltipText() const override;
	virtual FText GetMenuCategory() const override;
	virtual FLinearColor GetNodeTitleColor() const override;
};
