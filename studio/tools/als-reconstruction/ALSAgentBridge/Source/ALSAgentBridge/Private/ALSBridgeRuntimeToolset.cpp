#include "ALSBridgeRuntimeToolset.h"

#include "ALSBridgeUtils.h"
#include "Animation/AnimBlueprint.h"
#include "Animation/AnimInstance.h"
#include "Animation/AnimNode_StateMachine.h"
#include "Animation/SkeletalMeshActor.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/Engine.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "Misc/OutputDeviceNull.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

using namespace UE::ALSBridge;

namespace
{
	/** Owns a transient game world for the duration of a probe. */
	struct FProbeWorld
	{
		UWorld* World = nullptr;

		FProbeWorld()
		{
			World = UWorld::CreateWorld(EWorldType::Game, /*bInformEngineOfWorld*/ false, TEXT("ALSRProbeWorld"));
			FWorldContext& Context = GEngine->CreateNewWorldContext(EWorldType::Game);
			Context.SetCurrentWorld(World);
			World->InitializeActorsForPlay(FURL());
			World->BeginPlay();
		}

		~FProbeWorld()
		{
			if (World)
			{
				World->EndPlay(EEndPlayReason::Quit);
				GEngine->DestroyWorldContext(World);
				World->DestroyWorld(/*bInformEngineOfWorld*/ false);
			}
		}
	};

	FName CurrentState(UAnimInstance* Instance, FName Machine)
	{
		const FAnimNode_StateMachine* StateMachine = Instance ? Instance->GetStateMachineInstanceFromName(Machine) : nullptr;
		return StateMachine ? StateMachine->GetCurrentStateName() : NAME_None;
	}

	void TickOnce(USkeletalMeshComponent* Component, float DeltaSeconds)
	{
		Component->TickAnimation(DeltaSeconds, /*bNeedsValidRootMotion*/ false);
		Component->RefreshBoneTransforms();
	}
}

FALSBridgeResult UALSBridgeRuntimeToolset::ProbeAnimStateMachine(const FString& AnimBlueprint, const FString& SkeletalMesh, const FString& StateMachine, const FString& StepsJson)
{
	FALSBridgeResult Result;
	UAnimBlueprint* Blueprint = Cast<UAnimBlueprint>(LoadAssetByPath(AnimBlueprint));
	USkeletalMesh* Mesh = Cast<USkeletalMesh>(LoadAssetByPath(SkeletalMesh));
	if (!Blueprint || !Blueprint->GeneratedClass)
	{
		AddFail(Result, FString::Printf(TEXT("%s is not a compiled AnimBlueprint."), *AnimBlueprint));
		return Result;
	}
	if (!Mesh)
	{
		AddFail(Result, FString::Printf(TEXT("%s is not a skeletal mesh."), *SkeletalMesh));
		return Result;
	}
	TArray<TSharedPtr<FJsonValue>> Steps;
	const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(StepsJson);
	if (!FJsonSerializer::Deserialize(Reader, Steps))
	{
		AddFail(Result, TEXT("StepsJson is not a JSON array."));
		return Result;
	}

	FProbeWorld Probe;
	FActorSpawnParameters Params;
	Params.ObjectFlags |= RF_Transient;
	ASkeletalMeshActor* Actor = Probe.World->SpawnActor<ASkeletalMeshActor>(Params);
	USkeletalMeshComponent* Component = Actor ? Actor->GetSkeletalMeshComponent() : nullptr;
	if (!Component)
	{
		AddFail(Result, TEXT("Could not spawn a skeletal mesh actor in the probe world."));
		return Result;
	}
	Component->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
	Component->SetSkeletalMesh(Mesh);
	Component->SetAnimationMode(EAnimationMode::AnimationBlueprint);
	Component->SetAnimInstanceClass(Blueprint->GeneratedClass);
	UAnimInstance* Instance = Component->GetAnimInstance();
	if (!Instance)
	{
		AddFail(Result, TEXT("No anim instance after SetAnimInstanceClass (skeleton mismatch?)."));
		return Result;
	}

	const FName Machine(*StateMachine);
	TickOnce(Component, 0.f);
	TArray<TSharedPtr<FJsonValue>> Trace;
	auto Record = [&](const FString& What)
	{
		TSharedRef<FJsonObject> Entry = MakeShared<FJsonObject>();
		Entry->SetStringField(TEXT("after"), What);
		Entry->SetStringField(TEXT("state"), CurrentState(Instance, Machine).ToString());
		Trace.Add(MakeShared<FJsonValueObject>(Entry));
	};
	Record(TEXT("initialize"));
	if (!Instance->GetStateMachineInstanceFromName(Machine))
	{
		AddFail(Result, FString::Printf(TEXT("State machine '%s' not found in the running instance."), *StateMachine));
	}

	for (const TSharedPtr<FJsonValue>& StepValue : Steps)
	{
		const TSharedPtr<FJsonObject> Step = StepValue->AsObject();
		if (const TSharedPtr<FJsonObject> Set = GetObjectOrNull(Step, TEXT("set")))
		{
			for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : Set->Values)
			{
				FProperty* Property = FindFProperty<FProperty>(Instance->GetClass(), *Pair.Key);
				FOutputDeviceNull Null;
				if (!Property || !Property->ImportText_InContainer(*Pair.Value->AsString(), Instance, Instance, PPF_None, &Null))
				{
					AddFail(Result, FString::Printf(TEXT("Could not set %s = %s."), *Pair.Key, *Pair.Value->AsString()));
				}
			}
			Record(TEXT("set"));
		}
		double Seconds = 0.0;
		if (Step->TryGetNumberField(TEXT("tick"), Seconds))
		{
			int32 Count = 1;
			Step->TryGetNumberField(TEXT("count"), Count);
			for (int32 Index = 0; Index < Count; ++Index)
			{
				TickOnce(Component, static_cast<float>(Seconds));
			}
			Record(FString::Printf(TEXT("tick %gs x%d"), Seconds, Count));
		}
		FString Expected;
		if (Step->TryGetStringField(TEXT("expect_state"), Expected))
		{
			const FName Actual = CurrentState(Instance, Machine);
			if (Actual.ToString() != Expected)
			{
				AddFail(Result, FString::Printf(TEXT("Expected state %s, observed %s."), *Expected, *Actual.ToString()));
			}
			Record(TEXT("expect ") + Expected);
		}
	}

	TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
	Data->SetStringField(TEXT("anim_class"), Blueprint->GeneratedClass->GetPathName());
	Data->SetArrayField(TEXT("trace"), Trace);
	SetData(Result, Data);
	Actor->Destroy();
	return Result;
}
