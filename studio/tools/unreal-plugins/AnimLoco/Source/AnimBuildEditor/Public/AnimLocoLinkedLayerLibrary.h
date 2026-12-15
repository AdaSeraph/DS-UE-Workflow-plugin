// Editor bridge for ALS-Refactored linked animation layers and tag/data assets.
#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "AnimLocoLinkedLayerLibrary.generated.h"

UCLASS()
class ANIMBUILDEDITOR_API UAnimLocoLinkedLayerLibrary : public UBlueprintFunctionLibrary
{
    GENERATED_BODY()

public:
    UFUNCTION(BlueprintCallable, Category="AnimLoco|LinkedLayers")
    static FString CreateAnimLayerInterface(const FString& PackagePath, const FString& AssetName, const FString& LayerSignaturesJson);

    UFUNCTION(BlueprintCallable, Category="AnimLoco|LinkedLayers")
    static FString ImplementAnimLayerInterface(const FString& TargetAnimBlueprintPath, const FString& InterfacePath, const FString& LayerGraphsJson = TEXT("[]"));

    UFUNCTION(BlueprintCallable, Category="AnimLoco|LinkedLayers")
    static FString AddAndBindLinkedAnimNode(
        const FString& AnimBlueprintPath,
        const FString& GraphName,
        const FString& NodeKind,
        const FString& InterfacePath,
        const FString& LayerName,
        const FString& InstanceClassPath,
        const FString& PinBindingsJson,
        bool bDynamicSwitch = false,
        const FString& DynamicSwitchJson = TEXT("{}"));

    UFUNCTION(BlueprintCallable, Category="AnimLoco|LinkedLayers")
    static FString CreateAnimBlueprint(
        const FString& PackagePath,
        const FString& AssetName,
        const FString& SkeletonPath,
        const FString& ParentClassPath = TEXT("/Script/Engine.AnimInstance"));

    UFUNCTION(BlueprintCallable, Category="AnimLoco|GameplayTags")
    static FString ListGameplayTags(const FString& Prefix = TEXT("Als."));

    UFUNCTION(BlueprintCallable, Category="AnimLoco|GameplayTags")
    static FString ConfigureGameplayTagPins(
        const FString& AnimBlueprintPath,
        const FString& GraphName,
        const FString& NodeId,
        const FString& PinValuesJson);

    UFUNCTION(BlueprintCallable, Category="AnimLoco|DataAsset")
    static FString CreateOrUpdateDataAsset(
        const FString& PackagePath,
        const FString& AssetName,
        const FString& ClassPath,
        const FString& PropertiesJson);
};
