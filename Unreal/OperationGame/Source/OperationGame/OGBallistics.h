#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "OGBallistics.generated.h"

USTRUCT(BlueprintType)
struct FOGWeaponStats
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Weapon") float Damage = 30.f;
	/** Импульс в предмет при попадании (кг*см/с) */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Weapon") float Impulse = 25000.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Weapon") float Range = 15000.f;
	/** Дробь: сколько пуль за выстрел */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Weapon") int32 Pellets = 1;
	/** Разброс в градусах */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Weapon") float SpreadDeg = 0.4f;
	/** Отдача вверх в градусах */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Weapon") float Recoil = 0.6f;
	/** Звук выстрела (событие OGAudio) */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Weapon") FName ShotSound = TEXT("shot_rifle");
	/** Помповое: после выстрела передёргивание */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Weapon") bool bPump = false;
};

UCLASS()
class OPERATIONGAME_API UOGBallistics : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	/** Характеристики оружия по имени из characters.json (carbine, ak, shotgun, dmr, svd, smg, pistol) */
	UFUNCTION(BlueprintPure, Category = "OG|Weapon")
	static FOGWeaponStats GetWeaponStats(FName Weapon);

	/**
	 * Выстрел лучом. Предметы с физикой получают импульс в точку попадания,
	 * всё остальное — урон (ApplyPointDamage). Возвращает все попадания.
	 */
	UFUNCTION(BlueprintCallable, Category = "OG|Weapon", meta = (WorldContext = "WorldContextObject"))
	static TArray<FHitResult> Fire(UObject* WorldContextObject, AActor* Shooter, FVector Start, FVector Direction,
	                               const FOGWeaponStats& Stats, bool bDebug = false);
};
