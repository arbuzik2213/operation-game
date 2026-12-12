#pragma once

#include "CoreMinimal.h"
#include "OGCharacter.h"
#include "OGPlayerCharacter.generated.h"

class UCameraComponent;

/**
 * Игрок: камера закреплена на груди (как нагрудная камера), с покачиванием при ходьбе.
 * Управление: WASD, мышь, ЛКМ — огонь, Shift — бег, C — присесть, Пробел — прыжок, F3 — показать трассеры пуль.
 */
UCLASS()
class OPERATIONGAME_API AOGPlayerCharacter : public AOGCharacter
{
	GENERATED_BODY()

public:
	AOGPlayerCharacter();

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "OG|Camera")
	TObjectPtr<UCameraComponent> BodyCam;

	/** Высота камеры над центром капсулы (см). Грудь ~ +45 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "OG|Camera")
	float ChestHeight = 45.f;

	/** Наклон камеры набок (камера криво прицеплена к жилету) */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "OG|Camera")
	float CameraRoll = -3.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "OG|Camera")
	float BobAmount = 2.2f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "OG|Move")
	float WalkSpeed = 260.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "OG|Move")
	float RunSpeed = 520.f;

	/** Выстрелов в минуту при зажатой кнопке */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "OG|Weapon")
	float FireRate = 700.f;

	virtual void Tick(float DeltaSeconds) override;
	virtual void SetupPlayerInputComponent(UInputComponent* PlayerInputComponent) override;

protected:
	virtual void BeginPlay() override;

	void MoveForward(float V);
	void MoveRight(float V);
	void Turn(float V);
	void LookUp(float V);
	void FirePressed();
	void FireReleased();
	void RunPressed();
	void RunReleased();
	void CrouchToggle();
	void ToggleDebug();
	void FireOnce();
	void Footstep();
	void UpdateIndoor();

	bool bFiring = false;
	bool bDebugShots = false;
	double LastShotTime = 0.0;
	float BobPhase = 0.f;
	float RecoilKick = 0.f;
	double RunStartTime = -1.0;
	double NextIndoorCheck = 0.0;
	bool bIndoor = false;
	bool bRunning = false;
};
