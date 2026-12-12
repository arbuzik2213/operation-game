#include "OGCharacter.h"

#include "OGRoster.h"
#include "OGAudio.h"
#include "Animation/AnimInstance.h"
#include "Components/CapsuleComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/CollisionProfile.h"
#include "Engine/DamageEvents.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "ReferenceSkeleton.h"
#include "UObject/ConstructorHelpers.h"

namespace
{
	// Тело по умолчанию — манекен из шаблона Third Person (если он добавлен в проект)
	const TCHAR* DefaultBodyPath = TEXT("/Game/Characters/Mannequins/Meshes/SKM_Manny_Simple.SKM_Manny_Simple");
	const TCHAR* DefaultAnimPath = TEXT("/Game/Characters/Mannequins/Anims/Unarmed/ABP_Unarmed.ABP_Unarmed_C");

	// В манекене UE5 «вперёд» в пространстве меша — это +Y, «вверх» — +Z, «вбок» — +X
	FVector MeshSpace(float Side, float Forward, float Up) { return FVector(Side, Forward, Up); }

	float WeaponLength(FName W)
	{
		const FString S = W.ToString();
		if (S == TEXT("pistol")) return 0.22f;
		if (S == TEXT("smg")) return 0.6f;
		if (S == TEXT("shotgun")) return 1.0f;
		if (S == TEXT("dmr") || S == TEXT("svd")) return 1.15f;
		if (S == TEXT("ak")) return 0.9f;
		return 0.85f;
	}
}

AOGCharacter::AOGCharacter()
{
	PrimaryActorTick.bCanEverTick = true;

	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cyl(TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Sph(TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cub(TEXT("/Engine/BasicShapes/Cube.Cube"));
	static ConstructorHelpers::FObjectFinder<UMaterialInterface> Mat(TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
	CylinderMesh = Cyl.Object;
	SphereMesh = Sph.Object;
	CubeMesh = Cub.Object;
	ColorMaterial = Mat.Object;

	GetMesh()->SetRelativeLocation(FVector(0, 0, -90.f));
	GetMesh()->SetRelativeRotation(FRotator(0, -90.f, 0));

	Armband = MakePart(TEXT("Armband"));
	ArmbandStripe = MakePart(TEXT("ArmbandStripe"));
	ExtraBand = MakePart(TEXT("ExtraBand"));
	Headgear = MakePart(TEXT("Headgear"));
	Vest = MakePart(TEXT("Vest"));
	WeaponMesh = MakePart(TEXT("Weapon"));

	// персонаж толкает и пинает предметы с физикой
	UCharacterMovementComponent* Move = GetCharacterMovement();
	Move->bEnablePhysicsInteraction = true;
	Move->PushForceFactor = 400000.f;
	Move->TouchForceFactor = 1.f;
	Move->bPushForceScaledToMass = false;
	Move->MaxStepHeight = 40.f;

	// чтобы пули попадали по костям, а не по капсуле
	GetCapsuleComponent()->SetCollisionResponseToChannel(ECC_Visibility, ECR_Ignore);
	GetMesh()->SetCollisionResponseToChannel(ECC_Visibility, ECR_Block);
}

UStaticMeshComponent* AOGCharacter::MakePart(const TCHAR* Name)
{
	UStaticMeshComponent* C = CreateDefaultSubobject<UStaticMeshComponent>(Name);
	C->SetupAttachment(GetMesh());
	C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	C->SetCanEverAffectNavigation(false);
	C->SetGenerateOverlapEvents(false);
	return C;
}

void AOGCharacter::OnConstruction(const FTransform& Transform)
{
	Super::OnConstruction(Transform);
	ApplyLook();
}

void AOGCharacter::BeginPlay()
{
	Super::BeginPlay();
	ApplyLook();
}

bool AOGCharacter::GetRefBoneCS(FName Bone, FTransform& Out) const
{
	const USkeletalMesh* SK = GetMesh() ? GetMesh()->GetSkeletalMeshAsset() : nullptr;
	if (!SK)
	{
		return false;
	}
	const FReferenceSkeleton& Ref = SK->GetRefSkeleton();
	int32 Idx = Ref.FindBoneIndex(Bone);
	if (Idx == INDEX_NONE)
	{
		return false;
	}
	FTransform T = FTransform::Identity;
	while (Idx != INDEX_NONE)
	{
		T = T * Ref.GetRefBonePose()[Idx];
		Idx = Ref.GetParentIndex(Idx);
	}
	Out = T;
	return true;
}

bool AOGCharacter::AttachToBone(UStaticMeshComponent* Comp, FName Bone, const FVector& OffsetMeshSpace,
                                const FQuat& RotMeshSpace, const FVector& Scale)
{
	FTransform BoneCS;
	if (!GetRefBoneCS(Bone, BoneCS))
	{
		Comp->SetVisibility(false);
		return false;
	}
	const FTransform Desired(RotMeshSpace, BoneCS.GetLocation() + OffsetMeshSpace, Scale);
	Comp->AttachToComponent(GetMesh(), FAttachmentTransformRules::KeepRelativeTransform, Bone);
	Comp->SetRelativeTransform(Desired.GetRelativeTransform(BoneCS));
	Comp->SetVisibility(true);
	return true;
}

void AOGCharacter::Paint(UStaticMeshComponent* Comp, const FLinearColor& Color)
{
	if (!Comp || !ColorMaterial)
	{
		return;
	}
	if (UMaterialInstanceDynamic* MID = Comp->CreateDynamicMaterialInstance(0, ColorMaterial))
	{
		MID->SetVectorParameterValue(TEXT("Color"), Color);
	}
}

FLinearColor AOGCharacter::TintColor(EOGTintSource Source) const
{
	switch (Source)
	{
	case EOGTintSource::Pants: return Look.PantsColor;
	case EOGTintSource::Skin: return Look.SkinColor;
	case EOGTintSource::Gloves: return Look.bHasGloves ? Look.GlovesColor : Look.SkinColor;
	case EOGTintSource::Vest: return Look.VestColor;
	case EOGTintSource::Head: return Look.HeadColor;
	default: return Look.TopColor;
	}
}

void AOGCharacter::PlaceArmband(UStaticMeshComponent* Band, UStaticMeshComponent* Stripe, bool bLeft, float Along)
{
	FTransform Upper, Lower;
	const FName UB = bLeft ? UpperArmL : UpperArmR;
	const FName LB = bLeft ? LowerArmL : LowerArmR;
	if (!GetRefBoneCS(UB, Upper) || !GetRefBoneCS(LB, Lower))
	{
		Band->SetVisibility(false);
		if (Stripe) Stripe->SetVisibility(false);
		return;
	}
	const FVector A = Upper.GetLocation();
	const FVector B = Lower.GetLocation();
	const FVector Pos = FMath::Lerp(A, B, Along);
	const FQuat Rot = FRotationMatrix::MakeFromZ((B - A).GetSafeNormal()).ToQuat();
	const FVector Off = Pos - A;
	Band->SetStaticMesh(CylinderMesh);
	AttachToBone(Band, UB, Off, Rot, FVector(0.125f, 0.125f, 0.075f));
	if (Stripe)
	{
		Stripe->SetStaticMesh(CylinderMesh);
		AttachToBone(Stripe, UB, Off, Rot, FVector(0.128f, 0.128f, 0.02f));
	}
}

void AOGCharacter::PlaceHeadgear()
{
	const FName T = Look.HeadType;
	if (TObjectPtr<UStaticMesh>* Custom = HeadgearMeshes.Find(T))
	{
		Headgear->SetStaticMesh(*Custom);
		AttachToBone(Headgear, HeadBone, FVector::ZeroVector, FQuat::Identity, FVector::OneVector);
		return; // свои модели сохраняют свои материалы
	}

	// Заглушки из простых форм — чтобы сразу было видно, кто есть кто
	UStaticMesh* M = SphereMesh;
	FVector Off = MeshSpace(0, 1, 12), S(0.25f, 0.27f, 0.22f);
	const FString Type = T.ToString();
	if (Type.StartsWith(TEXT("helmet")))           { M = SphereMesh;   Off = MeshSpace(0, 1, 13);  S = FVector(0.26f, 0.28f, 0.22f); }
	else if (Type == TEXT("cap"))                  { M = CylinderMesh; Off = MeshSpace(0, 0, 17);  S = FVector(0.21f, 0.22f, 0.06f); }
	else if (Type == TEXT("beanie"))               { M = SphereMesh;   Off = MeshSpace(0, -1, 14); S = FVector(0.215f, 0.225f, 0.17f); }
	else if (Type == TEXT("bandana"))              { M = CylinderMesh; Off = MeshSpace(0, 0, 14);  S = FVector(0.205f, 0.215f, 0.045f); }
	else if (Type == TEXT("hair"))                 { M = SphereMesh;   Off = MeshSpace(0, -2, 13); S = FVector(0.2f, 0.21f, 0.15f); }
	else if (Type == TEXT("balaclava") || Type == TEXT("shemagh") || Type == TEXT("hood") || Type == TEXT("bag"))
	                                               { M = SphereMesh;   Off = MeshSpace(0, 1, 10);  S = FVector(0.235f, 0.25f, 0.28f); }
	else
	{
		Headgear->SetVisibility(false);
		return;
	}
	Headgear->SetStaticMesh(M);
	if (AttachToBone(Headgear, HeadBone, Off, FQuat::Identity, S))
	{
		Paint(Headgear, Look.HeadColor);
	}
}

void AOGCharacter::ApplyLook()
{
	if (!LookId.IsNone())
	{
		UOGRoster::FindLook(LookId, Look);
	}

	// тело по умолчанию, если ничего не назначено
	USkeletalMeshComponent* Body = GetMesh();
	if (!Body->GetSkeletalMeshAsset())
	{
		if (USkeletalMesh* SK = LoadObject<USkeletalMesh>(nullptr, DefaultBodyPath, nullptr, LOAD_NoWarn | LOAD_Quiet))
		{
			Body->SetSkeletalMesh(SK);
			if (UClass* Anim = LoadObject<UClass>(nullptr, DefaultAnimPath, nullptr, LOAD_NoWarn | LOAD_Quiet))
			{
				Body->SetAnimInstanceClass(Anim);
			}
		}
	}

	// рост и телосложение
	const float H = FMath::Clamp(Look.Height / 1.8f, 0.85f, 1.15f);
	float W = 1.f;
	if (Look.Build == TEXT("slim")) W = 0.93f;
	else if (Look.Build == TEXT("heavy")) W = 1.08f;
	Body->SetRelativeScale3D(FVector(H * W, H * W, H));

	// покраска тела
	for (const FOGSlotTint& Tint : SlotTints)
	{
		const TArray<FName> Slots = Body->GetMaterialSlotNames();
		for (int32 i = 0; i < Body->GetNumMaterials(); ++i)
		{
			if (Tint.SlotName.IsNone() || (Slots.IsValidIndex(i) && Slots[i] == Tint.SlotName))
			{
				if (UMaterialInstanceDynamic* MID = Body->CreateDynamicMaterialInstance(i))
				{
					MID->SetVectorParameterValue(Tint.Parameter, TintColor(Tint.Source));
				}
			}
		}
	}

	// повязки
	if (Look.bHasArmband)
	{
		PlaceArmband(Armband, ArmbandStripe, Look.bArmbandLeft, 0.35f);
		Paint(Armband, Look.ArmbandColor);
		Paint(ArmbandStripe, Look.ArmbandStripe);
	}
	else
	{
		Armband->SetVisibility(false);
		ArmbandStripe->SetVisibility(false);
	}
	if (Look.bHasExtraBand)
	{
		const bool bSameArm = Look.bExtraBandLeft == Look.bArmbandLeft;
		PlaceArmband(ExtraBand, nullptr, Look.bExtraBandLeft, bSameArm ? 0.62f : 0.35f);
		Paint(ExtraBand, Look.ExtraBandColor);
	}
	else
	{
		ExtraBand->SetVisibility(false);
	}

	PlaceHeadgear();

	// бронежилет / разгрузка
	if (Look.bHasVest)
	{
		const bool bRig = Look.VestType == TEXT("chest_rig");
		const bool bHeavy = Look.VestType == TEXT("heavy_armor");
		Vest->SetStaticMesh(VestMesh ? VestMesh.Get() : CubeMesh.Get());
		const FVector S = bRig ? FVector(0.34f, 0.08f, 0.25f) : (bHeavy ? FVector(0.42f, 0.3f, 0.5f) : FVector(0.38f, 0.27f, 0.42f));
		const FVector Off = bRig ? MeshSpace(0, 13, -6) : MeshSpace(0, 3, -4);
		if (AttachToBone(Vest, ChestBone, Off, FQuat::Identity, VestMesh ? FVector::OneVector : S) && !VestMesh)
		{
			Paint(Vest, Look.VestColor);
		}
	}
	else
	{
		Vest->SetVisibility(false);
	}

	// оружие
	if (!Look.Weapon.IsNone() && Look.Faction != EOGFaction::Hostage)
	{
		if (TObjectPtr<UStaticMesh>* Custom = WeaponMeshes.Find(Look.Weapon))
		{
			WeaponMesh->SetStaticMesh(*Custom);
			AttachToBone(WeaponMesh, HandBone, FVector::ZeroVector, FQuat::Identity, FVector::OneVector);
		}
		else
		{
			const float L = WeaponLength(Look.Weapon);
			WeaponMesh->SetStaticMesh(CubeMesh);
			if (AttachToBone(WeaponMesh, HandBone, MeshSpace(0, L * 100.f * 0.35f, 0), FQuat::Identity, FVector(0.05f, L, 0.09f)))
			{
				Paint(WeaponMesh, FLinearColor(0.02f, 0.02f, 0.02f));
			}
		}
		WeaponStats = UOGBallistics::GetWeaponStats(Look.Weapon);
	}
	else
	{
		WeaponMesh->SetVisibility(false);
	}
}

TArray<FHitResult> AOGCharacter::FireWeapon(FVector Start, FVector Direction, bool bDebug)
{
	if (bDead)
	{
		return {};
	}
	return UOGBallistics::Fire(this, this, Start, Direction, WeaponStats, bDebug);
}

float AOGCharacter::TakeDamage(float Damage, const FDamageEvent& DamageEvent, AController* EventInstigator, AActor* DamageCauser)
{
	const float Applied = Super::TakeDamage(Damage, DamageEvent, EventInstigator, DamageCauser);
	if (bDead)
	{
		// по телу всё ещё можно попасть — оно дёрнется
		if (DamageEvent.IsOfType(FPointDamageEvent::ClassID))
		{
			const FPointDamageEvent& P = static_cast<const FPointDamageEvent&>(DamageEvent);
			GetMesh()->AddImpulseAtLocation(P.ShotDirection * 4000.f, P.HitInfo.ImpactPoint, P.HitInfo.BoneName);
		}
		return Applied;
	}
	float Mult = 1.f;
	FVector Dir = GetActorForwardVector() * -1.f, Loc = GetActorLocation();
	FName Bone = NAME_None;
	if (DamageEvent.IsOfType(FPointDamageEvent::ClassID))
	{
		const FPointDamageEvent& P = static_cast<const FPointDamageEvent&>(DamageEvent);
		Dir = P.ShotDirection;
		Loc = P.HitInfo.ImpactPoint;
		Bone = P.HitInfo.BoneName;
		const FString B = Bone.ToString();
		if (B.Contains(TEXT("head")) || B.Contains(TEXT("neck"))) Mult = 4.f;
		else if (B.Contains(TEXT("spine")) || B.Contains(TEXT("pelvis"))) Mult = Look.bHasVest ? 0.35f : 1.f;
		else Mult = 0.7f;
	}
	Health -= Damage * Mult;
	if (Health <= 0.f)
	{
		Die(Dir, Loc, Bone);
	}
	return Applied;
}

void AOGCharacter::Die(FVector HitDirection, FVector HitLocation, FName HitBone)
{
	if (bDead)
	{
		return;
	}
	bDead = true;
	GetCharacterMovement()->DisableMovement();
	GetCapsuleComponent()->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	USkeletalMeshComponent* Body = GetMesh();
	Body->SetCollisionProfileName(TEXT("Ragdoll"));
	Body->SetSimulatePhysics(true);
	Body->SetAllBodiesSimulatePhysics(true);
	Body->WakeAllRigidBodies();
	Body->AddImpulseAtLocation(HitDirection.GetSafeNormal() * 9000.f, HitLocation, HitBone);
	UOGAudio::PlayDelayed(this, TEXT("body_fall"), GetActorLocation() - FVector(0, 0, 80.f), 0.45f, 1.f);

	// оружие выпадает из рук и падает с физикой
	if (WeaponMesh->IsVisible())
	{
		WeaponMesh->DetachFromComponent(FDetachmentTransformRules::KeepWorldTransform);
		WeaponMesh->SetCollisionProfileName(UCollisionProfile::PhysicsActor_ProfileName);
		WeaponMesh->SetSimulatePhysics(true);
	}
}
