// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "CoreMinimal.h"

class ULocalPlayer;

/** Where a setting reads and writes its value, resolved against the owning local player. */
class GAMESETTINGS_API FGameSettingDataSource : public TSharedFromThis<FGameSettingDataSource>
{
public:
	virtual ~FGameSettingDataSource() = default;

	/** Binds the source to InLocalPlayer. False if the path cannot be resolved. */
	virtual bool Resolve(ULocalPlayer* InLocalPlayer) = 0;

	virtual FString GetValueAsString(ULocalPlayer* InLocalPlayer) const = 0;
	virtual void SetValue(ULocalPlayer* InLocalPlayer, const FString& Value) = 0;

	virtual FString ToString() const = 0;
};
