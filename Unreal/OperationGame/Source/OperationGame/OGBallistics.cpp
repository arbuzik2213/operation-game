#include "OGBallistics.h"

#include "OGAudio.h"

#include "Components/PrimitiveComponent.h"
#include "DrawDebugHelpers.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "GameFramework/DamageType.h"
#include "GameFramework/Pawn.h"
#include "Kismet/GameplayStatics.h"

FOGWeaponStats UOGBallistics::GetWeaponStats(FName Weapon)
{
	FOGWeaponStats S;
	const FString W = Weapon.ToString();
	if (W == TEXT("shotgun"))      { S.Damage = 14.f; S.Impulse = 9000.f;  S.Range = 4000.f;  S.Pellets = 9; S.SpreadDeg = 3.0f; S.Recoil = 2.2f; S.ShotSound = TEXT("shot_shotgun"); S.bPump = true; }
	else if (W == TEXT("pistol"))  { S.Damage = 22.f; S.Impulse = 12000.f; S.Range = 6000.f;  S.SpreadDeg = 0.8f; S.Recoil = 0.9f; S.ShotSound = TEXT("shot_pistol"); }
	else if (W == TEXT("smg"))     { S.Damage = 20.f; S.Impulse = 12000.f; S.Range = 8000.f;  S.SpreadDeg = 0.9f; S.Recoil = 0.35f; S.ShotSound = TEXT("shot_smg"); }
	else if (W == TEXT("dmr") || W == TEXT("svd")) { S.Damage = 70.f; S.Impulse = 45000.f; S.Range = 40000.f; S.SpreadDeg = 0.08f; S.Recoil = 1.6f; S.ShotSound = TEXT("shot_sniper"); }
	else if (W == TEXT("ak"))      { S.Damage = 34.f; S.Impulse = 30000.f; S.Range = 15000.f; S.SpreadDeg = 0.55f; S.Recoil = 0.8f; S.ShotSound = TEXT("shot_ak"); }
	// carbine — значения по умолчанию
	return S;
}

TArray<FHitResult> UOGBallistics::Fire(UObject* WorldContextObject, AActor* Shooter, FVector Start, FVector Direction,
                                       const FOGWeaponStats& Stats, bool bDebug)
{
	TArray<FHitResult> Hits;
	UWorld* World = GEngine ? GEngine->GetWorldFromContextObject(WorldContextObject, EGetWorldErrorMode::LogAndReturnNull) : nullptr;
	if (!World)
	{
		return Hits;
	}

	// звук выстрела, гильза падает на пол, у помпового — передёргивание
	UOGAudio::Play(World, Stats.ShotSound, Start, 1.f, 0.04f);
	if (Shooter)
	{
		const FVector Feet = Shooter->GetActorLocation() - FVector(0, 0, 85.f) + Shooter->GetActorRightVector() * 40.f;
		UOGAudio::PlayDelayed(World, TEXT("casing"), Feet, Stats.bPump ? 0.9f : FMath::FRandRange(0.4f, 0.7f), 1.f);
	}
	if (Stats.bPump)
	{
		UOGAudio::PlayDelayed(World, TEXT("shotgun_pump"), Start, 0.35f, 1.f);
	}

	FCollisionQueryParams Params(SCENE_QUERY_STAT(OGFire), true, Shooter);
	Params.bReturnPhysicalMaterial = true;
	const FVector Dir = Direction.GetSafeNormal();

	for (int32 i = 0; i < FMath::Max(1, Stats.Pellets); ++i)
	{
		const FVector ShotDir = FMath::VRandCone(Dir, FMath::DegreesToRadians(Stats.SpreadDeg));
		const FVector End = Start + ShotDir * Stats.Range;
		FHitResult Hit;
		const bool bHit = World->LineTraceSingleByChannel(Hit, Start, End, ECC_Visibility, Params);
		if (bDebug)
		{
			DrawDebugLine(World, Start, bHit ? Hit.ImpactPoint : End, FColor(255, 200, 80), false, 1.5f, 0, 0.6f);
		}
		if (!bHit)
		{
			continue;
		}
		Hits.Add(Hit);

		// звук попадания по материалу (у дроби — не каждая дробина, а через одну)
		if (i % 2 == 0)
		{
			const FName Surf = UOGAudio::SurfaceFromHit(Hit);
			const FName Ev = Surf == TEXT("glass") ? FName(TEXT("glass_break"))
			               : Surf == TEXT("gravel") ? FName(TEXT("impact_concrete"))
			               : FName(*(TEXT("impact_") + Surf.ToString()));
			UOGAudio::Play(World, Ev, Hit.ImpactPoint, Stats.Pellets > 1 ? 0.6f : 1.f);
			if ((Surf == TEXT("metal") || Surf == TEXT("concrete")) && FMath::FRand() < 0.12f)
			{
				UOGAudio::Play(World, TEXT("ricochet"), Hit.ImpactPoint);
			}
		}

		UPrimitiveComponent* Comp = Hit.GetComponent();
		if (Comp && Comp->IsSimulatingPhysics(Hit.BoneName))
		{
			Comp->AddImpulseAtLocation(ShotDir * Stats.Impulse, Hit.ImpactPoint, Hit.BoneName);
		}
		if (AActor* Victim = Hit.GetActor())
		{
			AController* Instigator = Shooter ? Shooter->GetInstigatorController() : nullptr;
			UGameplayStatics::ApplyPointDamage(Victim, Stats.Damage, ShotDir, Hit, Instigator, Shooter, UDamageType::StaticClass());
		}
		if (bDebug)
		{
			DrawDebugPoint(World, Hit.ImpactPoint, 8.f, FColor::Red, false, 3.f);
		}
	}
	return Hits;
}
