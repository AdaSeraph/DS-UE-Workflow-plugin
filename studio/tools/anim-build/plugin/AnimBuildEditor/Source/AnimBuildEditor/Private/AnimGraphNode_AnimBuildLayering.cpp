#include "AnimGraphNode_AnimBuildLayering.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(AnimGraphNode_AnimBuildLayering)

#define LOCTEXT_NAMESPACE "AnimBuildLayering"

FText UAnimGraphNode_AnimBuildLayering::GetNodeTitle(ENodeTitleType::Type TitleType) const
{
	return LOCTEXT("Title", "AnimBuild Layering (ALS)");
}

FText UAnimGraphNode_AnimBuildLayering::GetTooltipText() const
{
	return LOCTEXT("Tooltip", "Per-part overlay layering: Layering_* curves on the overlay pose pick, per part, locomotion, the overlay, or the overlay plus the locomotion delta; then aim and hand IK.");
}

FText UAnimGraphNode_AnimBuildLayering::GetMenuCategory() const
{
	return LOCTEXT("Category", "AnimBuild");
}

FLinearColor UAnimGraphNode_AnimBuildLayering::GetNodeTitleColor() const
{
	return FLinearColor(0.2f, 0.6f, 0.8f);
}

#undef LOCTEXT_NAMESPACE
