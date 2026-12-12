#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "OGPhysicsProp.generated.h"

class USoundBase;

/**
 * Предмет с настоящей физикой: падает, катится, отлетает от пуль,
 * его толкают ногами. Если задано Health — ломается (на осколки или в Geometry Collection).
 */
UCLASS(Blueprintable)
class OPERATIONGAME_API AOGPhysicsProp : public AActor
{
	GENERATED_BODY()

public:
	AOGPhysicsProp();

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Prop")
	TObjectPtr<UStaticMeshComponent> Mesh;

	/** Масса в кг (0 — посчитать по объёму) */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Prop|Physics")
	float MassKg = 0.f;

	/** Прочность. 0 — не ломается. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Prop|Break")
	float Health = 0.f;

	/** Удар сильнее этого (кг*см/с) ломает предмет (0 — только от урона) */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Prop|Break")
	float BreakImpulse = 0.f;

	/** Что появится вместо предмета (например BP с Geometry Collection) */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Prop|Break")
	TSubclassOf<AActor> BrokenActorClass;

	/** Если BrokenActorClass не задан — разлетится на эти куски */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Prop|Break")
	TArray<TObjectPtr<UStaticMesh>> ChunkMeshes;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Prop|Sound")
	TObjectPtr<USoundBase> ImpactSound;

	/** Если ImpactSound не задан — событие OGAudio (пусто: подобрать по названию модели) */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Prop|Sound")
	FName ImpactEvent;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Prop|Sound")
	TObjectPtr<USoundBase> BreakSound;

	/** Удары слабее этого звук не издают */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Prop|Sound")
	float ImpactSoundThreshold = 300.f;

	UFUNCTION(BlueprintCallable, Category = "Prop")
	virtual void Break(FVector FromLocation);

	UFUNCTION(BlueprintCallable, Category = "Prop")
	void SetMesh(UStaticMesh* NewMesh, float NewMassKg = 0.f);

	virtual float TakeDamage(float Damage, const FDamageEvent& DamageEvent, AController* EventInstigator, AActor* DamageCauser) override;

	/** Создать предмет с физикой из кода (для мусора из мешка, осколков и т.п.) */
	static AOGPhysicsProp* SpawnLoose(UWorld* World, UStaticMesh* InMesh, const FTransform& Transform, float InMassKg,
	                                  const FVector& Impulse);

protected:
	virtual void BeginPlay() override;

	UFUNCTION()
	void OnMeshHit(UPrimitiveComponent* HitComp, AActor* OtherActor, UPrimitiveComponent* OtherComp, FVector NormalImpulse, const FHitResult& Hit);

	void ApplyPhysicsSettings();

	bool bBroken = false;
	double LastImpactSoundTime = 0.0;
};
