// MCP tools that observe compiled animation behaviour: in a transient game world, and in Play In Editor sessions.

#pragma once

#include "CoreMinimal.h"
#include "ALSBridgeTypes.h"
#include "ToolsetRegistry/ToolsetDefinition.h"

#include "ALSBridgeRuntimeToolset.generated.h"

/** ALS reconstruction: runtime observation of compiled animation assets. */
UCLASS(BlueprintType)
class UALSBridgeRuntimeToolset : public UToolsetDefinition
{
	GENERATED_BODY()

public:
	/**
	 * Spawns a skeletal mesh actor in a transient game world, runs the AnimBlueprint's generated class, executes a
	 * script of steps and records the active state of a state machine after each step.
	 * Steps (JSON array): {"set": {"VarName": "UE text"}}, {"tick": seconds, "count": n}, {"expect_state": "Name"}.
	 * @param AnimBlueprint AnimBlueprint asset path.
	 * @param SkeletalMesh Skeletal mesh asset path (must use the AnimBlueprint's skeleton).
	 * @param StateMachine State machine name as shown in the AnimGraph.
	 * @param StepsJson JSON array of steps.
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult ProbeAnimStateMachine(const FString& AnimBlueprint, const FString& SkeletalMesh, const FString& StateMachine, const FString& StepsJson);

	/**
	 * Opens a map in the editor and starts Play In Editor on it (in-process, new window). With bFixedTimeStep the engine
	 * advances game time by exactly 1/60 s per frame, so a timeline replays identically in two editors.
	 * @param MapPath Map asset path.
	 * @param NetMode "Standalone" or "ListenServer".
	 * @param NumClients Number of PIE instances (ListenServer: the server plus NumClients-1 clients).
	 * @param bFixedTimeStep Fixed 1/60 s frames.
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult StartPlaySession(const FString& MapPath, const FString& NetMode, int32 NumClients, bool bFixedTimeStep);

	/**
	 * Network emulation for the next StartPlaySession (ULevelEditorPlaySettings network emulation, applied to the PIE
	 * net drivers): latency in ms drawn from [MinLatencyMs, MaxLatencyMs] and packet loss in percent on outgoing traffic
	 * of Target ("Server", "Client" or "Any"). bEnabled=false turns it off. Stays set until changed.
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult SetNetworkEmulation(bool bEnabled, int32 MinLatencyMs, int32 MaxLatencyMs, int32 PacketLossPercent, const FString& Target);

	/**
	 * Runs a frame-indexed timeline in the running play session and returns at once; poll GetTimelineStatus. Frame 0 is
	 * the first frame at which every PIE instance has a possessed player pawn. Steps: {"frame", "world" (PIE instance
	 * index), "op": input|call|teleport|control_rotation|spawn_box|set_props|observe|console, ...}. The output file
	 * receives every observation and every issue.
	 * @param TimelineFile Timeline JSON.
	 * @param OutputFile Result JSON.
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult RunTimeline(const FString& TimelineFile, const FString& OutputFile);

	/** State of the timeline started by RunTimeline: running/done, current frame, issue count. */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult GetTimelineStatus();

	/** Ends Play In Editor and restores variable time steps. */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult StopPlaySession();
};
