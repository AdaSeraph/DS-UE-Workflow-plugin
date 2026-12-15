// AnimGraph node settings and animation assets UE 5.8 does not expose to scripting.
#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "AnimBuildGraphLibrary.generated.h"

class UAnimSequence;
class USkeleton;

UCLASS()
class ANIMBUILDEDITOR_API UAnimBuildGraphLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	/**
	 * Marks properties of an AnimGraph node's runtime struct "always dynamic" (the pin menu's Always Dynamic), so they
	 * live on the anim instance and native code can change them each update instead of being folded into constant
	 * class data. AnimGraphNode must be a UAnimGraphNode_Base. Returns false if it is not. Compile the blueprint after.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|AnimGraph")
	static bool SetAlwaysDynamicProperties(UObject* AnimGraphNode, const TArray<FName>& Properties);

	/**
	 * Wires a member variable of the AnimBlueprint (its own or a native parent's, e.g. UAnimBuildALSAnimInstance's)
	 * into a pin of an AnimGraph node: shows the pin if it is hidden, adds a variable getter beside the node and
	 * links them. PinName is the pin as the node shows it ("PlayRate", "X", "BlendWeights_0", "Alpha"). Returns
	 * an empty string on success, else what failed. Compile the blueprint after.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|AnimGraph")
	static FString BindPinToVariable(UObject* AnimGraphNode, FName PinName, FName VariableName);

	/**
	 * A node of one of the blueprint's graphs (AnimGraph, a state's graph, a function) by graph name and node id: the
	 * node GUID as VibeUE's BlueprintService returns it, or the node object's name. Null if there is none.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|AnimGraph")
	static UObject* FindGraphNode(UObject* Blueprint, const FString& GraphName, const FString& NodeId);

	/** The node's pins, "name:direction:category" (debugging a graph a script builds). */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|AnimGraph")
	static TArray<FString> DescribePins(UObject* GraphNode);

	/**
	 * Rebuilds the node's pins from its struct: a Layered Blend Per Bone given more layers through its node struct has
	 * no pins for them until then (the editor's own Add Blend Pin does both).
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|AnimGraph")
	static bool ReconstructNode(UObject* GraphNode);

	/**
	 * A pose link feeds one input only: a pose used in several places is saved once (Save Cached Pose) and read through
	 * one Use Cached Pose node per use. Names the cache of a Save Cached Pose node.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|AnimGraph")
	static bool SetCachedPoseName(UObject* SaveCachedPoseNode, const FString& CacheName);

	/** Adds a Use Cached Pose node reading the given Save Cached Pose node, in its graph. Returns the new node's guid. */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|AnimGraph")
	static FString AddUseCachedPose(UObject* SaveCachedPoseNode, int32 X, int32 Y);

	/**
	 * Reading a graph that exists (a reference's AnimBP): every node of every graph of a blueprint, nested graphs
	 * (state machines, states, transition rules) included.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|AnimGraph")
	static TArray<UObject*> ListGraphNodes(UObject* Blueprint);

	/**
	 * One node as text: its graph's path, class, title, its own properties (the anim node's struct among them; each
	 * value cut at MaxValueLength), and its pins with their defaults and what they link to ("Node.Pin").
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|AnimGraph")
	static FString DescribeNode(UObject* GraphNode, int32 MaxValueLength = 600);

	/**
	 * Play-in-editor networking (Editor Preferences > Play, private to Python): NetMode 0 standalone, 1 listen server,
	 * 2 client; NumClients players in all (one process). Returns the previous settings as [NetMode, NumClients] so a
	 * caller can put them back. For multiplayer tests of replicated characters.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|PIE")
	static TArray<int32> SetPlayNetMode(int32 NetMode, int32 NumClients);

	/**
	 * A key pressed (bPressed) or released on a player controller, as from its keyboard: the event is queued and its
	 * bindings run in the controller's own input tick. For tests that must act like a player: a function called
	 * from editor script runs actors' Server RPCs in place (the editor's script execution guard), so a client test
	 * driven by calls never reaches the server. Key: an FKey name ("Q", "LeftAlt", "R"). Returns false if unknown.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|PIE")
	static bool InjectKey(class APlayerController* PlayerController, FName Key, bool bPressed);

	/**
	 * Creates a BlendSpace (2D) or BlendSpace1D (AxisY empty) under PackagePath. Samples[i] is placed at
	 * (SampleX[i], SampleY[i]). The axes get the given ranges, grid divisions and interpolation time (s; ALS smooths
	 * its gait and stride axes). Overwrites nothing: fails if the asset exists. Returns the asset or null.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|BlendSpace")
	static UObject* CreateBlendSpace(const FString& PackagePath, const FString& AssetName, USkeleton* Skeleton,
	                                 const FString& AxisX, float XMin, float XMax, int32 XDivisions,
	                                 const FString& AxisY, float YMin, float YMax, int32 YDivisions,
	                                 const TArray<UAnimSequence*>& Samples, const TArray<float>& SampleX, const TArray<float>& SampleY,
	                                 float InterpolationTime);
};
