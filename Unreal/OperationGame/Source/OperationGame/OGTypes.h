#pragma once

#include "CoreMinimal.h"
#include "OGTypes.generated.h"

UENUM(BlueprintType)
enum class EOGFaction : uint8
{
	Agent,
	Terrorist,
	Leader,
	Hostage
};

/** Внешность персонажа — читается из Content/Data/characters.json */
USTRUCT(BlueprintType)
struct FOGLook
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") FName Id;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") EOGFaction Faction = EOGFaction::Terrorist;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") FString Callsign;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") FString Role;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") FName HeadType = TEXT("none");
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") FLinearColor HeadColor = FLinearColor::Black;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") FName TopType;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") FLinearColor TopColor = FLinearColor(0.1f, 0.1f, 0.1f);
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") FLinearColor PantsColor = FLinearColor(0.1f, 0.1f, 0.1f);
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") FLinearColor SkinColor = FLinearColor(0.7f, 0.55f, 0.45f);

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") bool bHasVest = false;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") FName VestType;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") FLinearColor VestColor = FLinearColor::Black;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") bool bHasGloves = false;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") FLinearColor GlovesColor = FLinearColor::Black;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") bool bHasArmband = false;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") bool bArmbandLeft = true;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") FLinearColor ArmbandColor = FLinearColor::Blue;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") FLinearColor ArmbandStripe = FLinearColor::White;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") FString ArmbandText;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") bool bHasExtraBand = false;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") bool bExtraBandLeft = false;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") FLinearColor ExtraBandColor = FLinearColor::White;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") float Height = 1.8f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") FName Build = TEXT("average");
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") FName Weapon;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") FString Face;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") bool bPlayer = false;
};

/** Какой цвет из внешности красить в какой слот/параметр материала тела */
UENUM(BlueprintType)
enum class EOGTintSource : uint8
{
	Top, Pants, Skin, Gloves, Vest, Head
};

USTRUCT(BlueprintType)
struct FOGSlotTint
{
	GENERATED_BODY()

	/** Имя слота материала на скелетном меше (пусто = все слоты) */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") FName SlotName;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") EOGTintSource Source = EOGTintSource::Top;
	/** Имя векторного параметра в материале (например Tint или BaseColor) */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Look") FName Parameter = TEXT("Tint");
};

/** Что высыпается из мешка */
USTRUCT(BlueprintType)
struct FOGSpill
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Spill") TObjectPtr<UStaticMesh> Mesh;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Spill") int32 MinCount = 1;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Spill") int32 MaxCount = 3;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Spill") float MassKg = 0.2f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Spill") float Scale = 1.0f;
};
