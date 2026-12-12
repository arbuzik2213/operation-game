#include "OGTrashBag.h"

#include "OGAudio.h"

#include "Components/SphereComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/DamageEvents.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/Character.h"
#include "Kismet/GameplayStatics.h"
#include "Sound/SoundBase.h"

AOGTrashBag::AOGTrashBag()
{
	MassKg = 3.f;
	// персонаж проходит «по» пакету — пакет не блокирует его, а рвётся под ногой
	Mesh->SetCollisionResponseToChannel(ECC_Pawn, ECR_Overlap);

	StepTrigger = CreateDefaultSubobject<USphereComponent>(TEXT("StepTrigger"));
	StepTrigger->SetupAttachment(Mesh);
	StepTrigger->SetSphereRadius(35.f);
	StepTrigger->SetCollisionProfileName(TEXT("Trigger"));
	StepTrigger->SetCanEverAffectNavigation(false);
}

void AOGTrashBag::BeginPlay()
{
	Super::BeginPlay();
	StepTrigger->OnComponentBeginOverlap.AddDynamic(this, &AOGTrashBag::OnStep);
}

void AOGTrashBag::OnStep(UPrimitiveComponent* OverlappedComp, AActor* OtherActor, UPrimitiveComponent* OtherComp,
                         int32 OtherBodyIndex, bool bFromSweep, const FHitResult& SweepResult)
{
	const ACharacter* Char = Cast<ACharacter>(OtherActor);
	if (!Char || bTorn)
	{
		return;
	}
	if (Char->GetVelocity().Size2D() >= StepTearSpeed || Char->GetVelocity().Z < -150.f)
	{
		// рвётся со стороны, откуда пришла нога
		Tear(Char->GetActorLocation() - FVector(0, 0, Char->GetSimpleCollisionHalfHeight()));
	}
}

float AOGTrashBag::TakeDamage(float Damage, const FDamageEvent& DamageEvent, AController* EventInstigator, AActor* DamageCauser)
{
	FVector From = GetActorLocation();
	if (DamageEvent.IsOfType(FPointDamageEvent::ClassID))
	{
		From = static_cast<const FPointDamageEvent&>(DamageEvent).HitInfo.ImpactPoint;
	}
	Tear(From); // любая пуля рвёт пакет
	return Damage;
}

void AOGTrashBag::Break(FVector FromLocation)
{
	Tear(FromLocation); // сильный удар тоже просто рвёт пакет
}

void AOGTrashBag::Tear(FVector FromLocation)
{
	if (bTorn)
	{
		return;
	}
	bTorn = true;
	UWorld* World = GetWorld();
	const FVector Center = Mesh->Bounds.Origin;
	const float Radius = FMath::Max(10.f, Mesh->Bounds.SphereRadius * 0.5f);

	if (TearSound)
	{
		UGameplayStatics::PlaySoundAtLocation(this, TearSound, Center);
	}
	else
	{
		UOGAudio::Play(this, TEXT("bag_tear"), Center);
		UOGAudio::PlayDelayed(this, TEXT("bag_rustle"), Center, 0.15f, 0.7f);
	}

	for (const FOGSpill& Item : Contents)
	{
		if (!Item.Mesh)
		{
			continue;
		}
		const int32 N = FMath::RandRange(Item.MinCount, FMath::Max(Item.MinCount, Item.MaxCount));
		for (int32 i = 0; i < N; ++i)
		{
			const FVector Offset = FMath::VRand() * FMath::FRandRange(0.f, Radius);
			FTransform T(FMath::VRand().Rotation(), Center + Offset + FVector(0, 0, 8.f), FVector(Item.Scale));
			// разлёт от места разрыва + немного вверх
			FVector Dir = (T.GetLocation() - FromLocation).GetSafeNormal2D();
			if (Dir.IsNearlyZero())
			{
				Dir = FMath::VRand().GetSafeNormal2D();
			}
			Dir = (Dir + FVector(0, 0, FMath::FRandRange(0.3f, 0.9f))).GetSafeNormal();
			const float Speed = SpillSpeed * FMath::FRandRange(0.4f, 1.2f);
			SpawnLoose(World, Item.Mesh, T, Item.MassKg, Dir * Speed * Item.MassKg);
		}
	}

	// сам пакет: рваная версия или сплющиваем пустой
	if (TornMesh)
	{
		Mesh->SetStaticMesh(TornMesh);
	}
	else
	{
		FVector S = Mesh->GetRelativeScale3D();
		Mesh->SetRelativeScale3D(FVector(S.X * 1.15f, S.Y * 1.15f, S.Z * 0.3f));
	}
	Mesh->SetMassOverrideInKg(NAME_None, 0.3f, true);
	Mesh->SetCollisionResponseToChannel(ECC_Pawn, ECR_Ignore);
	StepTrigger->SetCollisionEnabled(ECollisionEnabled::NoCollision);
}
