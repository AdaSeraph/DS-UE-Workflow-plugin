// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "DataSource/GameSettingDataSource.h"
#include "GameSettingValueDiscrete.h"

#include "GameSettingValueDiscreteDynamic.generated.h"

/**
 * A discrete setting whose value lives behind a data source (getter/setter path) and whose options
 * are (string value, display text) pairs. Subclasses add typed helpers: _Bool, _Number, _Enum.
 */
UCLASS(MinimalAPI)
class UGameSettingValueDiscreteDynamic : public UGameSettingValueDiscrete
{
	GENERATED_BODY()

public:
	GAMESETTINGS_API void SetDynamicGetter(const TSharedRef<FGameSettingDataSource>& InGetter);
	GAMESETTINGS_API void SetDynamicSetter(const TSharedRef<FGameSettingDataSource>& InSetter);
	GAMESETTINGS_API void SetDefaultValueFromString(FString InOptionValue);

	GAMESETTINGS_API void AddDynamicOption(FString InOptionValue, FText InOptionText);
	GAMESETTINGS_API void RemoveDynamicOption(FString InOptionValue);
	const TArray<FString>& GetDynamicOptions() const { return OptionValues; }

	GAMESETTINGS_API bool HasDynamicOption(const FString& InOptionValue) const;

	/** The current value as its option string. */
	GAMESETTINGS_API FString GetValueAsString() const;
	GAMESETTINGS_API void SetValueFromString(FString InStringValue);

	//~ Begin UGameSettingValue interface
	GAMESETTINGS_API virtual void StoreInitial() override;
	GAMESETTINGS_API virtual void ResetToDefault() override;
	GAMESETTINGS_API virtual void RestoreToInitial() override;
	//~ End UGameSettingValue interface

	//~ Begin UGameSettingValueDiscrete interface
	GAMESETTINGS_API virtual void SetDiscreteOptionByIndex(int32 Index) override;
	GAMESETTINGS_API virtual int32 GetDiscreteOptionIndex() const override;
	GAMESETTINGS_API virtual int32 GetDiscreteOptionDefaultIndex() const override;
	GAMESETTINGS_API virtual TArray<FText> GetDiscreteOptions() const override;
	//~ End UGameSettingValueDiscrete interface

protected:
	//~ Begin UGameSetting interface
	GAMESETTINGS_API virtual void OnInitialized() override;
	//~ End UGameSetting interface

	/** Writes InStringValue through the setter and broadcasts Reason. */
	GAMESETTINGS_API void ApplyStringValue(const FString& InStringValue, EGameSettingChangeReason Reason);

	/** How two option strings compare; numeric subclasses compare by value. */
	GAMESETTINGS_API virtual bool AreEqual(const FString& A, const FString& B) const;

	TSharedPtr<FGameSettingDataSource> Getter;
	TSharedPtr<FGameSettingDataSource> Setter;

	TOptional<FString> DefaultValue;
	FString InitialValue;

	TArray<FString> OptionValues;
	TArray<FText> OptionDisplayTexts;
};

/** On / off. */
UCLASS(MinimalAPI)
class UGameSettingValueDiscreteDynamic_Bool : public UGameSettingValueDiscreteDynamic
{
	GENERATED_BODY()

public:
	GAMESETTINGS_API UGameSettingValueDiscreteDynamic_Bool();

	GAMESETTINGS_API void SetDefaultValue(bool Value);
	GAMESETTINGS_API void SetTrueText(const FText& InText);
	GAMESETTINGS_API void SetFalseText(const FText& InText);

	GAMESETTINGS_API bool GetValue() const;
	GAMESETTINGS_API void SetValue(bool Value);
};

/** A list of numeric options. */
UCLASS(MinimalAPI)
class UGameSettingValueDiscreteDynamic_Number : public UGameSettingValueDiscreteDynamic
{
	GENERATED_BODY()

public:
	template <typename NumberType>
	void SetDefaultValue(NumberType InValue)
	{
		SetDefaultValueFromString(LexToString(InValue));
	}

	template <typename NumberType>
	void AddOption(NumberType InValue, const FText& InOptionText)
	{
		AddDynamicOption(LexToString(InValue), InOptionText);
	}

	template <typename NumberType>
	NumberType GetValue() const
	{
		NumberType Value{};
		LexFromString(Value, *GetValueAsString());
		return Value;
	}

	template <typename NumberType>
	void SetValue(NumberType InValue)
	{
		SetValueFromString(LexToString(InValue));
	}

protected:
	GAMESETTINGS_API virtual bool AreEqual(const FString& A, const FString& B) const override;
};

/** A list of enum options, stored by enumerator name. */
UCLASS(MinimalAPI)
class UGameSettingValueDiscreteDynamic_Enum : public UGameSettingValueDiscreteDynamic
{
	GENERATED_BODY()

public:
	template <typename EnumType>
	void SetDefaultValue(EnumType InEnumValue)
	{
		SetDefaultValueFromString(StaticEnum<EnumType>()->GetNameStringByValue((int64)InEnumValue));
	}

	template <typename EnumType>
	void AddEnumOption(EnumType InEnumValue, const FText& InOptionText)
	{
		AddDynamicOption(StaticEnum<EnumType>()->GetNameStringByValue((int64)InEnumValue), InOptionText);
	}

	template <typename EnumType>
	EnumType GetValue() const
	{
		return (EnumType)StaticEnum<EnumType>()->GetValueByNameString(GetValueAsString());
	}

	template <typename EnumType>
	void SetValue(EnumType InEnumValue)
	{
		SetValueFromString(StaticEnum<EnumType>()->GetNameStringByValue((int64)InEnumValue));
	}
};
