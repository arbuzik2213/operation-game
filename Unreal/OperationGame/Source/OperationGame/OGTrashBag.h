#pragma once

#include "CoreMinimal.h"
#include "OGPhysicsProp.h"
#include "OGTypes.h"
#include "OGTrashBag.generated.h"

class USphereComponent;

/**
 * Мусорный пакет. Рвётся, если на него наступить, выстрелить в него или сильно ударить,
 * и из него высыпается содержимое (банки, бутылки, бумага) — каждый предмет с физикой.
 */
UCLASS(Blueprintable)
class OPERATIONGAME_API AOGTrashBag : public AOGPhysicsProp
{
	GENERATED_BODY()

public:
	AOGTrashBag();

	/** Зона «наступил ногой» */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "TrashBag")
	TObjectPtr<USphereComponent> StepTrigger;

	/** Что внутри */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "TrashBag")
	TArray<FOGSpill> Contents;

	/** Меш порванного пакета (если пусто — пакет сплющивается) */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "TrashBag")
	TObjectPtr<UStaticMesh> TornMesh;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "TrashBag")
	TObjectPtr<USoundBase> TearSound;

	/** Скорость персонажа (см/с), при которой пакет рвётся под ногой */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "TrashBag")
	float StepTearSpeed = 60.f;

	/** С какой силой разлетается мусор (см/с) */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "TrashBag")
	float SpillSpeed = 220.f;

	UPROPERTY(BlueprintReadOnly, Category = "TrashBag")
	bool bTorn = false;

	UFUNCTION(BlueprintCallable, Category = "TrashBag")
	void Tear(FVector FromLocation);

	virtual void Break(FVector FromLocation) override;
	virtual float TakeDamage(float Damage, const FDamageEvent& DamageEvent, AController* EventInstigator, AActor* DamageCauser) override;

protected:
	virtual void BeginPlay() override;

	UFUNCTION()
	void OnStep(UPrimitiveComponent* OverlappedComp, AActor* OtherActor, UPrimitiveComponent* OtherComp,
	            int32 OtherBodyIndex, bool bFromSweep, const FHitResult& SweepResult);
};
