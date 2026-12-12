#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "OGAudio.generated.h"

class UAudioComponent;
class USoundAttenuation;
class USoundBase;
class UReverbEffect;

/**
 * Звуки по «событиям»: shot_ak, foot_concrete, can_hit ...
 * Файлы лежат в /Game/Audio/<событие>/<событие>_NN (импорт — Tools/build_map_unreal.py).
 * Каждый раз берётся случайный вариант (не повторяя предыдущий), с лёгким разбросом высоты тона.
 * Громкость и дальность слышимости заданы по категориям (выстрел слышно за 200 м, шаги — за 15 м).
 */
UCLASS()
class OPERATIONGAME_API UOGAudio : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	/** Звук в точке мира с затуханием по расстоянию */
	UFUNCTION(BlueprintCallable, Category = "OG|Audio", meta = (WorldContext = "WorldContextObject"))
	static UAudioComponent* Play(UObject* WorldContextObject, FName Event, FVector Location, float Volume = 1.f, float PitchJitter = 0.06f);

	/** Звук «в голове» игрока (рация, дыхание) */
	UFUNCTION(BlueprintCallable, Category = "OG|Audio", meta = (WorldContext = "WorldContextObject"))
	static void Play2D(UObject* WorldContextObject, FName Event, float Volume = 1.f);

	/** То же, но с задержкой (гильза падает через полсекунды после выстрела) */
	UFUNCTION(BlueprintCallable, Category = "OG|Audio", meta = (WorldContext = "WorldContextObject"))
	static void PlayDelayed(UObject* WorldContextObject, FName Event, FVector Location, float Delay, float Volume = 1.f);

	/** Материал поверхности по попаданию: concrete | metal | wood | glass | body | gravel */
	UFUNCTION(BlueprintPure, Category = "OG|Audio")
	static FName SurfaceFromHit(const FHitResult& Hit);

	/** Эхо помещения: включается, когда игрок под крышей */
	UFUNCTION(BlueprintCallable, Category = "OG|Audio", meta = (WorldContext = "WorldContextObject"))
	static void SetIndoorReverb(UObject* WorldContextObject, bool bIndoor);

	static USoundBase* Pick(FName Event);
	static USoundAttenuation* AttenuationFor(FName Event, float& OutVolume);

private:
	static TMap<FName, TArray<USoundBase*>> Cache;
	static TMap<FName, int32> LastIndex;
	static TMap<FName, USoundAttenuation*> Attenuations;
	static UReverbEffect* IndoorReverb;
};

/**
 * Источник фонового звука на карте: гул склада, ветер, жужжание ламп (петля)
 * или редкие случайные звуки (собаки, сирена) с интервалом.
 */
UCLASS(Blueprintable)
class OPERATIONGAME_API AOGAmbientEmitter : public AActor
{
	GENERATED_BODY()

public:
	AOGAmbientEmitter();

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ambience") FName Event = TEXT("amb_warehouse");
	/** true — играть по кругу; false — случайные одиночные звуки */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ambience") bool bLoop = true;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ambience") float Volume = 0.5f;
	/** Радиус слышимости (см). 0 — звучит везде одинаково (2D) */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ambience") float Radius = 3000.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ambience") float MinInterval = 15.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ambience") float MaxInterval = 40.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Ambience")
	TObjectPtr<UAudioComponent> Audio;

protected:
	virtual void BeginPlay() override;
	void ScheduleOneShot();
	void PlayOneShot();
	FTimerHandle Timer;
};
