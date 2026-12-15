#include "AnimGraphNode_AnimBuildSampleDriver.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(AnimGraphNode_AnimBuildSampleDriver)

#define LOCTEXT_NAMESPACE "AnimBuildSampleDriver"

FText UAnimGraphNode_AnimBuildSampleDriver::GetNodeTitle(ENodeTitleType::Type TitleType) const
{
	return LOCTEXT("Title", "AnimBuild Sample Driver (GASP)");
}

FText UAnimGraphNode_AnimBuildSampleDriver::GetTooltipText() const
{
	return LOCTEXT("Tooltip", "Last in a blend-stack sample graph: feeds the orientation warping and steering nodes below it the sample's clip, time, warping-curve alpha, velocity and desired facing, as GASP's pin bindings do.");
}

FText UAnimGraphNode_AnimBuildSampleDriver::GetMenuCategory() const
{
	return LOCTEXT("Category", "AnimBuild");
}

FLinearColor UAnimGraphNode_AnimBuildSampleDriver::GetNodeTitleColor() const
{
	return FLinearColor(0.2f, 0.6f, 0.8f);
}

#undef LOCTEXT_NAMESPACE
