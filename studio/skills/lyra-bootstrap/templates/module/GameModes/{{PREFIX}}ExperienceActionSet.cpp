// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "GameModes/{{PREFIX}}ExperienceActionSet.h"

#include "GameFeatureAction.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME({{PREFIX}}ExperienceActionSet)

#if WITH_EDITORONLY_DATA
void U{{PREFIX}}ExperienceActionSet::UpdateAssetBundleData()
{
	Super::UpdateAssetBundleData();

	// Let each action add the soft references it needs loaded (widget classes, input contexts...).
	for (UGameFeatureAction* Action : Actions)
	{
		if (Action)
		{
			Action->AddAdditionalAssetBundleData(AssetBundleData);
		}
	}
}
#endif
