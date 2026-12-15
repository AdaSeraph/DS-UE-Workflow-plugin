// AnimGraph node for FAnimNode_AnimBuildLayering (ALS per-part overlay layering).
#pragma once

#include "CoreMinimal.h"
#include "AnimGraphNode_Base.h"
#include "AnimNode_AnimBuildLayering.h"
#include "AnimGraphNode_AnimBuildLayering.generated.h"

UCLASS()
class ANIMBUILDEDITOR_API UAnimGraphNode_AnimBuildLayering : public UAnimGraphNode_Base
{
	GENERATED_BODY()

public:
	UPROPERTY(EditAnywhere, Category = Settings)
	FAnimNode_AnimBuildLayering Node;

	virtual FText GetNodeTitle(ENodeTitleType::Type TitleType) const override;
	virtual FText GetTooltipText() const override;
	virtual FText GetMenuCategory() const override;
	virtual FLinearColor GetNodeTitleColor() const override;
};
