// Play In Editor sessions and frame-indexed timelines (UALSBridgeRuntimeToolset). A timeline drives the game the way a
// player does (Enhanced Input injection of the project's input actions) or the way gameplay code does (UFUNCTION calls),
// and records state at exact frames. With a fixed time step the same timeline replays identically in two editors, so the
// reference and the reconstruction can be compared observation by observation.

#include "ALSBridgeRuntimeToolset.h"

#include "ALSBridgeUtils.h"
#include "Animation/AnimInstance.h"
#include "Hash/CityHash.h"
#include "Engine/NetDriver.h"
#include "PBDRigidsSolver.h"
#include "Physics/Experimental/PhysScene_Chaos.h"
#include "Engine/GameViewportClient.h"
#include "GenericPlatform/GenericPlatformInputDeviceMapper.h"
#include "InputKeyEventArgs.h"
#include "Animation/AnimMontage.h"
#include "Animation/AnimClassInterface.h"
#include "Animation/AnimNode_RelevantAssetPlayerBase.h"
#include "Animation/AnimNode_StateMachine.h"
#include "Animation/BlendSpace.h"
#include "Animation/BlendSpace1D.h"
#include "Animation/AnimationAsset.h"
#include "AssetCompilingManager.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "AssetRegistry/IAssetRegistry.h"
#include "AnimNodes/AnimNode_BlendSpacePlayer.h"
#include "Camera/PlayerCameraManager.h"
#include "AudioDevice.h"
#include "Components/AudioComponent.h"
#include "Components/DecalComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Containers/Ticker.h"
#include "Editor.h"
#include "Engine/CollisionProfile.h"
#include "Engine/Engine.h"
#include "EngineUtils.h"
#include "HAL/IConsoleManager.h"
#include "Engine/LocalPlayer.h"
#include "Engine/StaticMesh.h"
#include "Engine/StaticMeshActor.h"
#include "Engine/World.h"
#include "EnhancedInputSubsystems.h"
#include "FileHelpers.h"
#include "GameFramework/Character.h"
#include "Engine/ReplicatedState.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/PlayerController.h"
#include "InputAction.h"
#include "Misc/App.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "PhysicalMaterials/PhysicalMaterial.h"
#include "PhysicsEngine/BodySetup.h"
#include "PhysicsEngine/ConstraintInstance.h"
#include "PhysicsProxy/SingleParticlePhysicsProxy.h"
#include "PlayInEditorDataTypes.h"
#include "Settings/LevelEditorPlaySettings.h"
#include "Settings/LevelEditorPlayNetworkEmulationSettings.h"
#include "Sound/SoundBase.h"
#include "UObject/ObjectKey.h"
#include "UObject/UObjectIterator.h"
#include "UObject/UnrealType.h"

using namespace UE::ALSBridge;

namespace
{
	struct FHold
	{
		int32 World = 0;
		TWeakObjectPtr<const UInputAction> Action;
		FInputActionValue Value;
		int32 UntilFrame = 0;
	};

	struct FTimelineRun
	{
		TArray<TSharedPtr<FJsonObject>> Steps;
		FString OutputFile;
		int32 Frame = -1;
		int32 EndFrame = 0;
		// "rng_seed" (timeline): the engine's global random generators (FMath::Rand / FRand, FMath::SRand) are reseeded with
		// rng_seed + frame at the start of every frame, before the world ticks, so engine code that draws random numbers
		// on the game thread (e.g. a wave-oscillator camera shake's random initial phase, FMath::FRand) draws the same
		// numbers in every run and in both projects. -1: not reseeded.
		int64 RngSeed = -1;
		// "count_world_ticks" (timeline): a frame is an engine-loop iteration in which play world 0 ticked (its real time
		// advanced). Iterations without a world tick are skipped (no steps, no input, no records) and counted, so a
		// step at frame F always acts before the F-th world tick. Without it an iteration the world skipped shifted every
		// later step by one world tick (core trace 2026-10-03: world time unchanged between frames 1233 and 1234).
		bool bCountWorldTicks = false;
		// Play sessions ignore the operating system's input while a timeline runs (UGameViewportClient::SetIgnoreInput on
		// every play world, every frame): real mouse movement over an exposed editor window changed the player's control
		// rotation through ALS's look action in some runs (core batch C1, 2026-10-04). Injected Enhanced Input actions do
		// not pass through the viewport. "allow_viewport_input" (timeline): off for the isolation check's negative control.
		bool bAllowViewportInput = false;
		// "render_ready" (timeline; harness 3, diagnostic batches F1-F4, 2026-10-04): every character's skinned meshes
		// count as rendered from the timeline's first frame and from the frame they are respawned. A skinned mesh is
		// "recently rendered" while its last render time, written by the render thread, is within 1 s of world time;
		// whether the render thread's first write for a new mesh lands before world tick 4 or 5 is a race that the
		// world-tick harness does not control, and visibility-gated animation (ALS: OnlyTickPoseWhenRendered) starts on
		// it, which made identical runs of either project differ for the rest of the run. The stamp is the world time of
		// that frame; the render thread's own writes take over within the 1 s window.
		bool bRenderReady = false;
		int32 RenderStamps = 0;
		// "game_thread_anim" (timeline; harness 4, diagnostic batch F5, 2026-10-05): animation is evaluated on the game
		// thread while the timeline runs (a.ParallelAnimEvaluation 0; the previous value is restored when the run ends).
		// Under parallel evaluation the bone transforms a physics step receives as kinematic targets depend on whether the
		// worker threads finished before the physics start (FPhysScene_Chaos::OnStartFrame) — a timing race that made the
		// physics-step record of identical runs differ.
		bool bGameThreadAnim = false;
		int32 PreviousParallelAnimEvaluation = -1;
		double LastWorldRealTime = -1.0;
		int32 SkippedEngineFrames = 0;
		int32 WaitFrames = 0;
		bool bRunning = false;
		bool bDone = false;
		TArray<TSharedPtr<FJsonValue>> Records;
		TArray<FString> Issues;
		TArray<FHold> Holds;
		FTSTicker::FDelegateHandle Ticker;
		// Every audio component a play world spawns, logged on the first frame it exists (footsteps are one-shots that
		// a sample at a few observation frames would miss), and whether it still plays AudioRecheckFrames later.
		TArray<TSharedPtr<FJsonValue>> Audio;
		TSet<FObjectKey> SeenAudio;
		// Decal components spawned during the run (footstep decals): evidence that footstep notifies fired.
		TArray<TSharedPtr<FJsonValue>> Decals;
		TSet<FObjectKey> SeenDecals;
		struct FAudioCheck
		{
			TWeakObjectPtr<UAudioComponent> Component;
			int32 Frame = 0;
			TSharedPtr<FJsonObject> Entry;
		};
		TArray<FAudioCheck> AudioChecks;
		// Per-frame tracking of every character in every play world (op "track"): frames [TrackFrom, TrackUntil].
		int32 TrackFrom = -1;
		int32 TrackUntil = -1;
		TArray<FString> TrackProps;
		bool bTrackExact = false;
		bool bTrackBodies = false;
		// "steps" (track; core protocol v2): per physics step of play world 0, at the step's start (FPhysScene_Chaos::
		// OnPhysScenePreTick, after deferred kinematic updates were sent): the hash of every non-simulating body's kinematic
		// target and of the same bodies' pose, the simulating body count, the solver frame and the step delta (phys_steps).
		bool bTrackSteps = false;
		TWeakObjectPtr<USkeletalMeshComponent> StepMesh;
		FPhysScene* StepScene = nullptr;
		FDelegateHandle StepPreTick;
		TArray<TSharedPtr<FJsonValue>> PhysSteps;
		TArray<TSharedPtr<FJsonValue>> Track;
		// "pace_hz" (timeline; D-12 protocol v3): the engine loop is held to this real-time rate, so that a network
		// emulation latency given in milliseconds is the same number of simulation frames in every run (with a fixed time
		// step the engine does not wait). Every run records its real-time frame intervals and the net drivers' packet
		// simulation settings in effect.
		double PaceHz = 0.0;
		double LastPaceTime = -1.0;
		double LastFrameWallTime = -1.0;
		double StartWallTime = -1.0;
		TArray<TSharedPtr<FJsonValue>> FrameWallMs;
		TArray<TSharedPtr<FJsonValue>> NetEffective;
		bool bNetRecorded = false;
		// State feeds (op "proxy_feed"): a character in the simulated-proxy role receives recorded server states through
		// the replication entry points on a fixed schedule (deviation D-12 protocol, part A: matched inputs).
		struct FProxyFeed
		{
			TWeakObjectPtr<ACharacter> Proxy;
			TArray<TSharedPtr<FJsonValue>> Samples;
			int32 World = 0;
			int32 Start = 0;
			int32 Every = 1;
			int32 Lag = 0;
			int32 Applied = 0;
		};
		TArray<FProxyFeed> Feeds;
		FALSBridgeResult FeedResult;
	};
	struct FNetEmulation
	{
		bool bEnabled = false;
		int32 MinLatency = 0;
		int32 MaxLatency = 0;
		int32 Loss = 0;
		FString Target = TEXT("Any");
	};
	FNetEmulation GNetEmulation;
	constexpr int32 AudioRecheckFrames = 5;
	FTimelineRun GRun;

	void StampRendered(UWorld* World)
	{
		if (!World)
		{
			return;
		}
		const float Now = World->GetTimeSeconds();
		for (TActorIterator<ACharacter> It(World); It; ++It)
		{
			TInlineComponentArray<USkinnedMeshComponent*> Meshes(*It);
			for (USkinnedMeshComponent* Mesh : Meshes)
			{
				Mesh->SetLastRenderTime(Now);
				++GRun.RenderStamps;
			}
		}
	}

	bool GFixedTimeStepSet = false;

	TArray<UWorld*> PlayWorlds()
	{
		TArray<TPair<int32, UWorld*>> Found;
		for (const FWorldContext& Context : GEngine->GetWorldContexts())
		{
			if (Context.WorldType == EWorldType::PIE && Context.World())
			{
				Found.Add({Context.PIEInstance, Context.World()});
			}
		}
		Found.Sort([](const TPair<int32, UWorld*>& A, const TPair<int32, UWorld*>& B) { return A.Key < B.Key; });
		TArray<UWorld*> Worlds;
		for (const TPair<int32, UWorld*>& Pair : Found)
		{
			Worlds.Add(Pair.Value);
		}
		return Worlds;
	}

	APlayerController* LocalController(UWorld* World)
	{
		for (FConstPlayerControllerIterator It = World->GetPlayerControllerIterator(); It; ++It)
		{
			if (APlayerController* Controller = It->Get(); Controller && Controller->IsLocalController())
			{
				return Controller;
			}
		}
		return nullptr;
	}

	AActor* ResolveTarget(UWorld* World, const FString& Target)
	{
		if (Target.IsEmpty() || Target == TEXT("player"))
		{
			const APlayerController* Controller = LocalController(World);
			return Controller ? Controller->GetPawn() : nullptr;
		}
		if (Target.StartsWith(TEXT("actor:")))
		{
			const FString Name = Target.Mid(6);
			for (TActorIterator<AActor> It(World); It; ++It)
			{
				if (It->GetName() == Name || It->GetActorLabel(false) == Name)
				{
					return *It;
				}
			}
		}
		return nullptr;
	}

	TArray<TSharedPtr<FJsonValue>> Numbers(std::initializer_list<double> Values)
	{
		TArray<TSharedPtr<FJsonValue>> Out;
		for (const double V : Values)
		{
			Out.Add(MakeShared<FJsonValueNumber>(FMath::RoundToDouble(V * 1000000.0) / 1000000.0));
		}
		return Out;
	}

	FVector ReadVector(const TSharedPtr<FJsonObject>& Step, const FString& Field, const FVector& Default = FVector::ZeroVector)
	{
		const TArray<TSharedPtr<FJsonValue>>& A = GetArrayOrEmpty(Step, Field);
		return A.Num() >= 3 ? FVector(A[0]->AsNumber(), A[1]->AsNumber(), A[2]->AsNumber()) : Default;
	}

	FString ExportProperty(const UObject* Object, const FString& Name)
	{
		const FProperty* Property = Object ? FindFProperty<FProperty>(Object->GetClass(), *Name) : nullptr;
		if (!Property)
		{
			return TEXT("<no property>");
		}
		FString Text;
		Property->ExportText_InContainer(0, Text, Object, nullptr, const_cast<UObject*>(Object), PPF_None);
		return Text;
	}

	void Issue(const FString& Text)
	{
		GRun.Issues.Add(FString::Printf(TEXT("frame %d: %s"), GRun.Frame, *Text));
	}

	void Observe(UWorld* World, const TSharedPtr<FJsonObject>& Step, int32 WorldIndex)
	{
		TArray<AActor*> Targets;
		const FString Target = GetStringOr(Step, TEXT("target"), TEXT("player"));
		if (Target == TEXT("characters"))
		{
			for (TActorIterator<ACharacter> It(World); It; ++It)
			{
				Targets.Add(*It);
			}
		}
		else if (AActor* Actor = ResolveTarget(World, Target))
		{
			Targets.Add(Actor);
		}
		else
		{
			Issue(TEXT("observe: target not found: ") + Target);
		}
		for (AActor* Actor : Targets)
		{
			TSharedRef<FJsonObject> R = MakeShared<FJsonObject>();
			R->SetNumberField(TEXT("frame"), GRun.Frame);
			R->SetNumberField(TEXT("world"), WorldIndex);
			R->SetStringField(TEXT("label"), GetStringOr(Step, TEXT("label")));
			R->SetStringField(TEXT("actor"), Actor->GetName());
			R->SetStringField(TEXT("class"), Actor->GetClass()->GetName());
			const APawn* Pawn = Cast<APawn>(Actor);
			R->SetStringField(TEXT("local_role"), StaticEnum<ENetRole>()->GetNameStringByValue(Actor->GetLocalRole()));
			R->SetStringField(TEXT("remote_role"), StaticEnum<ENetRole>()->GetNameStringByValue(Actor->GetRemoteRole()));
			R->SetBoolField(TEXT("locally_controlled"), Pawn && Pawn->IsLocallyControlled());
			const FVector L = Actor->GetActorLocation();
			const FRotator O = Actor->GetActorRotation();
			const FVector V = Actor->GetVelocity();
			R->SetArrayField(TEXT("location"), Numbers({L.X, L.Y, L.Z}));
			R->SetArrayField(TEXT("rotation"), Numbers({O.Pitch, O.Yaw, O.Roll}));
			R->SetArrayField(TEXT("velocity"), Numbers({V.X, V.Y, V.Z}));
			TSharedRef<FJsonObject> Props = MakeShared<FJsonObject>();
			for (const TSharedPtr<FJsonValue>& Name : GetArrayOrEmpty(Step, TEXT("props")))
			{
				Props->SetStringField(Name->AsString(), ExportProperty(Actor, Name->AsString()));
			}
				R->SetObjectField(TEXT("props"), Props);
			// Components picked by class name (e.g. the ALS camera component): listed properties through reflection and,
			// for a skeletal mesh component, every curve of its anim instance (the camera's AB_Als_Camera).
			if (Step->HasField(TEXT("components")))
			{
				TSharedRef<FJsonObject> Picked = MakeShared<FJsonObject>();
				for (const TSharedPtr<FJsonValue>& Spec : GetArrayOrEmpty(Step, TEXT("components")))
				{
					const TSharedPtr<FJsonObject> S = Spec->AsObject();
					const FString ClassContains = GetStringOr(S, TEXT("class_contains"));
					for (UActorComponent* Component : Actor->GetComponents())
					{
						if (!Component || !Component->GetClass()->GetName().Contains(ClassContains))
						{
							continue;
						}
						TSharedRef<FJsonObject> C = MakeShared<FJsonObject>();
						C->SetStringField(TEXT("class"), Component->GetClass()->GetName());
						TSharedRef<FJsonObject> CProps = MakeShared<FJsonObject>();
						for (const TSharedPtr<FJsonValue>& Name : GetArrayOrEmpty(S, TEXT("props")))
						{
							CProps->SetStringField(Name->AsString(), ExportProperty(Component, Name->AsString()));
						}
						C->SetObjectField(TEXT("props"), CProps);
						const USkeletalMeshComponent* SkeletalComponent = Cast<USkeletalMeshComponent>(Component);
						if (UAnimInstance* ComponentAnim = SkeletalComponent ? SkeletalComponent->GetAnimInstance() : nullptr)
						{
							C->SetStringField(TEXT("anim_class"), ComponentAnim->GetClass()->GetName());
							TArray<FName> Names;
							ComponentAnim->GetAllCurveNames(Names);
							Names.Sort(FNameLexicalLess());
							TSharedRef<FJsonObject> Values = MakeShared<FJsonObject>();
							for (const FName& Name : Names)
							{
								Values->SetNumberField(Name.ToString(), FMath::RoundToDouble(ComponentAnim->GetCurveValue(Name) * 10000.0) / 10000.0);
							}
							C->SetObjectField(TEXT("curves"), Values);
						}
						Picked->SetObjectField(Component->GetName(), C);
					}
				}
				R->SetObjectField(TEXT("components"), Picked);
			}
			// The view the player sees: the controller's camera manager location, rotation and field of view.
			if (Step->HasField(TEXT("view")))
			{
				const APawn* ViewPawn = Cast<APawn>(Actor);
				const APlayerController* PC = ViewPawn ? Cast<APlayerController>(ViewPawn->GetController()) : nullptr;
				if (PC && PC->PlayerCameraManager)
				{
					const FVector CL = PC->PlayerCameraManager->GetCameraLocation();
					const FRotator CR = PC->PlayerCameraManager->GetCameraRotation();
					TSharedRef<FJsonObject> View = MakeShared<FJsonObject>();
					View->SetArrayField(TEXT("location"), Numbers({CL.X, CL.Y, CL.Z}));
					View->SetArrayField(TEXT("rotation"), Numbers({CR.Pitch, CR.Yaw, CR.Roll}));
					View->SetNumberField(TEXT("fov"), FMath::RoundToDouble(PC->PlayerCameraManager->GetFOVAngle() * 10000.0) / 10000.0);
					R->SetObjectField(TEXT("view"), View);
				}
			}

			if (const ACharacter* Character = Cast<ACharacter>(Actor))
			{
				USkeletalMeshComponent* Mesh = Character->GetMesh();
				UAnimInstance* Anim = Mesh ? Mesh->GetAnimInstance() : nullptr;
				TSharedRef<FJsonObject> A = MakeShared<FJsonObject>();
				A->SetStringField(TEXT("class"), Anim ? Anim->GetClass()->GetName() : FString(TEXT("None")));
				if (Anim)
				{
					TSharedRef<FJsonObject> AnimProps = MakeShared<FJsonObject>();
					for (const TSharedPtr<FJsonValue>& Name : GetArrayOrEmpty(Step, TEXT("anim_props")))
					{
						AnimProps->SetStringField(Name->AsString(), ExportProperty(Anim, Name->AsString()));
					}
					A->SetObjectField(TEXT("props"), AnimProps);
					TSharedRef<FJsonObject> Curves = MakeShared<FJsonObject>();
					for (const TSharedPtr<FJsonValue>& Name : GetArrayOrEmpty(Step, TEXT("curves")))
					{
						Curves->SetNumberField(Name->AsString(), FMath::RoundToDouble(Anim->GetCurveValue(FName(*Name->AsString())) * 10000.0) / 10000.0);
					}
					A->SetObjectField(TEXT("curves"), Curves);
					if (const UAnimMontage* Montage = Anim->GetCurrentActiveMontage())
					{
						A->SetStringField(TEXT("montage"), Montage->GetName());
						TArray<TSharedPtr<FJsonValue>> Sequences;
						for (const FSlotAnimationTrack& Track : Montage->SlotAnimTracks)
						{
							for (const FAnimSegment& Segment : Track.AnimTrack.AnimSegments)
							{
								if (const UAnimSequenceBase* Sequence = Segment.GetAnimReference())
								{
									Sequences.Add(MakeShared<FJsonValueString>(Track.SlotName.ToString() + TEXT(":") + Sequence->GetName()));
								}
							}
						}
						A->SetArrayField(TEXT("montage_sequences"), Sequences);
						A->SetNumberField(TEXT("montage_position"), FMath::RoundToDouble(Anim->Montage_GetPosition(Montage) * 10000.0) / 10000.0);
					}
					TArray<TSharedPtr<FJsonValue>> Linked;
					Mesh->ForEachAnimInstance([&Linked, Anim](UAnimInstance* Instance)
					{
						if (Instance && Instance != Anim)
						{
							Linked.Add(MakeShared<FJsonValueString>(Instance->GetClass()->GetName()));
						}
					});
					Linked.Sort([](const TSharedPtr<FJsonValue>& X, const TSharedPtr<FJsonValue>& Y) { return X->AsString() < Y->AsString(); });
					A->SetArrayField(TEXT("linked_layers"), Linked);
					// Diagnostics on request: every curve name active on each instance (main and linked layers) with its
					// value, to locate where in the layer chain a curve stops being produced.
					if (Step->HasField(TEXT("all_curves")))
					{
						TSharedRef<FJsonObject> PerInstance = MakeShared<FJsonObject>();
						Mesh->ForEachAnimInstance([&PerInstance](UAnimInstance* Instance)
						{
							if (!Instance)
							{
								return;
							}
							TArray<FName> Names;
							Instance->GetAllCurveNames(Names);
							Names.Sort(FNameLexicalLess());
							TSharedRef<FJsonObject> Values = MakeShared<FJsonObject>();
							for (const FName& Name : Names)
							{
								Values->SetNumberField(Name.ToString(), FMath::RoundToDouble(Instance->GetCurveValue(Name) * 10000.0) / 10000.0);
							}
							PerInstance->SetObjectField(Instance->GetClass()->GetName(), Values);
						});
						A->SetObjectField(TEXT("all_curves"), PerInstance);
						// Each state machine of each instance: current state, machine weight, and the state's most relevant asset player
						// (asset, time, cached blend weight).
						TSharedRef<FJsonObject> Machines = MakeShared<FJsonObject>();
						Mesh->ForEachAnimInstance([&Machines](UAnimInstance* Instance)
						{
							const IAnimClassInterface* AnimClass = Instance ? IAnimClassInterface::GetFromClass(Instance->GetClass()) : nullptr;
							if (!AnimClass)
							{
								return;
							}
							TArray<TSharedPtr<FJsonValue>> List;
							const TArray<FBakedAnimationStateMachine>& Baked = AnimClass->GetBakedStateMachines();
							for (const FBakedAnimationStateMachine& Desc : Baked)
							{
								// The instance accessors take the machine's anim node index (not its index among the baked machines).
								const int32 NodeIndex = Instance->GetStateMachineIndex(Desc.MachineName);
								const FAnimNode_StateMachine* Node = NodeIndex != INDEX_NONE ? Instance->GetStateMachineInstance(NodeIndex) : nullptr;
							// A machine that has not been updated yet has no current state (-1).
							if (Node && !Desc.States.IsValidIndex(Node->GetCurrentState()))
							{
								Node = nullptr;
							}
								TSharedRef<FJsonObject> M = MakeShared<FJsonObject>();
								M->SetStringField(TEXT("machine"), Desc.MachineName.ToString());
								M->SetStringField(TEXT("state"), Node ? Node->GetCurrentStateName().ToString() : FString(TEXT("(inactive)")));
								M->SetNumberField(TEXT("weight"), Node ? FMath::RoundToDouble(Instance->GetInstanceMachineWeight(NodeIndex) * 1000.0) / 1000.0 : 0.0);
								if (Node)
								{
									if (const FAnimNode_AssetPlayerRelevancyBase* Player = Instance->GetRelevantAssetPlayerInterfaceFromState(NodeIndex, Node->GetCurrentState()))
									{
										M->SetStringField(TEXT("asset"), Player->GetAnimAsset() ? Player->GetAnimAsset()->GetName() : FString(TEXT("None")));
										M->SetNumberField(TEXT("asset_time"), FMath::RoundToDouble(Player->GetCurrentAssetTime() * 1000.0) / 1000.0);
										M->SetNumberField(TEXT("asset_weight"), FMath::RoundToDouble(Player->GetCachedBlendWeight() * 1000.0) / 1000.0);
									}
								}
								List.Add(MakeShared<FJsonValueObject>(M));
							}
							Machines->SetArrayField(Instance->GetClass()->GetName(), List);
						});
						A->SetObjectField(TEXT("state_machines"), Machines);
					}
					// The blend spaces that ticked this frame, from each instance's tick records (ungrouped and sync-group players):
					// the runtime's own record of what contributed to the pose, with the effective weight, the input position and the
					// node's sample cache (the samples the blend space's triangulation weighted, with their weights). A player node in an
					// inactive state does not tick and is not reported (a node's cached weight would be stale).
					if (Step->HasField(TEXT("blend_spaces")))
					{
						TArray<TSharedPtr<FJsonValue>> Players;
						Mesh->ForEachAnimInstance([&Players](UAnimInstance* Instance)
						{
							if (!Instance)
							{
								return;
							}
							TArray<const FAnimTickRecord*> Records;
							for (const FAnimTickRecord& Record : Instance->GetUngroupedActivePlayersRead())
							{
								Records.Add(&Record);
							}
							for (const TPair<FName, FAnimGroupInstance>& Group : Instance->GetSyncGroupMapRead())
							{
								for (const FAnimTickRecord& Record : Group.Value.ActivePlayers)
								{
									Records.Add(&Record);
								}
							}
							TMap<FString, int32> Occurrences;
							for (const FAnimTickRecord* Record : Records)
							{
								const UBlendSpace* BlendSpace = Cast<UBlendSpace>(Record->SourceAsset);
								if (!BlendSpace)
								{
									continue;
								}
								const int32 Occurrence = Occurrences.FindOrAdd(BlendSpace->GetName())++;
								TSharedRef<FJsonObject> P = MakeShared<FJsonObject>();
								P->SetStringField(TEXT("instance"), Instance->GetClass()->GetName());
								P->SetStringField(TEXT("node"), FString::Printf(TEXT("%s#%d"), *BlendSpace->GetName(), Occurrence));
								P->SetStringField(TEXT("blend_space"), BlendSpace->GetName());
								P->SetBoolField(TEXT("evaluator"), Record->bIsEvaluator);
								P->SetArrayField(TEXT("position"), Numbers({Record->BlendSpace.BlendSpacePositionX, Record->BlendSpace.BlendSpacePositionY}));
								P->SetNumberField(TEXT("weight"), FMath::RoundToDouble(Record->EffectiveBlendWeight * 10000.0) / 10000.0);
								P->SetNumberField(TEXT("time"), Record->TimeAccumulator ? FMath::RoundToDouble(*Record->TimeAccumulator * 10000.0) / 10000.0 : 0.0);
								TArray<FBlendSampleData> Samples;
								if (Record->BlendSpace.BlendSampleDataCache)
								{
									Samples = *Record->BlendSpace.BlendSampleDataCache;
								}
								Samples.Sort([](const FBlendSampleData& X, const FBlendSampleData& Y) { return X.SampleDataIndex < Y.SampleDataIndex; });
								TArray<TSharedPtr<FJsonValue>> SampleList;
								for (const FBlendSampleData& Sample : Samples)
								{
									TSharedRef<FJsonObject> S = MakeShared<FJsonObject>();
									S->SetNumberField(TEXT("index"), Sample.SampleDataIndex);
									S->SetStringField(TEXT("animation"), Sample.Animation ? Sample.Animation->GetName() : FString(TEXT("None")));
									S->SetNumberField(TEXT("weight"), FMath::RoundToDouble(Sample.TotalWeight * 10000.0) / 10000.0);
									SampleList.Add(MakeShared<FJsonValueObject>(S));
								}
								P->SetArrayField(TEXT("samples"), SampleList);
								Players.Add(MakeShared<FJsonValueObject>(P));
							}
						});
						A->SetArrayField(TEXT("blend_spaces"), Players);
					}
					// Every blend space any player node of these instances uses, evaluated over its whole input domain: a grid
					// of 2 * GridNum + 1 points per axis between Min and Max, each with the samples and weights the blend space
					// gives there. Gameplay reaches only part of a blend space (AB_Als_Head evaluates BS_Als_Look at X = 0
					// only); this shows the runtime weighting everywhere.
					if (Step->HasField(TEXT("blend_space_sweep")))
					{
						TSharedRef<FJsonObject> Sweeps = MakeShared<FJsonObject>();
						Mesh->ForEachAnimInstance([&Sweeps](UAnimInstance* Instance)
						{
							const IAnimClassInterface* AnimClass = Instance ? IAnimClassInterface::GetFromClass(Instance->GetClass()) : nullptr;
							if (!AnimClass)
							{
								return;
							}
							for (const FStructProperty* NodeProperty : AnimClass->GetAnimNodeProperties())
							{
								if (!NodeProperty || !NodeProperty->Struct->IsChildOf(FAnimNode_BlendSpacePlayerBase::StaticStruct()))
								{
									continue;
								}
								const FAnimNode_BlendSpacePlayerBase* Node = NodeProperty->ContainerPtrToValuePtr<FAnimNode_BlendSpacePlayerBase>(Instance);
								const UBlendSpace* BlendSpace = Node ? Node->GetBlendSpace() : nullptr;
								if (!BlendSpace || Sweeps->HasField(BlendSpace->GetName()))
								{
									continue;
								}
								const int32 Axes = BlendSpace->IsA<UBlendSpace1D>() ? 1 : 2;
								TArray<TArray<double>> AxisValues;
								for (int32 Axis = 0; Axis < 2; ++Axis)
								{
									TArray<double>& Values = AxisValues.AddDefaulted_GetRef();
									if (Axis >= Axes)
									{
										Values.Add(0.0);
										continue;
									}
									const FBlendParameter& Parameter = BlendSpace->GetBlendParameter(Axis);
									const int32 Steps = FMath::Max(1, Parameter.GridNum) * 2;
									for (int32 Index = 0; Index <= Steps; ++Index)
									{
										Values.Add(Parameter.Min + (Parameter.Max - Parameter.Min) * Index / Steps);
									}
								}
								TArray<TSharedPtr<FJsonValue>> Points;
								for (const double X : AxisValues[0])
								{
									for (const double Y : AxisValues[1])
									{
										TArray<FBlendSampleData> Samples;
										int32 CachedTriangle = INDEX_NONE;
										BlendSpace->GetSamplesFromBlendInput(FVector(X, Y, 0.0), Samples, CachedTriangle, /*bCombineAnimations*/ true);
										Samples.Sort([](const FBlendSampleData& L, const FBlendSampleData& R) { return L.SampleDataIndex < R.SampleDataIndex; });
										TArray<TSharedPtr<FJsonValue>> Weights;
										for (const FBlendSampleData& Sample : Samples)
										{
											Weights.Add(MakeShared<FJsonValueArray>(Numbers({static_cast<double>(Sample.SampleDataIndex), FMath::RoundToDouble(Sample.TotalWeight * 10000.0) / 10000.0})));
										}
										TArray<TSharedPtr<FJsonValue>> Point = Numbers({X, Y});
										Point.Add(MakeShared<FJsonValueArray>(Weights));
										Points.Add(MakeShared<FJsonValueArray>(Point));
									}
								}
								Sweeps->SetArrayField(BlendSpace->GetName(), Points);
							}
						});
						A->SetObjectField(TEXT("blend_space_sweep"), Sweeps);
					}
					// The compiled state machines of each instance class: every baked transition as the runtime holds it
					// (crossfade, blend mode, logic type, bAllowInertializationForSelfTransitions, ...) through reflection,
					// and each state's bAlwaysResetOnEntry.
					if (Step->HasField(TEXT("baked_transitions")))
					{
						TSharedRef<FJsonObject> PerClass = MakeShared<FJsonObject>();
						Mesh->ForEachAnimInstance([&PerClass](UAnimInstance* Instance)
						{
							const IAnimClassInterface* AnimClass = Instance ? IAnimClassInterface::GetFromClass(Instance->GetClass()) : nullptr;
							if (!AnimClass || PerClass->HasField(Instance->GetClass()->GetName()))
							{
								return;
							}
							TArray<TSharedPtr<FJsonValue>> MachineList;
							for (const FBakedAnimationStateMachine& Desc : AnimClass->GetBakedStateMachines())
							{
								TSharedRef<FJsonObject> M = MakeShared<FJsonObject>();
								M->SetStringField(TEXT("machine"), Desc.MachineName.ToString());
								TArray<TSharedPtr<FJsonValue>> States;
								for (const FBakedAnimationState& State : Desc.States)
								{
									States.Add(MakeShared<FJsonValueString>(State.StateName.ToString() + (State.bAlwaysResetOnEntry ? TEXT(" reset_on_entry") : TEXT(""))));
								}
								M->SetArrayField(TEXT("states"), States);
								TArray<TSharedPtr<FJsonValue>> Transitions;
								for (const FAnimationTransitionBetweenStates& Transition : Desc.Transitions)
								{
									FString Text;
									FAnimationTransitionBetweenStates::StaticStruct()->ExportText(Text, &Transition, nullptr, nullptr, PPF_None, nullptr);
									const FString From = Desc.States.IsValidIndex(Transition.PreviousState) ? Desc.States[Transition.PreviousState].StateName.ToString() : FString(TEXT("?"));
									const FString To = Desc.States.IsValidIndex(Transition.NextState) ? Desc.States[Transition.NextState].StateName.ToString() : FString(TEXT("?"));
									Transitions.Add(MakeShared<FJsonValueString>(From + TEXT(" -> ") + To + TEXT(" ") + Text));
								}
								M->SetArrayField(TEXT("transitions"), Transitions);
								MachineList.Add(MakeShared<FJsonValueObject>(M));
							}
							PerClass->SetArrayField(Instance->GetClass()->GetName(), MachineList);
						});
						A->SetObjectField(TEXT("baked_transitions"), PerClass);
					}
				}
				R->SetObjectField(TEXT("anim"), A);
				R->SetBoolField(TEXT("simulating_physics"), Mesh && Mesh->IsSimulatingPhysics());

				// Pose: component-space transforms of every bone (or the listed ones).
				TArray<FString> Wanted;
				bool bAll = false;
				for (const TSharedPtr<FJsonValue>& B : GetArrayOrEmpty(Step, TEXT("bones")))
				{
					bAll |= B->AsString() == TEXT("all");
					Wanted.Add(B->AsString());
				}
				if (Mesh && Wanted.Num())
				{
					TSharedRef<FJsonObject> Bones = MakeShared<FJsonObject>();
					const TArray<FTransform>& Space = Mesh->GetComponentSpaceTransforms();
					for (int32 Index = 0; Index < Space.Num(); ++Index)
					{
						const FString Bone = Mesh->GetBoneName(Index).ToString();
						if (bAll || Wanted.Contains(Bone))
						{
							const FVector T = Space[Index].GetLocation();
							const FQuat Q = Space[Index].GetRotation();
							Bones->SetArrayField(Bone, Numbers({T.X, T.Y, T.Z, Q.X, Q.Y, Q.Z, Q.W}));
						}
					}
					R->SetObjectField(TEXT("bones"), Bones);
				}

				// Diagnostic: every rigid body's physics state at full precision (bit patterns of the doubles), to find the
				// first frame two projects' simulations differ at all (the rounded pose above hides differences below 1e-6).
				// Diagnostic: the animation's local (bone-space) output pose at full precision. With bUpdateJointsFromAnimation
				// (ragdoll flail) these are the joint drive targets.
				if (Mesh && Step->HasField(TEXT("pose_exact")))
				{
					TSharedRef<FJsonObject> Pose = MakeShared<FJsonObject>();
					const TArray<FTransform>& Local = Mesh->GetBoneSpaceTransforms();
					for (int32 Index = 0; Index < Local.Num(); ++Index)
					{
						const FVector T = Local[Index].GetLocation();
						const FQuat Q = Local[Index].GetRotation();
						FString Bits;
						for (const double D : {T.X, T.Y, T.Z, Q.X, Q.Y, Q.Z, Q.W})
						{
							Bits += FString::Printf(TEXT("%016llx "), BitCast<uint64>(D));
						}
						Pose->SetStringField(Mesh->GetBoneName(Index).ToString(), Bits.TrimEnd());
					}
					R->SetObjectField(TEXT("pose_exact"), Pose);

					// The joint drive targets UpdateRBJointMotors set from the animation pose, and the drive strengths.
					TSharedRef<FJsonObject> Drives = MakeShared<FJsonObject>();
					for (const FConstraintInstance* Constraint : Mesh->Constraints)
					{
						if (!Constraint)
						{
							continue;
						}
						const FAngularDriveConstraint& Drive = Constraint->ProfileInstance.AngularDrive;
						FString Bits;
						for (const double D : {Drive.OrientationTarget.Pitch, Drive.OrientationTarget.Yaw, Drive.OrientationTarget.Roll,
							static_cast<double>(Drive.SlerpDrive.Stiffness), static_cast<double>(Drive.SlerpDrive.Damping),
							static_cast<double>(Drive.SlerpDrive.bEnablePositionDrive), static_cast<double>(Drive.TwistDrive.bEnablePositionDrive),
							static_cast<double>(Drive.SwingDrive.bEnablePositionDrive), static_cast<double>(Drive.AngularDriveMode.GetValue())})
						{
							Bits += FString::Printf(TEXT("%016llx "), BitCast<uint64>(D));
						}
						Drives->SetStringField(Constraint->JointName.ToString(), Bits.TrimEnd());
					}
					R->SetObjectField(TEXT("drives_exact"), Drives);
				}

				if (Mesh && Step->HasField(TEXT("bodies_exact")))
				{
					TSharedRef<FJsonObject> Bodies = MakeShared<FJsonObject>();
					for (const FBodyInstance* Body : Mesh->Bodies)
					{
						if (!Body || !Body->IsValidBodyInstance())
						{
							continue;
						}
						const FTransform BodyTransform = Body->GetUnrealWorldTransform();
						const FVector BL = BodyTransform.GetLocation();
						const FQuat BQ = BodyTransform.GetRotation();
						const FVector BV = Body->GetUnrealWorldVelocity();
						const FVector BW = Body->GetUnrealWorldAngularVelocityInRadians();
						FString Bits;
						for (const double D : {BL.X, BL.Y, BL.Z, BQ.X, BQ.Y, BQ.Z, BQ.W, BV.X, BV.Y, BV.Z, BW.X, BW.Y, BW.Z})
						{
							Bits += FString::Printf(TEXT("%016llx "), BitCast<uint64>(D));
						}
						Bodies->SetStringField(Body->BodySetup.IsValid() && !Body->BodySetup->BoneName.IsNone() ? Body->BodySetup->BoneName.ToString() : TEXT("root"), Bits.TrimEnd());
					}
					R->SetObjectField(TEXT("bodies_exact"), Bodies);
				}
			}
			else if (Step->HasField(TEXT("bodies_exact")))
			{
				// Diagnostic: a non-character actor's root body at full precision (the falling engine cube).
				if (const UPrimitiveComponent* Root = Cast<UPrimitiveComponent>(Actor->GetRootComponent()); Root && Root->BodyInstance.IsValidBodyInstance())
				{
					const FBodyInstance& Body = Root->BodyInstance;
					const FTransform BodyTransform = Body.GetUnrealWorldTransform();
					FString Bits;
					for (const double D : {BodyTransform.GetLocation().X, BodyTransform.GetLocation().Y, BodyTransform.GetLocation().Z,
						BodyTransform.GetRotation().X, BodyTransform.GetRotation().Y, BodyTransform.GetRotation().Z, BodyTransform.GetRotation().W,
						Body.GetUnrealWorldVelocity().X, Body.GetUnrealWorldVelocity().Y, Body.GetUnrealWorldVelocity().Z,
						Body.GetUnrealWorldAngularVelocityInRadians().X, Body.GetUnrealWorldAngularVelocityInRadians().Y, Body.GetUnrealWorldAngularVelocityInRadians().Z})
					{
						Bits += FString::Printf(TEXT("%016llx "), BitCast<uint64>(D));
					}
					TSharedRef<FJsonObject> Bodies = MakeShared<FJsonObject>();
					Bodies->SetStringField(TEXT("root"), Bits.TrimEnd());
					R->SetObjectField(TEXT("bodies_exact"), Bodies);
				}
			}
			GRun.Records.Add(MakeShared<FJsonValueObject>(R));
		}
	}

	void CallFunction(UObject* Target, const TSharedPtr<FJsonObject>& Step)
	{
		const FString Name = GetStringOr(Step, TEXT("function"));
		UFunction* Function = Target ? Target->FindFunction(FName(*Name)) : nullptr;
		if (!Function)
		{
			Issue(FString::Printf(TEXT("call: %s not found on %s"), *Name, Target ? *Target->GetName() : TEXT("<no target>")));
			return;
		}
		uint8* Params = static_cast<uint8*>(FMemory::Malloc(FMath::Max<int32>(Function->ParmsSize, 1)));
		FMemory::Memzero(Params, Function->ParmsSize);
		for (TFieldIterator<FProperty> It(Function); It && It->HasAnyPropertyFlags(CPF_Parm); ++It)
		{
			It->InitializeValue_InContainer(Params);
		}
		const TSharedPtr<FJsonObject> Args = GetObjectOrNull(Step, TEXT("args"));
		if (Args.IsValid())
		{
			for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : Args->Values)
			{
				FProperty* Param = FindFProperty<FProperty>(Function, *Pair.Key);
				if (!Param || !Param->ImportText_InContainer(*Pair.Value->AsString(), Params, nullptr, PPF_None))
				{
					Issue(FString::Printf(TEXT("call %s: argument %s could not be set"), *Name, *Pair.Key));
				}
			}
		}
		Target->ProcessEvent(Function, Params);
		for (TFieldIterator<FProperty> It(Function); It && It->HasAnyPropertyFlags(CPF_Parm); ++It)
		{
			It->DestroyValue_InContainer(Params);
		}
		FMemory::Free(Params);
	}

	void Execute(UWorld* World, int32 WorldIndex, const TSharedPtr<FJsonObject>& Step)
	{
		const FString Op = GetStringOr(Step, TEXT("op"));
		const FString TargetName = GetStringOr(Step, TEXT("target"), TEXT("player"));
		if (Op == TEXT("observe"))
		{
			Observe(World, Step, WorldIndex);
		}
		else if (Op == TEXT("input"))
		{
			const UInputAction* Action = Cast<UInputAction>(LoadAssetByPath(GetStringOr(Step, TEXT("action"))));
			if (!Action)
			{
				Issue(TEXT("input: action not found: ") + GetStringOr(Step, TEXT("action")));
				return;
			}
			const TArray<TSharedPtr<FJsonValue>>& V = GetArrayOrEmpty(Step, TEXT("value"));
			FHold Hold;
			Hold.World = WorldIndex;
			Hold.Action = Action;
			Hold.Value = V.Num() >= 3 ? FInputActionValue(FVector(V[0]->AsNumber(), V[1]->AsNumber(), V[2]->AsNumber()))
				: V.Num() == 2 ? FInputActionValue(FVector2D(V[0]->AsNumber(), V[1]->AsNumber()))
				: V.Num() == 1 ? FInputActionValue(static_cast<float>(V[0]->AsNumber()))
				: FInputActionValue(true);
			double Frames = 1;
			Step->TryGetNumberField(TEXT("frames"), Frames);
			Hold.UntilFrame = GRun.Frame + FMath::Max(1, static_cast<int32>(Frames)) - 1;
			GRun.Holds.Add(Hold);
		}
		else if (Op == TEXT("call"))
		{
			CallFunction(ResolveTarget(World, TargetName), Step);
		}
		else if (Op == TEXT("teleport"))
		{
			if (AActor* Actor = ResolveTarget(World, TargetName))
			{
				double Yaw = 0;
				Step->TryGetNumberField(TEXT("yaw"), Yaw);
				Actor->SetActorLocationAndRotation(ReadVector(Step, TEXT("location")), FRotator(0, Yaw, 0), false, nullptr, ETeleportType::ResetPhysics);
				if (APawn* Pawn = Cast<APawn>(Actor); Pawn && Pawn->GetController())
				{
					Pawn->GetController()->SetControlRotation(FRotator(0, Yaw, 0));
				}
			}
			else
			{
				Issue(TEXT("teleport: target not found: ") + TargetName);
			}
		}
		else if (Op == TEXT("control_rotation"))
		{
			if (APlayerController* Controller = LocalController(World))
			{
				double Pitch = 0, Yaw = 0;
				Step->TryGetNumberField(TEXT("pitch"), Pitch);
				Step->TryGetNumberField(TEXT("yaw"), Yaw);
				Controller->SetControlRotation(FRotator(Pitch, Yaw, 0));
			}
		}
		else if (Op == TEXT("spawn_box"))
		{
			FActorSpawnParameters Params;
			Params.Name = FName(*GetStringOr(Step, TEXT("name"), TEXT("ALSR_TestBox")));
			Params.NameMode = FActorSpawnParameters::ESpawnActorNameMode::Requested;
			AStaticMeshActor* Box = World->SpawnActor<AStaticMeshActor>(ReadVector(Step, TEXT("location")), FRotator::ZeroRotator, Params);
			UStaticMesh* Cube = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
			if (!Box || !Cube)
			{
				Issue(TEXT("spawn_box failed"));
				return;
			}
			Box->GetStaticMeshComponent()->SetMobility(EComponentMobility::Movable);
			Box->GetStaticMeshComponent()->SetStaticMesh(Cube);
			Box->GetStaticMeshComponent()->SetCollisionProfileName(UCollisionProfile::BlockAll_ProfileName);
			Box->SetActorScale3D(ReadVector(Step, TEXT("size"), FVector(100.0)) / 100.0);
			if (Step->HasField(TEXT("simulate")))
			{
				// Diagnostic: a free-falling engine cube (no project content involved).
				Box->GetStaticMeshComponent()->SetSimulatePhysics(true);
			}
		}
		else if (Op == TEXT("set_props"))
		{
			if (AActor* Actor = ResolveTarget(World, TargetName))
			{
				FALSBridgeResult Ignored;
				ImportProperties(Ignored, Actor, GetObjectOrNull(Step, TEXT("props")), Actor->GetName());
				for (const FString& Text : Ignored.Issues)
				{
					Issue(Text);
				}
			}
		}
		else if (Op == TEXT("set_mesh_props"))
		{
			// Diagnostic: properties of the target character's skeletal mesh component (e.g. bUpdateJointsFromAnimation).
			const ACharacter* Character = Cast<ACharacter>(ResolveTarget(World, TargetName));
			if (USkeletalMeshComponent* Mesh = Character ? Character->GetMesh() : nullptr)
			{
				FALSBridgeResult Ignored;
				ImportProperties(Ignored, Mesh, GetObjectOrNull(Step, TEXT("props")), Mesh->GetName());
				for (const FString& Text : Ignored.Issues)
				{
					Issue(Text);
				}
			}
			else
			{
				Issue(TEXT("set_mesh_props: no character mesh for ") + TargetName);
			}
		}
		else if (Op == TEXT("respawn_players"))
		{
			// Fresh pawns through the game mode, on the same frame in both editors: animation state then starts from the
			// same frame regardless of how long the session took to load.
			AGameModeBase* GameMode = World->GetAuthGameMode();
			if (!GameMode)
			{
				Issue(TEXT("respawn_players: no authority game mode in this world"));
				return;
			}
			for (FConstPlayerControllerIterator It = World->GetPlayerControllerIterator(); It; ++It)
			{
				APlayerController* Controller = It->Get();
				if (!Controller)
				{
					continue;
				}
				if (APawn* Old = Controller->GetPawn())
				{
					Controller->UnPossess();
					Old->Destroy();
				}
				GameMode->RestartPlayer(Controller);
			}
			if (GRun.bRenderReady)
			{
				StampRendered(World);
			}
		}
		else if (Op == TEXT("track"))
		{
			// Every character in every play world, every frame from this one to "until" (inclusive): actor transform,
			// velocity, network role, the mesh's world transform (what is drawn: network smoothing offsets the mesh, not
			// the actor, on simulated proxies), and whether the mesh was recently rendered plus its visibility-based anim
			// tick option (rr, vt: whether the pose, and so the animation curves, were evaluated).
			double Until = GRun.Frame;
			Step->TryGetNumberField(TEXT("until"), Until);
			GRun.TrackFrom = GRun.Frame;
			GRun.TrackUntil = static_cast<int32>(Until);
			GRun.TrackProps.Reset();
			for (const TSharedPtr<FJsonValue>& Name : GetArrayOrEmpty(Step, TEXT("props")))
			{
				GRun.TrackProps.Add(Name->AsString());
			}
			// "exact": per frame also the bit patterns of the transforms and 64-bit hashes of the evaluated pose, the
			// animation curves and (while simulating) the rigid bodies, to find the first frame two runs differ at all.
			GRun.bTrackExact = false;
			Step->TryGetBoolField(TEXT("exact"), GRun.bTrackExact);
			GRun.bTrackBodies = false;
			Step->TryGetBoolField(TEXT("bodies"), GRun.bTrackBodies);
			GRun.bTrackSteps = false;
			Step->TryGetBoolField(TEXT("steps"), GRun.bTrackSteps);
		}
		else if (Op == TEXT("proxy_feed"))
		{
			// Spawns an unpossessed character of "class", sets it to the simulated-proxy role, and from this frame on applies
			// sample (k - lag) of "feed" every "every" frames (k = frames since this step): ReplicatedMovement, the server
			// timestamp and movement mode, and the recorded replicated properties, each followed by its rep-notify, then
			// OnRep_ReplicatedMovement - what the net driver does when an update arrives, with the same updates at the same
			// frames in every run.
			FString ClassPath = GetStringOr(Step, TEXT("class"));
			if (!ClassPath.Contains(TEXT(".")))
			{
				// A Blueprint package path: its generated class.
				ClassPath += TEXT(".") + FPackageName::GetShortName(ClassPath) + TEXT("_C");
			}
			UClass* Class = LoadClass<ACharacter>(nullptr, *ClassPath);
			const TSharedPtr<FJsonObject> Feed = ReadJsonFile(GRun.FeedResult, GetStringOr(Step, TEXT("feed")));
			if (!Class || !Feed.IsValid())
			{
				Issue(TEXT("proxy_feed: class or feed not found: ") + GetStringOr(Step, TEXT("class")) + TEXT(" ") + GetStringOr(Step, TEXT("feed")));
				return;
			}
			const FVector Location = ReadVector(Step, TEXT("location"));
			double Yaw = 0, Every = 1, Lag = 0;
			Step->TryGetNumberField(TEXT("yaw"), Yaw);
			Step->TryGetNumberField(TEXT("every"), Every);
			Step->TryGetNumberField(TEXT("lag"), Lag);
			FActorSpawnParameters Params;
			Params.Name = FName(*GetStringOr(Step, TEXT("name"), TEXT("ALSR_FeedProxy")));
			Params.NameMode = FActorSpawnParameters::ESpawnActorNameMode::Requested;
			Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
			Params.bDeferConstruction = true;
			ACharacter* Proxy = World->SpawnActor<ACharacter>(Class, Location, FRotator(0, Yaw, 0), Params);
			if (!Proxy)
			{
				Issue(TEXT("proxy_feed: spawn failed"));
				return;
			}
			Proxy->AutoPossessAI = EAutoPossessAI::Disabled;
			Proxy->AutoPossessPlayer = EAutoReceiveInput::Disabled;
			Proxy->FinishSpawning(FTransform(FRotator(0, Yaw, 0), Location));
			Proxy->SetRole(ROLE_SimulatedProxy);
			FTimelineRun::FProxyFeed Entry;
			Entry.Proxy = Proxy;
			Entry.Samples = GetArrayOrEmpty(Feed, TEXT("samples"));
			Entry.World = WorldIndex;
			Entry.Start = GRun.Frame;
			Entry.Every = FMath::Max(1, static_cast<int32>(Every));
			Entry.Lag = static_cast<int32>(Lag);
			GRun.Feeds.Add(Entry);
		}
		else if (Op == TEXT("physics_inventory"))
		{
			// Diagnostic: every body with a physics particle in this world, in actor-iteration order, with the particle's
			// unique index (Chaos orders collision work by it) and object state.
			TArray<TSharedPtr<FJsonValue>> Rows;
			for (TActorIterator<AActor> It(World); It; ++It)
			{
				TInlineComponentArray<UPrimitiveComponent*> Primitives(*It);
				for (UPrimitiveComponent* Primitive : Primitives)
				{
					if (!Primitive || !Primitive->IsPhysicsStateCreated())
					{
						continue;
					}
					TArray<const FBodyInstance*> BodyList;
					if (const USkeletalMeshComponent* Skeletal = Cast<USkeletalMeshComponent>(Primitive))
					{
						for (const FBodyInstance* Body : Skeletal->Bodies)
						{
							BodyList.Add(Body);
						}
					}
					BodyList.Add(&Primitive->BodyInstance);
					for (const FBodyInstance* Body : BodyList)
					{
						if (!Body || !Body->ActorHandle)
						{
							continue;
						}
						TSharedRef<FJsonObject> Row = MakeShared<FJsonObject>();
						Row->SetStringField(TEXT("actor"), It->GetName());
						Row->SetStringField(TEXT("component"), Primitive->GetName());
						Row->SetStringField(TEXT("bone"), Body->BodySetup.IsValid() ? Body->BodySetup->BoneName.ToString() : TEXT(""));
						Row->SetNumberField(TEXT("unique_idx"), Body->ActorHandle->GetGameThreadAPI().UniqueIdx().Idx);
						Row->SetNumberField(TEXT("object_state"), static_cast<int32>(Body->ActorHandle->GetGameThreadAPI().ObjectState()));
						Row->SetNumberField(TEXT("collision_enabled"), static_cast<int32>(Body->GetCollisionEnabled()));
						// Every per-body input of the contact solve, as bit patterns (doubles) so equal means identical.
						auto Bits = [](std::initializer_list<double> Values)
						{
							FString Out;
							for (const double D : Values)
							{
								Out += FString::Printf(TEXT("%016llx "), BitCast<uint64>(D));
							}
							return Out.TrimEnd();
						};
						const FVector Inertia = Body->GetBodyInertiaTensor();
						const FTransform MassLocal = Body->GetMassSpaceLocal();
						Row->SetStringField(TEXT("mass_inertia_com"), Bits({Body->GetBodyMass(), Inertia.X, Inertia.Y, Inertia.Z,
							MassLocal.GetLocation().X, MassLocal.GetLocation().Y, MassLocal.GetLocation().Z,
							MassLocal.GetRotation().X, MassLocal.GetRotation().Y, MassLocal.GetRotation().Z, MassLocal.GetRotation().W}));
						Row->SetStringField(TEXT("damping_depen"), Bits({Body->LinearDamping, Body->AngularDamping, Body->GetMaxDepenetrationVelocity(),
							static_cast<double>(Body->GetPositionSolverIterationCount()), static_cast<double>(Body->GetVelocitySolverIterationCount()),
							static_cast<double>(Body->bUseCCD), static_cast<double>(Body->bEnableGravity), static_cast<double>(Body->GetObjectType()),
							static_cast<double>(Body->GetOverrideMaxDepenetrationVelocity())}));
						if (const UPhysicalMaterial* Material = Body->GetSimplePhysicalMaterial())
						{
							Row->SetStringField(TEXT("material"), Material->GetPathName());
							Row->SetStringField(TEXT("material_values"), Bits({Material->Friction, Material->StaticFriction, Material->Restitution,
								Material->Density, static_cast<double>(Material->FrictionCombineMode), static_cast<double>(Material->bOverrideFrictionCombineMode),
								static_cast<double>(Material->RestitutionCombineMode), static_cast<double>(Material->bOverrideRestitutionCombineMode)}));
						}
						FString Responses;
						for (int32 Channel = 0; Channel <= ECC_GameTraceChannel18; ++Channel)
						{
							Responses.AppendInt(static_cast<int32>(Body->GetResponseToChannel(static_cast<ECollisionChannel>(Channel))));
						}
						Row->SetStringField(TEXT("responses"), Responses);
						Rows.Add(MakeShared<FJsonValueObject>(Row));
					}
				}
			}
			TSharedRef<FJsonObject> R = MakeShared<FJsonObject>();
			R->SetNumberField(TEXT("frame"), GRun.Frame);
			R->SetNumberField(TEXT("world"), WorldIndex);
			R->SetStringField(TEXT("label"), GetStringOr(Step, TEXT("label"), TEXT("physics_inventory")));
			R->SetStringField(TEXT("actor"), TEXT("<world>"));
			R->SetArrayField(TEXT("physics_inventory"), Rows);
			GRun.Records.Add(MakeShared<FJsonValueObject>(R));
		}
		else if (Op == TEXT("console"))
		{
			GEngine->Exec(World, *GetStringOr(Step, TEXT("command")));
		}
		else if (Op == TEXT("viewport_axis"))
		{
			// An axis event ("key", "delta") through the play world's viewport client: the path real mouse or gamepad
			// input takes (UGameViewportClient::InputAxis), for the input-isolation check.
			UGameViewportClient* Client = World ? World->GetGameViewport() : nullptr;
			if (!Client)
			{
				Issue(TEXT("viewport_axis: the play world has no viewport client"));
			}
			else
			{
				double Delta = 0.0;
				Step->TryGetNumberField(TEXT("delta"), Delta);
				const FInputKeyEventArgs Args(Client->Viewport, IPlatformInputDeviceMapper::Get().GetDefaultInputDevice(),
					FKey(FName(*GetStringOr(Step, TEXT("key")))), static_cast<float>(Delta), World->GetDeltaSeconds(), 1, FPlatformTime::Cycles64());
				Client->InputAxis(Args);
			}
		}
		else
		{
			Issue(TEXT("unknown op: ") + Op);
		}
	}

	/** The audio listener of every play world at its player's camera, the way UGameViewportClient::Draw sets it. The
	 * viewport sets it only while it draws and has audio focus, which an unattended editor's play window does not; with
	 * no listener nothing is audible and FAudioDevice::CreateComponent creates no sound (footsteps included). Both
	 * projects' sessions run this the same way. */
	void UpdateAudioListeners(const TArray<UWorld*>& Worlds)
	{
		for (UWorld* World : Worlds)
		{
			FAudioDevice* AudioDevice = World ? World->GetAudioDeviceRaw() : nullptr;
			const APlayerController* Controller = World ? LocalController(World) : nullptr;
			if (!AudioDevice || !Controller)
			{
				continue;
			}
			FVector Location, Front, Right;
			Controller->GetAudioListenerPosition(Location, Front, Right);
			FTransform Listener(FRotationMatrix::MakeFromXY(Front, Right));
			Listener.SetTranslation(Location);
			Listener.NormalizeRotation();
			AudioDevice->SetListener(World, 0, Listener, World->GetDeltaSeconds());
		}
	}

	void LogAudio(const TArray<UWorld*>& Worlds)
	{
		for (TObjectIterator<UAudioComponent> It; It; ++It)
		{
			UAudioComponent* Audio = *It;
			if (!Audio || Audio->HasAnyFlags(RF_ClassDefaultObject | RF_ArchetypeObject) || GRun.SeenAudio.Contains(FObjectKey(Audio)))
			{
				continue;
			}
			const int32 WorldIndex = Worlds.IndexOfByKey(Audio->GetWorld());
			if (WorldIndex == INDEX_NONE)
			{
				continue;
			}
			GRun.SeenAudio.Add(FObjectKey(Audio));
			TSharedRef<FJsonObject> Entry = MakeShared<FJsonObject>();
			Entry->SetNumberField(TEXT("frame"), GRun.Frame);
			Entry->SetNumberField(TEXT("world"), WorldIndex);
			Entry->SetStringField(TEXT("owner"), Audio->GetOwner() ? Audio->GetOwner()->GetClass()->GetName() : TEXT("None"));
			Entry->SetStringField(TEXT("sound"), Audio->Sound ? Audio->Sound->GetPathName() : TEXT("None"));
			Entry->SetBoolField(TEXT("playing"), Audio->IsPlaying());
			Entry->SetStringField(TEXT("location"), Audio->GetComponentLocation().ToString());
			Entry->SetNumberField(TEXT("volume_multiplier"), Audio->VolumeMultiplier);
			Entry->SetNumberField(TEXT("pitch_multiplier"), Audio->PitchMultiplier);
			Entry->SetStringField(TEXT("attach"), Audio->GetAttachParent()
				? Audio->GetAttachParent()->GetName() + TEXT(".") + Audio->GetAttachSocketName().ToString() : TEXT("None"));
			TArray<TSharedPtr<FJsonValue>> Params;
			for (const FAudioParameter& Param : Audio->GetInstanceParameters())
			{
				FString Text;
				FAudioParameter::StaticStruct()->ExportText(Text, &Param, nullptr, nullptr, PPF_None, nullptr);
				Params.Add(MakeShared<FJsonValueString>(Text));
			}
			Entry->SetArrayField(TEXT("params"), Params);
			GRun.Audio.Add(MakeShared<FJsonValueObject>(Entry));
			GRun.AudioChecks.Add({Audio, GRun.Frame + AudioRecheckFrames, Entry});
		}
		for (TObjectIterator<UDecalComponent> It; It; ++It)
		{
			UDecalComponent* Decal = *It;
			if (!Decal || Decal->HasAnyFlags(RF_ClassDefaultObject | RF_ArchetypeObject) || GRun.SeenDecals.Contains(FObjectKey(Decal)))
			{
				continue;
			}
			const int32 WorldIndex = Worlds.IndexOfByKey(Decal->GetWorld());
			if (WorldIndex == INDEX_NONE)
			{
				continue;
			}
			GRun.SeenDecals.Add(FObjectKey(Decal));
			TSharedRef<FJsonObject> Entry = MakeShared<FJsonObject>();
			Entry->SetNumberField(TEXT("frame"), GRun.Frame);
			Entry->SetNumberField(TEXT("world"), WorldIndex);
			Entry->SetStringField(TEXT("owner"), Decal->GetOwner() ? Decal->GetOwner()->GetClass()->GetName() : TEXT("None"));
			Entry->SetStringField(TEXT("material"), Decal->GetDecalMaterial() ? Decal->GetDecalMaterial()->GetPathName() : TEXT("None"));
			Entry->SetStringField(TEXT("location"), Decal->GetComponentLocation().ToString());
			GRun.Decals.Add(MakeShared<FJsonValueObject>(Entry));
		}
		for (int32 i = GRun.AudioChecks.Num() - 1; i >= 0; --i)
		{
			FTimelineRun::FAudioCheck& Check = GRun.AudioChecks[i];
			if (Check.Frame <= GRun.Frame)
			{
				Check.Entry->SetBoolField(TEXT("playing_after_frames"), Check.Component.IsValid() && Check.Component->IsPlaying());
				GRun.AudioChecks.RemoveAt(i);
			}
		}
	}

	FString BitsHex(std::initializer_list<double> Values)
	{
		FString Bits;
		for (const double D : Values)
		{
			Bits += FString::Printf(TEXT("%016llx "), BitCast<uint64>(D));
		}
		return Bits.TrimEnd();
	}

	void AppendLocationRotation(TArray<double>& Out, const FTransform& X)
	{
		const FVector L = X.GetLocation();
		const FQuat Q = X.GetRotation();
		Out.Append({L.X, L.Y, L.Z, Q.X, Q.Y, Q.Z, Q.W});
	}

	// One physics step: "<timeline frame> <engine frame> <solver frame> <dt bits> <targets hash> <pose hash> <simulating>"
	// over the non-simulating bodies of the tracked mesh, in body order.
	void OnPhysicsStep(FPhysScene_Chaos* Scene, float DeltaSeconds)
	{
		USkeletalMeshComponent* Mesh = GRun.StepMesh.Get();
		if (!Mesh || !Scene)
		{
			return;
		}
		TArray<double> Targets, Pose;
		int32 Simulating = 0;
		for (const FBodyInstance* Body : Mesh->Bodies)
		{
			if (!Body || !Body->IsValidBodyInstance())
			{
				continue;
			}
			if (Body->IsInstanceSimulatingPhysics())
			{
				++Simulating;
				continue;
			}
			FTransform Target = FTransform::Identity;
			Scene->GetKinematicTarget_AssumesLocked(Body, Target);
			AppendLocationRotation(Targets, Target);
			if (Body->InstanceBoneIndex != INDEX_NONE)
			{
				AppendLocationRotation(Pose, Mesh->GetBoneTransform(Body->InstanceBoneIndex));
			}
		}
		const int32 SolverFrame = Scene->GetSolver() ? Scene->GetSolver()->GetCurrentFrame() : -1;
		GRun.PhysSteps.Add(MakeShared<FJsonValueString>(FString::Printf(TEXT("%d %llu %d %s %016llx %016llx %d"), GRun.Frame,
			static_cast<unsigned long long>(GFrameCounter), SolverFrame, *BitsHex({static_cast<double>(DeltaSeconds)}),
			CityHash64(reinterpret_cast<const char*>(Targets.GetData()), Targets.Num() * sizeof(double)),
			CityHash64(reinterpret_cast<const char*>(Pose.GetData()), Pose.Num() * sizeof(double)), Simulating)));
	}

	void ClearStepHook()
	{
		if (GRun.StepScene && GRun.StepPreTick.IsValid())
		{
			GRun.StepScene->OnPhysScenePreTick.Remove(GRun.StepPreTick);
		}
		GRun.StepPreTick.Reset();
		GRun.StepScene = nullptr;
	}

	void RestoreParallelAnimEvaluation()
	{
		if (GRun.PreviousParallelAnimEvaluation >= 0)
		{
			if (IConsoleVariable* Var = IConsoleManager::Get().FindConsoleVariable(TEXT("a.ParallelAnimEvaluation")))
			{
				Var->Set(GRun.PreviousParallelAnimEvaluation, ECVF_SetByConsole);
			}
		}
	}

	void Finish()
	{
		ClearStepHook();
		RestoreParallelAnimEvaluation();
		TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
		Out->SetNumberField(TEXT("end_frame"), GRun.EndFrame);
		Out->SetNumberField(TEXT("rng_seed"), static_cast<double>(GRun.RngSeed));
		Out->SetBoolField(TEXT("count_world_ticks"), GRun.bCountWorldTicks);
		Out->SetNumberField(TEXT("skipped_engine_frames"), GRun.SkippedEngineFrames);
		Out->SetBoolField(TEXT("viewport_input_ignored"), !GRun.bAllowViewportInput);
		Out->SetBoolField(TEXT("render_ready"), GRun.bRenderReady);
		Out->SetBoolField(TEXT("game_thread_anim"), GRun.bGameThreadAnim && GRun.PreviousParallelAnimEvaluation >= 0);
		Out->SetNumberField(TEXT("parallel_anim_evaluation_before"), GRun.PreviousParallelAnimEvaluation);
		Out->SetNumberField(TEXT("render_stamps"), GRun.RenderStamps);
		Out->SetNumberField(TEXT("frames_run"), GRun.Frame);
		Out->SetBoolField(TEXT("fixed_time_step"), FApp::UseFixedTimeStep());
		Out->SetNumberField(TEXT("fixed_delta_time"), FApp::GetFixedDeltaTime());
		Out->SetArrayField(TEXT("records"), GRun.Records);
		Out->SetArrayField(TEXT("audio"), GRun.Audio);
		Out->SetArrayField(TEXT("decals"), GRun.Decals);
		Out->SetNumberField(TEXT("audio_recheck_frames"), AudioRecheckFrames);
		Out->SetArrayField(TEXT("track"), GRun.Track);
		if (GRun.PhysSteps.Num() > 0)
		{
			Out->SetArrayField(TEXT("phys_steps"), GRun.PhysSteps);
		}
		Out->SetNumberField(TEXT("pace_hz"), GRun.PaceHz);
		Out->SetArrayField(TEXT("frame_wall_ms"), GRun.FrameWallMs);
		Out->SetArrayField(TEXT("net_effective"), GRun.NetEffective);
		TSharedRef<FJsonObject> Emulation = MakeShared<FJsonObject>();
		Emulation->SetBoolField(TEXT("enabled"), GNetEmulation.bEnabled);
		Emulation->SetNumberField(TEXT("min_latency_ms"), GNetEmulation.MinLatency);
		Emulation->SetNumberField(TEXT("max_latency_ms"), GNetEmulation.MaxLatency);
		Emulation->SetNumberField(TEXT("loss_percent"), GNetEmulation.Loss);
		Emulation->SetStringField(TEXT("target"), GNetEmulation.Target);
		Out->SetObjectField(TEXT("net_emulation"), Emulation);
		TArray<TSharedPtr<FJsonValue>> Issues;
		for (const FString& Text : GRun.Issues)
		{
			Issues.Add(MakeShared<FJsonValueString>(Text));
		}
		Out->SetArrayField(TEXT("issues"), Issues);
		FALSBridgeResult Ignored;
		WriteJsonFile(Ignored, GRun.OutputFile, Out);
		GRun.bRunning = false;
		GRun.bDone = true;
	}

	bool Tick(float)
	{
		TArray<UWorld*> Worlds = PlayWorlds();
		if (GRun.Frame < 0)
		{
			// Start when every PIE instance has a possessed local player pawn.
			bool bReady = Worlds.Num() > 0;
			for (UWorld* World : Worlds)
			{
				const APlayerController* Controller = LocalController(World);
				bReady &= Controller && Controller->GetPawn();
			}
			if (!bReady)
			{
				if (++GRun.WaitFrames > 3600)
				{
					Issue(TEXT("play session never became ready (no possessed pawn)"));
					Finish();
					return false;
				}
				return true;
			}
			GRun.Frame = 0;
			if (GRun.bRenderReady)
			{
				for (UWorld* World : Worlds)
				{
					StampRendered(World);
				}
			}
		}
		if (GRun.PaceHz > 0.0)
		{
			const double Period = 1.0 / GRun.PaceHz;
			const double Now = FPlatformTime::Seconds();
			const double Target = GRun.LastPaceTime + Period;
			if (GRun.LastPaceTime >= 0.0 && Now < Target)
			{
				if (Target - Now > 0.002)
				{
					FPlatformProcess::SleepNoStats(static_cast<float>(Target - Now - 0.002));
				}
				while (FPlatformTime::Seconds() < Target)
				{
				}
				GRun.LastPaceTime = Target;
			}
			else
			{
				GRun.LastPaceTime = Now;
			}
		}
		if (GRun.bCountWorldTicks)
		{
			const double WorldRealTime = Worlds[0]->GetRealTimeSeconds();
			if (GRun.LastWorldRealTime >= 0.0 && WorldRealTime == GRun.LastWorldRealTime)
			{
				++GRun.SkippedEngineFrames;
				return true;
			}
			GRun.LastWorldRealTime = WorldRealTime;
		}
		UpdateAudioListeners(Worlds);
		{
			const double WallNow = FPlatformTime::Seconds();
			if (GRun.StartWallTime < 0.0)
			{
				GRun.StartWallTime = WallNow;
			}
			if (GRun.LastFrameWallTime >= 0.0)
			{
				GRun.FrameWallMs.Add(MakeShared<FJsonValueNumber>((WallNow - GRun.LastFrameWallTime) * 1000.0));
			}
			GRun.LastFrameWallTime = WallNow;
		}
		if (!GRun.bNetRecorded)
		{
			GRun.bNetRecorded = true;
			for (int32 Index = 0; Index < Worlds.Num(); ++Index)
			{
				UNetDriver* Driver = Worlds[Index] ? Worlds[Index]->GetNetDriver() : nullptr;
				TSharedRef<FJsonObject> Entry = MakeShared<FJsonObject>();
				Entry->SetNumberField(TEXT("world"), Index);
				Entry->SetBoolField(TEXT("net_driver"), Driver != nullptr);
#if DO_ENABLE_NET_TEST
				if (Driver)
				{
					FString Text;
					FPacketSimulationSettings::StaticStruct()->ExportText(Text, &Driver->PacketSimulationSettings, nullptr, nullptr, PPF_None, nullptr);
					Entry->SetStringField(TEXT("packet_simulation"), Text);
				}
#endif
				GRun.NetEffective.Add(MakeShared<FJsonValueObject>(Entry));
			}
		}
		if (!GRun.bAllowViewportInput)
		{
			for (UWorld* PlayWorld : Worlds)
			{
				if (UGameViewportClient* Client = PlayWorld ? PlayWorld->GetGameViewport() : nullptr)
				{
					Client->SetIgnoreInput(true);
				}
			}
		}
		if (GRun.RngSeed >= 0)
		{
			const int32 Seed = static_cast<int32>((GRun.RngSeed + GRun.Frame) & 0x7fffffff);
			FMath::RandInit(Seed);
			FMath::SRandInit(Seed);
		}
		// Steps first: an input step at frame F is injected from frame F on (frames = number of injected frames).
		for (const TSharedPtr<FJsonObject>& Step : GRun.Steps)
		{
			double Frame = -1, WorldIndex = 0;
			Step->TryGetNumberField(TEXT("frame"), Frame);
			Step->TryGetNumberField(TEXT("world"), WorldIndex);
			if (static_cast<int32>(Frame) != GRun.Frame)
			{
				continue;
			}
			if (!Worlds.IsValidIndex(static_cast<int32>(WorldIndex)))
			{
				Issue(FString::Printf(TEXT("no PIE instance %d"), static_cast<int32>(WorldIndex)));
				continue;
			}
			Execute(Worlds[static_cast<int32>(WorldIndex)], static_cast<int32>(WorldIndex), Step);
		}
		for (const FHold& Hold : GRun.Holds)
		{
			if (Hold.UntilFrame >= GRun.Frame && Worlds.IsValidIndex(Hold.World) && Hold.Action.IsValid())
			{
				const APlayerController* Controller = LocalController(Worlds[Hold.World]);
				const ULocalPlayer* Player = Controller ? Controller->GetLocalPlayer() : nullptr;
				if (UEnhancedInputLocalPlayerSubsystem* Input = Player ? Player->GetSubsystem<UEnhancedInputLocalPlayerSubsystem>() : nullptr)
				{
					Input->InjectInputForAction(Hold.Action.Get(), Hold.Value, {}, {});
				}
			}
		}
		for (FTimelineRun::FProxyFeed& Feed : GRun.Feeds)
		{
			ACharacter* Proxy = Feed.Proxy.Get();
			const int32 K = GRun.Frame - Feed.Start;
			if (!Proxy || K < 0 || K % Feed.Every != 0)
			{
				continue;
			}
			const int32 Index = K - Feed.Lag;
			if (!Feed.Samples.IsValidIndex(Index))
			{
				continue;
			}
			const TSharedPtr<FJsonObject> Sample = Feed.Samples[Index]->AsObject();
			const TSharedPtr<FJsonObject> SampleProps = GetObjectOrNull(Sample, TEXT("p"));
			for (const auto& Pair : SampleProps.IsValid() ? SampleProps->Values : FJsonObject().Values)
			{
				const FString Key(Pair.Key);
				FProperty* Property = FindFProperty<FProperty>(Proxy->GetClass(), *Key);
				if (!Property)
				{
					Issue(TEXT("proxy_feed: no property ") + Key);
					continue;
				}
				void* Value = Property->ContainerPtrToValuePtr<void>(Proxy);
				TArray<uint8> Previous;
				Previous.SetNumZeroed(Property->GetElementSize());
				Property->InitializeValue(Previous.GetData());
				Property->CopySingleValue(Previous.GetData(), Value);
				Property->ImportText_Direct(*Pair.Value->AsString(), Value, Proxy, PPF_None);
				if (!Property->RepNotifyFunc.IsNone() && !Property->Identical(Previous.GetData(), Value))
				{
					if (UFunction* Notify = Proxy->FindFunction(Property->RepNotifyFunc))
					{
						TArray<uint8> Params;
						Params.SetNumZeroed(FMath::Max<int32>(Notify->ParmsSize, 1));
						if (Notify->NumParms == 1)
						{
							Property->CopySingleValue(Params.GetData(), Previous.GetData());
						}
						Proxy->ProcessEvent(Notify, Params.GetData());
					}
				}
				Property->DestroyValue(Previous.GetData());
			}
			bool bCrouched = false;
			Sample->TryGetBoolField(TEXT("crouched"), bCrouched);
			if ((Proxy->bIsCrouched != 0) != bCrouched)
			{
				Proxy->bIsCrouched = bCrouched;
				Proxy->OnRep_IsCrouched();
			}
			FRepMovement Movement = Proxy->GetReplicatedMovement();
			Movement.Location = ReadVector(Sample, TEXT("l"));
			const FVector R = ReadVector(Sample, TEXT("r"));
			Movement.Rotation = FRotator(R.X, R.Y, R.Z);
			Movement.LinearVelocity = ReadVector(Sample, TEXT("v"));
			Proxy->SetReplicatedMovement(Movement);
			double Time = 0, Mode = 0;
			Sample->TryGetNumberField(TEXT("t"), Time);
			Sample->TryGetNumberField(TEXT("mm"), Mode);
			// The setters are protected; the values are reflected UPROPERTYs (what replication writes).
			if (const FFloatProperty* Stamp = FindFProperty<FFloatProperty>(ACharacter::StaticClass(), TEXT("ReplicatedServerLastTransformUpdateTimeStamp")))
			{
				Stamp->SetPropertyValue_InContainer(Proxy, static_cast<float>(Time));
			}
			if (const FByteProperty* ModeProperty = FindFProperty<FByteProperty>(ACharacter::StaticClass(), TEXT("ReplicatedMovementMode")))
			{
				ModeProperty->SetPropertyValue_InContainer(Proxy, static_cast<uint8>(Mode));
			}
			Proxy->OnRep_ReplicatedMovement();
			++Feed.Applied;
		}
		LogAudio(Worlds);
		if (GRun.TrackFrom >= 0 && GRun.Frame >= GRun.TrackFrom && GRun.Frame <= GRun.TrackUntil)
		{
			for (int32 WorldIndex = 0; WorldIndex < Worlds.Num(); ++WorldIndex)
			{
				for (TActorIterator<ACharacter> It(Worlds[WorldIndex]); It; ++It)
				{
					const ACharacter* Character = *It;
					const USkeletalMeshComponent* Mesh = Character->GetMesh();
					const FVector L = Character->GetActorLocation();
					const FRotator O = Character->GetActorRotation();
					const FVector V = Character->GetVelocity();
					const FVector ML = Mesh ? Mesh->GetComponentLocation() : FVector::ZeroVector;
					const FRotator MO = Mesh ? Mesh->GetComponentRotation() : FRotator::ZeroRotator;
					TSharedRef<FJsonObject> T = MakeShared<FJsonObject>();
					T->SetNumberField(TEXT("f"), GRun.Frame);
					T->SetNumberField(TEXT("w"), WorldIndex);
					T->SetStringField(TEXT("a"), Character->GetName());
					T->SetStringField(TEXT("role"), StaticEnum<ENetRole>()->GetNameStringByValue(Character->GetLocalRole()));
					T->SetBoolField(TEXT("local"), Character->IsLocallyControlled());
					T->SetArrayField(TEXT("l"), Numbers({L.X, L.Y, L.Z}));
					T->SetArrayField(TEXT("r"), Numbers({O.Pitch, O.Yaw, O.Roll}));
					T->SetArrayField(TEXT("v"), Numbers({V.X, V.Y, V.Z}));
					T->SetArrayField(TEXT("ml"), Numbers({ML.X, ML.Y, ML.Z}));
					T->SetArrayField(TEXT("mr"), Numbers({MO.Pitch, MO.Yaw, MO.Roll}));
					// The controller's control rotation as bit patterns (view input): only look steps may change it; a change
					// without one means input reached the play session from outside the timeline.
					if (const APlayerController* Controller = Cast<APlayerController>(Character->GetController()))
					{
						const FRotator CR = Controller->GetControlRotation();
						T->SetStringField(TEXT("cr"), FString::Printf(TEXT("%016llx %016llx %016llx"), BitCast<uint64>(CR.Pitch), BitCast<uint64>(CR.Yaw), BitCast<uint64>(CR.Roll)));
					}
					if (Mesh)
					{
						// Whether the pose was evaluated: a mesh that was not rendered with a tick option above AlwaysTickPose
						// keeps last frame's curves (ALS applies its RotationYawSpeed curve every frame regardless).
						T->SetBoolField(TEXT("rr"), Mesh->bRecentlyRendered != 0);
						T->SetNumberField(TEXT("vt"), static_cast<int32>(Mesh->VisibilityBasedAnimTickOption));
					}
					if (GRun.bTrackExact && Mesh)
					{
						auto Hex = [](std::initializer_list<double> Values)
						{
							FString Bits;
							for (const double D : Values)
							{
								Bits += FString::Printf(TEXT("%016llx "), BitCast<uint64>(D));
							}
							return Bits.TrimEnd();
						};
						auto HashDoubles = [](const TArray<double>& Values)
						{
							return FString::Printf(TEXT("%016llx"), CityHash64(reinterpret_cast<const char*>(Values.GetData()), Values.Num() * sizeof(double)));
						};
						auto AppendTransform = [](TArray<double>& Out, const FTransform& X)
						{
							const FVector Tr = X.GetLocation();
							const FQuat Q = X.GetRotation();
							const FVector S = X.GetScale3D();
							Out.Append({Tr.X, Tr.Y, Tr.Z, Q.X, Q.Y, Q.Z, Q.W, S.X, S.Y, S.Z});
						};
						T->SetStringField(TEXT("xb"), Hex({L.X, L.Y, L.Z, O.Pitch, O.Yaw, O.Roll, V.X, V.Y, V.Z, ML.X, ML.Y, ML.Z, MO.Pitch, MO.Yaw, MO.Roll}));

						T->SetStringField(TEXT("wt"), Hex({Worlds[WorldIndex]->GetTimeSeconds(), static_cast<double>(Worlds[WorldIndex]->GetDeltaSeconds())}));
						TArray<double> Local;
						for (const FTransform& X : const_cast<USkeletalMeshComponent*>(Mesh)->GetBoneSpaceTransforms())  // read only; not const in 5.8
						{
							AppendTransform(Local, X);
						}
						T->SetStringField(TEXT("ph"), HashDoubles(Local));
						TArray<double> Space;
						for (const FTransform& X : Mesh->GetComponentSpaceTransforms())
						{
							AppendTransform(Space, X);
						}
						T->SetStringField(TEXT("cs"), HashDoubles(Space));
						if (const UAnimInstance* Anim = Mesh->GetAnimInstance())
						{
							TArray<TPair<FName, float>> Curves;
							for (const TPair<FName, float>& Curve : Anim->GetAnimationCurveList(EAnimCurveType::AttributeCurve))
							{
								Curves.Add(Curve);
							}
							Curves.Sort([](const TPair<FName, float>& A, const TPair<FName, float>& B) { return A.Key.LexicalLess(B.Key); });
							TArray<double> CurveValues;
							FString CurveNames;
							for (const TPair<FName, float>& Curve : Curves)
							{
								CurveNames += Curve.Key.ToString() + TEXT(",");
								CurveValues.Add(static_cast<double>(Curve.Value));
							}
							T->SetStringField(TEXT("ch"), HashDoubles(CurveValues) + FString::Printf(TEXT("/%08x"), GetTypeHash(CurveNames)));
							T->SetNumberField(TEXT("cn"), Curves.Num());
						}
						bool bSimulating = false;
						TArray<double> BodyValues;
						for (const FBodyInstance* Body : Mesh->Bodies)
						{
							if (Body && Body->IsValidBodyInstance())
							{
								bSimulating |= Body->IsInstanceSimulatingPhysics();
								AppendTransform(BodyValues, Body->GetUnrealWorldTransform());
								const FVector BV = Body->GetUnrealWorldVelocity();
								const FVector BW = Body->GetUnrealWorldAngularVelocityInRadians();
								BodyValues.Append({BV.X, BV.Y, BV.Z, BW.X, BW.Y, BW.Z});
							}
						}
						T->SetBoolField(TEXT("sim"), bSimulating);
						T->SetStringField(TEXT("bh"), HashDoubles(BodyValues));
						// Physics stepping as sampled here, before the next world tick: the play world's solver frame, whether the
						// mesh still holds a deferred kinematic update, the engine frame. Mesh collision state (physics contacts
						// only with QueryAndPhysics / PhysicsOnly), the simulating bodies, root motion, and the wall clock (not a
						// simulation quantity).
						{
							int32 SolverFrame = -1;
							if (FPhysScene* PhysScene = Worlds[WorldIndex]->GetPhysicsScene())
							{
								if (Chaos::FPhysicsSolver* Solver = PhysScene->GetSolver())
								{
									SolverFrame = Solver->GetCurrentFrame();
								}
							}
							T->SetStringField(TEXT("pk"), FString::Printf(TEXT("%d %d %llu"), SolverFrame,
								Mesh->DeferredKinematicUpdateIndex != INDEX_NONE ? 1 : 0, static_cast<unsigned long long>(GFrameCounter)));
							T->SetNumberField(TEXT("mce"), static_cast<int32>(Mesh->GetCollisionEnabled()));
							FString SimBodies;
							for (const FBodyInstance* Body : Mesh->Bodies)
							{
								if (Body && Body->IsValidBodyInstance() && Body->IsInstanceSimulatingPhysics())
								{
									SimBodies += (Body->BodySetup.IsValid() ? Body->BodySetup->BoneName.ToString() : TEXT("root")) + TEXT(",");
								}
							}
							T->SetStringField(TEXT("bsim"), SimBodies);
							FString RootMotion = TEXT("-");
							if (const UAnimInstance* RMAnim = Mesh->GetAnimInstance())
							{
								if (const FAnimMontageInstance* Montage = RMAnim->GetActiveMontageInstance())
								{
									// A dynamic montage (created at runtime from a sequence) has an auto-numbered transient name that
									// differs run to run: it is identified by its source animation instead.
									FString MontageName = TEXT("?");
									if (const UAnimMontage* Played = Montage->Montage)
									{
										MontageName = Played->GetName();
										if (Played->GetOutermost() == GetTransientPackage() && Played->SlotAnimTracks.Num() > 0 &&
											Played->SlotAnimTracks[0].AnimTrack.AnimSegments.Num() > 0)
										{
											const UAnimSequenceBase* Source = Played->SlotAnimTracks[0].AnimTrack.AnimSegments[0].GetAnimReference();
											MontageName = TEXT("dynamic:") + (Source ? Source->GetName() : FString(TEXT("?")));
										}
									}
									RootMotion = MontageName + TEXT(" ") + BitsHex({static_cast<double>(Montage->GetPosition())});
								}
							}
							if (const UCharacterMovementComponent* Movement = Character->GetCharacterMovement())
							{
								const FVector RMT = Movement->RootMotionParams.GetRootMotionTransform().GetTranslation();
								RootMotion += FString::Printf(TEXT(" | %d %d "), Movement->CurrentRootMotion.HasActiveRootMotionSources() ? 1 : 0,
									Movement->RootMotionParams.bHasRootMotion ? 1 : 0) + BitsHex({RMT.X, RMT.Y, RMT.Z});
							}
							T->SetStringField(TEXT("rm"), RootMotion);
							T->SetNumberField(TEXT("wc"), (FPlatformTime::Seconds() - GRun.StartWallTime) * 1000.0);
							if (GRun.bTrackSteps && WorldIndex == 0 && Character->IsLocallyControlled() && !GRun.StepMesh.IsValid())
							{
								GRun.StepMesh = const_cast<USkeletalMeshComponent*>(Mesh);
								if (FPhysScene* Scene = Worlds[0]->GetPhysicsScene())
								{
									GRun.StepScene = Scene;
									GRun.StepPreTick = Scene->OnPhysScenePreTick.AddStatic(&OnPhysicsStep);
								}
							}
						}
						if (GRun.bTrackBodies)
						{
							// Per body: transform, linear and angular velocity as bit patterns (which body and which value differ).
							TSharedRef<FJsonObject> PerBody = MakeShared<FJsonObject>();
							for (const FBodyInstance* Body : Mesh->Bodies)
							{
								if (Body && Body->IsValidBodyInstance())
								{
									const FTransform X = Body->GetUnrealWorldTransform();
									const FVector BV = Body->GetUnrealWorldVelocity();
									const FVector BW = Body->GetUnrealWorldAngularVelocityInRadians();
									PerBody->SetStringField(Body->BodySetup.IsValid() ? Body->BodySetup->BoneName.ToString() : TEXT("root"),
										Hex({X.GetLocation().X, X.GetLocation().Y, X.GetLocation().Z, X.GetRotation().X, X.GetRotation().Y,
											X.GetRotation().Z, X.GetRotation().W, BV.X, BV.Y, BV.Z, BW.X, BW.Y, BW.Z}));
								}
							}
							T->SetObjectField(TEXT("bodies"), PerBody);
						}
					}
					if (GRun.TrackProps.Num())
					{
						TSharedRef<FJsonObject> Props = MakeShared<FJsonObject>();
						for (const FString& Name : GRun.TrackProps)
						{
							Props->SetStringField(Name, ExportProperty(Character, Name));
						}
						T->SetObjectField(TEXT("p"), Props);
						T->SetNumberField(TEXT("mm"), Character->GetCharacterMovement() ? Character->GetCharacterMovement()->PackNetworkMovementMode() : 0);
						T->SetBoolField(TEXT("crouched"), Character->bIsCrouched != 0);
						T->SetNumberField(TEXT("t"), Worlds[WorldIndex]->GetTimeSeconds());
					}
					GRun.Track.Add(MakeShared<FJsonValueObject>(T));
				}
			}
		}
		if (++GRun.Frame > GRun.EndFrame)
		{
			Finish();
			return false;
		}
		return true;
	}
}

FALSBridgeResult UALSBridgeRuntimeToolset::StartPlaySession(const FString& MapPath, const FString& NetMode, int32 NumClients, bool bFixedTimeStep)
{
	FALSBridgeResult Result;
	if (!GEditor || GEditor->PlayWorld)
	{
		AddFail(Result, TEXT("No editor, or a play session is already running."));
		return Result;
	}
	FString Filename;
	if (!FPackageName::DoesPackageExist(PackageOf(MapPath), &Filename) || !UEditorLoadingAndSavingUtils::LoadMap(FPaths::ConvertRelativePathToFull(Filename)))
	{
		AddFail(Result, MapPath + TEXT(": map could not be opened."));
		return Result;
	}
	// The same starting state in every editor session: every animation asset of the content roots loaded and compiled,
	// and the map's deferred construction scripts run, before the play session duplicates the world. Without it the first
	// run after an editor launch evaluated animations whose compression had not completed on one side (head 0.27 cm off;
	// the same run in warmed-up editors matched to 3e-5 cm, 2026-10-01).
	int32 Preloaded = 0;
	{
		IAssetRegistry& Registry = FModuleManager::LoadModuleChecked<FAssetRegistryModule>("AssetRegistry").Get();
		FARFilter Filter;
		Filter.PackagePaths = {FName(TEXT("/ALS")), FName(TEXT("/Game"))};
		Filter.bRecursivePaths = true;
		Filter.ClassPaths.Add(UAnimationAsset::StaticClass()->GetClassPathName());
		Filter.bRecursiveClasses = true;
		TArray<FAssetData> Assets;
		Registry.GetAssets(Filter, Assets);
		for (const FAssetData& AssetData : Assets)
		{
			Preloaded += AssetData.GetAsset() ? 1 : 0;
		}
		FAssetCompilingManager::Get().FinishAllCompilation();
	}
	if (bFixedTimeStep)
	{
		FApp::SetUseFixedTimeStep(true);
		FApp::SetFixedDeltaTime(1.0 / 60.0);
		GFixedTimeStepSet = true;
	}
	ULevelEditorPlaySettings* Settings = NewObject<ULevelEditorPlaySettings>();
	Settings->SetPlayNetMode(NetMode == TEXT("ListenServer") ? EPlayNetMode::PIE_ListenServer : EPlayNetMode::PIE_Standalone);
	Settings->SetPlayNumberOfClients(FMath::Max(1, NumClients));
	Settings->SetRunUnderOneProcess(true);
	Settings->bLaunchSeparateServer = false;
	Settings->NewWindowWidth = 1280;
	Settings->NewWindowHeight = 720;
	if (GNetEmulation.bEnabled)
	{
		FLevelEditorPlayNetworkEmulationSettings& Emulation = Settings->NetworkEmulationSettings;
		Emulation.bIsNetworkEmulationEnabled = true;
		Emulation.EmulationTarget = GNetEmulation.Target == TEXT("Server") ? NetworkEmulationTarget::Server
			: GNetEmulation.Target == TEXT("Client") ? NetworkEmulationTarget::Client : NetworkEmulationTarget::Any;
		Emulation.CurrentProfile = TEXT("Custom");
		Emulation.OutPackets.MinLatency = GNetEmulation.MinLatency;
		Emulation.OutPackets.MaxLatency = GNetEmulation.MaxLatency;
		Emulation.OutPackets.PacketLossPercentage = GNetEmulation.Loss;
		Emulation.InPackets.MinLatency = 0;
		Emulation.InPackets.MaxLatency = 0;
		Emulation.InPackets.PacketLossPercentage = 0;
	}
	FRequestPlaySessionParams Params;
	Params.EditorPlaySettings = Settings;
	GEditor->RequestPlaySession(Params);
	TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
	Data->SetStringField(TEXT("map"), MapPath);
	Data->SetStringField(TEXT("net_mode"), NetMode);
	Data->SetBoolField(TEXT("fixed_time_step"), FApp::UseFixedTimeStep());
	Data->SetNumberField(TEXT("preloaded_animation_assets"), Preloaded);
	Data->SetBoolField(TEXT("net_emulation"), GNetEmulation.bEnabled);
	SetData(Result, Data);
	return Result;
}

FALSBridgeResult UALSBridgeRuntimeToolset::RunTimeline(const FString& TimelineFile, const FString& OutputFile)
{
	FALSBridgeResult Result;
	if (GRun.bRunning)
	{
		AddFail(Result, TEXT("A timeline is already running."));
		return Result;
	}
	const TSharedPtr<FJsonObject> Timeline = ReadJsonFile(Result, TimelineFile);
	if (!Timeline.IsValid())
	{
		return Result;
	}
	GRun = FTimelineRun();
	for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Timeline, TEXT("steps")))
	{
		GRun.Steps.Add(Value->AsObject());
	}
	double EndFrame = 0;
	Timeline->TryGetNumberField(TEXT("end_frame"), EndFrame);
	GRun.EndFrame = static_cast<int32>(EndFrame);
	double RngSeed = -1;
	Timeline->TryGetNumberField(TEXT("rng_seed"), RngSeed);
	GRun.RngSeed = static_cast<int64>(RngSeed);
	Timeline->TryGetBoolField(TEXT("count_world_ticks"), GRun.bCountWorldTicks);
	Timeline->TryGetBoolField(TEXT("allow_viewport_input"), GRun.bAllowViewportInput);
	GRun.bRenderReady = false;
	GRun.RenderStamps = 0;
	Timeline->TryGetBoolField(TEXT("render_ready"), GRun.bRenderReady);
	Timeline->TryGetBoolField(TEXT("game_thread_anim"), GRun.bGameThreadAnim);
	if (GRun.bGameThreadAnim)
	{
		IConsoleVariable* Var = IConsoleManager::Get().FindConsoleVariable(TEXT("a.ParallelAnimEvaluation"));
		if (Var)
		{
			GRun.PreviousParallelAnimEvaluation = Var->GetInt();
			Var->Set(0, ECVF_SetByConsole);
		}
		if (!Var || Var->GetInt() != 0)
		{
			GRun.PreviousParallelAnimEvaluation = -1;
			GRun.Issues.Add(TEXT("game_thread_anim: a.ParallelAnimEvaluation could not be set to 0"));
		}
	}
	Timeline->TryGetNumberField(TEXT("pace_hz"), GRun.PaceHz);
	GRun.OutputFile = OutputFile;
	GRun.bRunning = true;
	GRun.Ticker = FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateStatic(&Tick));
	return Result;
}

FALSBridgeResult UALSBridgeRuntimeToolset::GetTimelineStatus()
{
	FALSBridgeResult Result;
	TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
	Data->SetBoolField(TEXT("running"), GRun.bRunning);
	Data->SetBoolField(TEXT("done"), GRun.bDone);
	Data->SetNumberField(TEXT("frame"), GRun.Frame);
	Data->SetNumberField(TEXT("end_frame"), GRun.EndFrame);
	Data->SetNumberField(TEXT("issues"), GRun.Issues.Num());
	Data->SetNumberField(TEXT("play_worlds"), PlayWorlds().Num());
	SetData(Result, Data);
	return Result;
}

FALSBridgeResult UALSBridgeRuntimeToolset::StopPlaySession()
{
	FALSBridgeResult Result;
	if (GRun.bRunning)
	{
		FTSTicker::GetCoreTicker().RemoveTicker(GRun.Ticker);
		GRun.Issues.Add(TEXT("stopped before the end frame"));
		Finish();
	}
	if (GEditor && GEditor->PlayWorld)
	{
		GEditor->RequestEndPlayMap();
	}
	if (GFixedTimeStepSet)
	{
		FApp::SetUseFixedTimeStep(false);
		GFixedTimeStepSet = false;
	}
	return Result;
}

FALSBridgeResult UALSBridgeRuntimeToolset::SetNetworkEmulation(bool bEnabled, int32 MinLatencyMs, int32 MaxLatencyMs, int32 PacketLossPercent, const FString& Target)
{
	FALSBridgeResult Result;
	GNetEmulation.bEnabled = bEnabled;
	GNetEmulation.MinLatency = FMath::Clamp(MinLatencyMs, 0, 5000);
	GNetEmulation.MaxLatency = FMath::Clamp(FMath::Max(MinLatencyMs, MaxLatencyMs), 0, 5000);
	GNetEmulation.Loss = FMath::Clamp(PacketLossPercent, 0, 100);
	GNetEmulation.Target = Target.IsEmpty() ? TEXT("Any") : Target;
	TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
	Data->SetBoolField(TEXT("enabled"), GNetEmulation.bEnabled);
	Data->SetNumberField(TEXT("min_latency_ms"), GNetEmulation.MinLatency);
	Data->SetNumberField(TEXT("max_latency_ms"), GNetEmulation.MaxLatency);
	Data->SetNumberField(TEXT("loss_percent"), GNetEmulation.Loss);
	Data->SetStringField(TEXT("target"), GNetEmulation.Target);
	SetData(Result, Data);
	return Result;
}
