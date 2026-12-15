// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "GameModes/{{PREFIX}}ExperienceDefinition.h"

#include "GameFeatureAction.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME({{PREFIX}}ExperienceDefinition)

U{{PREFIX}}ExperienceDefinition::U{{PREFIX}}ExperienceDefinition()
{
}

#if WITH_EDITORONLY_DATA
void U{{PREFIX}}ExperienceDefinition::UpdateAssetBundleData()
{
	Super::UpdateAssetBundleData();

	for (UGameFeatureAction* Action : Actions)
	{
		if (Action)
		{
			Action->AddAdditionalAssetBundleData(AssetBundleData);
		}
	}
}
#endif
