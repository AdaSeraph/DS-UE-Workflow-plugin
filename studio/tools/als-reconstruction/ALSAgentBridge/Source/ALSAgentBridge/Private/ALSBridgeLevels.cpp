#include "ALSBridgeLevels.h"

#include "ALSBridgeBuilder.h"
#include "ALSBridgeExporter.h"
#include "ALSBridgeUtils.h"
#include "ActorFactories/ActorFactory.h"
#include "AssetCompilingManager.h"
#include "ComponentInstanceDataCache.h"
#include "Components/ActorComponent.h"
#include "Components/SceneComponent.h"
#include "Editor.h"
#include "Engine/Brush.h"
#include "Engine/BrushBuilder.h"
#include "Engine/Level.h"
#include "Engine/LevelScriptActor.h"
#include "Engine/LevelScriptBlueprint.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "ExternalPackageHelper.h"
#include "FileHelpers.h"
#include "GameFramework/Volume.h"
#include "GameFramework/WorldSettings.h"
#include "HAL/FileManager.h"
#include "Landscape.h"
#include "LandscapeComponent.h"
#include "LandscapeEdit.h"
#include "LandscapeEditLayer.h"
#include "LandscapeInfo.h"
#include "LandscapeProxy.h"
#include "Misc/Base64.h"
#include "Engine/Texture2D.h"
#include "Misc/FileHelper.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "Misc/SecureHash.h"
#include "NavigationSystem.h"
#include "NavMesh/RecastNavMesh.h"
#include "PackageTools.h"
#include "UObject/Package.h"
#include "UObject/UObjectHash.h"

namespace UE::ALSBridge::Levels
{
	namespace
	{
		FString PathOrNone(const UObject* Object)
		{
			return Object ? Object->GetPathName() : FString(TEXT("None"));
		}

		FString CreationName(EComponentCreationMethod Method)
		{
			return StaticEnum<EComponentCreationMethod>()->GetNameStringByValue(static_cast<int64>(Method));
		}

		FString Sha1Hex(const uint8* Data, uint64 Size)
		{
			FSHAHash Hash;
			FSHA1::HashBuffer(Data, Size, Hash.Hash);
			return Hash.ToString().ToLower();
		}

		TSharedRef<FJsonObject> ExportLandscape(FALSBridgeResult& Result, ALandscapeProxy* Proxy)
		{
			TSharedRef<FJsonObject> J = MakeShared<FJsonObject>();
			J->SetNumberField(TEXT("component_size_quads"), Proxy->ComponentSizeQuads);
			J->SetNumberField(TEXT("subsection_size_quads"), Proxy->SubsectionSizeQuads);
			J->SetNumberField(TEXT("num_subsections"), Proxy->NumSubsections);
			J->SetStringField(TEXT("guid"), Proxy->GetLandscapeGuid().ToString(EGuidFormats::Digits));
			J->SetStringField(TEXT("material"), PathOrNone(Proxy->LandscapeMaterial));
			ULandscapeInfo* Info = Proxy->GetLandscapeInfo();
			int32 MinX = 0, MinY = 0, MaxX = 0, MaxY = 0;
			if (!Info || !Info->GetLandscapeExtent(MinX, MinY, MaxX, MaxY))
			{
				AddNotAssessed(Result, Proxy->GetName() + TEXT(": landscape extent unavailable; height data not exported."));
				return J;
			}
			TArray<TSharedPtr<FJsonValue>> Extent;
			for (const int32 Value : {MinX, MinY, MaxX, MaxY})
			{
				Extent.Add(MakeShared<FJsonValueNumber>(Value));
			}
			J->SetArrayField(TEXT("extent"), Extent);
			const int32 Width = MaxX - MinX + 1;
			const int32 Height = MaxY - MinY + 1;

			// Height data per edit layer: the data the editor imports per layer guid (ALandscape::Import).
			TArray<TSharedPtr<FJsonValue>> Layers;
			if (ALandscape* Landscape = Proxy->GetLandscapeActor())
			{
				for (const ULandscapeEditLayerBase* Layer : Landscape->GetEditLayersConst())
				{
					if (!Layer)
					{
						continue;
					}
					TArray<uint16> Heights;
					Heights.SetNumZeroed(Width * Height);
					{
						FLandscapeEditDataInterface Edit(Info, Layer->GetGuid(), /*bInUploadTextureChangesToGPU*/ false);
						Edit.GetHeightDataFast(MinX, MinY, MaxX, MaxY, Heights.GetData(), 0);
					}
					const uint8* Bytes = reinterpret_cast<const uint8*>(Heights.GetData());
					const uint32 NumBytes = Heights.Num() * sizeof(uint16);
					TSharedRef<FJsonObject> L = MakeShared<FJsonObject>();
					L->SetStringField(TEXT("name"), Layer->GetName().ToString());
					L->SetStringField(TEXT("class"), Layer->GetClass()->GetPathName());
					L->SetStringField(TEXT("guid"), Layer->GetGuid().ToString(EGuidFormats::Digits));
					TSharedRef<FJsonObject> H = MakeShared<FJsonObject>();
					H->SetNumberField(TEXT("width"), Width);
					H->SetNumberField(TEXT("height"), Height);
					H->SetStringField(TEXT("format"), TEXT("uint16le"));
					H->SetStringField(TEXT("sha1"), Sha1Hex(Bytes, NumBytes));
					H->SetStringField(TEXT("data_base64"), FBase64::Encode(Bytes, NumBytes));
					L->SetObjectField(TEXT("heights"), H);
					int32 LayerAllocations = 0;
					for (const ULandscapeComponent* Component : Proxy->LandscapeComponents)
					{
						LayerAllocations += Component ? Component->GetWeightmapLayerAllocations(Layer->GetGuid()).Num() : 0;
					}
					L->SetNumberField(TEXT("weightmap_allocations"), LayerAllocations);
					Layers.Add(MakeShared<FJsonValueObject>(L));
				}
			}
			J->SetArrayField(TEXT("edit_layers"), Layers);

			TArray<TSharedPtr<FJsonValue>> Targets;
			bool bPaintLayers = false;
			for (const FLandscapeInfoLayerSettings& Settings : Info->Layers)
			{
				TSharedRef<FJsonObject> T = MakeShared<FJsonObject>();
				T->SetStringField(TEXT("name"), Settings.LayerName.ToString());
				T->SetStringField(TEXT("layer_info"), PathOrNone(Settings.LayerInfoObj));
				bPaintLayers |= Settings.LayerInfoObj != nullptr && Settings.LayerInfoObj != ALandscapeProxy::VisibilityLayer;
				Targets.Add(MakeShared<FJsonValueObject>(T));
			}
			J->SetArrayField(TEXT("target_layers"), Targets);
			// Weightmaps (paint layers, or holes painted on the visibility layer) are data this version does not export.
			int32 Allocations = 0;
			for (const ULandscapeComponent* Component : Proxy->LandscapeComponents)
			{
				Allocations += Component ? Component->GetWeightmapLayerAllocations().Num() : 0;
			}
			J->SetNumberField(TEXT("weightmap_allocations"), Allocations);
			// Heightmap textures (final and per edit layer), mip 0 of the texture source: R,G = height, B,A = normal.
			// Evidence for the landscape audit (heights encoded as declared; normals derived by the engine).
			TArray<TSharedPtr<FJsonValue>> Textures;
			TSet<const UTexture2D*> SeenTextures;
			auto AddTexture = [&](const UTexture2D* Texture, const FString& Role, const FString& Component)
			{
				if (!Texture || SeenTextures.Contains(Texture))
				{
					return;
				}
				SeenTextures.Add(Texture);
				TArray64<uint8> Mip;
				if (!const_cast<UTexture2D*>(Texture)->Source.GetMipData(Mip, 0))
				{
					AddNotAssessed(Result, Proxy->GetName() + TEXT(": heightmap texture source unreadable: ") + Texture->GetName());
					return;
				}
				TSharedRef<FJsonObject> T = MakeShared<FJsonObject>();
				T->SetStringField(TEXT("name"), Texture->GetName());
				T->SetStringField(TEXT("role"), Role);
				T->SetStringField(TEXT("first_component"), Component);
				T->SetNumberField(TEXT("size_x"), Texture->Source.GetSizeX());
				T->SetNumberField(TEXT("size_y"), Texture->Source.GetSizeY());
				T->SetNumberField(TEXT("num_mips"), Texture->Source.GetNumMips());
				T->SetStringField(TEXT("format"), StaticEnum<ETextureSourceFormat>()->GetNameStringByValue(Texture->Source.GetFormat()));
				T->SetStringField(TEXT("sha1"), Sha1Hex(Mip.GetData(), static_cast<uint32>(Mip.Num())));
				T->SetStringField(TEXT("data_base64"), FBase64::Encode(Mip.GetData(), static_cast<uint32>(Mip.Num())));
				// The lower mips too: the landscape renders its distant LODs from them (heights and normals).
				TArray<TSharedPtr<FJsonValue>> Mips;
				for (int32 MipIndex = 1; MipIndex < Texture->Source.GetNumMips(); ++MipIndex)
				{
					TArray64<uint8> Lower;
					TSharedRef<FJsonObject> M = MakeShared<FJsonObject>();
					M->SetNumberField(TEXT("mip"), MipIndex);
					if (!const_cast<UTexture2D*>(Texture)->Source.GetMipData(Lower, MipIndex))
					{
						AddNotAssessed(Result, FString::Printf(TEXT("%s: heightmap texture %s mip %d unreadable"), *Proxy->GetName(), *Texture->GetName(), MipIndex));
						continue;
					}
					M->SetNumberField(TEXT("size_x"), FMath::Max(1, Texture->Source.GetSizeX() >> MipIndex));
					M->SetNumberField(TEXT("size_y"), FMath::Max(1, Texture->Source.GetSizeY() >> MipIndex));
					M->SetStringField(TEXT("sha1"), Sha1Hex(Lower.GetData(), static_cast<uint32>(Lower.Num())));
					M->SetStringField(TEXT("data_base64"), FBase64::Encode(Lower.GetData(), static_cast<uint32>(Lower.Num())));
					Mips.Add(MakeShared<FJsonValueObject>(M));
				}
				T->SetArrayField(TEXT("mips"), Mips);
				Textures.Add(MakeShared<FJsonValueObject>(T));
			};
			for (ULandscapeComponent* Component : Proxy->LandscapeComponents)
			{
				if (!Component)
				{
					continue;
				}
				AddTexture(Component->GetHeightmap(false), TEXT("final"), Component->GetName());
				Component->ForEachLayer([&](const FGuid& LayerGuid, FLandscapeLayerComponentData& LayerData)
				{
					AddTexture(LayerData.HeightmapData.Texture, TEXT("edit_layer:") + LayerGuid.ToString(EGuidFormats::Digits), Component->GetName());
				});
			}
			J->SetArrayField(TEXT("heightmap_textures"), Textures);
			if (bPaintLayers || Allocations > 0)
			{
				AddNotAssessed(Result, FString::Printf(TEXT("%s: %d weightmap allocation(s)%s; weightmap data is not exported by this version."),
					*Proxy->GetName(), Allocations, bPaintLayers ? TEXT(" and paint layer infos") : TEXT("")));
			}
			return J;
		}
	}

	TSharedRef<FJsonObject> ExportLevel(FALSBridgeResult& Result, UWorld* World)
	{
		TSharedRef<FJsonObject> Json = Export::ExportObjectProps(World);
		ULevel* Level = World->PersistentLevel;
		if (!Level)
		{
			AddFail(Result, World->GetName() + TEXT(": no persistent level."));
			return Json;
		}
		TSharedRef<FJsonObject> L = MakeShared<FJsonObject>();
		L->SetBoolField(TEXT("use_external_actors"), Level->IsUsingExternalActors());
		L->SetBoolField(TEXT("use_actor_folders"), Level->IsUsingActorFolders());
		TArray<TSharedPtr<FJsonValue>> Actors;
		for (AActor* Actor : Level->Actors)
		{
			if (!Actor || Actor->HasAnyFlags(RF_Transient))
			{
				continue;
			}
			TSharedRef<FJsonObject> A = MakeShared<FJsonObject>();
			A->SetStringField(TEXT("name"), Actor->GetName());
			A->SetStringField(TEXT("class"), Actor->GetClass()->GetPathName());
			A->SetStringField(TEXT("label"), Actor->GetActorLabel(false));
			A->SetStringField(TEXT("folder_path"), Actor->GetFolderPath().ToString());
			A->SetBoolField(TEXT("external"), Actor->IsPackageExternal());
			// Built navigation data is custom-serialized (not visible in the property export): its populated tile count shows
			// whether the level carries a usable nav mesh (AI pathing depends on it).
			if (const ARecastNavMesh* NavMesh = Cast<ARecastNavMesh>(Actor))
			{
				TSharedRef<FJsonObject> Nav = MakeShared<FJsonObject>();
				Nav->SetNumberField(TEXT("active_tiles"), NavMesh->GetNumActiveTiles());
				A->SetObjectField(TEXT("navmesh"), Nav);
			}
			FString Role = TEXT("actor");
			if (Actor->IsA<AWorldSettings>())
			{
				Role = TEXT("world_settings");
			}
			else if (Actor == World->GetDefaultBrush())
			{
				Role = TEXT("default_brush");
			}
			else if (Actor->IsA<ALevelScriptActor>())
			{
				Role = TEXT("level_script_actor");
			}
			A->SetStringField(TEXT("role"), Role);
			A->SetStringField(TEXT("root_component"), Actor->GetRootComponent() ? Actor->GetRootComponent()->GetName() : FString(TEXT("None")));

			TArray<UActorComponent*> Components = Actor->GetComponents().Array();
			Components.Sort([](const UActorComponent& X, const UActorComponent& Y) { return X.GetName() < Y.GetName(); });
			TArray<TSharedPtr<FJsonValue>> ComponentList;
			for (const UActorComponent* Component : Components)
			{
				// Transient components (editor sprites a scene component creates for itself) are not part of the level.
				if (!Component || Component->HasAnyFlags(RF_Transient))
				{
					continue;
				}
				TSharedRef<FJsonObject> C = MakeShared<FJsonObject>();
				C->SetStringField(TEXT("name"), Component->GetName());
				C->SetStringField(TEXT("class"), Component->GetClass()->GetPathName());
				C->SetStringField(TEXT("creation"), CreationName(Component->CreationMethod));
				if (const USceneComponent* Scene = Cast<USceneComponent>(Component))
				{
					C->SetStringField(TEXT("attach_parent"), PathOrNone(Scene->GetAttachParent()));
					C->SetStringField(TEXT("attach_socket"), Scene->GetAttachSocketName().ToString());
				}
				// The engine's own record of what the user construction script set on this component (taken after each
				// construction in an editor world, and migrated from older packages on load): these values are construction
				// output, regenerated on every load and spawn, not authored instance data.
				TSet<const FProperty*> UcsModified;
				Component->GetUCSModifiedProperties(UcsModified);
				if (UcsModified.Num())
				{
					TArray<FString> Names;
					for (const FProperty* Property : UcsModified)
					{
						Names.Add(Property->GetName());
					}
					Names.Sort();
					TArray<TSharedPtr<FJsonValue>> Values;
					for (const FString& Name : Names)
					{
						Values.Add(MakeShared<FJsonValueString>(Name));
					}
					C->SetArrayField(TEXT("ucs_modified"), Values);
				}
				ComponentList.Add(MakeShared<FJsonValueObject>(C));
			}
			A->SetArrayField(TEXT("components"), ComponentList);
			if (const ABrush* Brush = Cast<ABrush>(Actor))
			{
				A->SetStringField(TEXT("brush_builder"), Brush->BrushBuilder ? Brush->BrushBuilder->GetName() : FString(TEXT("None")));
			}
			if (ALandscapeProxy* Proxy = Cast<ALandscapeProxy>(Actor))
			{
				A->SetObjectField(TEXT("landscape"), ExportLandscape(Result, Proxy));
			}
			Actors.Add(MakeShared<FJsonValueObject>(A));
		}
		L->SetArrayField(TEXT("actors"), Actors);
		if (ULevelScriptBlueprint* Script = Level->GetLevelScriptBlueprint(/*bDontCreate*/ true))
		{
			L->SetObjectField(TEXT("level_script"), Export::ExportBlueprint(Result, Script));
		}
		Json->SetObjectField(TEXT("level"), L);
		return Json;
	}

	namespace
	{
		/** Root component relative location/rotation/scale from recipe props, read through the engine's own text import. */
		FTransform RootTransform(FALSBridgeResult& Result, const TSharedPtr<FJsonObject>& RootProps, const FString& Context)
		{
			if (!RootProps.IsValid())
			{
				return FTransform::Identity;
			}
			TSharedRef<FJsonObject> Only = MakeShared<FJsonObject>();
			for (const TCHAR* Key : {TEXT("RelativeLocation"), TEXT("RelativeRotation"), TEXT("RelativeScale3D"),
				TEXT("RelativeLocation@exact"), TEXT("RelativeRotation@exact"), TEXT("RelativeScale3D@exact")})
			{
				FString Text;
				if (RootProps->TryGetStringField(Key, Text))
				{
					Only->SetStringField(Key, Text);
				}
			}
			USceneComponent* Scratch = NewObject<USceneComponent>(GetTransientPackage());
			ImportProperties(Result, Scratch, Only, Context + TEXT(" root transform"));
			return Scratch->GetRelativeTransform();
		}

		TSharedPtr<FJsonObject> FindComponentRecipe(const TSharedPtr<FJsonObject>& ActorRecipe, const FString& Name)
		{
			for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(ActorRecipe, TEXT("components")))
			{
				if (GetStringOr(Value->AsObject(), TEXT("name")) == Name)
				{
					return Value->AsObject();
				}
			}
			return nullptr;
		}

		UActorComponent* FindComponent(AActor* Actor, const FString& Name)
		{
			for (UActorComponent* Component : Actor->GetComponents())
			{
				if (Component && Component->GetName() == Name)
				{
					return Component;
				}
			}
			return nullptr;
		}

		/** Details-panel equivalent for imported component values (refreshes component caches, re-registers). */
		void NotifyEdits(UObject* Object, const TSharedPtr<FJsonObject>& Props)
		{
			if (!Object || !Props.IsValid())
			{
				return;
			}
			for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : Props->Values)
			{
				FString Name = Pair.Key;
				int32 Bracket;
				if (Name.FindChar(TEXT('['), Bracket))
				{
					Name.LeftInline(Bracket);
				}
				if (FProperty* Property = FindFProperty<FProperty>(Object->GetClass(), *Name))
				{
					FPropertyChangedEvent Event(Property, EPropertyChangeType::ValueSet);
					Object->PostEditChangeProperty(Event);
				}
			}
		}

		/**
		 * Writes the recipe's relative transforms (with their exact companions) of every component again, last. Spawning
		 * passes the root transform through a quaternion, and a construction script rerun re-attaches child actors keeping
		 * their world transform; both move the stored doubles by a few ulps. World transforms are then recomputed.
		 */
		void ApplyExactRelativeTransforms(FALSBridgeResult& Result, AActor* Actor, const TSharedPtr<FJsonObject>& ActorRecipe)
		{
			for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(ActorRecipe, TEXT("components")))
			{
				const TSharedPtr<FJsonObject> C = Value->AsObject();
				const TSharedPtr<FJsonObject> Props = GetObjectOrNull(C, TEXT("props"));
				USceneComponent* Scene = Cast<USceneComponent>(FindComponent(Actor, GetStringOr(C, TEXT("name"))));
				if (!Scene || !Props.IsValid())
				{
					continue;
				}
				TSharedRef<FJsonObject> Only = MakeShared<FJsonObject>();
				for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : Props->Values)
				{
					// RelativeLocation, RelativeRotation, RelativeScale3D and their "@exact" companions.
					if (Pair.Key.StartsWith(TEXT("Relative")))
					{
						Only->SetField(Pair.Key, Pair.Value);
					}
				}
				if (Only->Values.Num())
				{
					ImportProperties(Result, Scene, Only, Actor->GetName() + TEXT(".") + Scene->GetName() + TEXT(" relative transform"));
					Scene->UpdateComponentToWorld();
				}
			}
		}

		/** Height data of one edit layer from a declared input file (path relative to <Project>/ALSRInputs), sha1-checked. */
		bool ReadHeights(FALSBridgeResult& Result, const TSharedPtr<FJsonObject>& Heights, TArray<uint16>& Out, const FString& Context)
		{
			const FString Input = GetStringOr(Heights, TEXT("input"));
			const FString File = FPaths::Combine(FPaths::ProjectDir(), TEXT("ALSRInputs"), Input);
			TArray<uint8> Bytes;
			if (Input.IsEmpty() || !FFileHelper::LoadFileToArray(Bytes, *File))
			{
				AddFail(Result, FString::Printf(TEXT("%s: height input '%s' not found (%s)."), *Context, *Input, *File));
				return false;
			}
			const FString Expected = GetStringOr(Heights, TEXT("sha1")).ToLower();
			const FString Actual = Sha1Hex(Bytes.GetData(), Bytes.Num());
			if (Expected != Actual)
			{
				AddFail(Result, FString::Printf(TEXT("%s: height input sha1 %s does not match the recipe (%s)."), *Context, *Actual, *Expected));
				return false;
			}
			double Width = 0, Height = 0;
			Heights->TryGetNumberField(TEXT("width"), Width);
			Heights->TryGetNumberField(TEXT("height"), Height);
			if (Bytes.Num() != static_cast<int32>(Width * Height) * 2)
			{
				AddFail(Result, FString::Printf(TEXT("%s: height input has %d bytes, expected %dx%d uint16."), *Context, Bytes.Num(), static_cast<int32>(Width), static_cast<int32>(Height)));
				return false;
			}
			Out.SetNumUninitialized(Bytes.Num() / 2);
			FMemory::Memcpy(Out.GetData(), Bytes.GetData(), Bytes.Num());
			return true;
		}

		/** New landscape the way the landscape editor creates one (spawn, material, scale, Import of the height data). */
		void ApplyRecordedHeightmapTexels(FALSBridgeResult& Result, ALandscape* Landscape, const TSharedPtr<FJsonObject>& Textures, const FString& Name);

		ALandscape* BuildLandscape(FALSBridgeResult& Result, UWorld* World, ULevel* Level, const TSharedPtr<FJsonObject>& ActorRecipe, const FTransform& Transform)
		{
			const FString Name = GetStringOr(ActorRecipe, TEXT("name"));
			const TSharedPtr<FJsonObject> Settings = GetObjectOrNull(ActorRecipe, TEXT("landscape"));
			const TArray<TSharedPtr<FJsonValue>>& Layers = GetArrayOrEmpty(Settings, TEXT("edit_layers"));
			if (Layers.Num() != 1)
			{
				AddFail(Result, FString::Printf(TEXT("%s: %d edit layers; this builder version imports exactly one."), *Name, Layers.Num()));
				return nullptr;
			}
			const TArray<TSharedPtr<FJsonValue>>& Extent = GetArrayOrEmpty(Settings, TEXT("extent"));
			if (Extent.Num() != 4)
			{
				AddFail(Result, Name + TEXT(": landscape extent missing."));
				return nullptr;
			}
			TArray<uint16> Heights;
			if (!ReadHeights(Result, GetObjectOrNull(Layers[0]->AsObject(), TEXT("heights")), Heights, Name))
			{
				return nullptr;
			}
			FActorSpawnParameters Params;
			Params.Name = FName(*Name);
			Params.NameMode = FActorSpawnParameters::ESpawnActorNameMode::Required_ErrorAndReturnNull;
			Params.OverrideLevel = Level;
			ALandscape* Landscape = World->SpawnActor<ALandscape>(ALandscape::StaticClass(), Transform, Params);
			if (!Landscape)
			{
				AddFail(Result, Name + TEXT(": landscape could not be spawned."));
				return nullptr;
			}
			Landscape->LandscapeMaterial = Cast<UMaterialInterface>(LoadAssetByPath(GetStringOr(Settings, TEXT("material"))));
			Landscape->SetActorRelativeScale3D(Transform.GetScale3D());
			FGuid Guid;
			FGuid::Parse(GetStringOr(Settings, TEXT("guid")), Guid);
			double NumSubsections = 1, SubsectionSizeQuads = 63;
			Settings->TryGetNumberField(TEXT("num_subsections"), NumSubsections);
			Settings->TryGetNumberField(TEXT("subsection_size_quads"), SubsectionSizeQuads);
			TMap<FGuid, TArray<uint16>> HeightDataPerLayers;
			HeightDataPerLayers.Add(FGuid(), MoveTemp(Heights));
			TMap<FGuid, TArray<FLandscapeImportLayerInfo>> MaterialLayerDataPerLayers;
			MaterialLayerDataPerLayers.Add(FGuid(), TArray<FLandscapeImportLayerInfo>());
			Landscape->Import(Guid.IsValid() ? Guid : FGuid::NewGuid(),
				static_cast<int32>(Extent[0]->AsNumber()), static_cast<int32>(Extent[1]->AsNumber()),
				static_cast<int32>(Extent[2]->AsNumber()), static_cast<int32>(Extent[3]->AsNumber()),
				static_cast<int32>(NumSubsections), static_cast<int32>(SubsectionSizeQuads), HeightDataPerLayers, TEXT(""),
				MaterialLayerDataPerLayers, ELandscapeImportAlphamapType::Additive, TArrayView<const FLandscapeLayer>());
			if (ULandscapeInfo* Info = Landscape->GetLandscapeInfo())
			{
				Info->UpdateLayerInfoMap(Landscape);
			}
			// Recorded actor values the spawn and Import write on their own (PostActorCreated sets the grid-size naming
			// flag on every new landscape; Import records its reimport destination layer): set to the recorded values.
			ImportProperties(Result, Landscape, GetObjectOrNull(Settings, TEXT("actor_values")), Name);
			// Heightmap texture settings the 5.8 import writes on its own (CompressionQuality, OodleTextureSdkVersion), set
			// per texture role to the reference's recorded values; a value the reference does not hold (null) is the class
			// default (deviation D-10, avoidable part).
			if (const TSharedPtr<FJsonObject> TextureSettings = GetObjectOrNull(Settings, TEXT("heightmap_texture_settings")))
			{
				TSet<UTexture2D*> Done;
				const UTexture2D* Defaults = GetDefault<UTexture2D>();
				auto Apply = [&](UTexture2D* Texture, const FString& Role)
				{
					const TSharedPtr<FJsonObject> Values = GetObjectOrNull(TextureSettings, Role);
					if (!Texture || !Values.IsValid() || Done.Contains(Texture))
					{
						return;
					}
					Done.Add(Texture);
					Texture->Modify();
					for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : Values->Values)
					{
						const FProperty* Property = FindFProperty<FProperty>(UTexture2D::StaticClass(), *Pair.Key);
						if (!Property)
						{
							AddFail(Result, FString::Printf(TEXT("%s: heightmap texture setting %s is not a texture property."), *Name, *Pair.Key));
							continue;
						}
						if (!Pair.Value.IsValid() || Pair.Value->IsNull())
						{
							Property->CopyCompleteValue_InContainer(Texture, Defaults);
						}
						else if (!Property->ImportText_InContainer(*Pair.Value->AsString(), Texture, Texture, PPF_None))
						{
							AddFail(Result, FString::Printf(TEXT("%s: heightmap texture setting %s=%s could not be set."), *Name, *Pair.Key, *Pair.Value->AsString()));
						}
					}
					Texture->PostEditChange();
				};
				for (ULandscapeComponent* Component : Landscape->LandscapeComponents)
				{
					if (!Component)
					{
						continue;
					}
					Apply(Component->GetHeightmap(false), TEXT("final"));
					Component->ForEachLayer([&](const FGuid&, FLandscapeLayerComponentData& LayerData)
					{
						Apply(LayerData.HeightmapData.Texture, TEXT("edit_layer"));
					});
				}
			}
			ApplyRecordedHeightmapTexels(Result, Landscape, GetObjectOrNull(Settings, TEXT("heightmap_textures")), Name);
			return Landscape;
		}

		/**
		 * The reference's persisted heightmap texel values (user decision 2026-10-03, D-10 rejected: the pinned level's
		 * stored normals and lower mips are reproduced, not the ones 5.8.3 recomputes). Per texture role ("final", the
		 * component heightmap; "edit_layer", the layer's texture): mip 0's normal channels (B, A) from normals_b64, and
		 * every lower mip's four channels from its heights_b64 (R, G) and normals_b64 (B, A). Mip 0's heights come from
		 * the declared input through Import and are checked against heights_sha1, never written. Written through the
		 * texture source (FTextureSource::LockMip / UnlockMip, which re-derives the content-hash source id) after the
		 * import's layer merge has run, so no pending merge recomputes them; a merge still pending afterwards is a FAIL.
		 */
		void ApplyRecordedHeightmapTexels(FALSBridgeResult& Result, ALandscape* Landscape, const TSharedPtr<FJsonObject>& Textures, const FString& Name)
		{
			if (!Textures.IsValid())
			{
				AddFail(Result, Name + TEXT(": recipe has no heightmap_textures (recorded texel values) to build from."));
				return;
			}
			Landscape->ForceUpdateLayersContent();
			if (!Landscape->IsUpToDate())
			{
				AddFail(Result, Name + TEXT(": the import's landscape layer update did not complete before the recorded texels are written."));
				return;
			}
			auto Decode = [](const FString& Text)
			{
				TArray<uint8> Bytes;
				FBase64::Decode(Text, Bytes);
				return Bytes;
			};
			TSet<UTexture2D*> Done;
			auto Write = [&](UTexture2D* Texture, const FString& Role)
			{
				const TSharedPtr<FJsonObject> Values = GetObjectOrNull(Textures, Role);
				if (!Texture || Done.Contains(Texture))
				{
					return;
				}
				Done.Add(Texture);
				if (!Values.IsValid() || !Values->HasField(TEXT("normals_b64")))
				{
					AddFail(Result, FString::Printf(TEXT("%s: no recorded texels for heightmap role %s."), *Name, *Role));
					return;
				}
				FTextureSource& Source = Texture->Source;
				const int32 SizeX = Source.GetSizeX(), SizeY = Source.GetSizeY();
				if (Source.GetFormat() != TSF_BGRA8)
				{
					AddFail(Result, FString::Printf(TEXT("%s: heightmap %s source is not BGRA8."), *Name, *Role));
					return;
				}
				const TArray<uint8> Normals = Decode(GetStringOr(Values, TEXT("normals_b64")));
				if (Normals.Num() != 2 * SizeX * SizeY)
				{
					AddFail(Result, FString::Printf(TEXT("%s: heightmap %s: %d recorded normal bytes for %dx%d texels."), *Name, *Role, Normals.Num(), SizeX, SizeY));
					return;
				}
				Texture->Modify();
				uint8* Mip0 = Source.LockMip(0);
				TArray<uint8> Heights;
				Heights.Reserve(2 * SizeX * SizeY);
				for (int32 Index = 0; Index < SizeX * SizeY; ++Index)
				{
					Heights.Add(Mip0[4 * Index + 2]);
					Heights.Add(Mip0[4 * Index + 1]);
				}
				const bool bHeightsMatch = Sha1Hex(Heights.GetData(), Heights.Num()) == GetStringOr(Values, TEXT("heights_sha1"));
				if (bHeightsMatch)
				{
					for (int32 Index = 0; Index < SizeX * SizeY; ++Index)
					{
						Mip0[4 * Index + 0] = Normals[2 * Index + 0];
						Mip0[4 * Index + 3] = Normals[2 * Index + 1];
					}
				}
				Source.UnlockMip(0);
				if (!bHeightsMatch)
				{
					AddFail(Result, FString::Printf(TEXT("%s: heightmap %s mip 0 heights differ from the recorded ones after Import; texels not written."), *Name, *Role));
					return;
				}
				for (const TSharedPtr<FJsonValue>& MipValue : GetArrayOrEmpty(Values, TEXT("mips")))
				{
					const TSharedPtr<FJsonObject> Mip = MipValue->AsObject();
					double MipIndex = -1;
					Mip->TryGetNumberField(TEXT("mip"), MipIndex);
					const int32 M = static_cast<int32>(MipIndex);
					const int32 W = FMath::Max(1, SizeX >> M), H = FMath::Max(1, SizeY >> M);
					const TArray<uint8> MipHeights = Decode(GetStringOr(Mip, TEXT("heights_b64")));
					const TArray<uint8> MipNormals = Decode(GetStringOr(Mip, TEXT("normals_b64")));
					if (M < 1 || M >= Source.GetNumMips() || MipHeights.Num() != 2 * W * H || MipNormals.Num() != 2 * W * H)
					{
						AddFail(Result, FString::Printf(TEXT("%s: heightmap %s mip %d: recorded texels do not fit the texture (%d mips)."), *Name, *Role, M, Source.GetNumMips()));
						continue;
					}
					uint8* Data = Source.LockMip(M);
					for (int32 Index = 0; Index < W * H; ++Index)
					{
						Data[4 * Index + 0] = MipNormals[2 * Index + 0];
						Data[4 * Index + 1] = MipHeights[2 * Index + 1];
						Data[4 * Index + 2] = MipHeights[2 * Index + 0];
						Data[4 * Index + 3] = MipNormals[2 * Index + 1];
					}
					Source.UnlockMip(M);
				}
				Texture->PostEditChange();
			};
			for (ULandscapeComponent* Component : Landscape->LandscapeComponents)
			{
				if (!Component)
				{
					continue;
				}
				Write(Component->GetHeightmap(false), TEXT("final"));
				Component->ForEachLayer([&](const FGuid&, FLandscapeLayerComponentData& LayerData)
				{
					Write(LayerData.HeightmapData.Texture, TEXT("edit_layer"));
				});
			}
			if (!Landscape->IsUpToDate())
			{
				AddFail(Result, Name + TEXT(": a landscape layer update is pending after the recorded texels were written (it would recompute them)."));
			}
		}

		/** A volume's shape from its brush builder, the way the actor factory places a volume (CreateBrushForVolumeActor). */
		void BuildBrush(FALSBridgeResult& Result, UWorld* World, ABrush* Brush, const TSharedPtr<FJsonObject>& BuilderRecipe, const FString& Context)
		{
			UClass* BuilderClass = LoadClassByPath(GetStringOr(BuilderRecipe, TEXT("class")));
			if (!BuilderClass || !BuilderClass->IsChildOf(UBrushBuilder::StaticClass()))
			{
				AddFail(Result, FString::Printf(TEXT("%s: brush builder class %s not found."), *Context, *GetStringOr(BuilderRecipe, TEXT("class"))));
				return;
			}
			UBrushBuilder* Builder = NewObject<UBrushBuilder>(GetTransientPackage(), BuilderClass);
			ImportProperties(Result, Builder, GetObjectOrNull(BuilderRecipe, TEXT("props")), Context + TEXT(" brush builder"));
			if (AVolume* Volume = Cast<AVolume>(Brush))
			{
				UActorFactory::CreateBrushForVolumeActor(Volume, Builder);
			}
			else
			{
				Builder->Build(World, Brush);
				Brush->BrushBuilder = DuplicateObject<UBrushBuilder>(Builder, Brush);
			}
			const FString Wanted = GetStringOr(BuilderRecipe, TEXT("name"));
			if (Brush->BrushBuilder && !Wanted.IsEmpty() && Brush->BrushBuilder->GetName() != Wanted
				&& !StaticFindObjectFast(UObject::StaticClass(), Brush, FName(*Wanted)))
			{
				Brush->BrushBuilder->Rename(*Wanted, nullptr, REN_DontCreateRedirectors | REN_NonTransactional);
			}
		}
	}

	namespace
	{
		/** The relative transform fields a recipe component sets: RelativeLocation, RelativeRotation, RelativeScale3D. */
		constexpr const TCHAR* RelativeTransformFields[] = {TEXT("RelativeLocation"), TEXT("RelativeRotation"), TEXT("RelativeScale3D")};

		/** The nine relative transform doubles of a component (location, pitch/yaw/roll, scale). */
		TArray<double> ReadRelative(const USceneComponent* Scene)
		{
			const FVector L = Scene->GetRelativeLocation();
			const FRotator R = Scene->GetRelativeRotation();
			const FVector S = Scene->GetRelativeScale3D();
			return {L.X, L.Y, L.Z, R.Pitch, R.Yaw, R.Roll, S.X, S.Y, S.Z};
		}

		/** Writes the fields in FieldMask (bit i: RelativeTransformFields[i]); the others keep their value. */
		void WriteRelative(USceneComponent* Scene, const TArray<double>& V, uint32 FieldMask)
		{
			if (FieldMask & 1u)
			{
				Scene->SetRelativeLocation_Direct(FVector(V[0], V[1], V[2]));
			}
			if (FieldMask & 2u)
			{
				Scene->SetRelativeRotation_Direct(FRotator(V[3], V[4], V[5]));
			}
			if (FieldMask & 4u)
			{
				Scene->SetRelativeScale3D_Direct(FVector(V[6], V[7], V[8]));
			}
			Scene->UpdateComponentToWorld();
		}

		/** Leaf index (0..8 in ReadRelative order) of an exact-companion path of field Field (".X", ".Yaw", ...); -1 if none. */
		int32 RelativeLeafIndex(int32 Field, const FString& Path)
		{
			static const TCHAR* VectorLeaves[] = {TEXT(".X"), TEXT(".Y"), TEXT(".Z")};
			static const TCHAR* RotatorLeaves[] = {TEXT(".Pitch"), TEXT(".Yaw"), TEXT(".Roll")};
			for (int32 Leaf = 0; Leaf < 3; ++Leaf)
			{
				if (Path == (Field == 1 ? RotatorLeaves[Leaf] : VectorLeaves[Leaf]))
				{
					return Field * 3 + Leaf;
				}
			}
			return -1;
		}

		/**
		 * Every construction script reruns when the editor loads a level (ULevel::IncrementalRunConstructionScripts), and a
		 * rerun detaches and re-attaches attached actors keeping their world transform (ActorConstruction.cpp), so the
		 * relative transform read after loading is a recomputation of the saved one, a few ulps away. The saved value is
		 * solved for: the level is reloaded, every relative transform double the recipe records bit-exact ("@exact") that
		 * does not read back bit-exact is nudged by its ulp error, the changed actor packages are saved, and the level is
		 * reloaded again. Leaves without an exact record are specified by their text (6 decimals) and are not solved.
		 */
		void SolveLoadedRelativeTransforms(FALSBridgeResult& Result, const FString& PackageName, const TSharedPtr<FJsonObject>& LevelRecipe, const TSharedRef<FJsonObject>& Report)
		{
			struct FWanted
			{
				FString Actor;
				FString Component;
				uint32 FieldMask = 0; // bit i: RelativeTransformFields[i] is set by the recipe
				uint32 LeafMask = 0;  // bit i: leaf i (ReadRelative order) is recorded bit-exact
				TArray<double> Values;
				TArray<double> Stored;
			};
			TArray<FWanted> Wanted;
			for (const TSharedPtr<FJsonValue>& ActorValue : GetArrayOrEmpty(LevelRecipe, TEXT("actors")))
			{
				const TSharedPtr<FJsonObject> A = ActorValue->AsObject();
				for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(A, TEXT("components")))
				{
					const TSharedPtr<FJsonObject> Props = GetObjectOrNull(Value->AsObject(), TEXT("props"));
					if (!Props.IsValid())
					{
						continue;
					}
					FWanted W;
					W.Actor = GetStringOr(A, TEXT("name"));
					W.Component = GetStringOr(Value->AsObject(), TEXT("name"));
					TSharedRef<FJsonObject> Only = MakeShared<FJsonObject>();
					for (int32 Field = 0; Field < UE_ARRAY_COUNT(RelativeTransformFields); ++Field)
					{
						const FString Key = RelativeTransformFields[Field];
						if (Props->HasField(Key))
						{
							W.FieldMask |= 1u << Field;
							Only->SetField(Key, Props->TryGetField(Key));
							FString Exact;
							if (Props->TryGetStringField(Key + TEXT("@exact"), Exact))
							{
								Only->SetStringField(Key + TEXT("@exact"), Exact);
								TArray<FString> Entries;
								Exact.ParseIntoArray(Entries, TEXT(";"));
								for (const FString& Entry : Entries)
								{
									const int32 Leaf = RelativeLeafIndex(Field, Entry.Left(Entry.Find(TEXT("="))));
									if (Leaf >= 0)
									{
										W.LeafMask |= 1u << Leaf;
									}
								}
							}
						}
					}
					if (!W.LeafMask)
					{
						continue;
					}
					USceneComponent* Scratch = NewObject<USceneComponent>(GetTransientPackage());
					ImportProperties(Result, Scratch, Only, W.Actor + TEXT(".") + W.Component + TEXT(" relative transform"));
					W.Values = ReadRelative(Scratch);
					W.Stored = W.Values;
					Wanted.Add(MoveTemp(W));
				}
			}

			TArray<FString> Solved;
			TArray<TSharedPtr<FJsonValue>> Trace;
			for (int32 Attempt = 0; Attempt < 8; ++Attempt)
			{
				if (!ReloadLevel(Result, PackageName))
				{
					return;
				}
				ULevel* Level = GEditor->GetEditorWorldContext().World()->PersistentLevel;
				TMap<AActor*, int32> Changed;
				for (FWanted& W : Wanted)
				{
					AActor* Actor = Cast<AActor>(StaticFindObjectFast(AActor::StaticClass(), Level, FName(*W.Actor)));
					USceneComponent* Scene = Actor ? Cast<USceneComponent>(FindComponent(Actor, W.Component)) : nullptr;
					if (!Scene)
					{
						AddFail(Result, FString::Printf(TEXT("%s.%s: not found after reloading %s."), *W.Actor, *W.Component, *PackageName));
						continue;
					}
					const TArray<double> Got = ReadRelative(Scene);
					bool bMismatch = false;
					for (int32 Index = 0; Index < 9; ++Index)
					{
						int64 WantBits, GotBits, StoredBits;
						FMemory::Memcpy(&WantBits, &W.Values[Index], 8);
						FMemory::Memcpy(&GotBits, &Got[Index], 8);
						if (!(W.LeafMask & (1u << Index)) || WantBits == GotBits)
						{
							continue;
						}
						bMismatch = true;
						FMemory::Memcpy(&StoredBits, &W.Stored[Index], 8);
						Trace.Add(MakeShared<FJsonValueString>(FString::Printf(TEXT("%d %s.%s[%d] stored=%016llX got=%016llX want=%016llX"),
							Attempt, *W.Actor, *W.Component, Index, (uint64)StoredBits, (uint64)GotBits, (uint64)WantBits)));
						StoredBits += WantBits - GotBits;
						FMemory::Memcpy(&W.Stored[Index], &StoredBits, 8);
					}
					if (bMismatch)
					{
						Changed.FindOrAdd(Actor) = 0;
						Solved.AddUnique(W.Actor + TEXT(".") + W.Component);
					}
				}
				Report->SetArrayField(TEXT("load_time_transform_trace"), Trace);
				if (!Changed.Num())
				{
					// The loaded level now holds the recomputed (recipe) values; the solved values are what must be on disk.
					// They are put back in memory so that a later save of the level writes them, not the recomputation.
					for (const FWanted& W : Wanted)
					{
						AActor* Actor = W.Stored != W.Values ? Cast<AActor>(StaticFindObjectFast(AActor::StaticClass(), Level, FName(*W.Actor))) : nullptr;
						if (USceneComponent* Scene = Actor ? Cast<USceneComponent>(FindComponent(Actor, W.Component)) : nullptr)
						{
							WriteRelative(Scene, W.Stored, W.FieldMask);
						}
					}
					TArray<TSharedPtr<FJsonValue>> Names;
					for (const FString& Name : Solved)
					{
						Names.Add(MakeShared<FJsonValueString>(Name));
					}
					Report->SetArrayField(TEXT("load_time_transforms_solved"), Names);
					Report->SetNumberField(TEXT("load_time_transform_reloads"), Attempt + 1);
					return;
				}
				// Every recipe transform of a changed actor is written (its package is saved whole).
				TArray<UPackage*> Packages;
				for (const FWanted& W : Wanted)
				{
					for (const TPair<AActor*, int32>& Pair : Changed)
					{
						if (Pair.Key->GetName() == W.Actor)
						{
							if (USceneComponent* Scene = Cast<USceneComponent>(FindComponent(Pair.Key, W.Component)))
							{
								WriteRelative(Scene, W.Stored, W.FieldMask);
							}
							Pair.Key->MarkPackageDirty();
							Packages.AddUnique(Pair.Key->IsPackageExternal() ? Pair.Key->GetExternalPackage() : Pair.Key->GetPackage());
						}
					}
				}
				if (!UEditorLoadingAndSavingUtils::SavePackages(Packages, /*bOnlyDirty*/ false))
				{
					AddFail(Result, PackageName + TEXT(": saving solved actor transforms failed."));
					return;
				}
			}
			AddFail(Result, FString::Printf(TEXT("%s: relative transforms do not read back bit-exact after loading (%s)."), *PackageName, *FString::Join(Solved, TEXT(", "))));
		}
	}

	UObject* BuildLevel(FALSBridgeResult& Result, const TSharedPtr<FJsonObject>& Recipe, const TSharedRef<FJsonObject>& Report)
	{
		const FString PackageName = PackageOf(GetStringOr(GetObjectOrNull(Recipe, TEXT("asset")), TEXT("path")));
		const TSharedPtr<FJsonObject> LevelRecipe = GetObjectOrNull(Recipe, TEXT("level"));
		if (PackageName.IsEmpty() || !LevelRecipe.IsValid())
		{
			AddFail(Result, TEXT("Level recipe needs asset.path and a level section."));
			return nullptr;
		}
		if (FPackageName::DoesPackageExist(PackageName))
		{
			AddFail(Result, PackageName + TEXT(" already exists; the builder never overwrites."));
			return nullptr;
		}
		if (!GEditor)
		{
			AddFail(Result, TEXT("No editor; levels are built in the editor world."));
			return nullptr;
		}
		UnloadLevel(PackageName);
		if (FindPackage(nullptr, *PackageName))
		{
			AddFail(Result, PackageName + TEXT(" is still loaded and could not be unloaded; a new map cannot take its name."));
			return nullptr;
		}

		// 1. New map, saved at its destination first so the actor packages are created under the level's path.
		UWorld* World = GEditor->NewMap(/*bIsPartitionedWorld*/ false);
		if (!World || !UEditorLoadingAndSavingUtils::SaveMap(World, PackageName))
		{
			AddFail(Result, PackageName + TEXT(": new map could not be created and saved."));
			return nullptr;
		}
		World = GEditor->GetEditorWorldContext().World();
		ULevel* Level = World->PersistentLevel;
		bool bExternal = false, bFolders = false;
		LevelRecipe->TryGetBoolField(TEXT("use_external_actors"), bExternal);
		LevelRecipe->TryGetBoolField(TEXT("use_actor_folders"), bFolders);
		Level->SetUseExternalActors(bExternal);
		Level->SetUseActorFolders(bFolders, /*bInteractive*/ false);
		Report->SetBoolField(TEXT("use_external_actors"), Level->IsUsingExternalActors());
		Report->SetBoolField(TEXT("use_actor_folders"), Level->IsUsingActorFolders());

		FDeferredImports Deferred;
		TMap<FString, AActor*> Built;
		TArray<TPair<AActor*, TSharedPtr<FJsonObject>>> Pending;

		// 2. Actors. World settings and the default brush come with the map; the level script actor with its Blueprint.
		for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(LevelRecipe, TEXT("actors")))
		{
			const TSharedPtr<FJsonObject> A = Value->AsObject();
			const FString Name = GetStringOr(A, TEXT("name"));
			const FString Role = GetStringOr(A, TEXT("role"), TEXT("actor"));
			AActor* Actor = nullptr;
			if (Role == TEXT("world_settings"))
			{
				Actor = World->GetWorldSettings();
			}
			else if (Role == TEXT("default_brush"))
			{
				Actor = World->GetDefaultBrush();
			}
			else if (Role == TEXT("level_script_actor"))
			{
				continue; // created by the level script Blueprint below
			}
			const FTransform Transform = RootTransform(Result, GetObjectOrNull(FindComponentRecipe(A, GetStringOr(A, TEXT("root_component"))), TEXT("props")), Name);
			if (!Actor && GetObjectOrNull(A, TEXT("landscape")).IsValid())
			{
				Actor = BuildLandscape(Result, World, Level, A, Transform);
				if (!Actor)
				{
					continue;
				}
				ImportProperties(Result, Actor, GetObjectOrNull(A, TEXT("props")), Name, &Deferred);
			}
			else if (!Actor)
			{
				UClass* Class = LoadClassByPath(GetStringOr(A, TEXT("class")));
				if (!Class || !Class->IsChildOf(AActor::StaticClass()))
				{
					AddFail(Result, FString::Printf(TEXT("Actor %s: class %s not found."), *Name, *GetStringOr(A, TEXT("class"))));
					continue;
				}
				FActorSpawnParameters Params;
				Params.Name = FName(*Name);
				Params.NameMode = FActorSpawnParameters::ESpawnActorNameMode::Required_ErrorAndReturnNull;
				Params.OverrideLevel = Level;
				Params.bDeferConstruction = true;
				Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
				Params.ObjectFlags |= RF_Transactional;
				// Packaging as the reference stores it: a level using external actors still keeps some actors in the level
				// package (the navigation mesh, whose built data is saved with the level).
				bool bActorExternal = Level->IsUsingExternalActors();
				A->TryGetBoolField(TEXT("external"), bActorExternal);
				Params.bCreateActorPackage = bActorExternal;
				Actor = World->SpawnActor(Class, &Transform, Params);
				if (!Actor)
				{
					AddFail(Result, FString::Printf(TEXT("Actor %s (%s) could not be spawned."), *Name, *Class->GetName()));
					continue;
				}
				// Instance values (exposed Blueprint variables) before construction, as the details panel provides them.
				ImportProperties(Result, Actor, GetObjectOrNull(A, TEXT("props")), Name, &Deferred);
				Actor->FinishSpawning(Transform);
				if (Level->IsUsingExternalActors() && Actor->IsPackageExternal() != bActorExternal)
				{
					Actor->SetPackageExternal(bActorExternal, /*bShouldDirty*/ false);
				}
				// The spawn parameters' collision override is stored on the actor; a placed actor keeps its class default.
				if (!(GetObjectOrNull(A, TEXT("props")).IsValid() && GetObjectOrNull(A, TEXT("props"))->HasField(TEXT("SpawnCollisionHandlingMethod"))))
				{
					Actor->SpawnCollisionHandlingMethod = Class->GetDefaultObject<AActor>()->SpawnCollisionHandlingMethod;
				}
			}
			else if (Actor->GetName() != Name && !StaticFindObjectFast(UObject::StaticClass(), Level, FName(*Name)))
			{
				Actor->Rename(*Name, nullptr, REN_DontCreateRedirectors | REN_NonTransactional);
			}
			if (Role != TEXT("actor"))
			{
				// World settings carry instanced subobjects (navigation system config) next to their own values.
				TSharedRef<FJsonObject> Own = MakeShared<FJsonObject>();
				Own->SetObjectField(TEXT("props"), GetObjectOrNull(A, TEXT("props")).IsValid() ? GetObjectOrNull(A, TEXT("props")) : MakeShared<FJsonObject>());
				Own->SetArrayField(TEXT("subobjects"), GetArrayOrEmpty(A, TEXT("subobjects")));
				ApplyObjectRecipe(Result, Actor, Own, Name, &Deferred);
			}
			Built.Add(Name, Actor);
			Pending.Add({Actor, A});
		}

		// 3. Volume and builder brushes, components (after every actor exists: attachments cross actors), labels, folders.
		for (const TPair<AActor*, TSharedPtr<FJsonObject>>& Pair : Pending)
		{
			AActor* Actor = Pair.Key;
			const TSharedPtr<FJsonObject>& A = Pair.Value;
			const FString Name = Actor->GetName();
			if (const TSharedPtr<FJsonObject> Builder = GetObjectOrNull(A, TEXT("brush_builder")))
			{
				if (ABrush* Brush = Cast<ABrush>(Actor))
				{
					BuildBrush(Result, World, Brush, Builder, Name);
				}
			}
			for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(A, TEXT("components")))
			{
				const TSharedPtr<FJsonObject> C = Value->AsObject();
				const FString ComponentName = GetStringOr(C, TEXT("name"));
				UActorComponent* Component = FindComponent(Actor, ComponentName);
				if (!Component && GetStringOr(C, TEXT("creation")) == TEXT("Instance"))
				{
					UClass* Class = LoadClassByPath(GetStringOr(C, TEXT("class")));
					if (Class && Class->IsChildOf(UActorComponent::StaticClass()))
					{
						Component = NewObject<UActorComponent>(Actor, Class, FName(*ComponentName), RF_Transactional);
						Component->CreationMethod = EComponentCreationMethod::Instance;
						Actor->AddInstanceComponent(Component);
						Component->RegisterComponent();
					}
				}
				if (!Component)
				{
					if (!GetObjectOrNull(A, TEXT("landscape")).IsValid())
					{
						AddFail(Result, FString::Printf(TEXT("%s: component %s (%s) was not created by the class."), *Name, *ComponentName, *GetStringOr(C, TEXT("creation"))));
					}
					continue;
				}
				const TSharedPtr<FJsonObject> Props = GetObjectOrNull(C, TEXT("props"));
				ImportProperties(Result, Component, Props, Name + TEXT(".") + ComponentName, &Deferred);
				// The edit notifications keep derived editor state current (a mesh's known asset for thumbnails); their
				// other side effects are undone (5.8 sizes a static mesh's MaterialSlotsOverlayMaterial to its slots).
				const FPropertySnapshot BeforeNotify(Component);
				NotifyEdits(Component, Props);
				BeforeNotify.RestoreUnlisted(Component, Props);
				USceneComponent* Scene = Cast<USceneComponent>(Component);
				const FString ParentPath = GetStringOr(C, TEXT("attach_parent"), TEXT("None"));
				if (Scene && ParentPath != TEXT("None"))
				{
					USceneComponent* Parent = FindObject<USceneComponent>(nullptr, *ParentPath);
					if (!Parent)
					{
						AddFail(Result, FString::Printf(TEXT("%s.%s: attach parent %s not found."), *Name, *ComponentName, *ParentPath));
					}
					else if (Scene->GetAttachParent() != Parent)
					{
						const FString Socket = GetStringOr(C, TEXT("attach_socket"), TEXT("None"));
						Scene->AttachToComponent(Parent, FAttachmentTransformRules::KeepRelativeTransform, Socket == TEXT("None") ? NAME_None : FName(*Socket));
					}
				}
			}
			const FString Label = GetStringOr(A, TEXT("label"));
			if (!Label.IsEmpty() && Actor->GetActorLabel(false) != Label)
			{
				Actor->SetActorLabel(Label, /*bMarkDirty*/ true);
			}
			const FString Folder = GetStringOr(A, TEXT("folder_path"), TEXT("None"));
			if (Folder != TEXT("None") && !Folder.IsEmpty())
			{
				Actor->SetFolderPath(FName(*Folder));
			}
		}
		ApplyDeferredImports(Result, Deferred);
		for (const TPair<AActor*, TSharedPtr<FJsonObject>>& Pair : Pending)
		{
			Pair.Key->PostEditChange();
		}
		for (const TPair<AActor*, TSharedPtr<FJsonObject>>& Pair : Pending)
		{
			ApplyExactRelativeTransforms(Result, Pair.Key, Pair.Value);
		}

		// 4. Actors the new map created that the recipe does not contain.
		TArray<TSharedPtr<FJsonValue>> Removed;
		for (AActor* Actor : TArray<AActor*>(Level->Actors))
		{
			// Transient actors (default physics volume, debug managers, abstract nav data) belong to the running world, not the level.
			if (Actor && !Actor->HasAnyFlags(RF_Transient) && !Built.Contains(Actor->GetName()) && !Actor->IsA<ALevelScriptActor>()
				&& Actor != World->GetWorldSettings() && Actor != World->GetDefaultBrush())
			{
				Removed.Add(MakeShared<FJsonValueString>(Actor->GetName() + TEXT(" (") + Actor->GetClass()->GetName() + TEXT(")")));
				World->EditorDestroyActor(Actor, true);
			}
		}
		Report->SetArrayField(TEXT("removed_defaults"), Removed);

		// 5. Level script Blueprint (its compile spawns the level script actor).
		if (const TSharedPtr<FJsonObject> Script = GetObjectOrNull(LevelRecipe, TEXT("level_script")))
		{
			if (ULevelScriptBlueprint* Blueprint = Level->GetLevelScriptBlueprint(/*bDontCreate*/ false))
			{
				TSharedRef<FJsonObject> ScriptReport = MakeShared<FJsonObject>();
				Build::PopulateBlueprint(Result, Blueprint, Script, ScriptReport);
				Report->SetObjectField(TEXT("level_script"), ScriptReport);
			}
			else
			{
				AddFail(Result, PackageName + TEXT(": level script Blueprint could not be created."));
			}
		}

		// 6. Navigation data is built output of the volumes and geometry (as Build > Build Paths does).
		if (UNavigationSystemV1* Navigation = UNavigationSystemV1::GetCurrent(World))
		{
			// An editor world's navigation system starts with ENavigationBuildLock::AsyncLoadLock and releases it from a
			// ticker once no asset is compiling; within one tool call no tick runs, so Build() refused ("navigation build is
			// locked (flags: 0x20)") and the level was saved without navigation data. Finish compilation and release that
			// lock as the ticker does, then build, and check the result instead of assuming it.
			FAssetCompilingManager::Get().FinishAllCompilation();
			Navigation->RemoveNavigationBuildLock(ENavigationBuildLock::AsyncLoadLock, UNavigationSystemV1::ELockRemovalRebuildAction::NoRebuild);
			Navigation->Build();
			int32 Tiles = 0;
			int32 NavMeshes = 0;
			for (TActorIterator<ARecastNavMesh> It(World); It; ++It)
			{
				++NavMeshes;
				Tiles += It->GetNumActiveTiles();
			}
			Report->SetBoolField(TEXT("navigation_built"), NavMeshes == 0 || Tiles > 0);
			Report->SetNumberField(TEXT("navigation_active_tiles"), Tiles);
			if (NavMeshes && !Tiles)
			{
				AddFail(Result, PackageName + TEXT(": navigation build produced no navigation tiles."));
			}
		}

		// 7. Save the map and every actor/object package of the level.
		if (!UEditorLoadingAndSavingUtils::SaveMap(World, PackageName))
		{
			AddFail(Result, PackageName + TEXT(": SaveMap failed."));
		}
		TArray<UPackage*> Packages = PackagesToSave(World);
		if (Packages.Num() && !UEditorLoadingAndSavingUtils::SavePackages(Packages, /*bOnlyDirty*/ false))
		{
			AddFail(Result, PackageName + TEXT(": saving the level's external packages failed."));
		}
		Report->SetNumberField(TEXT("actors"), Built.Num());
		Report->SetNumberField(TEXT("packages_saved"), Packages.Num());

		// 8. Relative transforms the editor recomputes when it loads the level.
		SolveLoadedRelativeTransforms(Result, PackageName, LevelRecipe, Report);
		return GEditor->GetEditorWorldContext().World();
	}

	TArray<UPackage*> PackagesToSave(UWorld* World)
	{
		TArray<UPackage*> Packages;
		if (!World)
		{
			return Packages;
		}
		Packages.Add(World->GetPackage());
		if (ULevel* Level = World->PersistentLevel)
		{
			for (AActor* Actor : Level->Actors)
			{
				if (Actor && Actor->IsPackageExternal())
				{
					Packages.AddUnique(Actor->GetExternalPackage());
				}
			}
			for (UPackage* Package : Level->GetLoadedExternalObjectPackages())
			{
				Packages.AddUnique(Package);
			}
		}
		return Packages;
	}

	FString LeaveSavedEditorWorld()
	{
		UWorld* World = GEditor ? GEditor->GetEditorWorldContext().World() : nullptr;
		if (!World)
		{
			return FString();
		}
		const FString PackageName = World->GetOutermost()->GetName();
		if (!FPackageName::DoesPackageExist(PackageName))
		{
			return FString(); // already an unsaved (blank) map
		}
		UEditorLoadingAndSavingUtils::NewBlankMap(/*bSaveExistingMap*/ false);
		CollectGarbage(GARBAGE_COLLECTION_KEEPFLAGS);
		return PackageName;
	}

	bool ReloadLevel(FALSBridgeResult& Result, const FString& PackageName)
	{
		FString Filename;
		if (!FPackageName::DoesPackageExist(PackageName, &Filename))
		{
			AddFail(Result, PackageName + TEXT(": no map on disk to reload."));
			return false;
		}
		UEditorLoadingAndSavingUtils::NewBlankMap(/*bSaveExistingMap*/ false);
		CollectGarbage(GARBAGE_COLLECTION_KEEPFLAGS);
		if (FindPackage(nullptr, *PackageName))
		{
			AddNotAssessed(Result, PackageName + TEXT(": package still in memory after unloading; the reload may not read the file."));
		}
		UWorld* World = UEditorLoadingAndSavingUtils::LoadMap(FPaths::ConvertRelativePathToFull(Filename));
		if (!World)
		{
			AddFail(Result, PackageName + TEXT(": LoadMap failed."));
			return false;
		}
		// While static meshes are still compiling, the editor defers the construction scripts of the actors that use them
		// (ULevel::DeferRunningConstructionScripts -> FActorDeferredScriptManager) and runs them on a later tick. Finish
		// all asset compilation, which also runs those deferred scripts, so the level is complete before anything reads
		// it; without this, what an export saw depended on mesh compile timing.
		FAssetCompilingManager::Get().FinishAllCompilation();
		return true;
	}

	void UnloadLevel(const FString& PackageName)
	{
		if (GEditor)
		{
			const UWorld* Current = GEditor->GetEditorWorldContext().World();
			if (Current && Current->GetPackage()->GetName() == PackageName)
			{
				UEditorLoadingAndSavingUtils::NewBlankMap(/*bSaveExistingMap*/ false);
				CollectGarbage(GARBAGE_COLLECTION_KEEPFLAGS);
			}
		}
		// A level loaded as a plain asset (e.g. by an export) is not the editor world but still holds the package name.
		if (UPackage* Package = FindPackage(nullptr, *PackageName))
		{
			TArray<UPackage*> Packages = PackagesToSave(UWorld::FindWorldInPackage(Package));
			Packages.AddUnique(Package);
			FText Error;
			UPackageTools::UnloadPackages(Packages, Error, /*bUnloadDirtyPackages*/ true);
			CollectGarbage(GARBAGE_COLLECTION_KEEPFLAGS);
		}
	}

	TArray<FString> PrepareLevelDelete(const FString& PackageName)
	{
		UnloadLevel(PackageName);
		TArray<FString> Directories;
		for (const FString& Path : ULevel::GetExternalActorsPaths(PackageName))
		{
			FString Directory;
			if (FPackageName::TryConvertLongPackageNameToFilename(Path, Directory))
			{
				Directories.Add(FPaths::ConvertRelativePathToFull(Directory));
			}
		}
		for (const FString& Path : ULevel::GetExternalObjectsPaths(PackageName))
		{
			FString Directory;
			if (FPackageName::TryConvertLongPackageNameToFilename(Path, Directory))
			{
				Directories.Add(FPaths::ConvertRelativePathToFull(Directory));
			}
		}
		return Directories;
	}
}
