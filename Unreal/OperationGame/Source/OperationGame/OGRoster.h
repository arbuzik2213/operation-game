#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "OGTypes.h"
#include "OGRoster.generated.h"

/** Состав персонажей из Content/Data/characters.json. Работает и в редакторе, и в игре. */
UCLASS()
class OPERATIONGAME_API UOGRoster : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintCallable, Category = "OG|Roster")
	static bool FindLook(FName Id, FOGLook& OutLook);

	UFUNCTION(BlueprintCallable, Category = "OG|Roster")
	static TArray<FName> GetIds(EOGFaction Faction);

	/** Перечитать файл (после правок characters.json) */
	UFUNCTION(BlueprintCallable, Category = "OG|Roster")
	static void Reload();

private:
	static void EnsureLoaded();
	static TMap<FName, FOGLook> Cache;
	static bool bLoaded;
};
