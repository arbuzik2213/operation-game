#include "OGPlayerCharacter.h"

#include "OGAudio.h"

#include "Camera/CameraComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/InputComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"

AOGPlayerCharacter::AOGPlayerCharacter()
{
	LookId = TEXT("alpha2");

	BodyCam = CreateDefaultSubobject<UCameraComponent>(TEXT("BodyCam"));
	BodyCam->SetupAttachment(GetCapsuleComponent());
	BodyCam->SetRelativeLocation(FVector(18.f, 6.f, 45.f));
	BodyCam->bUsePawnControlRotation = true;
	BodyCam->SetFieldOfView(100.f); // широкий угол как у нагрудной камеры

	// своё тело видно только другим (камера на груди)
	GetMesh()->SetOwnerNoSee(true);
	GetCharacterMovement()->MaxWalkSpeed = 260.f;
	GetCharacterMovement()->GetNavAgentPropertiesRef().bCanCrouch = true;
	GetCharacterMovement()->MaxWalkSpeedCrouched = 130.f;
	bUseControllerRotationYaw = true;
}

void AOGPlayerCharacter::BeginPlay()
{
	Super::BeginPlay();
	GetCharacterMovement()->MaxWalkSpeed = WalkSpeed;
	Armband->SetOwnerNoSee(true);
	ArmbandStripe->SetOwnerNoSee(true);
	ExtraBand->SetOwnerNoSee(true);
	Headgear->SetOwnerNoSee(true);
	Vest->SetOwnerNoSee(true);
	WeaponMesh->SetOwnerNoSee(true);
	// начало операции: щелчок рации
	UOGAudio::Play2D(this, TEXT("radio_squelch"), 0.8f);
}

void AOGPlayerCharacter::SetupPlayerInputComponent(UInputComponent* In)
{
	Super::SetupPlayerInputComponent(In);
	In->BindAxis(TEXT("MoveForward"), this, &AOGPlayerCharacter::MoveForward);
	In->BindAxis(TEXT("MoveRight"), this, &AOGPlayerCharacter::MoveRight);
	In->BindAxis(TEXT("Turn"), this, &AOGPlayerCharacter::Turn);
	In->BindAxis(TEXT("LookUp"), this, &AOGPlayerCharacter::LookUp);
	In->BindAction(TEXT("Fire"), IE_Pressed, this, &AOGPlayerCharacter::FirePressed);
	In->BindAction(TEXT("Fire"), IE_Released, this, &AOGPlayerCharacter::FireReleased);
	In->BindAction(TEXT("Run"), IE_Pressed, this, &AOGPlayerCharacter::RunPressed);
	In->BindAction(TEXT("Run"), IE_Released, this, &AOGPlayerCharacter::RunReleased);
	In->BindAction(TEXT("Jump"), IE_Pressed, this, &ACharacter::Jump);
	In->BindAction(TEXT("Jump"), IE_Released, this, &ACharacter::StopJumping);
	In->BindAction(TEXT("Crouch"), IE_Pressed, this, &AOGPlayerCharacter::CrouchToggle);
	In->BindAction(TEXT("DebugShots"), IE_Pressed, this, &AOGPlayerCharacter::ToggleDebug);
}

void AOGPlayerCharacter::MoveForward(float V)
{
	if (V != 0.f && !bDead)
	{
		AddMovementInput(FRotationMatrix(FRotator(0, GetControlRotation().Yaw, 0)).GetUnitAxis(EAxis::X), V);
	}
}

void AOGPlayerCharacter::MoveRight(float V)
{
	if (V != 0.f && !bDead)
	{
		AddMovementInput(FRotationMatrix(FRotator(0, GetControlRotation().Yaw, 0)).GetUnitAxis(EAxis::Y), V);
	}
}

void AOGPlayerCharacter::Turn(float V) { AddControllerYawInput(V); }
void AOGPlayerCharacter::LookUp(float V) { AddControllerPitchInput(V); }
void AOGPlayerCharacter::FirePressed() { bFiring = true; FireOnce(); }
void AOGPlayerCharacter::FireReleased() { bFiring = false; }
void AOGPlayerCharacter::RunPressed()
{
	GetCharacterMovement()->MaxWalkSpeed = RunSpeed;
	bRunning = true;
	RunStartTime = GetWorld()->GetTimeSeconds();
}

void AOGPlayerCharacter::RunReleased()
{
	GetCharacterMovement()->MaxWalkSpeed = WalkSpeed;
	// после долгого бега — одышка
	if (bRunning && GetWorld()->GetTimeSeconds() - RunStartTime > 5.0)
	{
		UOGAudio::Play2D(this, TEXT("breath_run"), 0.35f);
	}
	bRunning = false;
}

void AOGPlayerCharacter::Footstep()
{
	FHitResult Hit;
	FCollisionQueryParams P(SCENE_QUERY_STAT(OGFootstep), true, this);
	const FVector Start = GetActorLocation();
	const FVector End = Start - FVector(0, 0, GetCapsuleComponent()->GetScaledCapsuleHalfHeight() + 40.f);
	if (!GetWorld()->LineTraceSingleByChannel(Hit, Start, End, ECC_Visibility, P))
	{
		return;
	}
	const FName Surf = UOGAudio::SurfaceFromHit(Hit);
	const FName Ev = Surf == TEXT("metal") ? FName(TEXT("foot_metal"))
	               : Surf == TEXT("gravel") ? FName(TEXT("foot_gravel"))
	               : FName(TEXT("foot_concrete"));
	const float Speed = GetVelocity().Size2D();
	const float Vol = bIsCrouched ? 0.4f : FMath::GetMappedRangeValueClamped(FVector2D(100.f, RunSpeed), FVector2D(0.6f, 1.3f), Speed);
	UOGAudio::Play(this, Ev, Hit.ImpactPoint, Vol, 0.08f);
	if (Speed > WalkSpeed + 50.f && FMath::FRand() < 0.5f)
	{
		UOGAudio::Play(this, TEXT("gear_rattle"), GetActorLocation(), 1.f, 0.1f);
	}
}

void AOGPlayerCharacter::UpdateIndoor()
{
	// под крышей — эхо зала
	FHitResult Hit;
	FCollisionQueryParams P(SCENE_QUERY_STAT(OGIndoor), true, this);
	const FVector Start = BodyCam->GetComponentLocation();
	const bool bNow = GetWorld()->LineTraceSingleByChannel(Hit, Start, Start + FVector(0, 0, 2500.f), ECC_Visibility, P);
	if (bNow != bIndoor)
	{
		bIndoor = bNow;
		UOGAudio::SetIndoorReverb(this, bIndoor);
	}
}
void AOGPlayerCharacter::ToggleDebug() { bDebugShots = !bDebugShots; }

void AOGPlayerCharacter::CrouchToggle()
{
	if (bIsCrouched) UnCrouch(); else Crouch();
}

void AOGPlayerCharacter::FireOnce()
{
	if (bDead)
	{
		return;
	}
	const double Now = GetWorld()->GetTimeSeconds();
	if (Now - LastShotTime < 60.0 / FMath::Max(1.f, FireRate))
	{
		return;
	}
	LastShotTime = Now;
	// пуля летит из центра камеры, куда смотрит игрок
	FireWeapon(BodyCam->GetComponentLocation(), BodyCam->GetForwardVector(), bDebugShots);
	RecoilKick += WeaponStats.Recoil;
	AddControllerPitchInput(-WeaponStats.Recoil * 0.6f);
	AddControllerYawInput(FMath::FRandRange(-0.25f, 0.25f) * WeaponStats.Recoil);
}

void AOGPlayerCharacter::Tick(float Dt)
{
	Super::Tick(Dt);
	if (bFiring)
	{
		FireOnce();
	}

	// покачивание камеры при ходьбе + крен как у криво висящей камеры
	const float Speed = GetVelocity().Size2D();
	const bool bGround = GetCharacterMovement()->IsMovingOnGround();
	const float PrevPhase = BobPhase;
	BobPhase += Dt * (bGround ? Speed / 45.f : 0.f);
	// шаг — каждый полупериод покачивания
	if (bGround && Speed > 40.f && FMath::FloorToInt(BobPhase / PI) != FMath::FloorToInt(PrevPhase / PI))
	{
		Footstep();
	}
	const double Now = GetWorld()->GetTimeSeconds();
	if (Now >= NextIndoorCheck)
	{
		NextIndoorCheck = Now + 0.5;
		UpdateIndoor();
	}
	const float Amt = FMath::Clamp(Speed / RunSpeed, 0.f, 1.f) * BobAmount;
	const float Base = bIsCrouched ? ChestHeight * 0.55f : ChestHeight;
	const FVector Loc(18.f, 6.f + FMath::Sin(BobPhase) * Amt, Base + FMath::Abs(FMath::Cos(BobPhase)) * Amt * 1.3f);
	BodyCam->SetRelativeLocation(Loc);
	RecoilKick = FMath::FInterpTo(RecoilKick, 0.f, Dt, 8.f);
	if (APlayerController* PC = Cast<APlayerController>(GetController()))
	{
		FRotator R = PC->GetControlRotation();
		R.Roll = CameraRoll + FMath::Sin(BobPhase * 0.5f) * Amt * 0.6f + RecoilKick * 0.8f;
		PC->SetControlRotation(R);
	}
}
