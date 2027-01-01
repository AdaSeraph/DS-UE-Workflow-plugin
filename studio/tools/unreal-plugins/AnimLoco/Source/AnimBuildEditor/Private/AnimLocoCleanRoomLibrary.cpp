#include "AnimLocoCleanRoomLibrary.h"

#include "AnimPose.h"
#include "Animation/AnimData/IAnimationDataController.h"
#include "Animation/AnimData/IAnimationDataModel.h"
#include "Animation/AnimInstance.h"
#include "Animation/AnimNotifies/AnimNotify.h"
#include "Animation/AnimNotifies/AnimNotifyState.h"
#include "Animation/AnimSequence.h"
#include "Animation/AnimTypes.h"
#include "Animation/Skeleton.h"
#include "Engine/AssetUserData.h"
#include "AssetExportTask.h"
#include "AssetImportTask.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "AssetToolsModule.h"
#include "Dom/JsonObject.h"
#include "Dom/JsonValue.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Exporters/Exporter.h"
#include "Exporters/FbxExportOption.h"
#include "Factories/FbxAnimSequenceImportData.h"
#include "Factories/FbxImportUI.h"
#include "Factories/FbxSkeletalMeshImportData.h"
#include "Factories/FbxStaticMeshImportData.h"
#include "Factories/MaterialFactoryNew.h"
#include "HAL/FileManager.h"
#include "IAssetTools.h"
#include "Materials/Material.h"
#include "Materials/MaterialExpressionConstant.h"
#include "Materials/MaterialExpressionConstant3Vector.h"
#include "MeshDescription.h"
#include "Misc/FileHelper.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "PhysicsAssetUtils.h"
#include "PhysicsEngine/BodySetup.h"
#include "PhysicsEngine/ConstraintInstance.h"
#include "PhysicsEngine/PhysicsAsset.h"
#include "PhysicsEngine/PhysicsConstraintTemplate.h"
#include "PhysicsEngine/SkeletalBodySetup.h"
#include "ReferenceSkeleton.h"
#include "Rendering/SkeletalMeshRenderData.h"
#include "RetargetEditor/IKRetargeterController.h"
#include "Retargeter/IKRetargeter.h"
#include "Retargeter/IKRetargetProcessor.h"
#include "Retargeter/IKRetargetProfile.h"
#include "Rig/IKRigDefinition.h"
#include "RigEditor/IKRigController.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "SkeletalMeshAttributes.h"
#include "StaticMeshAttributes.h"
#include "StaticToSkeletalMeshConverter.h"
#include "UObject/Package.h"
#include "UObject/SavePackage.h"
#include "UObject/UObjectGlobals.h"

namespace
{
	FString JsonToString(const TSharedRef<FJsonObject>& Obj)
	{
		FString Out;
		TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&Out);
		FJsonSerializer::Serialize(Obj, Writer);
		return Out;
	}

	bool ParseJson(const FString& Text, TSharedPtr<FJsonObject>& OutObj)
	{
		TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Text);
		return FJsonSerializer::Deserialize(Reader, OutObj) && OutObj.IsValid();
	}

	FString MakeCleanRoomError(const FString& Msg)
	{
		TSharedRef<FJsonObject> Obj = MakeShared<FJsonObject>();
		Obj->SetBoolField(TEXT("ok"), false);
		Obj->SetStringField(TEXT("error"), Msg);
		return JsonToString(Obj);
	}

	bool SavePackageToDisk(UPackage* Package, UObject* Asset)
	{
		if (!Package || !Asset)
		{
			return false;
		}
		Package->MarkPackageDirty();
		const FString PkgName = Package->GetName();
		const FString FilePath = FPackageName::LongPackageNameToFilename(PkgName, FPackageName::GetAssetPackageExtension());
		IFileManager::Get().MakeDirectory(*FPaths::GetPath(FilePath), true);
		FSavePackageArgs SaveArgs;
		SaveArgs.TopLevelFlags = RF_Public | RF_Standalone;
		SaveArgs.Error = GError;
		SaveArgs.bForceByteSwapping = false;
		SaveArgs.bWarnOfLongFilename = false;
		SaveArgs.SaveFlags = SAVE_None;
		return UPackage::SavePackage(Package, Asset, *FilePath, SaveArgs);
	}

	UPackage* GetOrCreateAssetPackage(const FString& FullPackageName)
	{
		UPackage* Pkg = CreatePackage(*FullPackageName);
		if (Pkg)
		{
			Pkg->FullyLoad();
		}
		return Pkg;
	}

	FVector ReadVec(const TArray<TSharedPtr<FJsonValue>>& Arr, int32 StartIdx = 0)
	{
		if (Arr.Num() < StartIdx + 3)
		{
			return FVector::ZeroVector;
		}
		return FVector(Arr[StartIdx]->AsNumber(), Arr[StartIdx + 1]->AsNumber(), Arr[StartIdx + 2]->AsNumber());
	}

	FQuat ReadQuat(const TArray<TSharedPtr<FJsonValue>>& Arr, int32 StartIdx = 0)
	{
		if (Arr.Num() < StartIdx + 4)
		{
			return FQuat::Identity;
		}
		FQuat Q(Arr[StartIdx]->AsNumber(), Arr[StartIdx + 1]->AsNumber(), Arr[StartIdx + 2]->AsNumber(), Arr[StartIdx + 3]->AsNumber());
		Q.Normalize();
		return Q;
	}

	// Append a beveled-free crisp 12-triangle box spanning [MinP, MaxP] rigidly weighted to BoneIndex.
	void AppendSkinnedBox(
		FMeshDescription& MD,
		FSkeletalMeshAttributes& Attrs,
		FPolygonGroupID PolyGroup,
		const FVector3f& Center,
		const FVector3f& HalfExtent,
		int32 BoneIndex)
	{
		TVertexAttributesRef<FVector3f> Positions = MD.GetVertexPositions();
		TVertexInstanceAttributesRef<FVector3f> Normals = Attrs.GetVertexInstanceNormals();
		TVertexInstanceAttributesRef<FVector2f> UVs = Attrs.GetVertexInstanceUVs();
		FSkinWeightsVertexAttributesRef SkinWeights = Attrs.GetVertexSkinWeights();

		UE::AnimationCore::FBoneWeight BW(static_cast<FBoneIndexType>(BoneIndex), 1.0f);
		UE::AnimationCore::FBoneWeights Weights = UE::AnimationCore::FBoneWeights::Create({ BW });

		const FVector3f P000 = Center + FVector3f(-HalfExtent.X, -HalfExtent.Y, -HalfExtent.Z);
		const FVector3f P100 = Center + FVector3f(+HalfExtent.X, -HalfExtent.Y, -HalfExtent.Z);
		const FVector3f P110 = Center + FVector3f(+HalfExtent.X, +HalfExtent.Y, -HalfExtent.Z);
		const FVector3f P010 = Center + FVector3f(-HalfExtent.X, +HalfExtent.Y, -HalfExtent.Z);
		const FVector3f P001 = Center + FVector3f(-HalfExtent.X, -HalfExtent.Y, +HalfExtent.Z);
		const FVector3f P101 = Center + FVector3f(+HalfExtent.X, -HalfExtent.Y, +HalfExtent.Z);
		const FVector3f P111 = Center + FVector3f(+HalfExtent.X, +HalfExtent.Y, +HalfExtent.Z);
		const FVector3f P011 = Center + FVector3f(-HalfExtent.X, +HalfExtent.Y, +HalfExtent.Z);

		auto AddCorner = [&](const FVector3f& Pos) -> FVertexID
		{
			FVertexID VID = MD.CreateVertex();
			Positions[VID] = Pos;
			SkinWeights.Set(VID, Weights);
			return VID;
		};

		const FVertexID V[8] = {
			AddCorner(P000), AddCorner(P100), AddCorner(P110), AddCorner(P010),
			AddCorner(P001), AddCorner(P101), AddCorner(P111), AddCorner(P011)
		};

		auto AddQuad = [&](int32 A, int32 B, int32 C, int32 D, const FVector3f& Nrm)
		{
			const int32 Idx[4] = { A, B, C, D };
			const FVector2f QuadUV[4] = {
				FVector2f(0.f, 0.f), FVector2f(1.f, 0.f), FVector2f(1.f, 1.f), FVector2f(0.f, 1.f)
			};
			FVertexInstanceID VI[4];
			for (int32 i = 0; i < 4; ++i)
			{
				VI[i] = MD.CreateVertexInstance(V[Idx[i]]);
				Normals[VI[i]] = Nrm;
				UVs.Set(VI[i], 0, QuadUV[i]);
			}
			MD.CreateTriangle(PolyGroup, { VI[0], VI[1], VI[2] });
			MD.CreateTriangle(PolyGroup, { VI[0], VI[2], VI[3] });
		};

		// Outward CCW faces in Unreal LH coordinates (X fwd, Y right, Z up)
		AddQuad(4, 5, 6, 7, FVector3f(0.f, 0.f, 1.f));    // +Z top
		AddQuad(0, 3, 2, 1, FVector3f(0.f, 0.f, -1.f));   // -Z bottom
		AddQuad(1, 2, 6, 5, FVector3f(1.f, 0.f, 0.f));    // +X front
		AddQuad(3, 0, 4, 7, FVector3f(-1.f, 0.f, 0.f));   // -X back
		AddQuad(2, 3, 7, 6, FVector3f(0.f, 1.f, 0.f));    // +Y right
		AddQuad(0, 1, 5, 4, FVector3f(0.f, -1.f, 0.f));   // -Y left
	}

	void AppendOrientedSegmentBox(
		FMeshDescription& MD,
		FSkeletalMeshAttributes& Attrs,
		FPolygonGroupID PolyGroup,
		const FVector& A,
		const FVector& B,
		float ThicknessY,
		float ThicknessZ,
		int32 BoneIndex)
	{
		FVector Mid = (A + B) * 0.5;
		FVector Diff = B - A;
		float Len = static_cast<float>(Diff.Size());
		if (Len < 1.0f)
		{
			AppendSkinnedBox(MD, Attrs, PolyGroup, FVector3f(Mid), FVector3f(ThicknessY, ThicknessY, ThicknessZ), BoneIndex);
			return;
		}
		FVector Dir = Diff / Len;
		FVector UpRef = (FMath::Abs(Dir.Z) > 0.92) ? FVector(1, 0, 0) : FVector(0, 0, 1);
		FVector Side = FVector::CrossProduct(UpRef, Dir).GetSafeNormal();
		FVector Up = FVector::CrossProduct(Dir, Side).GetSafeNormal();
		const FMatrix Rot(Dir, Side, Up, Mid);

		TVertexAttributesRef<FVector3f> Positions = MD.GetVertexPositions();
		TVertexInstanceAttributesRef<FVector3f> Normals = Attrs.GetVertexInstanceNormals();
		TVertexInstanceAttributesRef<FVector2f> UVs = Attrs.GetVertexInstanceUVs();
		FSkinWeightsVertexAttributesRef SkinWeights = Attrs.GetVertexSkinWeights();

		UE::AnimationCore::FBoneWeight BW(static_cast<FBoneIndexType>(BoneIndex), 1.0f);
		UE::AnimationCore::FBoneWeights Weights = UE::AnimationCore::FBoneWeights::Create({ BW });

		const float hx = Len * 0.5f + 1.0f;
		const float hy = FMath::Max(1.5f, ThicknessY);
		const float hz = FMath::Max(1.5f, ThicknessZ);
		const FVector LocalCorners[8] = {
			FVector(-hx, -hy, -hz), FVector(+hx, -hy, -hz), FVector(+hx, +hy, -hz), FVector(-hx, +hy, -hz),
			FVector(-hx, -hy, +hz), FVector(+hx, -hy, +hz), FVector(+hx, +hy, +hz), FVector(-hx, +hy, +hz)
		};
		FVertexID V[8];
		for (int32 i = 0; i < 8; ++i)
		{
			V[i] = MD.CreateVertex();
			Positions[V[i]] = FVector3f(FVector(Rot.TransformPosition(LocalCorners[i])));
			SkinWeights.Set(V[i], Weights);
		}
		auto AddQuad = [&](int32 AIdx, int32 BIdx, int32 CIdx, int32 DIdx, const FVector& LocalNrm)
		{
			const int32 Idx[4] = { AIdx, BIdx, CIdx, DIdx };
			const FVector2f QuadUV[4] = {
				FVector2f(0.f, 0.f), FVector2f(1.f, 0.f), FVector2f(1.f, 1.f), FVector2f(0.f, 1.f)
			};
			const FVector3f Nrm = FVector3f(FVector(Rot.TransformVector(LocalNrm)).GetSafeNormal());
			FVertexInstanceID VI[4];
			for (int32 i = 0; i < 4; ++i)
			{
				VI[i] = MD.CreateVertexInstance(V[Idx[i]]);
				Normals[VI[i]] = Nrm;
				UVs.Set(VI[i], 0, QuadUV[i]);
			}
			MD.CreateTriangle(PolyGroup, { VI[0], VI[1], VI[2] });
			MD.CreateTriangle(PolyGroup, { VI[0], VI[2], VI[3] });
		};
		AddQuad(4, 5, 6, 7, FVector(0, 0, 1));
		AddQuad(0, 3, 2, 1, FVector(0, 0, -1));
		AddQuad(1, 2, 6, 5, FVector(1, 0, 0));
		AddQuad(3, 0, 4, 7, FVector(-1, 0, 0));
		AddQuad(2, 3, 7, 6, FVector(0, 1, 0));
		AddQuad(0, 1, 5, 4, FVector(0, -1, 0));
	}
}

FString UAnimLocoCleanRoomLibrary::CreateCleanMaterial(
	const FString& PackagePath,
	const FString& AssetName,
	FLinearColor BaseColor,
	float Roughness,
	float Metallic,
	float Opacity)
{
	const FString CleanPath = PackagePath.TrimStartAndEnd().Replace(TEXT("\\"), TEXT("/"));
	const FString FullPkg = CleanPath / AssetName;
	if (!FullPkg.StartsWith(TEXT("/Game/")))
	{
		return MakeCleanRoomError(FString::Printf(TEXT("Material path must start with /Game/: %s"), *FullPkg));
	}

	UPackage* Pkg = GetOrCreateAssetPackage(FullPkg);
	if (!Pkg)
	{
		return MakeCleanRoomError(FString::Printf(TEXT("Failed creating package: %s"), *FullPkg));
	}

	UMaterial* Mat = FindObject<UMaterial>(Pkg, *AssetName);
	if (!Mat)
	{
		UMaterialFactoryNew* Factory = NewObject<UMaterialFactoryNew>();
		Mat = Cast<UMaterial>(Factory->FactoryCreateNew(
			UMaterial::StaticClass(), Pkg, *AssetName, RF_Public | RF_Standalone, nullptr, GWarn));
	}
	if (!Mat)
	{
		return MakeCleanRoomError(FString::Printf(TEXT("Failed creating UMaterial: %s"), *FullPkg));
	}

	UMaterialEditorOnlyData* EditorData = Mat->GetEditorOnlyData();
	Mat->GetExpressionCollection().Empty();

	UMaterialExpressionConstant3Vector* ColorExpr = NewObject<UMaterialExpressionConstant3Vector>(Mat);
	ColorExpr->Constant = BaseColor;
	ColorExpr->MaterialExpressionEditorX = -260;
	ColorExpr->MaterialExpressionEditorY = -60;
	Mat->GetExpressionCollection().AddExpression(ColorExpr);
	EditorData->BaseColor.Expression = ColorExpr;

	UMaterialExpressionConstant* RoughExpr = NewObject<UMaterialExpressionConstant>(Mat);
	RoughExpr->R = Roughness;
	RoughExpr->MaterialExpressionEditorX = -260;
	RoughExpr->MaterialExpressionEditorY = 80;
	Mat->GetExpressionCollection().AddExpression(RoughExpr);
	EditorData->Roughness.Expression = RoughExpr;

	UMaterialExpressionConstant* MetalExpr = NewObject<UMaterialExpressionConstant>(Mat);
	MetalExpr->R = Metallic;
	MetalExpr->MaterialExpressionEditorX = -260;
	MetalExpr->MaterialExpressionEditorY = 160;
	Mat->GetExpressionCollection().AddExpression(MetalExpr);
	EditorData->Metallic.Expression = MetalExpr;

	if (Opacity < 0.995f)
	{
		Mat->BlendMode = BLEND_Translucent;
		Mat->TwoSided = true;
		UMaterialExpressionConstant* OpExpr = NewObject<UMaterialExpressionConstant>(Mat);
		OpExpr->R = Opacity;
		OpExpr->MaterialExpressionEditorX = -260;
		OpExpr->MaterialExpressionEditorY = 240;
		Mat->GetExpressionCollection().AddExpression(OpExpr);
		EditorData->Opacity.Expression = OpExpr;
	}
	else
	{
		Mat->BlendMode = BLEND_Opaque;
		Mat->TwoSided = false;
	}

	Mat->PreEditChange(nullptr);
	Mat->PostEditChange();
	FAssetRegistryModule::AssetCreated(Mat);
	const bool bSaved = SavePackageToDisk(Pkg, Mat);

	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	Out->SetBoolField(TEXT("ok"), bSaved);
	Out->SetStringField(TEXT("path"), FullPkg);
	return JsonToString(Out);
}

FString UAnimLocoCleanRoomLibrary::CreateSyntheticSkeletalAssetFromJson(const FString& SpecJson)
{
	TSharedPtr<FJsonObject> Root;
	if (!ParseJson(SpecJson, Root))
	{
		return MakeCleanRoomError(TEXT("Invalid JSON in CreateSyntheticSkeletalAssetFromJson"));
	}

	const FString PackagePath = Root->GetStringField(TEXT("package_path")).Replace(TEXT("\\"), TEXT("/"));
	const FString SkelName = Root->GetStringField(TEXT("skeleton_name"));
	const FString MeshName = Root->GetStringField(TEXT("mesh_name"));
	const FString MatPath = Root->HasField(TEXT("material_path")) ? Root->GetStringField(TEXT("material_path")) : FString();
	const FString AccentMatPath = Root->HasField(TEXT("accent_material_path")) ? Root->GetStringField(TEXT("accent_material_path")) : MatPath;

	if (!PackagePath.StartsWith(TEXT("/Game/")))
	{
		return MakeCleanRoomError(FString::Printf(TEXT("package_path must be under /Game/: %s"), *PackagePath));
	}

	const TArray<TSharedPtr<FJsonValue>>* BonesArr = nullptr;
	if (!Root->TryGetArrayField(TEXT("bones"), BonesArr) || !BonesArr || BonesArr->Num() == 0)
	{
		return MakeCleanRoomError(TEXT("Missing non-empty 'bones' array"));
	}

	// Build component-space ref transforms and parent map
	struct FBoneRec
	{
		FName Name;
		FName Parent;
		int32 ParentIdx = INDEX_NONE;
		FTransform CompTf = FTransform::Identity;
		FTransform LocalTf = FTransform::Identity;
	};
	TArray<FBoneRec> Bones;
	TMap<FName, int32> BoneIndexMap;
	for (const TSharedPtr<FJsonValue>& BV : *BonesArr)
	{
		TSharedPtr<FJsonObject> BO = BV->AsObject();
		if (!BO.IsValid())
		{
			continue;
		}
		FBoneRec Rec;
		Rec.Name = FName(*BO->GetStringField(TEXT("name")));
		if (BO->HasTypedField<EJson::String>(TEXT("parent")))
		{
			const FString PStr = BO->GetStringField(TEXT("parent"));
			Rec.Parent = PStr.IsEmpty() ? NAME_None : FName(*PStr);
		}
		const TArray<TSharedPtr<FJsonValue>>* PosArr = nullptr;
		if (BO->TryGetArrayField(TEXT("pos"), PosArr) && PosArr)
		{
			Rec.CompTf.SetTranslation(ReadVec(*PosArr));
		}
		const TArray<TSharedPtr<FJsonValue>>* RotArr = nullptr;
		if (BO->TryGetArrayField(TEXT("rot"), RotArr) && RotArr)
		{
			Rec.CompTf.SetRotation(ReadQuat(*RotArr));
		}
		BoneIndexMap.Add(Rec.Name, Bones.Num());
		Bones.Add(Rec);
	}

	for (int32 i = 0; i < Bones.Num(); ++i)
	{
		if (Bones[i].Parent != NAME_None)
		{
			if (const int32* PIdx = BoneIndexMap.Find(Bones[i].Parent))
			{
				Bones[i].ParentIdx = *PIdx;
				Bones[i].LocalTf = Bones[i].CompTf.GetRelativeTransform(Bones[*PIdx].CompTf);
			}
		}
		else
		{
			Bones[i].LocalTf = Bones[i].CompTf;
		}
	}

	// Build FReferenceSkeleton
	FReferenceSkeleton RefSkel;
	{
		FReferenceSkeletonModifier Mod(RefSkel, nullptr);
		for (int32 i = 0; i < Bones.Num(); ++i)
		{
			Mod.Add(FMeshBoneInfo(Bones[i].Name, Bones[i].Name.ToString(), Bones[i].ParentIdx), Bones[i].LocalTf);
		}
	}

	// Build crisp stylized FMeshDescription rigidly weighted to the non-standard bone hierarchy
	FMeshDescription MD;
	FSkeletalMeshAttributes Attrs(MD);
	Attrs.Register();

	TPolygonGroupAttributesRef<FName> SlotNames = Attrs.GetPolygonGroupMaterialSlotNames();
	const FPolygonGroupID PrimaryPG = MD.CreatePolygonGroup();
	SlotNames[PrimaryPG] = TEXT("PrimaryMat");
	const FPolygonGroupID AccentPG = MD.CreatePolygonGroup();
	SlotNames[AccentPG] = TEXT("AccentMat");

	const TArray<TSharedPtr<FJsonValue>>* PartsArr = nullptr;
	if (Root->TryGetArrayField(TEXT("mesh_parts"), PartsArr) && PartsArr && PartsArr->Num() > 0)
	{
		for (const TSharedPtr<FJsonValue>& PV : *PartsArr)
		{
			TSharedPtr<FJsonObject> PO = PV->AsObject();
			if (!PO.IsValid())
			{
				continue;
			}
			const FName BName(*PO->GetStringField(TEXT("bone")));
			const int32* BIdxPtr = BoneIndexMap.Find(BName);
			if (!BIdxPtr)
			{
				continue;
			}
			const FPolygonGroupID PG = (PO->HasField(TEXT("accent")) && PO->GetBoolField(TEXT("accent"))) ? AccentPG : PrimaryPG;
			if (PO->HasField(TEXT("to_bone")))
			{
				const int32* ToIdx = BoneIndexMap.Find(FName(*PO->GetStringField(TEXT("to_bone"))));
				if (ToIdx)
				{
					const float TY = PO->HasField(TEXT("thickness_y")) ? static_cast<float>(PO->GetNumberField(TEXT("thickness_y"))) : 5.0f;
					const float TZ = PO->HasField(TEXT("thickness_z")) ? static_cast<float>(PO->GetNumberField(TEXT("thickness_z"))) : 5.0f;
					AppendOrientedSegmentBox(MD, Attrs, PG, Bones[*BIdxPtr].CompTf.GetTranslation(), Bones[*ToIdx].CompTf.GetTranslation(), TY, TZ, *BIdxPtr);
					continue;
				}
			}
			const TArray<TSharedPtr<FJsonValue>>* CenterArr = nullptr;
			const TArray<TSharedPtr<FJsonValue>>* HalfArr = nullptr;
			FVector3f Center = FVector3f(Bones[*BIdxPtr].CompTf.GetTranslation());
			if (PO->TryGetArrayField(TEXT("center"), CenterArr) && CenterArr)
			{
				Center = FVector3f(ReadVec(*CenterArr));
			}
			FVector3f Half(6.0f, 6.0f, 6.0f);
			if (PO->TryGetArrayField(TEXT("half_extent"), HalfArr) && HalfArr)
			{
				Half = FVector3f(ReadVec(*HalfArr));
			}
			AppendSkinnedBox(MD, Attrs, PG, Center, Half, *BIdxPtr);
		}
	}
	else
	{
		// Fallback: generate bone-connected boxes automatically
		for (int32 i = 1; i < Bones.Num(); ++i)
		{
			if (Bones[i].ParentIdx > 0)
			{
				AppendOrientedSegmentBox(MD, Attrs, PrimaryPG, Bones[Bones[i].ParentIdx].CompTf.GetTranslation(), Bones[i].CompTf.GetTranslation(), 4.5f, 4.5f, Bones[i].ParentIdx);
			}
		}
	}

	// Load clean materials
	UMaterialInterface* PrimaryMat = MatPath.IsEmpty() ? nullptr : LoadObject<UMaterialInterface>(nullptr, *MatPath);
	UMaterialInterface* AccentMat = AccentMatPath.IsEmpty() ? PrimaryMat : LoadObject<UMaterialInterface>(nullptr, *AccentMatPath);
	if (!PrimaryMat)
	{
		PrimaryMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
	}
	if (!AccentMat)
	{
		AccentMat = PrimaryMat;
	}

	TArray<FSkeletalMaterial> Materials;
	Materials.Add(FSkeletalMaterial(PrimaryMat, true, false, TEXT("PrimaryMat"), TEXT("PrimaryMat")));
	Materials.Add(FSkeletalMaterial(AccentMat, true, false, TEXT("AccentMat"), TEXT("AccentMat")));

	// Create USkeleton and USkeletalMesh
	const FString SkelPkgName = PackagePath / SkelName;
	const FString MeshPkgName = PackagePath / MeshName;
	UPackage* SkelPkg = GetOrCreateAssetPackage(SkelPkgName);
	UPackage* MeshPkg = GetOrCreateAssetPackage(MeshPkgName);
	if (!SkelPkg || !MeshPkg)
	{
		return MakeCleanRoomError(TEXT("Failed creating Skeleton/SkeletalMesh packages"));
	}

	// Always build into a clean USkeleton / USkeletalMesh object name
	USkeleton* Skel = FindObject<USkeleton>(SkelPkg, *SkelName);
	if (Skel)
	{
		Skel->Rename(nullptr, GetTransientPackage(), REN_DontCreateRedirectors | REN_AllowPackageLinkerMismatch | REN_NonTransactional);
	}
	Skel = NewObject<USkeleton>(SkelPkg, *SkelName, RF_Public | RF_Standalone);

	USkeletalMesh* Mesh = FindObject<USkeletalMesh>(MeshPkg, *MeshName);
	if (Mesh)
	{
		Mesh->Rename(nullptr, GetTransientPackage(), REN_DontCreateRedirectors | REN_AllowPackageLinkerMismatch | REN_NonTransactional);
	}
	Mesh = NewObject<USkeletalMesh>(MeshPkg, *MeshName, RF_Public | RF_Standalone);

	TArray<const FMeshDescription*> MDViews;
	MDViews.Add(&MD);
	FStaticToSkeletalMeshConverter::FInitializationParams InitParams;
	InitParams.Materials = Materials;
	InitParams.bRecomputeNormals = false;
	InitParams.bRecomputeTangents = true;
	InitParams.bCacheOptimize = true;

	const bool bBuilt = FStaticToSkeletalMeshConverter::InitializeSkeletalMeshFromMeshDescriptions(Mesh, MDViews, RefSkel, InitParams);
	if (!bBuilt)
	{
		return MakeCleanRoomError(FString::Printf(TEXT("InitializeSkeletalMeshFromMeshDescriptions failed for %s"), *MeshPkgName));
	}

	// Strictly ZERO PostProcessAnimBlueprint (clean-room guarantee)
	Mesh->SetPostProcessAnimBlueprint(nullptr);
	Skel->MergeAllBonesToBoneTree(Mesh);
	Mesh->SetSkeleton(Skel);
	Mesh->CalculateExtendedBounds();
	Mesh->PostEditChange();

	FAssetRegistryModule::AssetCreated(Skel);
	FAssetRegistryModule::AssetCreated(Mesh);
	const bool bSkelSaved = SavePackageToDisk(SkelPkg, Skel);
	const bool bMeshSaved = SavePackageToDisk(MeshPkg, Mesh);

	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	Out->SetBoolField(TEXT("ok"), bSkelSaved && bMeshSaved);
	Out->SetStringField(TEXT("skeleton_path"), SkelPkgName);
	Out->SetStringField(TEXT("mesh_path"), MeshPkgName);
	Out->SetNumberField(TEXT("bone_count"), Bones.Num());
	Out->SetNumberField(TEXT("vertex_count"), MD.Vertices().Num());
	Out->SetNumberField(TEXT("triangle_count"), MD.Triangles().Num());
	return JsonToString(Out);
}

FString UAnimLocoCleanRoomLibrary::CreateOrUpdateAnimSequenceFromJson(const FString& SpecJson)
{
	TSharedPtr<FJsonObject> Root;
	if (!ParseJson(SpecJson, Root))
	{
		return MakeCleanRoomError(TEXT("Invalid JSON in CreateOrUpdateAnimSequenceFromJson"));
	}

	const FString PackagePath = Root->GetStringField(TEXT("package_path")).Replace(TEXT("\\"), TEXT("/"));
	const FString AssetName = Root->GetStringField(TEXT("asset_name"));
	const FString SkelPath = Root->GetStringField(TEXT("skeleton_path"));
	const bool bRootMotion = Root->HasField(TEXT("root_motion")) && Root->GetBoolField(TEXT("root_motion"));
	const bool bForceRootLock = Root->HasField(TEXT("force_root_lock")) ? Root->GetBoolField(TEXT("force_root_lock")) : !bRootMotion;
	const int32 SampleRate = Root->HasField(TEXT("sample_rate")) ? FMath::Max(1, static_cast<int32>(Root->GetNumberField(TEXT("sample_rate")))) : 30;

	if (!PackagePath.StartsWith(TEXT("/Game/")))
	{
		return MakeCleanRoomError(FString::Printf(TEXT("AnimSequence path must be under /Game/: %s"), *PackagePath));
	}

	const FString CleanSkelPkg = SkelPath.Contains(TEXT(".")) ? SkelPath.Left(SkelPath.Find(TEXT("."))) : SkelPath;
	USkeleton* Skel = LoadObject<USkeleton>(nullptr, *(CleanSkelPkg + TEXT(".") + FPaths::GetBaseFilename(CleanSkelPkg)));
	if (!Skel)
	{
		return MakeCleanRoomError(FString::Printf(TEXT("Could not load skeleton: %s"), *SkelPath));
	}

	const TArray<TSharedPtr<FJsonValue>>* TimesArr = nullptr;
	if (!Root->TryGetArrayField(TEXT("times"), TimesArr) || !TimesArr || TimesArr->Num() < 2)
	{
		return MakeCleanRoomError(TEXT("Missing 'times' array with >= 2 samples"));
	}
	const int32 NumKeys = TimesArr->Num();
	const TSharedPtr<FJsonObject>* TracksObj = nullptr;
	if (!Root->TryGetObjectField(TEXT("tracks"), TracksObj) || !TracksObj || !(*TracksObj).IsValid())
	{
		return MakeCleanRoomError(TEXT("Missing 'tracks' object"));
	}

	const FReferenceSkeleton& RefSkel = Skel->GetReferenceSkeleton();
	const int32 NumBones = RefSkel.GetNum();
	if (NumBones <= 0)
	{
		return MakeCleanRoomError(TEXT("Target USkeleton has 0 bones"));
	}

	// Evaluate ref component-space pose for fallback bones
	TArray<FTransform> RefCompPose;
	RefCompPose.SetNum(NumBones);
	for (int32 b = 0; b < NumBones; ++b)
	{
		const int32 PIdx = RefSkel.GetParentIndex(b);
		const FTransform Local = RefSkel.GetRefBonePose()[b];
		RefCompPose[b] = (PIdx != INDEX_NONE) ? (Local * RefCompPose[PIdx]) : Local;
	}

	// Sample component-space pose for every bone & keyframe, then convert cleanly to local-space
	TArray<TArray<FVector>> LocalPos;
	TArray<TArray<FQuat>> LocalRot;
	TArray<TArray<FVector>> LocalScale;
	LocalPos.SetNum(NumBones);
	LocalRot.SetNum(NumBones);
	LocalScale.SetNum(NumBones);
	for (int32 b = 0; b < NumBones; ++b)
	{
		LocalPos[b].SetNum(NumKeys);
		LocalRot[b].SetNum(NumKeys);
		LocalScale[b].Init(FVector::OneVector, NumKeys);
	}

	TArray<FTransform> FrameCompPose;
	FrameCompPose.SetNum(NumBones);
	for (int32 k = 0; k < NumKeys; ++k)
	{
		for (int32 b = 0; b < NumBones; ++b)
		{
			const FString BName = RefSkel.GetBoneName(b).ToString();
			const TArray<TSharedPtr<FJsonValue>>* TrackArr = nullptr;
			if ((*TracksObj)->TryGetArrayField(BName, TrackArr) && TrackArr && k < TrackArr->Num())
			{
				const TArray<TSharedPtr<FJsonValue>>* PoseArr = nullptr;
				if ((*TrackArr)[k]->TryGetArray(PoseArr) && PoseArr && PoseArr->Num() >= 7)
				{
					FrameCompPose[b] = FTransform(ReadQuat(*PoseArr, 3), ReadVec(*PoseArr, 0), FVector::OneVector);
					continue;
				}
			}
			// Fallback: maintain bone's relative offset from animated parent (or ref comp pose)
			const int32 PIdx = RefSkel.GetParentIndex(b);
			FrameCompPose[b] = (PIdx != INDEX_NONE) ? (RefSkel.GetRefBonePose()[b] * FrameCompPose[PIdx]) : RefCompPose[b];
		}

		for (int32 b = 0; b < NumBones; ++b)
		{
			const int32 PIdx = RefSkel.GetParentIndex(b);
			const FTransform Rel = (PIdx != INDEX_NONE)
				? FrameCompPose[b].GetRelativeTransform(FrameCompPose[PIdx])
				: FrameCompPose[b];
			LocalPos[b][k] = Rel.GetTranslation();
			LocalRot[b][k] = Rel.GetRotation().GetNormalized();
			if (k > 0 && (LocalRot[b][k] | LocalRot[b][k - 1]) < 0.0f)
			{
				LocalRot[b][k] = LocalRot[b][k] * -1.0;
			}
			LocalScale[b][k] = FVector::OneVector;
		}
	}

	const FString FullPkg = PackagePath / AssetName;
	UPackage* Pkg = GetOrCreateAssetPackage(FullPkg);
	if (!Pkg)
	{
		return MakeCleanRoomError(FString::Printf(TEXT("Failed creating AnimSequence package: %s"), *FullPkg));
	}
	UAnimSequence* Seq = FindObject<UAnimSequence>(Pkg, *AssetName);
	const bool bIsNewSeq = (Seq == nullptr);
	if (!Seq)
	{
		Seq = NewObject<UAnimSequence>(Pkg, *AssetName, RF_Public | RF_Standalone);
	}
	Seq->SetSkeleton(Skel);

	IAnimationDataController& Ctrl = Seq->GetController();
	if (bIsNewSeq || !Seq->GetDataModelInterface())
	{
		Ctrl.InitializeModel();
	}
	Ctrl.OpenBracket(FText::FromString(TEXT("PopulateCleanRoomAnimSequence")), false);
	Ctrl.RemoveAllBoneTracks(false);
	Ctrl.SetFrameRate(FFrameRate(SampleRate, 1), false);
	Ctrl.SetNumberOfFrames(FFrameNumber(NumKeys - 1), false);
	for (int32 b = 0; b < NumBones; ++b)
	{
		const FName BName = RefSkel.GetBoneName(b);
		Ctrl.AddBoneCurve(BName, false);
		Ctrl.SetBoneTrackKeys(BName, LocalPos[b], LocalRot[b], LocalScale[b], false);
	}
	Ctrl.NotifyPopulated();
	Ctrl.CloseBracket(false);

	Seq->bEnableRootMotion = bRootMotion;
	Seq->bForceRootLock = bForceRootLock;
	Seq->RootMotionRootLock = ERootMotionRootLock::RefPose;
	Seq->PostEditChange();

	FAssetRegistryModule::AssetCreated(Seq);
	const bool bSaved = SavePackageToDisk(Pkg, Seq);

	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	Out->SetBoolField(TEXT("ok"), bSaved);
	Out->SetStringField(TEXT("path"), FullPkg);
	Out->SetNumberField(TEXT("frames"), NumKeys);
	Out->SetNumberField(TEXT("bones_written"), NumBones);
	Out->SetBoolField(TEXT("root_motion"), bRootMotion);
	Out->SetNumberField(TEXT("length"), Seq->GetPlayLength());
	return JsonToString(Out);
}

FString UAnimLocoCleanRoomLibrary::ImportRawFbxBatch(const FString& BatchJson)
{
	TSharedPtr<FJsonObject> Root;
	if (!ParseJson(BatchJson, Root))
	{
		return MakeCleanRoomError(TEXT("Invalid JSON in ImportRawFbxBatch"));
	}
	const TArray<TSharedPtr<FJsonValue>>* Items = nullptr;
	if (!Root->TryGetArrayField(TEXT("items"), Items) || !Items)
	{
		return MakeCleanRoomError(TEXT("Missing 'items' array"));
	}

	IAssetTools& AT = FModuleManager::LoadModuleChecked<FAssetToolsModule>(TEXT("AssetTools")).Get();
	TArray<TSharedPtr<FJsonValue>> Results;
	int32 OkCount = 0;
	int32 FailCount = 0;

	for (const TSharedPtr<FJsonValue>& ItemVal : *Items)
	{
		TSharedPtr<FJsonObject> Item = ItemVal->AsObject();
		if (!Item.IsValid())
		{
			continue;
		}
		const FString FbxPath = Item->GetStringField(TEXT("fbx_path"));
		const FString DestPath = Item->GetStringField(TEXT("dest_path")).Replace(TEXT("\\"), TEXT("/"));
		const FString DestName = Item->GetStringField(TEXT("dest_name"));
		const FString Kind = Item->HasField(TEXT("kind")) ? Item->GetStringField(TEXT("kind")).ToLower() : TEXT("anim");
		const FString SkelPath = Item->HasField(TEXT("skeleton_path")) ? Item->GetStringField(TEXT("skeleton_path")) : FString();

		TSharedRef<FJsonObject> R = MakeShared<FJsonObject>();
		R->SetStringField(TEXT("dest"), DestPath / DestName);

		if (!FPaths::FileExists(FbxPath))
		{
			R->SetBoolField(TEXT("ok"), false);
			R->SetStringField(TEXT("error"), TEXT("Missing FBX file"));
			Results.Add(MakeShared<FJsonValueObject>(R));
			++FailCount;
			continue;
		}

		UAssetImportTask* Task = NewObject<UAssetImportTask>();
		Task->Filename = FbxPath;
		Task->DestinationPath = DestPath;
		Task->DestinationName = DestName;
		Task->bAutomated = true;
		Task->bReplaceExisting = true;
		Task->bSave = true;

		UFbxImportUI* UI = NewObject<UFbxImportUI>();
		UI->bImportMaterials = false;
		UI->bImportTextures = false;
		UI->bCreatePhysicsAsset = false;

		if (Kind == TEXT("skeletal"))
		{
			UI->bImportMesh = true;
			UI->bImportAsSkeletal = true;
			UI->bImportAnimations = false;
			UI->MeshTypeToImport = FBXIT_SkeletalMesh;
			UI->SkeletalMeshImportData->bImportMorphTargets = false;
			UI->SkeletalMeshImportData->bUseT0AsRefPose = false;
			if (!SkelPath.IsEmpty())
			{
				const FString Clean = SkelPath.Contains(TEXT(".")) ? SkelPath.Left(SkelPath.Find(TEXT("."))) : SkelPath;
				UI->Skeleton = LoadObject<USkeleton>(nullptr, *(Clean + TEXT(".") + FPaths::GetBaseFilename(Clean)));
			}
		}
		else if (Kind == TEXT("static"))
		{
			UI->bImportMesh = true;
			UI->bImportAsSkeletal = false;
			UI->bImportAnimations = false;
			UI->MeshTypeToImport = FBXIT_StaticMesh;
			UI->StaticMeshImportData->bCombineMeshes = true;
			UI->StaticMeshImportData->bGenerateLightmapUVs = false;
		}
		else
		{
			UI->bImportMesh = false;
			UI->bImportAnimations = true;
			UI->MeshTypeToImport = FBXIT_Animation;
			UI->AnimSequenceImportData->bImportMeshesInBoneHierarchy = false;
			UI->AnimSequenceImportData->AnimationLength = FBXALIT_ExportedTime;
			UI->AnimSequenceImportData->bUseDefaultSampleRate = true;
			UI->AnimSequenceImportData->bImportCustomAttribute = false;
			if (!SkelPath.IsEmpty())
			{
				const FString Clean = SkelPath.Contains(TEXT(".")) ? SkelPath.Left(SkelPath.Find(TEXT("."))) : SkelPath;
				UI->Skeleton = LoadObject<USkeleton>(nullptr, *(Clean + TEXT(".") + FPaths::GetBaseFilename(Clean)));
			}
		}
		Task->Options = UI;
		TArray<UAssetImportTask*> Tasks;
		Tasks.Add(Task);
		AT.ImportAssetTasks(Tasks);

		const bool bOk = Task->ImportedObjectPaths.Num() > 0;
		R->SetBoolField(TEXT("ok"), bOk);
		TArray<TSharedPtr<FJsonValue>> ImpPaths;
		for (const FString& P : Task->ImportedObjectPaths)
		{
			ImpPaths.Add(MakeShared<FJsonValueString>(P));
		}
		R->SetArrayField(TEXT("imported_paths"), ImpPaths);
		Results.Add(MakeShared<FJsonValueObject>(R));
		if (bOk)
		{
			++OkCount;
		}
		else
		{
			++FailCount;
		}
	}

	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	Out->SetBoolField(TEXT("ok"), FailCount == 0);
	Out->SetNumberField(TEXT("ok_count"), OkCount);
	Out->SetNumberField(TEXT("fail_count"), FailCount);
	Out->SetArrayField(TEXT("results"), Results);
	return JsonToString(Out);
}

FString UAnimLocoCleanRoomLibrary::ExportFbxBatch(const FString& BatchJson)
{
	TSharedPtr<FJsonObject> Root;
	if (!ParseJson(BatchJson, Root))
	{
		return MakeCleanRoomError(TEXT("Invalid JSON in ExportFbxBatch"));
	}
	const TArray<TSharedPtr<FJsonValue>>* Items = nullptr;
	if (!Root->TryGetArrayField(TEXT("items"), Items) || !Items)
	{
		return MakeCleanRoomError(TEXT("Missing 'items' array"));
	}

	TArray<TSharedPtr<FJsonValue>> Results;
	int32 OkCount = 0;
	int32 FailCount = 0;

	for (const TSharedPtr<FJsonValue>& ItemVal : *Items)
	{
		TSharedPtr<FJsonObject> Item = ItemVal->AsObject();
		if (!Item.IsValid())
		{
			continue;
		}
		const FString AssetPath = Item->GetStringField(TEXT("asset_path"));
		const FString OutFile = Item->GetStringField(TEXT("fbx_path"));
		IFileManager::Get().MakeDirectory(*FPaths::GetPath(OutFile), true);

		const FString Clean = AssetPath.Contains(TEXT(".")) ? AssetPath : (AssetPath + TEXT(".") + FPaths::GetBaseFilename(AssetPath));
		UObject* Asset = LoadObject<UObject>(nullptr, *Clean);
		TSharedRef<FJsonObject> R = MakeShared<FJsonObject>();
		R->SetStringField(TEXT("asset"), AssetPath);
		R->SetStringField(TEXT("fbx"), OutFile);

		if (!Asset || !(Asset->IsA<UAnimSequence>() || Asset->IsA<USkeletalMesh>() || Asset->IsA<UStaticMesh>()))
		{
			R->SetBoolField(TEXT("ok"), false);
			R->SetStringField(TEXT("error"), TEXT("Asset missing or disallowed class (only AnimSequence/SkeletalMesh/StaticMesh allowed)"));
			Results.Add(MakeShared<FJsonValueObject>(R));
			++FailCount;
			continue;
		}

		UAssetExportTask* Task = NewObject<UAssetExportTask>();
		Task->Object = Asset;
		Task->Filename = OutFile;
		Task->bSelected = false;
		Task->bReplaceIdentical = true;
		Task->bPrompt = false;
		Task->bAutomated = true;
		Task->bUseFileArchive = false;
		Task->bWriteEmptyFiles = false;

		UFbxExportOption* Opt = NewObject<UFbxExportOption>();
		Opt->FbxExportCompatibility = EFbxExportCompatibility::FBX_2020;
		Opt->bExportLocalTime = true;
		Opt->bExportMorphTargets = false;
		Opt->bExportPreviewMesh = false;
		Opt->LevelOfDetail = false;
		Opt->Collision = false;
		Task->Options = Opt;

		const bool bOk = UExporter::RunAssetExportTask(Task) && FPaths::FileExists(OutFile);
		R->SetBoolField(TEXT("ok"), bOk);
		Results.Add(MakeShared<FJsonValueObject>(R));
		if (bOk)
		{
			++OkCount;
		}
		else
		{
			++FailCount;
		}
	}

	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	Out->SetBoolField(TEXT("ok"), FailCount == 0);
	Out->SetNumberField(TEXT("ok_count"), OkCount);
	Out->SetNumberField(TEXT("fail_count"), FailCount);
	Out->SetArrayField(TEXT("results"), Results);
	return JsonToString(Out);
}

FString UAnimLocoCleanRoomLibrary::SanitizeRawAsset(const FString& AssetPath)
{
	const FString Clean = AssetPath.Contains(TEXT(".")) ? AssetPath : (AssetPath + TEXT(".") + FPaths::GetBaseFilename(AssetPath));
	UObject* Asset = LoadObject<UObject>(nullptr, *Clean);
	if (!Asset)
	{
		return MakeCleanRoomError(FString::Printf(TEXT("Asset not found: %s"), *AssetPath));
	}

	bool bModified = false;
	int32 RemovedNotifies = 0;

	if (USkeletalMesh* SM = Cast<USkeletalMesh>(Asset))
	{
		if (SM->GetPostProcessAnimBlueprint() != nullptr)
		{
			SM->SetPostProcessAnimBlueprint(nullptr);
			bModified = true;
		}
	}
	else if (UAnimSequence* Seq = Cast<UAnimSequence>(Asset))
	{
		for (int32 i = Seq->Notifies.Num() - 1; i >= 0; --i)
		{
			const FAnimNotifyEvent& Ev = Seq->Notifies[i];
			bool bExternalBP = false;
			if (Ev.Notify && !Ev.Notify->GetClass()->GetPathName().StartsWith(TEXT("/Script/")) && !Ev.Notify->GetClass()->GetPathName().StartsWith(TEXT("/Engine/")))
			{
				bExternalBP = true;
			}
			if (Ev.NotifyStateClass && !Ev.NotifyStateClass->GetClass()->GetPathName().StartsWith(TEXT("/Script/")) && !Ev.NotifyStateClass->GetClass()->GetPathName().StartsWith(TEXT("/Engine/")))
			{
				bExternalBP = true;
			}
			if (bExternalBP)
			{
				Seq->Notifies.RemoveAt(i);
				++RemovedNotifies;
				bModified = true;
			}
		}
		if (const TArray<UAssetUserData*>* Aud = Seq->GetAssetUserDataArray())
		{
			if (Aud->Num() > 0)
			{
				TArray<UAssetUserData*> Copy = *Aud;
				for (UAssetUserData* Item : Copy)
				{
					if (Item)
					{
						Seq->RemoveUserDataOfClass(Item->GetClass());
						bModified = true;
					}
				}
			}
		}
	}

	bool bSaved = true;
	if (bModified)
	{
		Asset->MarkPackageDirty();
		bSaved = SavePackageToDisk(Asset->GetOutermost(), Asset);
	}

	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	Out->SetBoolField(TEXT("ok"), bSaved);
	Out->SetBoolField(TEXT("modified"), bModified);
	Out->SetNumberField(TEXT("removed_notifies"), RemovedNotifies);
	return JsonToString(Out);
}

bool UAnimLocoCleanRoomLibrary::SaveAssetPackage(const FString& PackagePath)
{
	const FString CleanPkg = PackagePath.Contains(TEXT(".")) ? PackagePath.Left(PackagePath.Find(TEXT("."))) : PackagePath;
	UPackage* Pkg = FindPackage(nullptr, *CleanPkg);
	if (!Pkg)
	{
		Pkg = LoadPackage(nullptr, *CleanPkg, LOAD_None);
	}
	if (!Pkg)
	{
		return false;
	}
	UObject* MainAsset = Pkg->FindAssetInPackage();
	if (!MainAsset)
	{
		return false;
	}
	return SavePackageToDisk(Pkg, MainAsset);
}

namespace
{
	USkeletalMesh* LoadSkeletalMeshFromPath(const FString& AssetPath)
	{
		if (AssetPath.IsEmpty())
		{
			return nullptr;
		}
		const FString Clean = AssetPath.Contains(TEXT(".")) ? AssetPath : (AssetPath + TEXT(".") + FPaths::GetBaseFilename(AssetPath));
		return LoadObject<USkeletalMesh>(nullptr, *Clean);
	}

	FName FindFirstBoneMatch(const FReferenceSkeleton& RefSkel, std::initializer_list<const TCHAR*> Candidates)
	{
		for (const TCHAR* Name : Candidates)
		{
			const FName BoneName(Name);
			if (RefSkel.FindBoneIndex(BoneName) != INDEX_NONE)
			{
				return BoneName;
			}
		}
		return NAME_None;
	}

	void EnsureBasicBipedRetargetChains(UIKRigController* Ctrl, USkeletalMesh* Mesh)
	{
		if (!Ctrl || !Mesh)
		{
			return;
		}
		Ctrl->SetSkeletalMesh(Mesh);
		const bool bAuto = Ctrl->ApplyAutoGeneratedRetargetDefinition();
		if (bAuto && Ctrl->GetRetargetChains().Num() > 0 && Ctrl->GetRetargetRoot() != NAME_None)
		{
			return;
		}

		const FReferenceSkeleton& RefSkel = Mesh->GetRefSkeleton();
		const FName Pelvis = FindFirstBoneMatch(RefSkel, { TEXT("pelvis"), TEXT("Pelvis"), TEXT("hips"), TEXT("Hips") });
		if (Pelvis != NAME_None)
		{
			Ctrl->SetRetargetRoot(Pelvis);
		}

		auto TryAddChain = [&](const TCHAR* ChainName, std::initializer_list<const TCHAR*> StartCandidates, std::initializer_list<const TCHAR*> EndCandidates)
		{
			const FName S = FindFirstBoneMatch(RefSkel, StartCandidates);
			const FName E = FindFirstBoneMatch(RefSkel, EndCandidates);
			if (S != NAME_None && E != NAME_None)
			{
				Ctrl->AddRetargetChain(FName(ChainName), S, E, NAME_None);
			}
		};

		TryAddChain(TEXT("Spine"), { TEXT("spine_01"), TEXT("Spine"), TEXT("spine") }, { TEXT("spine_05"), TEXT("spine_03"), TEXT("Spine2"), TEXT("spine2") });
		TryAddChain(TEXT("Head"), { TEXT("neck_01"), TEXT("Neck"), TEXT("head"), TEXT("Head") }, { TEXT("head"), TEXT("Head") });
		TryAddChain(TEXT("LeftClavicle"), { TEXT("clavicle_l"), TEXT("LeftShoulder") }, { TEXT("clavicle_l"), TEXT("LeftShoulder") });
		TryAddChain(TEXT("RightClavicle"), { TEXT("clavicle_r"), TEXT("RightShoulder") }, { TEXT("clavicle_r"), TEXT("RightShoulder") });
		TryAddChain(TEXT("LeftArm"), { TEXT("upperarm_l"), TEXT("LeftArm") }, { TEXT("hand_l"), TEXT("LeftHand") });
		TryAddChain(TEXT("RightArm"), { TEXT("upperarm_r"), TEXT("RightArm") }, { TEXT("hand_r"), TEXT("RightHand") });
		TryAddChain(TEXT("LeftLeg"), { TEXT("thigh_l"), TEXT("LeftUpLeg") }, { TEXT("ball_l"), TEXT("foot_l"), TEXT("LeftToeBase"), TEXT("LeftFoot") });
		TryAddChain(TEXT("RightLeg"), { TEXT("thigh_r"), TEXT("RightUpLeg") }, { TEXT("ball_r"), TEXT("foot_r"), TEXT("RightToeBase"), TEXT("RightFoot") });
	}
}

FString UAnimLocoCleanRoomLibrary::RetargetAnimSequencesCleanRoom(const FString& RequestJson)
{
	TSharedPtr<FJsonObject> Root;
	if (!ParseJson(RequestJson, Root))
	{
		return MakeCleanRoomError(TEXT("Invalid JSON in RetargetAnimSequencesCleanRoom"));
	}

	const FString SourceMeshPath = Root->HasField(TEXT("source_mesh_path")) ? Root->GetStringField(TEXT("source_mesh_path")) : FString();
	const FString TargetMeshPath = Root->HasField(TEXT("target_mesh_path")) ? Root->GetStringField(TEXT("target_mesh_path")) : FString();
	const bool bAutoAlign = Root->HasField(TEXT("auto_align")) ? Root->GetBoolField(TEXT("auto_align")) : true;

	USkeletalMesh* SourceMesh = LoadSkeletalMeshFromPath(SourceMeshPath);
	USkeletalMesh* TargetMesh = LoadSkeletalMeshFromPath(TargetMeshPath);
	if (!SourceMesh || !SourceMesh->GetSkeleton())
	{
		return MakeCleanRoomError(FString::Printf(TEXT("Source SkeletalMesh missing or has null Skeleton: %s"), *SourceMeshPath));
	}
	if (!TargetMesh || !TargetMesh->GetSkeleton())
	{
		return MakeCleanRoomError(FString::Printf(TEXT("Target SkeletalMesh missing or has null Skeleton: %s"), *TargetMeshPath));
	}

	const TArray<TSharedPtr<FJsonValue>>* Items = nullptr;
	if (!Root->TryGetArrayField(TEXT("items"), Items) || !Items)
	{
		return MakeCleanRoomError(TEXT("Missing 'items' array in RetargetAnimSequencesCleanRoom"));
	}

	// Build transient IKRigs & IKRetargeter purely in GetTransientPackage() so zero IKRig/IKRetargeter assets touch disk.
	UIKRigDefinition* SourceRig = NewObject<UIKRigDefinition>(GetTransientPackage(), NAME_None, RF_Transient);
	UIKRigDefinition* TargetRig = NewObject<UIKRigDefinition>(GetTransientPackage(), NAME_None, RF_Transient);
	UIKRetargeter* Retargeter = NewObject<UIKRetargeter>(GetTransientPackage(), NAME_None, RF_Transient);

	UIKRigController* SourceRigCtrl = UIKRigController::GetController(SourceRig);
	UIKRigController* TargetRigCtrl = UIKRigController::GetController(TargetRig);
	EnsureBasicBipedRetargetChains(SourceRigCtrl, SourceMesh);
	EnsureBasicBipedRetargetChains(TargetRigCtrl, TargetMesh);

	UIKRetargeterController* RetargetCtrl = UIKRetargeterController::GetController(Retargeter);
	RetargetCtrl->SetIKRig(ERetargetSourceOrTarget::Source, SourceRig);
	RetargetCtrl->SetIKRig(ERetargetSourceOrTarget::Target, TargetRig);
	RetargetCtrl->SetPreviewMesh(ERetargetSourceOrTarget::Source, SourceMesh);
	RetargetCtrl->SetPreviewMesh(ERetargetSourceOrTarget::Target, TargetMesh);
	RetargetCtrl->AddDefaultOps();
	RetargetCtrl->AssignIKRigToAllOps(ERetargetSourceOrTarget::Source, SourceRig);
	RetargetCtrl->AssignIKRigToAllOps(ERetargetSourceOrTarget::Target, TargetRig);
	RetargetCtrl->AutoMapChains(EAutoMapChainType::Fuzzy, true);
	if (bAutoAlign)
	{
		RetargetCtrl->AutoAlignAllBones(ERetargetSourceOrTarget::Target);
	}

	FIKRetargetProcessor Processor;
	FRetargetInitParameters InitParams;
	InitParams.SourceSkeletalMesh = SourceMesh;
	InitParams.TargetSkeletalMesh = TargetMesh;
	InitParams.RetargeterAsset = Retargeter;
	InitParams.bSuppressWarnings = false;
	Processor.Initialize(InitParams);

	if (!Processor.IsInitialized())
	{
		SourceRig->MarkAsGarbage();
		TargetRig->MarkAsGarbage();
		Retargeter->MarkAsGarbage();
		return MakeCleanRoomError(TEXT("FIKRetargetProcessor failed to initialize with transient Source/Target IKRigs"));
	}

	const FRetargetSkeleton& ProcSourceSkel = Processor.GetSkeleton(ERetargetSourceOrTarget::Source);
	const FRetargetSkeleton& ProcTargetSkel = Processor.GetSkeleton(ERetargetSourceOrTarget::Target);
	const TArray<FName>& SourceBoneNames = ProcSourceSkel.BoneNames;
	const TArray<FName>& TargetBoneNames = ProcTargetSkel.BoneNames;
	const int32 NumSourceBones = SourceBoneNames.Num();
	const int32 NumTargetBones = TargetBoneNames.Num();

	const int32 PelvisIdx = TargetBoneNames.IndexOfByKey(FName(TEXT("pelvis")));
	const int32 FootLIdx = TargetBoneNames.IndexOfByKey(FName(TEXT("foot_l")));
	const int32 FootRIdx = TargetBoneNames.IndexOfByKey(FName(TEXT("foot_r")));

	IAssetTools& AT = FModuleManager::LoadModuleChecked<FAssetToolsModule>(TEXT("AssetTools")).Get();

	TArray<TSharedPtr<FJsonValue>> Results;
	int32 OkCount = 0;
	int32 FailCount = 0;
	int32 TempCounter = 0;

	for (const TSharedPtr<FJsonValue>& ItemVal : *Items)
	{
		TSharedPtr<FJsonObject> Item = ItemVal.IsValid() ? ItemVal->AsObject() : nullptr;
		if (!Item.IsValid())
		{
			continue;
		}

		const FString FbxPath = Item->HasField(TEXT("fbx_path")) ? Item->GetStringField(TEXT("fbx_path")) : FString();
		const FString SourceAnimPath = Item->HasField(TEXT("source_anim_path")) ? Item->GetStringField(TEXT("source_anim_path")) : FString();
		const FString DestPath = Item->GetStringField(TEXT("dest_path")).Replace(TEXT("\\"), TEXT("/"));
		const FString DestName = Item->GetStringField(TEXT("dest_name"));
		const bool bHasRootMotionOverride = Item->HasField(TEXT("root_motion"));
		const bool bRootMotionOverride = bHasRootMotionOverride ? Item->GetBoolField(TEXT("root_motion")) : false;
		const bool bHasForceRootLockOverride = Item->HasField(TEXT("force_root_lock"));
		const bool bForceRootLockOverride = bHasForceRootLockOverride ? Item->GetBoolField(TEXT("force_root_lock")) : false;

		TSharedRef<FJsonObject> R = MakeShared<FJsonObject>();
		const FString DestPkgName = DestPath / DestName;
		R->SetStringField(TEXT("dest"), DestPkgName);

		UAnimSequence* SourceSeq = nullptr;
		UAnimSequence* TempImportedSeq = nullptr;

		if (!FbxPath.IsEmpty())
		{
			if (!FPaths::FileExists(FbxPath))
			{
				R->SetBoolField(TEXT("ok"), false);
				R->SetStringField(TEXT("error"), FString::Printf(TEXT("Missing FBX file: %s"), *FbxPath));
				Results.Add(MakeShared<FJsonValueObject>(R));
				++FailCount;
				continue;
			}

			const FString TempName = FString::Printf(TEXT("_TmpRetargetSrc_%d_%s"), ++TempCounter, *DestName);
			UAssetImportTask* Task = NewObject<UAssetImportTask>();
			Task->Filename = FbxPath;
			Task->DestinationPath = TEXT("/Game/_AnimLocoTempRetarget");
			Task->DestinationName = TempName;
			Task->bAutomated = true;
			Task->bReplaceExisting = true;
			Task->bSave = false;

			UFbxImportUI* UI = NewObject<UFbxImportUI>();
			UI->bImportMaterials = false;
			UI->bImportTextures = false;
			UI->bCreatePhysicsAsset = false;
			UI->bImportMesh = false;
			UI->bImportAnimations = true;
			UI->MeshTypeToImport = FBXIT_Animation;
			UI->Skeleton = SourceMesh->GetSkeleton();
			UI->AnimSequenceImportData->bImportMeshesInBoneHierarchy = false;
			UI->AnimSequenceImportData->AnimationLength = FBXALIT_ExportedTime;
			UI->AnimSequenceImportData->bUseDefaultSampleRate = true;
			UI->AnimSequenceImportData->bImportCustomAttribute = false;
			Task->Options = UI;

			TArray<UAssetImportTask*> Tasks;
			Tasks.Add(Task);
			AT.ImportAssetTasks(Tasks);

			if (Task->ImportedObjectPaths.Num() > 0)
			{
				TempImportedSeq = LoadObject<UAnimSequence>(nullptr, *Task->ImportedObjectPaths[0]);
				SourceSeq = TempImportedSeq;
			}
		}
		else if (!SourceAnimPath.IsEmpty())
		{
			const FString CleanSrc = SourceAnimPath.Contains(TEXT("."))
				? SourceAnimPath
				: (SourceAnimPath + TEXT(".") + FPaths::GetBaseFilename(SourceAnimPath));
			SourceSeq = LoadObject<UAnimSequence>(nullptr, *CleanSrc);
		}

		if (!SourceSeq || !SourceSeq->GetDataModel())
		{
			R->SetBoolField(TEXT("ok"), false);
			R->SetStringField(TEXT("error"), TEXT("Failed to load/import source UAnimSequence"));
			Results.Add(MakeShared<FJsonValueObject>(R));
			++FailCount;
			continue;
		}

		UPackage* TargetPkg = GetOrCreateAssetPackage(DestPkgName);
		UAnimSequence* TargetSeq = FindObject<UAnimSequence>(TargetPkg, *DestName);
		if (!TargetSeq)
		{
			TargetSeq = NewObject<UAnimSequence>(TargetPkg, FName(*DestName), RF_Public | RF_Standalone);
			FAssetRegistryModule::AssetCreated(TargetSeq);
		}
		TargetSeq->SetSkeleton(TargetMesh->GetSkeleton());
		TargetSeq->SetPreviewMesh(TargetMesh);
		TargetSeq->SetRetargetSourceAsset(nullptr);
		TargetSeq->bEnableRootMotion = bHasRootMotionOverride ? bRootMotionOverride : SourceSeq->bEnableRootMotion;
		TargetSeq->bForceRootLock = bHasForceRootLockOverride ? bForceRootLockOverride : SourceSeq->bForceRootLock;

		const int32 NumFrames = FMath::Max(1, SourceSeq->GetNumberOfSampledKeys());
		const FFrameRate SourceRate = SourceSeq->GetDataModel()->GetFrameRate();
		const FFrameNumber SourceNumFrames = SourceSeq->GetDataModel()->GetNumberOfFrames();

		IAnimationDataController& Controller = TargetSeq->GetController();
		constexpr bool bShouldTransact = false;
		Controller.OpenBracket(FText::FromString(TEXT("CleanRoomRetargetAnim")), bShouldTransact);
		Controller.InitializeModel();
		Controller.RemoveAllBoneTracks(bShouldTransact);
		Controller.SetFrameRate(SourceRate, bShouldTransact);
		Controller.SetNumberOfFrames(SourceNumFrames, bShouldTransact);
		Controller.NotifyPopulated();
		Controller.UpdateWithSkeleton(TargetMesh->GetSkeleton(), bShouldTransact);

		TArray<FRawAnimSequenceTrack> BoneTracks;
		BoneTracks.SetNum(NumTargetBones);
		for (int32 BoneIdx = 0; BoneIdx < NumTargetBones; ++BoneIdx)
		{
			BoneTracks[BoneIdx].PosKeys.SetNum(NumFrames);
			BoneTracks[BoneIdx].RotKeys.SetNum(NumFrames);
			BoneTracks[BoneIdx].ScaleKeys.SetNum(NumFrames);
		}

		TArray<FTransform> SourceComponentPose;
		SourceComponentPose.SetNum(NumSourceBones);

		FAnimPoseEvaluationOptions EvalOptions;
		EvalOptions.OptionalSkeletalMesh = SourceMesh;
		EvalOptions.bExtractRootMotion = false;
		EvalOptions.bIncorporateRootMotionIntoPose = true;

		FRetargetProfile SettingsProfile;
		SettingsProfile.FillProfileWithAssetSettings(Retargeter);

		Processor.OnPlaybackReset();

		double PelvisZMin = TNumericLimits<double>::Max();
		double PelvisZMax = TNumericLimits<double>::Lowest();
		double FootLZMin = TNumericLimits<double>::Max();
		double FootLZMax = TNumericLimits<double>::Lowest();
		double FootRZMin = TNumericLimits<double>::Max();
		double FootRZMax = TNumericLimits<double>::Lowest();

		for (int32 FrameIndex = 0; FrameIndex < NumFrames; ++FrameIndex)
		{
			FAnimPose SourcePoseAtFrame;
			UAnimPoseExtensions::GetAnimPoseAtFrame(SourceSeq, FrameIndex, EvalOptions, SourcePoseAtFrame);

			for (int32 BoneIdx = 0; BoneIdx < NumSourceBones; ++BoneIdx)
			{
				SourceComponentPose[BoneIdx] = UAnimPoseExtensions::GetBonePose(
					SourcePoseAtFrame, SourceBoneNames[BoneIdx], EAnimPoseSpaces::World);
				SourceComponentPose[BoneIdx].SetScale3D(FVector::OneVector);
			}

			const float TimeAtCurrentFrame = SourceSeq->GetTimeAtFrame(FrameIndex);
			float DeltaTime = TimeAtCurrentFrame;
			if (FrameIndex > 0)
			{
				DeltaTime = TimeAtCurrentFrame - SourceSeq->GetTimeAtFrame(FrameIndex - 1);
			}

			Processor.ApplySourceScaleToPose(SourceComponentPose);
			Processor.UpdateOpsFromAnimSequence(SourceSeq, TimeAtCurrentFrame);

			FRetargetRunParameters RunParams;
			RunParams.SourceGlobalPose = &SourceComponentPose;
			RunParams.Profile = &SettingsProfile;
			RunParams.DeltaTime = DeltaTime;
			const TArray<FTransform>& TargetComponentPose = Processor.RunRetargeter(RunParams);

			if (TargetComponentPose.IsValidIndex(PelvisIdx))
			{
				const double Z = TargetComponentPose[PelvisIdx].GetLocation().Z;
				PelvisZMin = FMath::Min(PelvisZMin, Z);
				PelvisZMax = FMath::Max(PelvisZMax, Z);
			}
			if (TargetComponentPose.IsValidIndex(FootLIdx))
			{
				const double Z = TargetComponentPose[FootLIdx].GetLocation().Z;
				FootLZMin = FMath::Min(FootLZMin, Z);
				FootLZMax = FMath::Max(FootLZMax, Z);
			}
			if (TargetComponentPose.IsValidIndex(FootRIdx))
			{
				const double Z = TargetComponentPose[FootRIdx].GetLocation().Z;
				FootRZMin = FMath::Min(FootRZMin, Z);
				FootRZMax = FMath::Max(FootRZMax, Z);
			}

			TArray<FTransform> TargetLocalPose = TargetComponentPose;
			ProcTargetSkel.UpdateLocalTransformsBelowBone(0, TargetLocalPose, TargetComponentPose);

			for (int32 BoneIdx = 0; BoneIdx < NumTargetBones; ++BoneIdx)
			{
				const FTransform& LocalPose = TargetLocalPose[BoneIdx];
				FRawAnimSequenceTrack& Track = BoneTracks[BoneIdx];
				Track.PosKeys[FrameIndex] = FVector3f(LocalPose.GetLocation());
				Track.RotKeys[FrameIndex] = FQuat4f(LocalPose.GetRotation().GetNormalized());
				Track.ScaleKeys[FrameIndex] = FVector3f(LocalPose.GetScale3D());
			}
		}

		for (int32 BoneIdx = 0; BoneIdx < NumTargetBones; ++BoneIdx)
		{
			const FName& BoneName = TargetBoneNames[BoneIdx];
			const FRawAnimSequenceTrack& RawTrack = BoneTracks[BoneIdx];
			Controller.AddBoneCurve(BoneName, bShouldTransact);
			Controller.SetBoneTrackKeys(BoneName, RawTrack.PosKeys, RawTrack.RotKeys, RawTrack.ScaleKeys, bShouldTransact);
		}

		Controller.CloseBracket(bShouldTransact);
		TargetSeq->PostEditChange();
		const bool bSaved = SavePackageToDisk(TargetPkg, TargetSeq);

		// Purge any temporary FBX-imported sequence so nothing lingers in memory or on disk under _AnimLocoTempRetarget.
		if (TempImportedSeq)
		{
			UPackage* TempPkg = TempImportedSeq->GetOutermost();
			TempImportedSeq->ClearFlags(RF_Public | RF_Standalone);
			TempImportedSeq->MarkAsGarbage();
			if (TempPkg)
			{
				TempPkg->ClearDirtyFlag();
				const FString TempFile = FPackageName::LongPackageNameToFilename(TempPkg->GetName(), FPackageName::GetAssetPackageExtension());
				if (FPaths::FileExists(TempFile))
				{
					IFileManager::Get().Delete(*TempFile);
				}
			}
		}

		R->SetBoolField(TEXT("ok"), bSaved);
		R->SetNumberField(TEXT("num_frames"), NumFrames);
		R->SetNumberField(TEXT("duration"), TargetSeq->GetPlayLength());
		if (PelvisZMin <= PelvisZMax)
		{
			R->SetNumberField(TEXT("pelvis_z_min"), PelvisZMin);
			R->SetNumberField(TEXT("pelvis_z_max"), PelvisZMax);
		}
		if (FootLZMin <= FootLZMax)
		{
			R->SetNumberField(TEXT("foot_l_z_min"), FootLZMin);
			R->SetNumberField(TEXT("foot_l_z_max"), FootLZMax);
		}
		if (FootRZMin <= FootRZMax)
		{
			R->SetNumberField(TEXT("foot_r_z_min"), FootRZMin);
			R->SetNumberField(TEXT("foot_r_z_max"), FootRZMax);
		}
		Results.Add(MakeShared<FJsonValueObject>(R));
		if (bSaved)
		{
			++OkCount;
		}
		else
		{
			++FailCount;
		}
	}

	SourceRig->MarkAsGarbage();
	TargetRig->MarkAsGarbage();
	Retargeter->MarkAsGarbage();

	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	Out->SetBoolField(TEXT("ok"), FailCount == 0 && OkCount > 0);
	Out->SetNumberField(TEXT("ok_count"), OkCount);
	Out->SetNumberField(TEXT("fail_count"), FailCount);
	Out->SetStringField(TEXT("source_mesh"), SourceMeshPath);
	Out->SetStringField(TEXT("target_mesh"), TargetMeshPath);
	Out->SetArrayField(TEXT("results"), Results);
	return JsonToString(Out);
}

FString UAnimLocoCleanRoomLibrary::CreatePhysicsAsset(
	const FString& SkeletalMeshPath,
	const FString& TargetAssetPath,
	bool bAssignToMesh,
	float MinBoneSize,
	bool bDisableCollisionsByDefault)
{
	USkeletalMesh* SkelMesh = LoadSkeletalMeshFromPath(SkeletalMeshPath);
	if (!SkelMesh)
	{
		return MakeCleanRoomError(FString::Printf(TEXT("SkeletalMesh not found: %s"), *SkeletalMeshPath));
	}

	if (!SkelMesh->GetResourceForRendering())
	{
		SkelMesh->Build();
	}
	if (!SkelMesh->GetResourceForRendering())
	{
		return MakeCleanRoomError(FString::Printf(TEXT("SkeletalMesh has no render data: %s"), *SkeletalMeshPath));
	}

	FString PkgName = TargetAssetPath.TrimStartAndEnd().Replace(TEXT("\\"), TEXT("/"));
	if (PkgName.Contains(TEXT(".")))
	{
		PkgName = PkgName.Left(PkgName.Find(TEXT(".")));
	}
	if (PkgName.IsEmpty() || !PkgName.StartsWith(TEXT("/Game/")))
	{
		return MakeCleanRoomError(FString::Printf(TEXT("TargetAssetPath must be a valid /Game/... package path: %s"), *TargetAssetPath));
	}

	const FString AssetName = FPackageName::GetLongPackageAssetName(PkgName);
	if (AssetName.IsEmpty())
	{
		return MakeCleanRoomError(FString::Printf(TEXT("Could not resolve asset name from TargetAssetPath: %s"), *TargetAssetPath));
	}

	UPackage* Pkg = GetOrCreateAssetPackage(PkgName);
	if (!Pkg)
	{
		return MakeCleanRoomError(FString::Printf(TEXT("Failed to create or load package: %s"), *PkgName));
	}

	UObject* ExistingObj = FindObject<UObject>(Pkg, *AssetName);
	if (!ExistingObj)
	{
		ExistingObj = Pkg->FindAssetInPackage();
	}
	UPhysicsAsset* PhysAsset = nullptr;
	if (ExistingObj)
	{
		PhysAsset = Cast<UPhysicsAsset>(ExistingObj);
		if (!PhysAsset)
		{
			return MakeCleanRoomError(FString::Printf(
				TEXT("Existing non-PhysicsAsset object (%s) occupies %s"),
				*ExistingObj->GetClass()->GetName(), *PkgName));
		}
		PhysAsset->Modify();
		PhysAsset->SkeletalBodySetups.Empty();
		PhysAsset->ConstraintSetup.Empty();
		PhysAsset->CollisionDisableTable.Empty();
		PhysAsset->BoundsBodies.Empty();
		PhysAsset->BodySetupIndexMap.Empty();
#if WITH_EDITORONLY_DATA
		PhysAsset->EditorBodyFlags.Empty();
#endif
	}
	else
	{
		PhysAsset = NewObject<UPhysicsAsset>(Pkg, FName(*AssetName), RF_Public | RF_Standalone);
		FAssetRegistryModule::AssetCreated(PhysAsset);
	}

	if (!PhysAsset)
	{
		return MakeCleanRoomError(FString::Printf(TEXT("Failed to allocate UPhysicsAsset at %s"), *PkgName));
	}

	FPhysAssetCreateParams Params;
	Params.MinBoneSize = FMath::Max(1.0f, MinBoneSize);
	Params.MinWeldSize = KINDA_SMALL_NUMBER;
	Params.GeomType = EFG_Sphyl;
	Params.VertWeight = EVW_DominantWeight;
	Params.bAlwaysUseVertices = true;
	Params.bIncludeChildBones = true;
	Params.bAutoOrientToBone = true;
	Params.bCreateConstraints = true;
	Params.bWalkPastSmall = true;
	Params.bBodyForAll = false;
	Params.bDisableCollisionsByDefault = bDisableCollisionsByDefault;
	Params.AngularConstraintMode = ACM_Limited;

	FText ErrorMsg;
	const bool bCreated = FPhysicsAssetUtils::CreateFromSkeletalMesh(
		PhysAsset,
		SkelMesh,
		Params,
		ErrorMsg,
		bAssignToMesh,
		/*bShowProgress=*/false);

	if (!bCreated || PhysAsset->SkeletalBodySetups.IsEmpty())
	{
		const FString ErrStr = ErrorMsg.IsEmpty()
			? TEXT("FPhysicsAssetUtils::CreateFromSkeletalMesh returned false with 0 bodies")
			: ErrorMsg.ToString();
		return MakeCleanRoomError(ErrStr);
	}

	// Configure bodies & constraints for stable world-space ragdoll collapse without jitter or locking.
	PhysAsset->SetPreviewMesh(SkelMesh);
	PhysAsset->SolverType = EPhysicsAssetSolverType::World;

	TArray<TSharedPtr<FJsonValue>> BodyNames;
	for (const TObjectPtr<USkeletalBodySetup>& BodyPtr : PhysAsset->SkeletalBodySetups)
	{
		if (USkeletalBodySetup* BS = BodyPtr.Get())
		{
			BS->Modify();
			BS->CollisionTraceFlag = CTF_UseSimpleAsComplex;
			BS->CollisionReponse = EBodyCollisionResponse::BodyCollision_Enabled;
			BS->PhysicsType = PhysType_Default;
			BS->DefaultInstance.LinearDamping = 0.05f;
			BS->DefaultInstance.AngularDamping = 0.5f;
			BodyNames.Add(MakeShared<FJsonValueString>(BS->BoneName.ToString()));
		}
	}

	for (const TObjectPtr<UPhysicsConstraintTemplate>& ConstraintPtr : PhysAsset->ConstraintSetup)
	{
		if (UPhysicsConstraintTemplate* CS = ConstraintPtr.Get())
		{
			CS->Modify();
			CS->DefaultInstance.SetLinearLimits(LCM_Locked, LCM_Locked, LCM_Locked, 0.0f);
			CS->DefaultInstance.SetAngularSwing1Limit(ACM_Limited, 45.0f);
			CS->DefaultInstance.SetAngularSwing2Limit(ACM_Limited, 45.0f);
			CS->DefaultInstance.SetAngularTwistLimit(ACM_Limited, 35.0f);
			CS->DefaultInstance.ProfileInstance.bEnableProjection = true;
			CS->DefaultInstance.ProfileInstance.bEnableMassConditioning = true;
			CS->SetDefaultProfile(CS->DefaultInstance);
		}
	}

	PhysAsset->UpdateBodySetupIndexMap();
	PhysAsset->UpdateBoundsBodiesArray();
	PhysAsset->PostEditChange();
	PhysAsset->MarkPackageDirty();

	const bool bSavedAsset = SavePackageToDisk(Pkg, PhysAsset);
	bool bSavedMesh = true;
	if (bAssignToMesh)
	{
		SkelMesh->SetPhysicsAsset(PhysAsset);
		SkelMesh->PostEditChange();
		SkelMesh->MarkPackageDirty();
		bSavedMesh = SavePackageToDisk(SkelMesh->GetOutermost(), SkelMesh);
	}

	const FString ObjectPath = FString::Printf(TEXT("%s.%s"), *PkgName, *AssetName);
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	Out->SetBoolField(TEXT("ok"), bSavedAsset && bSavedMesh);
	Out->SetStringField(TEXT("asset_path"), ObjectPath);
	Out->SetStringField(TEXT("package_path"), PkgName);
	Out->SetStringField(TEXT("skeletal_mesh"), SkeletalMeshPath);
	Out->SetBoolField(TEXT("assigned_to_mesh"), bAssignToMesh && bSavedMesh);
	Out->SetNumberField(TEXT("body_count"), PhysAsset->SkeletalBodySetups.Num());
	Out->SetNumberField(TEXT("constraint_count"), PhysAsset->ConstraintSetup.Num());
	Out->SetArrayField(TEXT("bodies"), BodyNames);
	if (!(bSavedAsset && bSavedMesh))
	{
		Out->SetStringField(TEXT("error"), TEXT("Failed to save PhysicsAsset or SkeletalMesh package to disk"));
	}
	return JsonToString(Out);
}
