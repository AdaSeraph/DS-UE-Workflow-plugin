// Verification probes for the deviation decisions of 2026-10-03 (D-7, D-10, D-11). Read-only with respect to assets:
// nothing here modifies, saves or dirties a package.

#include "ALSBridgeAssetToolset.h"

#include "ALSBridgeUtils.h"
#include "AssetCompilingManager.h"
#include "AudioDevice.h"
#include "Components/PrimitiveComponent.h"
#include "Components/SceneCaptureComponent2D.h"
#include "Components/SplineComponent.h"
#include "ContentStreaming.h"
#include "Dom/JsonObject.h"
#include "Editor.h"
#include "Engine/BlueprintGeneratedClass.h"
#include "Engine/Engine.h"
#include "Engine/SCS_Node.h"
#include "Engine/SimpleConstructionScript.h"
#include "Engine/Texture2D.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Engine/World.h"
#include "FileHelpers.h"
#include "HAL/IConsoleManager.h"
#include "EngineUtils.h"
#include "ImageUtils.h"
#include "Landscape.h"
#include "LandscapeComponent.h"
#include "LandscapeEdit.h"
#include "TextureResource.h"
#include "Kismet2/StructureEditorUtils.h"
#include "UserDefinedStructure/UserDefinedStructEditorData.h"
#include "MetasoundSource.h"
#include "Materials/MaterialInterface.h"
#include "Misc/Base64.h"
#include "Misc/FileHelper.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "Misc/SecureHash.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/MemoryReader.h"
#include "Serialization/MemoryWriter.h"
#include "Serialization/ObjectAndNameAsStringProxyArchive.h"
#include "Serialization/StructuredArchiveAdapters.h"
#include "ShaderCompiler.h"
#include "Sound/SoundGenerator.h"
#include "Sound/SoundWave.h"
#include "StructUtils/UserDefinedStruct.h"
#include "UObject/UObjectIterator.h"

using namespace UE::ALSBridge;

namespace ALSBridgeVerificationLocal
{
	FString DoubleBits(const double D)
	{
		return FString::Printf(TEXT("%016llx"), BitCast<uint64>(D));
	}

	/** Tagged serialization through a name/object-as-string proxy, so the bytes are portable between projects. */
	template <typename FnType>
	TArray<uint8> WriteTagged(FnType&& Fn)
	{
		TArray<uint8> Bytes;
		FMemoryWriter Writer(Bytes);
		FObjectAndNameAsStringProxyArchive Proxy(Writer, false);
		Fn(static_cast<FArchive&>(Proxy));
		return Bytes;
	}

	template <typename FnType>
	void ReadTagged(const TArray<uint8>& Bytes, FnType&& Fn)
	{
		FMemoryReader Reader(Bytes);
		FObjectAndNameAsStringProxyArchive Proxy(Reader, false);
		Fn(static_cast<FArchive&>(Proxy));
	}

	int32 CountGuid(const TArray<uint8>& Bytes, const FGuid& Guid)
	{
		uint8 Pattern[16];
		FMemory::Memcpy(Pattern, &Guid, 16);
		int32 Count = 0;
		for (int32 Index = 0; Index + 16 <= Bytes.Num(); ++Index)
		{
			Count += FMemory::Memcmp(Bytes.GetData() + Index, Pattern, 16) == 0 ? 1 : 0;
		}
		return Count;
	}

	bool UsesStruct(const FProperty* Property, const TSet<const UScriptStruct*>& Structs)
	{
		if (const FStructProperty* Struct = CastField<FStructProperty>(Property))
		{
			return Structs.Contains(Struct->Struct);
		}
		if (const FArrayProperty* Array = CastField<FArrayProperty>(Property))
		{
			return UsesStruct(Array->Inner, Structs);
		}
		if (const FSetProperty* Set = CastField<FSetProperty>(Property))
		{
			return UsesStruct(Set->ElementProp, Structs);
		}
		if (const FMapProperty* Map = CastField<FMapProperty>(Property))
		{
			return UsesStruct(Map->KeyProp, Structs) || UsesStruct(Map->ValueProp, Structs);
		}
		return false;
	}

	FString ExportValue(const FProperty* Property, const void* Value)
	{
		FString Text;
		Property->ExportTextItem_Direct(Text, Value, nullptr, nullptr, PPF_None);
		return Text;
	}

	FString Sha1Hex(const uint8* Data, uint64 Size)
	{
		FSHAHash Hash;
		FSHA1::HashBuffer(Data, Size, Hash.Hash);
		return Hash.ToString().ToLower();
	}

	bool WriteJson(FALSBridgeResult& Result, const TSharedRef<FJsonObject>& Json, const FString& File)
	{
		FString Text;
		const TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&Text);
		FJsonSerializer::Serialize(Json, Writer);
		if (!FFileHelper::SaveStringToFile(Text, *File, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM))
		{
			AddFail(Result, TEXT("could not write ") + File);
			return false;
		}
		return true;
	}
}

using namespace ALSBridgeVerificationLocal;

FALSBridgeResult UALSBridgeAssetToolset::ProbeEngineStamps(const TArray<FString>& SplineOwners, const TArray<FString>& StructPaths,
	const FString& DataOwner, const FString& ForeignFile, const FString& OutputFile)
{
	FALSBridgeResult Result;
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	const TSharedPtr<FJsonObject> Foreign = ForeignFile.IsEmpty() ? nullptr : ReadJsonFile(Result, ForeignFile);

	// --- Splines (LastAuthority) ---
	TArray<TSharedPtr<FJsonValue>> Splines;
	const FProperty* LastAuthority = FindFProperty<FProperty>(USplineComponent::StaticClass(), TEXT("LastAuthority"));
	Out->SetStringField(TEXT("last_authority_property_flags"), LastAuthority ? FString::Printf(TEXT("%016llx"), static_cast<uint64>(LastAuthority->PropertyFlags)) : TEXT("<none>"));
	for (const FString& Path : SplineOwners)
	{
		const UBlueprint* Blueprint = LoadObject<UBlueprint>(nullptr, *Path);
		const UBlueprintGeneratedClass* Class = Blueprint ? Cast<UBlueprintGeneratedClass>(Blueprint->GeneratedClass) : nullptr;
		if (!Class || !Class->SimpleConstructionScript)
		{
			AddFail(Result, Path + TEXT(": not a Blueprint with a construction script."));
			continue;
		}
		for (const USCS_Node* Node : Class->SimpleConstructionScript->GetAllNodes())
		{
			const USplineComponent* Spline = Node ? Cast<USplineComponent>(Node->ComponentTemplate) : nullptr;
			if (!Spline)
			{
				continue;
			}
			TSharedRef<FJsonObject> S = MakeShared<FJsonObject>();
			S->SetStringField(TEXT("owner"), FPackageName::GetShortName(PackageOf(Path)));
			S->SetStringField(TEXT("component"), Node->GetVariableName().ToString());
			S->SetStringField(TEXT("LastAuthority"), LastAuthority ? ExportValue(LastAuthority, LastAuthority->ContainerPtrToValuePtr<void>(Spline)) : TEXT("<no property>"));
			S->SetNumberField(TEXT("points"), Spline->GetNumberOfSplinePoints());
			const float Length = Spline->GetSplineLength();
			S->SetStringField(TEXT("length_bits"), DoubleBits(Length));
			TArray<TSharedPtr<FJsonValue>> Samples;
			for (int32 Index = 0; Index <= 32; ++Index)
			{
				const float Distance = Length * Index / 32.0f;
				const FVector L = Spline->GetLocationAtDistanceAlongSpline(Distance, ESplineCoordinateSpace::Local);
				const FRotator R = Spline->GetRotationAtDistanceAlongSpline(Distance, ESplineCoordinateSpace::Local);
				Samples.Add(MakeShared<FJsonValueString>(FString::Join(TArray<FString>{DoubleBits(L.X), DoubleBits(L.Y), DoubleBits(L.Z),
					DoubleBits(R.Pitch), DoubleBits(R.Yaw), DoubleBits(R.Roll)}, TEXT(" "))));
			}
			S->SetArrayField(TEXT("samples"), Samples);
			Splines.Add(MakeShared<FJsonValueObject>(S));
		}
	}
	Out->SetArrayField(TEXT("splines"), Splines);

	// --- User-defined structs (PropertyIDs) ---
	TSharedRef<FJsonObject> Structs = MakeShared<FJsonObject>();
	TSet<const UScriptStruct*> StructSet;
	const TSharedPtr<FJsonObject> ForeignStructs = Foreign.IsValid() ? GetObjectOrNull(Foreign, TEXT("structs")) : nullptr;
	for (const FString& Path : StructPaths)
	{
		UUserDefinedStruct* Struct = LoadObject<UUserDefinedStruct>(nullptr, *Path);
		if (!Struct)
		{
			AddFail(Result, Path + TEXT(": not a user-defined struct."));
			continue;
		}
		StructSet.Add(Struct);
		const FString Key = FPackageName::GetShortName(PackageOf(Path));
		TSharedRef<FJsonObject> E = MakeShared<FJsonObject>();
		E->SetBoolField(TEXT("property_guids_available"), Struct->ArePropertyGuidsAvailable());
		TArray<TSharedPtr<FJsonValue>> Members;
		TArray<FGuid> MemberGuids;
		for (const FStructVariableDescription& Var : FStructureEditorUtils::GetVarDesc(Struct))
		{
			TSharedRef<FJsonObject> M = MakeShared<FJsonObject>();
			const FProperty* Property = FStructureEditorUtils::GetPropertyByGuid(Struct, Var.VarGuid);
			M->SetStringField(TEXT("var_name"), Var.VarName.ToString());
			M->SetStringField(TEXT("var_guid"), Var.VarGuid.ToString());
			M->SetStringField(TEXT("property"), Property ? Property->GetName() : TEXT("<none>"));
			M->SetStringField(TEXT("name_from_guid"), Struct->FindPropertyNameFromGuid(Var.VarGuid).ToString());
			M->SetStringField(TEXT("guid_from_name"), Struct->FindPropertyGuidFromName(Var.VarName).ToString());
			Members.Add(MakeShared<FJsonValueObject>(M));
			MemberGuids.Add(Var.VarGuid);
		}
		E->SetArrayField(TEXT("members"), Members);

		TArray<uint8> Value, Back;
		Value.SetNumZeroed(Struct->GetStructureSize());
		Back.SetNumZeroed(Struct->GetStructureSize());
		Struct->InitializeStruct(Value.GetData());
		Struct->InitializeStruct(Back.GetData());
		const TArray<uint8> Bytes = WriteTagged([&](FArchive& Ar) { Struct->SerializeItem(Ar, Value.GetData(), nullptr); });
		ReadTagged(Bytes, [&](FArchive& Ar) { Struct->SerializeItem(Ar, Back.GetData(), nullptr); });
		E->SetStringField(TEXT("bytes"), FBase64::Encode(Bytes));
		E->SetNumberField(TEXT("byte_count"), Bytes.Num());
		int32 GuidsInBytes = 0;
		for (const FGuid& Guid : MemberGuids)
		{
			GuidsInBytes += CountGuid(Bytes, Guid);
		}
		E->SetNumberField(TEXT("member_guids_in_bytes"), GuidsInBytes);
		E->SetBoolField(TEXT("round_trip_equal"), Struct->CompareScriptStruct(Value.GetData(), Back.GetData(), PPF_None));
		{
			FString Text;
			Struct->ExportText(Text, Value.GetData(), nullptr, nullptr, PPF_None, nullptr);
			E->SetStringField(TEXT("default_text"), Text);
		}
		if (const TSharedPtr<FJsonObject> F = ForeignStructs.IsValid() ? GetObjectOrNull(ForeignStructs, Key) : nullptr)
		{
			TArray<uint8> ForeignBytes, Loaded;
			FBase64::Decode(GetStringOr(F, TEXT("bytes")), ForeignBytes);
			Loaded.SetNumZeroed(Struct->GetStructureSize());
			Struct->InitializeStruct(Loaded.GetData());
			ReadTagged(ForeignBytes, [&](FArchive& Ar) { Struct->SerializeItem(Ar, Loaded.GetData(), nullptr); });
			E->SetBoolField(TEXT("foreign_equal"), Struct->CompareScriptStruct(Value.GetData(), Loaded.GetData(), PPF_None));
			Struct->DestroyStruct(Loaded.GetData());
		}
		Struct->DestroyStruct(Value.GetData());
		Struct->DestroyStruct(Back.GetData());
		Structs->SetObjectField(Key, E);
	}
	Out->SetObjectField(TEXT("structs"), Structs);

	// --- Real data that uses the structs (DataOwner's class defaults) ---
	TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
	const TSharedPtr<FJsonObject> ForeignData = Foreign.IsValid() ? GetObjectOrNull(Foreign, TEXT("data")) : nullptr;
	if (!DataOwner.IsEmpty())
	{
		const UBlueprint* Owner = LoadObject<UBlueprint>(nullptr, *DataOwner);
		UClass* Class = Owner ? Owner->GeneratedClass.Get() : nullptr;
		UObject* CDO = Class ? Class->GetDefaultObject() : nullptr;
		if (!CDO)
		{
			AddFail(Result, DataOwner + TEXT(": no generated class."));
		}
		for (TFieldIterator<FProperty> It(Class, EFieldIteratorFlags::ExcludeSuper); CDO && It; ++It)
		{
			const FProperty* Property = *It;
			if (!UsesStruct(Property, StructSet))
			{
				continue;
			}
			void* ValuePtr = Property->ContainerPtrToValuePtr<void>(CDO);
			TArray<uint8> Back;
			Back.SetNumZeroed(Property->GetElementSize());
			Property->InitializeValue(Back.GetData());
			const TArray<uint8> Bytes = WriteTagged([&](FArchive& Ar)
			{
				FStructuredArchiveFromArchive Adapter(Ar);
				Property->SerializeItem(Adapter.GetSlot(), ValuePtr, nullptr);
			});
			ReadTagged(Bytes, [&](FArchive& Ar)
			{
				FStructuredArchiveFromArchive Adapter(Ar);
				Property->SerializeItem(Adapter.GetSlot(), Back.GetData(), nullptr);
			});
			TSharedRef<FJsonObject> E = MakeShared<FJsonObject>();
			E->SetStringField(TEXT("type"), Property->GetCPPType());
			E->SetStringField(TEXT("bytes"), FBase64::Encode(Bytes));
			E->SetNumberField(TEXT("byte_count"), Bytes.Num());
			E->SetBoolField(TEXT("round_trip_equal"), Property->Identical(ValuePtr, Back.GetData(), PPF_None));
			E->SetNumberField(TEXT("value_text_length"), ExportValue(Property, ValuePtr).Len());
			if (const TSharedPtr<FJsonObject> F = ForeignData.IsValid() ? GetObjectOrNull(ForeignData, Property->GetName()) : nullptr)
			{
				TArray<uint8> ForeignBytes, Loaded;
				FBase64::Decode(GetStringOr(F, TEXT("bytes")), ForeignBytes);
				Loaded.SetNumZeroed(Property->GetElementSize());
				Property->InitializeValue(Loaded.GetData());
				ReadTagged(ForeignBytes, [&](FArchive& Ar)
				{
					FStructuredArchiveFromArchive Adapter(Ar);
					Property->SerializeItem(Adapter.GetSlot(), Loaded.GetData(), nullptr);
				});
				E->SetBoolField(TEXT("foreign_equal"), Property->Identical(ValuePtr, Loaded.GetData(), PPF_None));
				Property->DestroyValue(Loaded.GetData());
			}
			Property->DestroyValue(Back.GetData());
			Data->SetObjectField(Property->GetName(), E);
		}
	}
	Out->SetObjectField(TEXT("data"), Data);

	if (!WriteJson(Result, Out, OutputFile))
	{
		return Result;
	}
	TSharedRef<FJsonObject> Summary = MakeShared<FJsonObject>();
	Summary->SetStringField(TEXT("file"), OutputFile);
	Summary->SetNumberField(TEXT("splines"), Splines.Num());
	Summary->SetNumberField(TEXT("structs"), Structs->Values.Num());
	Summary->SetNumberField(TEXT("data"), Data->Values.Num());
	SetData(Result, Summary);
	return Result;
}

FALSBridgeResult UALSBridgeAssetToolset::ExportSoundWavePCM(const TArray<FString>& AssetPaths, const FString& OutputDir)
{
	FALSBridgeResult Result;
	TArray<TSharedPtr<FJsonValue>> Rows;
	for (const FString& Path : AssetPaths)
	{
		const USoundWave* Wave = LoadObject<USoundWave>(nullptr, *Path);
		TArray<uint8> Pcm;
		uint32 SampleRate = 0;
		uint16 Channels = 0;
		if (!Wave || !Wave->GetImportedSoundWaveData(Pcm, SampleRate, Channels))
		{
			AddFail(Result, Path + TEXT(": no imported PCM data."));
			continue;
		}
		const FString Name = FPackageName::GetShortName(PackageOf(Path));
		const FString File = OutputDir / Name + TEXT(".pcm16");
		FFileHelper::SaveArrayToFile(Pcm, *File);
		TSharedRef<FJsonObject> Row = MakeShared<FJsonObject>();
		Row->SetStringField(TEXT("asset"), Name);
		Row->SetStringField(TEXT("file"), File);
		Row->SetNumberField(TEXT("sample_rate"), SampleRate);
		Row->SetNumberField(TEXT("channels"), Channels);
		Row->SetNumberField(TEXT("bytes"), Pcm.Num());
		Rows.Add(MakeShared<FJsonValueObject>(Row));
	}
	TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
	Data->SetArrayField(TEXT("waves"), Rows);
	WriteJson(Result, Data, OutputDir / TEXT("waves.json"));
	SetData(Result, Data);
	return Result;
}

FALSBridgeResult UALSBridgeAssetToolset::RenderMetaSound(const FString& AssetPath, const FString& IntParameterName, int32 IntParameterValue,
	int32 Renders, float MaxSeconds, const FString& OutputDir)
{
	FALSBridgeResult Result;
	UMetaSoundSource* Source = LoadObject<UMetaSoundSource>(nullptr, *AssetPath);
	FAudioDevice* Device = GEngine ? GEngine->GetMainAudioDeviceRaw() : nullptr;
	if (!Source || !Device)
	{
		AddFail(Result, AssetPath + TEXT(": no MetaSound source or no audio device."));
		return Result;
	}
	Source->InitResources();
	constexpr int32 NumChannels = 2;
	constexpr int32 BlockFrames = 256;
	TArray<TSharedPtr<FJsonValue>> Rows;
	for (int32 Render = 0; Render < Renders; ++Render)
	{
		FSoundGeneratorInitParams Params;
		Params.AudioDeviceID = Device->DeviceID;
		Params.SampleRate = Device->GetSampleRate();
		Params.AudioMixerNumOutputFrames = Device->GetBufferLength();
		Params.NumChannels = NumChannels;
		Params.NumFramesPerCallback = BlockFrames;
		Params.InstanceID = 0x41530000ull + Render;
		Params.GraphName = Source->GetName();
		TArray<FAudioParameter> Defaults;
		if (!IntParameterName.IsEmpty())
		{
			Defaults.Add(FAudioParameter(FName(*IntParameterName), IntParameterValue));
		}
		ISoundGeneratorPtr Generator = Source->CreateSoundGenerator(Params, MoveTemp(Defaults));
		if (!Generator.IsValid())
		{
			AddFail(Result, TEXT("CreateSoundGenerator returned no generator."));
			break;
		}
		Generator->OnBeginGenerate();
		TArray<float> Samples;
		TArray<float> Block;
		Block.SetNumZeroed(BlockFrames * NumChannels);
		const int32 MaxFrames = FMath::CeilToInt(MaxSeconds * Params.SampleRate);
		int32 Frames = 0;
		while (Frames < MaxFrames && !Generator->IsFinished())
		{
			Generator->GetNextBuffer(Block.GetData(), Block.Num(), true);
			Samples.Append(Block);
			Frames += BlockFrames;
		}
		const bool bFinished = Generator->IsFinished();
		Generator->OnEndGenerate();
		const FString File = OutputDir / FString::Printf(TEXT("render_%s_%d_%03d.f32"), *IntParameterName, IntParameterValue, Render);
		FFileHelper::SaveArrayToFile(TArrayView<const uint8>(reinterpret_cast<const uint8*>(Samples.GetData()), Samples.Num() * sizeof(float)), *File);
		TSharedRef<FJsonObject> Row = MakeShared<FJsonObject>();
		Row->SetStringField(TEXT("file"), File);
		Row->SetNumberField(TEXT("frames"), Frames);
		Row->SetBoolField(TEXT("finished"), bFinished);
		Rows.Add(MakeShared<FJsonValueObject>(Row));
	}
	TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
	Data->SetStringField(TEXT("asset"), AssetPath);
	Data->SetNumberField(TEXT("sample_rate"), Device->GetSampleRate());
	Data->SetNumberField(TEXT("channels"), NumChannels);
	Data->SetArrayField(TEXT("renders"), Rows);
	WriteJson(Result, Data, OutputDir / FString::Printf(TEXT("renders_%s_%d.json"), *IntParameterName, IntParameterValue));
	SetData(Result, Data);
	return Result;
}

FALSBridgeResult UALSBridgeAssetToolset::CaptureView(const FString& LevelPath, const FVector& Location, const FRotator& Rotation, float FOVDegrees,
	int32 Width, int32 Height, int32 WarmupCaptures, bool bDirectLightOnly, int32 ForcedLOD, const FString& ShowFlags, bool bRecaptureSky, const FString& OutputBase)
{
	FALSBridgeResult Result;
	UWorld* World = GEditor ? GEditor->GetEditorWorldContext().World() : nullptr;
	if (!World || World->GetOutermost()->GetName() != PackageOf(LevelPath))
	{
		FString Filename;
		if (!FPackageName::DoesPackageExist(PackageOf(LevelPath), &Filename) || !UEditorLoadingAndSavingUtils::LoadMap(FPaths::ConvertRelativePathToFull(Filename)))
		{
			AddFail(Result, LevelPath + TEXT(": could not load the level into the editor world."));
			return Result;
		}
		World = GEditor->GetEditorWorldContext().World();
	}
	// A transient capture component registered with the editor world (no actor is spawned, no package is dirtied).
	UTextureRenderTarget2D* Target = NewObject<UTextureRenderTarget2D>(GetTransientPackage());
	Target->RenderTargetFormat = RTF_RGBA32f;
	Target->ClearColor = FLinearColor::Black;
	Target->bAutoGenerateMips = false;
	Target->InitAutoFormat(Width, Height);
	Target->UpdateResourceImmediate(true);
	USceneCaptureComponent2D* Capture = NewObject<USceneCaptureComponent2D>(GetTransientPackage());
	Capture->TextureTarget = Target;
	Capture->CaptureSource = SCS_SceneColorHDR;
	Capture->FOVAngle = FOVDegrees;
	Capture->bCaptureEveryFrame = false;
	Capture->bCaptureOnMovement = false;
	Capture->bAlwaysPersistRenderingState = true;
	// Show flags go through ShowFlagSettings: USceneCaptureComponent::OnRegister (UpdateShowFlags) resets ShowFlags to the
	// archetype's and applies only ShowFlagSettings, so flags set directly before registration are discarded (found
	// 2026-10-03: earlier captures of this tool ran with default show flags). After registration every requested flag
	// is read back; one not in effect is a FAIL.
	// Deterministic, non-temporal image: no temporal AA, motion blur, eye adaptation or screen-space / global
	// illumination history; manual exposure. bDirectLightOnly: also no sky light (its captured cubemap is editor-state
	// dependent), atmosphere, fog or clouds. ShowFlags: extra flags for diagnosis, "Name=0,Name=1".
	TArray<TPair<FString, bool>> Wanted = {{TEXT("TemporalAA"), false}, {TEXT("MotionBlur"), false}, {TEXT("EyeAdaptation"), false},
		{TEXT("Bloom"), false}, {TEXT("ScreenSpaceReflections"), false}, {TEXT("AmbientOcclusion"), false},
		{TEXT("GlobalIllumination"), false}, {TEXT("LumenGlobalIllumination"), false}, {TEXT("LumenReflections"), false}};
	if (bDirectLightOnly)
	{
		Wanted.Append({{TEXT("SkyLighting"), false}, {TEXT("Atmosphere"), false}, {TEXT("Fog"), false}, {TEXT("VolumetricFog"), false},
			{TEXT("Cloud"), false}});
	}
	TArray<FString> FlagItems;
	ShowFlags.ParseIntoArray(FlagItems, TEXT(","), true);
	for (const FString& Item : FlagItems)
	{
		FString FlagName, FlagValue;
		Item.TrimStartAndEnd().Split(TEXT("="), &FlagName, &FlagValue);
		// A later entry for the same flag overrides an earlier one (ShowFlags over the bDirectLightOnly defaults).
		const FString Key = FlagName.TrimStartAndEnd();
		Wanted.RemoveAll([&Key](const TPair<FString, bool>& Existing) { return Existing.Key == Key; });
		Wanted.Add({Key, FlagValue.TrimStartAndEnd() != TEXT("0")});
	}
	TArray<FEngineShowFlagsSetting> Settings;
	for (const TPair<FString, bool>& Flag : Wanted)
	{
		if (FEngineShowFlags::FindIndexByName(*Flag.Key) == INDEX_NONE)
		{
			AddFail(Result, TEXT("unknown show flag: ") + Flag.Key);
			Capture->MarkAsGarbage();
			return Result;
		}
		FEngineShowFlagsSetting Setting;
		Setting.ShowFlagName = Flag.Key;
		Setting.Enabled = Flag.Value;
		Settings.Add(Setting);
	}
	Capture->SetShowFlagSettings(Settings);
	// ForcedLOD >= 0: meshes and the landscape render at that LOD (the landscape samples heightmap mip LOD;
	// LandscapeRender.cpp GetViewLodOverride reads r.ForceLOD, clamped to the landscape's last LOD). The console
	// variable is restored after the capture.
	IConsoleVariable* ForceLODVar = IConsoleManager::Get().FindConsoleVariable(TEXT("r.ForceLOD"));
	const int32 PreviousForceLOD = ForceLODVar ? ForceLODVar->GetInt() : -1;
	if (ForcedLOD >= 0 && ForceLODVar)
	{
		ForceLODVar->Set(ForcedLOD, ECVF_SetByCode);
	}
	Capture->PostProcessSettings.bOverride_AutoExposureMethod = true;
	Capture->PostProcessSettings.AutoExposureMethod = AEM_Manual;
	Capture->PostProcessSettings.bOverride_AutoExposureBias = true;
	Capture->PostProcessSettings.AutoExposureBias = 0.0f;
	Capture->SetWorldLocationAndRotation(Location, Rotation);
	Capture->RegisterComponentWithWorld(World);
	TArray<TSharedPtr<FJsonValue>> FlagsInEffect;
	for (const TPair<FString, bool>& Flag : Wanted)
	{
		const bool bValue = Capture->ShowFlags.GetSingleFlag(FEngineShowFlags::FindIndexByName(*Flag.Key));
		if (bValue != Flag.Value)
		{
			AddFail(Result, FString::Printf(TEXT("show flag %s is %d after registration, %d requested."), *Flag.Key, bValue, Flag.Value));
		}
		FlagsInEffect.Add(MakeShared<FJsonValueString>(FString::Printf(TEXT("%s=%d"), *Flag.Key, bValue)));
	}
	if (Result.Status == TEXT("FAIL"))
	{
		Capture->UnregisterComponent();
		Capture->MarkAsGarbage();
		return Result;
	}
	// What the image depends on is finished first: asset and shader compilation (a material still compiling renders
	// with the default material), and texture streaming for this view (mip levels).
	FAssetCompilingManager::Get().FinishAllCompilation();
	if (GShaderCompilingManager)
	{
		GShaderCompilingManager->FinishAllCompilation();
	}
	// Every texture the level's primitives render with (their materials' textures, and the landscape heightmaps) is
	// forced fully resident before the capture, and a texture not fully streamed in afterwards is a FAIL. Found
	// 2026-10-03: right after an editor started, a close view's landscape textures could still be at a lower mip while
	// the streaming manager reported nothing in flight; those captures were repeatable but incomplete.
	TSet<UTexture2D*> ForcedResident;
	for (TObjectIterator<UPrimitiveComponent> It; It; ++It)
	{
		UPrimitiveComponent* Primitive = *It;
		if (!IsValid(Primitive) || Primitive->GetWorld() != World || !Primitive->IsRegistered())
		{
			continue;
		}
		TArray<UMaterialInterface*> Materials;
		Primitive->GetUsedMaterials(Materials);
		for (const UMaterialInterface* Material : Materials)
		{
			TArray<UTexture*> Textures;
			if (Material)
			{
				Material->GetUsedTextures(Textures);
			}
			for (UTexture* Texture : Textures)
			{
				if (UTexture2D* Texture2D = Cast<UTexture2D>(Texture))
				{
					ForcedResident.Add(Texture2D);
				}
			}
		}
		if (const ULandscapeComponent* LandscapeComponent = Cast<ULandscapeComponent>(Primitive))
		{
			if (UTexture2D* Heightmap = LandscapeComponent->GetHeightmap(false))
			{
				ForcedResident.Add(Heightmap);
			}
		}
	}
	for (UTexture2D* Texture : ForcedResident)
	{
		Texture->SetForceMipLevelsToBeResident(60.0f);
	}
	IStreamingManager::Get().AddViewInformation(Location, Width, Width / FMath::Tan(FMath::DegreesToRadians(FOVDegrees * 0.5f)));
	const int32 StreamingInFlight = IStreamingManager::Get().StreamAllResources(30.0f);
	FlushRenderingCommands();
	TArray<TSharedPtr<FJsonValue>> NotResident;
	for (UTexture2D* Texture : ForcedResident)
	{
		if (!Texture->IsFullyStreamedIn())
		{
			NotResident.Add(MakeShared<FJsonValueString>(FString::Printf(TEXT("%s (%d of %d mips)"), *Texture->GetPathName(),
				Texture->GetNumResidentMips(), Texture->GetNumMips())));
		}
	}
	if (NotResident.Num() > 0)
	{
		AddFail(Result, FString::Printf(TEXT("%d texture(s) not fully streamed in after 30 s; the capture would not show full resolution."), NotResident.Num()));
	}
	if (bRecaptureSky)
	{
		// The editor's own "recapture" (sky light details, reflection capture build): a captured-scene sky light takes its
		// cubemap when the level loads, from the scene as it is then; recapturing after compilation and streaming makes
		// the sky lighting independent of load timing.
		World->UpdateAllSkyCaptures();
		FlushRenderingCommands();
	}
	// Each capture advances the capture's view state (frame index: temporal noise of shadow filtering and dithering), so
	// consecutive captures of one component differ by design; a fresh component with the same warm-up sequence gives
	// the same image on every call. Repeatability is therefore checked across calls by the caller (d10_render_effect).
	for (int32 Index = 0; Index < FMath::Max(1, WarmupCaptures + 1); ++Index)
	{
		Capture->CaptureScene();
	}
	FlushRenderingCommands();
	TArray<FLinearColor> Pixels;
	FTextureRenderTargetResource* Resource = Target->GameThread_GetRenderTargetResource();
	const bool bRead = Resource && Resource->ReadLinearColorPixels(Pixels);
	Capture->UnregisterComponent();
	Capture->MarkAsGarbage();
	if (ForcedLOD >= 0 && ForceLODVar)
	{
		ForceLODVar->Set(PreviousForceLOD, ECVF_SetByCode);
		FlushRenderingCommands();
	}
	if (!bRead || Pixels.Num() != Width * Height)
	{
		AddFail(Result, TEXT("render target readback failed."));
		return Result;
	}
	FFileHelper::SaveArrayToFile(TArrayView<const uint8>(reinterpret_cast<const uint8*>(Pixels.GetData()), Pixels.Num() * sizeof(FLinearColor)), *(OutputBase + TEXT(".rgba32f")));
	TArray<FColor> Preview;
	Preview.Reserve(Pixels.Num());
	for (const FLinearColor& Pixel : Pixels)
	{
		Preview.Add(Pixel.ToFColor(true));
	}
	TArray64<uint8> Png;
	FImageUtils::PNGCompressImageArray(Width, Height, Preview, Png);
	FFileHelper::SaveArrayToFile(Png, *(OutputBase + TEXT(".png")));
	TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
	Data->SetStringField(TEXT("raw"), OutputBase + TEXT(".rgba32f"));
	Data->SetStringField(TEXT("png"), OutputBase + TEXT(".png"));
	Data->SetNumberField(TEXT("width"), Width);
	Data->SetNumberField(TEXT("height"), Height);
	Data->SetStringField(TEXT("world"), World->GetOutermost()->GetName());
	Data->SetNumberField(TEXT("streaming_requests_in_flight"), StreamingInFlight);
	Data->SetNumberField(TEXT("textures_forced_resident"), ForcedResident.Num());
	Data->SetArrayField(TEXT("textures_not_fully_resident"), NotResident);
	Data->SetNumberField(TEXT("forced_lod"), ForcedLOD);
	Data->SetStringField(TEXT("show_flags"), ShowFlags);
	Data->SetArrayField(TEXT("show_flags_in_effect"), FlagsInEffect);
	Data->SetBoolField(TEXT("sky_recaptured"), bRecaptureSky);
	SetData(Result, Data);
	return Result;
}

FALSBridgeResult UALSBridgeAssetToolset::ExportLandscapeHeightmapData(const FString& LevelPath, bool bForceRebuildPlatformData, const FString& OutputFile)
{
	FALSBridgeResult Result;
	UWorld* World = GEditor ? GEditor->GetEditorWorldContext().World() : nullptr;
	if (!World || World->GetOutermost()->GetName() != PackageOf(LevelPath))
	{
		FString Filename;
		if (!FPackageName::DoesPackageExist(PackageOf(LevelPath), &Filename) || !UEditorLoadingAndSavingUtils::LoadMap(FPaths::ConvertRelativePathToFull(Filename)))
		{
			AddFail(Result, LevelPath + TEXT(": could not load the level into the editor world."));
			return Result;
		}
		World = GEditor->GetEditorWorldContext().World();
	}
	FAssetCompilingManager::Get().FinishAllCompilation();
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	TArray<TSharedPtr<FJsonValue>> Landscapes;
	for (TActorIterator<ALandscape> It(World); It; ++It)
	{
		TSharedRef<FJsonObject> L = MakeShared<FJsonObject>();
		L->SetStringField(TEXT("name"), It->GetName());
		L->SetBoolField(TEXT("up_to_date"), It->IsUpToDate());
		TSharedRef<FJsonObject> Roles = MakeShared<FJsonObject>();
		TSet<UTexture2D*> Done;
		auto Describe = [&](UTexture2D* Texture, const FString& Role)
		{
			if (!Texture || Done.Contains(Texture) || Roles->HasField(Role))
			{
				return;
			}
			Done.Add(Texture);
			TSharedRef<FJsonObject> T = MakeShared<FJsonObject>();
			T->SetStringField(TEXT("texture"), Texture->GetName());
			// Source mips (what the package stores).
			TArray<TArray64<uint8>> SourceMips;
			TArray<TSharedPtr<FJsonValue>> SourceRows;
			for (int32 Mip = 0; Mip < Texture->Source.GetNumMips(); ++Mip)
			{
				TArray64<uint8>& Bytes = SourceMips.AddDefaulted_GetRef();
				Texture->Source.GetMipData(Bytes, Mip);
				TSharedRef<FJsonObject> M = MakeShared<FJsonObject>();
				M->SetNumberField(TEXT("mip"), Mip);
				M->SetNumberField(TEXT("bytes"), static_cast<double>(Bytes.Num()));
				M->SetStringField(TEXT("sha1"), Sha1Hex(Bytes.GetData(), static_cast<uint32>(Bytes.Num())));
				SourceRows.Add(MakeShared<FJsonValueObject>(M));
			}
			T->SetArrayField(TEXT("source"), SourceRows);
			// Platform data (what the renderer uploads), optionally rebuilt from the source first (derived data
			// regeneration); compared byte for byte with the source mip for an uncompressed BGRA8 format.
			if (bForceRebuildPlatformData)
			{
				Texture->ForceRebuildPlatformData();
			}
			Texture->FinishCachePlatformData();
			const FTexturePlatformData* Platform = Texture->GetPlatformData();
			if (!Platform)
			{
				AddNotAssessed(Result, Texture->GetName() + TEXT(": no platform data."));
			}
			else
			{
				const EPixelFormat Format = Platform->PixelFormat;
				T->SetStringField(TEXT("pixel_format"), GetPixelFormatString(Format));
				const int32 NumMips = Platform->Mips.Num();
				TArray<void*> MipData;
				MipData.SetNumZeroed(NumMips);
				Texture->GetMipData(0, MipData.GetData());
				TArray<TSharedPtr<FJsonValue>> PlatformRows;
				for (int32 Mip = 0; Mip < NumMips; ++Mip)
				{
					const FTexture2DMipMap& Map = Platform->Mips[Mip];
					const int64 Bytes = Format == PF_B8G8R8A8 ? static_cast<int64>(Map.SizeX) * Map.SizeY * 4 : -1;
					TSharedRef<FJsonObject> M = MakeShared<FJsonObject>();
					M->SetNumberField(TEXT("mip"), Mip);
					M->SetNumberField(TEXT("size_x"), Map.SizeX);
					M->SetNumberField(TEXT("size_y"), Map.SizeY);
					if (MipData[Mip] && Bytes > 0)
					{
						M->SetStringField(TEXT("sha1"), Sha1Hex(static_cast<const uint8*>(MipData[Mip]), static_cast<uint32>(Bytes)));
						M->SetBoolField(TEXT("equals_source"), SourceMips.IsValidIndex(Mip) && SourceMips[Mip].Num() == Bytes
							&& FMemory::Memcmp(SourceMips[Mip].GetData(), MipData[Mip], Bytes) == 0);
					}
					else
					{
						AddNotAssessed(Result, FString::Printf(TEXT("%s mip %d: platform data not readable as BGRA8."), *Texture->GetName(), Mip));
					}
					PlatformRows.Add(MakeShared<FJsonValueObject>(M));
					if (MipData[Mip])
					{
						FMemory::Free(MipData[Mip]);
					}
				}
				T->SetArrayField(TEXT("platform"), PlatformRows);
				T->SetBoolField(TEXT("platform_rebuilt"), bForceRebuildPlatformData);
			}
			Roles->SetObjectField(Role, T);
		};
		for (ULandscapeComponent* Component : It->LandscapeComponents)
		{
			if (!Component)
			{
				continue;
			}
			Describe(Component->GetHeightmap(false), TEXT("final"));
			Component->ForEachLayer([&](const FGuid&, FLandscapeLayerComponentData& LayerData)
			{
				Describe(LayerData.HeightmapData.Texture, TEXT("edit_layer"));
			});
		}
		L->SetObjectField(TEXT("heightmaps"), Roles);
		Landscapes.Add(MakeShared<FJsonValueObject>(L));
	}
	Out->SetArrayField(TEXT("landscapes"), Landscapes);
	if (Landscapes.Num() == 0)
	{
		AddNotAssessed(Result, LevelPath + TEXT(": no landscape in the level."));
	}
	WriteJson(Result, Out, OutputFile);
	SetData(Result, Out);
	return Result;
}
