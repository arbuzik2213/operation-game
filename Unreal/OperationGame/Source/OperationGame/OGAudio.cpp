#include "OGAudio.h"

#include "Components/AudioComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/Engine.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/Character.h"
#include "Kismet/GameplayStatics.h"
#include "Materials/MaterialInterface.h"
#include "Sound/ReverbEffect.h"
#include "Sound/SoundAttenuation.h"
#include "Sound/SoundBase.h"
#include "Sound/SoundWave.h"
#include "TimerManager.h"

TMap<FName, TArray<USoundBase*>> UOGAudio::Cache;
TMap<FName, int32> UOGAudio::LastIndex;
TMap<FName, USoundAttenuation*> UOGAudio::Attenuations;
UReverbEffect* UOGAudio::IndoorReverb = nullptr;

namespace
{
	struct FCat
	{
		const TCHAR* Prefix;
		float Volume;
		float Inner;   // см: до этого расстояния громкость полная
		float Falloff; // см: за сколько затухает до нуля
	};
	// громкость и дальность по категориям
	const FCat Cats[] = {
		{TEXT("shot_sniper"), 1.0f, 3000.f, 40000.f},
		{TEXT("shot_"),       1.0f, 2000.f, 20000.f},
		{TEXT("door_kick"),   1.0f, 300.f,  5000.f},
		{TEXT("impact_"),     0.8f, 200.f,  4000.f},
		{TEXT("ricochet"),    0.7f, 300.f,  5000.f},
		{TEXT("glass_break"), 0.8f, 200.f,  4000.f},
		{TEXT("foot_"),       0.35f, 100.f, 1500.f},
		{TEXT("casing"),      0.35f, 50.f,  800.f},
		{TEXT("shotgun_pump"),0.7f, 100.f,  1500.f},
		{TEXT("reload_mag"),  0.6f, 100.f,  1200.f},
		{TEXT("dry_fire"),    0.6f, 50.f,   800.f},
		{TEXT("gear_rattle"), 0.2f, 50.f,   600.f},
		{TEXT("body_fall"),   0.8f, 100.f,  2500.f},
		{TEXT("bag_"),        0.6f, 100.f,  1500.f},
		{TEXT("amb_"),        0.6f, 1000.f, 8000.f},
	};
	const FCat DefaultCat = {TEXT(""), 0.6f, 100.f, 2500.f}; // удары предметов

	const FCat& CatFor(FName Event)
	{
		const FString E = Event.ToString();
		for (const FCat& C : Cats)
		{
			if (E.StartsWith(C.Prefix))
			{
				return C;
			}
		}
		return DefaultCat;
	}

	bool HasAny(const FString& S, std::initializer_list<const TCHAR*> Words)
	{
		for (const TCHAR* W : Words)
		{
			if (S.Contains(W))
			{
				return true;
			}
		}
		return false;
	}
}

USoundBase* UOGAudio::Pick(FName Event)
{
	TArray<USoundBase*>* List = Cache.Find(Event);
	if (!List)
	{
		TArray<USoundBase*> Found;
		const FString E = Event.ToString();
		for (int32 i = 1; i <= 24; ++i)
		{
			const FString Name = FString::Printf(TEXT("%s_%02d"), *E, i);
			const FString Path = FString::Printf(TEXT("/Game/Audio/%s/%s.%s"), *E, *Name, *Name);
			if (USoundBase* S = LoadObject<USoundBase>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet))
			{
				S->AddToRoot(); // держим в памяти — кэш статический
				Found.Add(S);
			}
		}
		if (Found.Num() == 0)
		{
			UE_LOG(LogTemp, Warning, TEXT("OGAudio: нет звуков для события %s"), *E);
		}
		List = &Cache.Add(Event, Found);
	}
	if (List->Num() == 0)
	{
		return nullptr;
	}
	int32& Last = LastIndex.FindOrAdd(Event, -1);
	int32 Idx = FMath::RandRange(0, List->Num() - 1);
	if (List->Num() > 1 && Idx == Last)
	{
		Idx = (Idx + 1) % List->Num();
	}
	Last = Idx;
	return (*List)[Idx];
}

USoundAttenuation* UOGAudio::AttenuationFor(FName Event, float& OutVolume)
{
	const FCat& C = CatFor(Event);
	OutVolume = C.Volume;
	const FName Key(C.Prefix);
	if (USoundAttenuation** Found = Attenuations.Find(Key))
	{
		return *Found;
	}
	USoundAttenuation* A = NewObject<USoundAttenuation>(GetTransientPackage());
	A->AddToRoot();
	FSoundAttenuationSettings& S = A->Attenuation;
	S.bAttenuate = true;
	S.bSpatialize = true;
	S.AttenuationShape = EAttenuationShape::Sphere;
	S.AttenuationShapeExtents = FVector(C.Inner, 0.f, 0.f);
	S.FalloffDistance = C.Falloff;
	S.DistanceAlgorithm = EAttenuationDistanceModel::NaturalSound;
	S.bAttenuateWithLPF = true; // вдали звук глуше
	S.LPFRadiusMin = C.Inner;
	S.LPFRadiusMax = C.Inner + C.Falloff;
	S.bEnableReverbSend = true;
	Attenuations.Add(Key, A);
	return A;
}

UAudioComponent* UOGAudio::Play(UObject* WorldContextObject, FName Event, FVector Location, float Volume, float PitchJitter)
{
	USoundBase* S = Pick(Event);
	if (!S || !WorldContextObject)
	{
		return nullptr;
	}
	float CatVol = 1.f;
	USoundAttenuation* Att = AttenuationFor(Event, CatVol);
	const float Pitch = 1.f + FMath::FRandRange(-PitchJitter, PitchJitter);
	return UGameplayStatics::SpawnSoundAtLocation(WorldContextObject, S, Location, FRotator::ZeroRotator,
	                                              Volume * CatVol, Pitch, 0.f, Att);
}

void UOGAudio::Play2D(UObject* WorldContextObject, FName Event, float Volume)
{
	if (USoundBase* S = Pick(Event))
	{
		UGameplayStatics::PlaySound2D(WorldContextObject, S, Volume);
	}
}

void UOGAudio::PlayDelayed(UObject* WorldContextObject, FName Event, FVector Location, float Delay, float Volume)
{
	UWorld* World = GEngine ? GEngine->GetWorldFromContextObject(WorldContextObject, EGetWorldErrorMode::ReturnNull) : nullptr;
	if (!World)
	{
		return;
	}
	TWeakObjectPtr<UWorld> WeakWorld(World);
	FTimerHandle Handle;
	World->GetTimerManager().SetTimer(Handle, FTimerDelegate::CreateLambda([WeakWorld, Event, Location, Volume]()
	{
		if (UWorld* W = WeakWorld.Get())
		{
			UOGAudio::Play(W, Event, Location, Volume);
		}
	}), FMath::Max(0.01f, Delay), false);
}

FName UOGAudio::SurfaceFromHit(const FHitResult& Hit)
{
	const UPrimitiveComponent* Comp = Hit.GetComponent();
	if (Cast<ACharacter>(Hit.GetActor()) || Cast<USkeletalMeshComponent>(Comp))
	{
		return TEXT("body");
	}
	FString S;
	if (Comp)
	{
		if (const UMaterialInterface* M = Comp->GetMaterial(0))
		{
			S += M->GetName();
		}
		if (const UStaticMeshComponent* SM = Cast<UStaticMeshComponent>(Comp))
		{
			if (SM->GetStaticMesh())
			{
				S += TEXT(" ") + SM->GetStaticMesh()->GetName();
			}
		}
	}
	if (Hit.GetActor())
	{
		S += TEXT(" ") + Hit.GetActor()->GetName();
	}
	S = S.ToLower();
	if (HasAny(S, {TEXT("glass")})) return TEXT("glass");
	if (HasAny(S, {TEXT("metal"), TEXT("rack"), TEXT("container"), TEXT("barrel"), TEXT("steel"), TEXT("iron"),
	               TEXT("roof"), TEXT("vehicle"), TEXT("shutter"), TEXT("fence"), TEXT("can_"), TEXT("car"),
	               TEXT("cart"), TEXT("locker"), TEXT("shelves"), TEXT("jerrycan"), TEXT("propane"), TEXT("tank")}))
		return TEXT("metal");
	if (HasAny(S, {TEXT("wood"), TEXT("crate"), TEXT("pallet"), TEXT("plank"), TEXT("table"), TEXT("door")}))
		return TEXT("wood");
	if (HasAny(S, {TEXT("asphalt"), TEXT("gravel"), TEXT("ground")}))
		return TEXT("gravel");
	return TEXT("concrete");
}

void UOGAudio::SetIndoorReverb(UObject* WorldContextObject, bool bIndoor)
{
	static const FName Tag(TEXT("OG_Indoor"));
	if (!bIndoor)
	{
		UGameplayStatics::DeactivateReverbEffect(WorldContextObject, Tag);
		return;
	}
	if (!IndoorReverb)
	{
		// большой бетонный зал: длинный хвост, много ранних отражений
		IndoorReverb = NewObject<UReverbEffect>(GetTransientPackage());
		IndoorReverb->AddToRoot();
		IndoorReverb->Density = 1.f;
		IndoorReverb->Diffusion = 0.9f;
		IndoorReverb->Gain = 0.45f;
		IndoorReverb->GainHF = 0.75f;
		IndoorReverb->DecayTime = 2.6f;
		IndoorReverb->DecayHFRatio = 0.55f;
		IndoorReverb->ReflectionsGain = 0.6f;
		IndoorReverb->ReflectionsDelay = 0.025f;
		IndoorReverb->LateGain = 1.3f;
		IndoorReverb->LateDelay = 0.035f;
		IndoorReverb->AirAbsorptionGainHF = 0.99f;
		IndoorReverb->RoomRolloffFactor = 0.f;
	}
	UGameplayStatics::ActivateReverbEffect(WorldContextObject, IndoorReverb, Tag, 1.f, 1.f, 0.6f);
}

// ------------------------------------------------------------------ фоновый источник

AOGAmbientEmitter::AOGAmbientEmitter()
{
	PrimaryActorTick.bCanEverTick = false;
	Audio = CreateDefaultSubobject<UAudioComponent>(TEXT("Audio"));
	RootComponent = Audio;
	Audio->bAutoActivate = false;
}

void AOGAmbientEmitter::BeginPlay()
{
	Super::BeginPlay();
	if (!bLoop)
	{
		ScheduleOneShot();
		return;
	}
	USoundBase* S = UOGAudio::Pick(Event);
	if (!S)
	{
		return;
	}
	if (USoundWave* W = Cast<USoundWave>(S))
	{
		W->bLooping = true;
	}
	Audio->SetSound(S);
	Audio->SetVolumeMultiplier(Volume);
	if (Radius > 0.f)
	{
		Audio->bOverrideAttenuation = true;
		Audio->AttenuationOverrides.bAttenuate = true;
		Audio->AttenuationOverrides.bSpatialize = true;
		Audio->AttenuationOverrides.AttenuationShapeExtents = FVector(Radius * 0.3f, 0.f, 0.f);
		Audio->AttenuationOverrides.FalloffDistance = Radius;
	}
	else
	{
		Audio->bAllowSpatialization = false;
	}
	Audio->Play(FMath::FRandRange(0.f, 20.f)); // с разных мест петли, чтобы не звучало одинаково
}

void AOGAmbientEmitter::ScheduleOneShot()
{
	GetWorldTimerManager().SetTimer(Timer, this, &AOGAmbientEmitter::PlayOneShot,
	                                FMath::FRandRange(MinInterval, FMath::Max(MinInterval, MaxInterval)), false);
}

void AOGAmbientEmitter::PlayOneShot()
{
	if (Radius > 0.f)
	{
		const FVector Off = FMath::VRand() * FMath::FRandRange(0.f, Radius * 0.3f);
		UOGAudio::Play(this, Event, GetActorLocation() + FVector(Off.X, Off.Y, 0.f), Volume);
	}
	else
	{
		UOGAudio::Play2D(this, Event, Volume);
	}
	ScheduleOneShot();
}
