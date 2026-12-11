#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "OGBallistics.h"
#include "OGTypes.h"
#include "OGCharacter.generated.h"

class UMaterialInterface;
class UStaticMesh;
class UStaticMeshComponent;

/**
 * Любой человек в игре: агент, террорист, заложник.
 * Внешность берётся из characters.json по LookId и видна сразу в редакторе.
 * Тело — любой скелетный меш (Manny/Quinn или MetaHuman); повязки, головные уборы
 * и бронежилет крепятся к костям поверх.
 */
UCLASS(Blueprintable)
class OPERATIONGAME_API AOGCharacter : public ACharacter
{
	GENERATED_BODY()

public:
	AOGCharacter();

	/** id из characters.json (alpha1, t_leader, h_office ...) */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "OG|Look")
	FName LookId;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "OG|Look")
	FOGLook Look;

	// --- детали внешности
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "OG|Look") TObjectPtr<UStaticMeshComponent> Armband;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "OG|Look") TObjectPtr<UStaticMeshComponent> ArmbandStripe;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "OG|Look") TObjectPtr<UStaticMeshComponent> ExtraBand;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "OG|Look") TObjectPtr<UStaticMeshComponent> Headgear;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "OG|Look") TObjectPtr<UStaticMeshComponent> Vest;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "OG|Look") TObjectPtr<UStaticMeshComponent> WeaponMesh;

	/** Свои модели головных уборов по типу (helmet_ops, cap, balaclava...). Если нет — простая форма-заглушка. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "OG|Look")
	TMap<FName, TObjectPtr<UStaticMesh>> HeadgearMeshes;

	/** Свои модели оружия по имени (carbine, ak, shotgun...) */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "OG|Look")
	TMap<FName, TObjectPtr<UStaticMesh>> WeaponMeshes;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "OG|Look")
	TObjectPtr<UStaticMesh> VestMesh;

	/** Материал с векторным параметром Color (по умолчанию BasicShapeMaterial) */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "OG|Look")
	TObjectPtr<UMaterialInterface> ColorMaterial;

	/** Покраска тела: какой цвет в какой слот/параметр материала */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "OG|Look")
	TArray<FOGSlotTint> SlotTints;

	UPROPERTY(EditAnywhere, Category = "OG|Bones") FName UpperArmL = TEXT("upperarm_l");
	UPROPERTY(EditAnywhere, Category = "OG|Bones") FName LowerArmL = TEXT("lowerarm_l");
	UPROPERTY(EditAnywhere, Category = "OG|Bones") FName UpperArmR = TEXT("upperarm_r");
	UPROPERTY(EditAnywhere, Category = "OG|Bones") FName LowerArmR = TEXT("lowerarm_r");
	UPROPERTY(EditAnywhere, Category = "OG|Bones") FName HeadBone = TEXT("head");
	UPROPERTY(EditAnywhere, Category = "OG|Bones") FName ChestBone = TEXT("spine_04");
	UPROPERTY(EditAnywhere, Category = "OG|Bones") FName HandBone = TEXT("hand_r");

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "OG|Health") float Health = 100.f;
	UPROPERTY(BlueprintReadOnly, Category = "OG|Health") bool bDead = false;

	/** Применить внешность (вызывается само в редакторе и при старте) */
	UFUNCTION(BlueprintCallable, CallInEditor, Category = "OG|Look")
	void ApplyLook();

	UFUNCTION(BlueprintCallable, Category = "OG|Weapon")
	TArray<FHitResult> FireWeapon(FVector Start, FVector Direction, bool bDebug = false);

	UFUNCTION(BlueprintCallable, Category = "OG|Health")
	virtual void Die(FVector HitDirection, FVector HitLocation, FName HitBone);

	virtual void OnConstruction(const FTransform& Transform) override;
	virtual void BeginPlay() override;
	virtual float TakeDamage(float Damage, const FDamageEvent& DamageEvent, AController* EventInstigator, AActor* DamageCauser) override;

protected:
	UStaticMeshComponent* MakePart(const TCHAR* Name);
	void Paint(UStaticMeshComponent* Comp, const FLinearColor& Color);
	FLinearColor TintColor(EOGTintSource Source) const;
	/** Прикрепить деталь к кости так, чтобы её положение задавалось в осях тела (вверх/вперёд/вбок) */
	bool AttachToBone(UStaticMeshComponent* Comp, FName Bone, const FVector& OffsetMeshSpace,
	                  const FQuat& RotMeshSpace, const FVector& Scale);
	bool GetRefBoneCS(FName Bone, FTransform& Out) const;
	void PlaceArmband(UStaticMeshComponent* Band, UStaticMeshComponent* Stripe, bool bLeft, float Along);
	void PlaceHeadgear();

	UPROPERTY() TObjectPtr<UStaticMesh> CylinderMesh;
	UPROPERTY() TObjectPtr<UStaticMesh> SphereMesh;
	UPROPERTY() TObjectPtr<UStaticMesh> CubeMesh;

	FOGWeaponStats WeaponStats;
};
