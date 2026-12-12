#include "OGPhysicsProp.h"

#include "OGAudio.h"

#include "Components/StaticMeshComponent.h"
#include "Engine/CollisionProfile.h"
#include "Engine/DamageEvents.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Kismet/GameplayStatics.h"
#include "Sound/SoundBase.h"

AOGPhysicsProp::AOGPhysicsProp()
{
	PrimaryActorTick.bCanEverTick = false;

	Mesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Mesh"));
	RootComponent = Mesh;
	Mesh->SetMobility(EComponentMobility::Movable);
	Mesh->SetCollisionProfileName(UCollisionProfile::PhysicsActor_ProfileName);
	Mesh->SetSimulatePhysics(true);
	Mesh->SetNotifyRigidBodyCollision(true);
	Mesh->BodyInstance.bUseCCD = true; // мелочь не проваливается сквозь пол
	Mesh->SetCanEverAffectNavigation(false);
	// персонаж может наступать на предмет и пинать его
	Mesh->CanCharacterStepUpOn = ECB_Yes;
}

void AOGPhysicsProp::BeginPlay()
{
	Super::BeginPlay();
	ApplyPhysicsSettings();
	Mesh->OnComponentHit.AddDynamic(this, &AOGPhysicsProp::OnMeshHit);
	if (!ImpactSound && ImpactEvent.IsNone() && Mesh->GetStaticMesh())
	{
		// звук удара по названию модели
		const FString N = Mesh->GetStaticMesh()->GetName().ToLower();
		if (N.Contains(TEXT("can")) || N.Contains(TEXT("food"))) ImpactEvent = TEXT("can_hit");
		else if (N.Contains(TEXT("bottle")) || N.Contains(TEXT("plastic")) || N.Contains(TEXT("pastic"))) ImpactEvent = TEXT("bottle_hit");
		else if (N.Contains(TEXT("cardboard")) || N.Contains(TEXT("notepad")) || N.Contains(TEXT("cigarette"))) ImpactEvent = TEXT("cardboard_hit");
		else if (N.Contains(TEXT("barrel")) || N.Contains(TEXT("drum")) || N.Contains(TEXT("trash_can"))) ImpactEvent = TEXT("barrel_hit");
		else if (N.Contains(TEXT("tyre")) || N.Contains(TEXT("tire"))) ImpactEvent = TEXT("tire_hit");
		else if (N.Contains(TEXT("wood")) || N.Contains(TEXT("crate")) || N.Contains(TEXT("pallet"))) ImpactEvent = TEXT("wood_hit");
		else if (N.Contains(TEXT("bag"))) ImpactEvent = TEXT("bag_rustle");
		else ImpactEvent = TEXT("metal_hit");
	}
}

void AOGPhysicsProp::ApplyPhysicsSettings()
{
	if (MassKg > 0.f)
	{
		Mesh->SetMassOverrideInKg(NAME_None, MassKg, true);
	}
	Mesh->SetLinearDamping(0.05f);
	Mesh->SetAngularDamping(0.2f);
}

void AOGPhysicsProp::SetMesh(UStaticMesh* NewMesh, float NewMassKg)
{
	Mesh->SetStaticMesh(NewMesh);
	if (NewMassKg > 0.f)
	{
		MassKg = NewMassKg;
	}
	ApplyPhysicsSettings();
}

void AOGPhysicsProp::OnMeshHit(UPrimitiveComponent* HitComp, AActor* OtherActor, UPrimitiveComponent* OtherComp,
                               FVector NormalImpulse, const FHitResult& Hit)
{
	const float Strength = NormalImpulse.Size() / FMath::Max(1.f, Mesh->GetMass());
	const double Now = GetWorld()->GetTimeSeconds();
	if ((ImpactSound || !ImpactEvent.IsNone()) && Strength > ImpactSoundThreshold && Now - LastImpactSoundTime > 0.12)
	{
		LastImpactSoundTime = Now;
		const float Volume = FMath::Clamp(Strength / (ImpactSoundThreshold * 6.f), 0.15f, 1.f);
		if (ImpactSound)
		{
			UGameplayStatics::PlaySoundAtLocation(this, ImpactSound, Hit.ImpactPoint, Volume, FMath::FRandRange(0.9f, 1.1f));
		}
		else
		{
			UOGAudio::Play(this, ImpactEvent, Hit.ImpactPoint, Volume, 0.1f);
		}
	}
	if (BreakImpulse > 0.f && NormalImpulse.Size() > BreakImpulse)
	{
		Break(Hit.ImpactPoint);
	}
}

float AOGPhysicsProp::TakeDamage(float Damage, const FDamageEvent& DamageEvent, AController* EventInstigator, AActor* DamageCauser)
{
	const float Applied = Super::TakeDamage(Damage, DamageEvent, EventInstigator, DamageCauser);
	if (Health > 0.f && !bBroken)
	{
		Health -= Damage;
		if (Health <= 0.f)
		{
			FVector From = GetActorLocation();
			if (DamageEvent.IsOfType(FPointDamageEvent::ClassID))
			{
				From = static_cast<const FPointDamageEvent&>(DamageEvent).HitInfo.ImpactPoint;
			}
			Break(From);
		}
	}
	return Applied;
}

void AOGPhysicsProp::Break(FVector FromLocation)
{
	if (bBroken)
	{
		return;
	}
	bBroken = true;
	UWorld* World = GetWorld();
	const FTransform T = GetActorTransform();
	const FVector Vel = Mesh->GetPhysicsLinearVelocity();

	if (BreakSound)
	{
		UGameplayStatics::PlaySoundAtLocation(this, BreakSound, T.GetLocation());
	}
	if (BrokenActorClass)
	{
		World->SpawnActor<AActor>(BrokenActorClass, T);
	}
	else
	{
		const float ChunkMass = FMath::Max(0.05f, Mesh->GetMass() / FMath::Max(1, ChunkMeshes.Num()));
		for (UStaticMesh* Chunk : ChunkMeshes)
		{
			if (!Chunk)
			{
				continue;
			}
			const FVector Offset = FMath::VRand() * 10.f;
			FTransform CT = T;
			CT.AddToTranslation(Offset);
			const FVector Away = (CT.GetLocation() - FromLocation).GetSafeNormal() + FVector(0, 0, 0.5f);
			SpawnLoose(World, Chunk, CT, ChunkMass, Away.GetSafeNormal() * 300.f * ChunkMass + Vel * ChunkMass);
		}
	}
	Destroy();
}

AOGPhysicsProp* AOGPhysicsProp::SpawnLoose(UWorld* World, UStaticMesh* InMesh, const FTransform& Transform, float InMassKg,
                                           const FVector& Impulse)
{
	if (!World || !InMesh)
	{
		return nullptr;
	}
	AOGPhysicsProp* P = World->SpawnActorDeferred<AOGPhysicsProp>(AOGPhysicsProp::StaticClass(), Transform, nullptr, nullptr,
	                                                              ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
	if (!P)
	{
		return nullptr;
	}
	P->Mesh->SetStaticMesh(InMesh);
	P->MassKg = InMassKg;
	UGameplayStatics::FinishSpawningActor(P, Transform);
	P->Mesh->AddImpulse(Impulse);
	P->Mesh->AddAngularImpulseInDegrees(FMath::VRand() * 200.f * InMassKg);
	return P;
}
