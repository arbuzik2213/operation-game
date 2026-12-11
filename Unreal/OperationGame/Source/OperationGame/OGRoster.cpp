#include "OGRoster.h"

#include "Dom/JsonObject.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

TMap<FName, FOGLook> UOGRoster::Cache;
bool UOGRoster::bLoaded = false;

namespace
{
	FLinearColor ReadColor(const TSharedPtr<FJsonObject>& Obj, const FString& Field, const FLinearColor& Default)
	{
		const TArray<TSharedPtr<FJsonValue>>* Arr = nullptr;
		if (Obj.IsValid() && Obj->TryGetArrayField(Field, Arr) && Arr && Arr->Num() >= 3)
		{
			return FLinearColor((float)(*Arr)[0]->AsNumber(), (float)(*Arr)[1]->AsNumber(), (float)(*Arr)[2]->AsNumber());
		}
		return Default;
	}

	TSharedPtr<FJsonObject> ReadObject(const TSharedPtr<FJsonObject>& Obj, const FString& Field)
	{
		const TSharedPtr<FJsonObject>* Sub = nullptr;
		if (Obj.IsValid() && Obj->TryGetObjectField(Field, Sub) && Sub)
		{
			return *Sub;
		}
		return nullptr;
	}

	FString ReadString(const TSharedPtr<FJsonObject>& Obj, const FString& Field, const FString& Default = FString())
	{
		FString Out;
		if (Obj.IsValid() && Obj->TryGetStringField(Field, Out))
		{
			return Out;
		}
		return Default;
	}

	EOGFaction ParseFaction(const FString& S)
	{
		if (S == TEXT("agent")) return EOGFaction::Agent;
		if (S == TEXT("leader")) return EOGFaction::Leader;
		if (S == TEXT("hostage")) return EOGFaction::Hostage;
		return EOGFaction::Terrorist;
	}
}

void UOGRoster::Reload()
{
	bLoaded = false;
	Cache.Reset();
	EnsureLoaded();
}

void UOGRoster::EnsureLoaded()
{
	if (bLoaded)
	{
		return;
	}
	bLoaded = true;

	const FString Path = FPaths::ProjectContentDir() / TEXT("Data/characters.json");
	FString Text;
	if (!FFileHelper::LoadFileToString(Text, *Path))
	{
		UE_LOG(LogTemp, Error, TEXT("OGRoster: не найден %s"), *Path);
		return;
	}

	TSharedPtr<FJsonObject> Root;
	const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Text);
	if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
	{
		UE_LOG(LogTemp, Error, TEXT("OGRoster: ошибка JSON в %s"), *Path);
		return;
	}

	const TSharedPtr<FJsonObject> Factions = ReadObject(Root, TEXT("factions"));
	const TArray<TSharedPtr<FJsonValue>>* Chars = nullptr;
	if (!Root->TryGetArrayField(TEXT("characters"), Chars) || !Chars)
	{
		return;
	}

	for (const TSharedPtr<FJsonValue>& V : *Chars)
	{
		const TSharedPtr<FJsonObject> C = V->AsObject();
		if (!C.IsValid())
		{
			continue;
		}
		FOGLook L;
		L.Id = FName(*ReadString(C, TEXT("id")));
		const FString FactionName = ReadString(C, TEXT("faction"), TEXT("terrorist"));
		L.Faction = ParseFaction(FactionName);
		L.Callsign = ReadString(C, TEXT("callsign"));
		L.Role = ReadString(C, TEXT("role"));
		L.Face = ReadString(C, TEXT("face"));
		L.Weapon = FName(*ReadString(C, TEXT("weapon")));
		L.Build = FName(*ReadString(C, TEXT("build"), TEXT("average")));
		L.SkinColor = ReadColor(C, TEXT("skin"), L.SkinColor);
		L.PantsColor = ReadColor(C, TEXT("pants"), L.PantsColor);
		C->TryGetBoolField(TEXT("player"), L.bPlayer);
		double H = 1.8;
		if (C->TryGetNumberField(TEXT("height"), H))
		{
			L.Height = (float)H;
		}

		if (const TSharedPtr<FJsonObject> Head = ReadObject(C, TEXT("head")))
		{
			L.HeadType = FName(*ReadString(Head, TEXT("type"), TEXT("none")));
			L.HeadColor = ReadColor(Head, TEXT("color"), L.HeadColor);
		}
		if (const TSharedPtr<FJsonObject> Top = ReadObject(C, TEXT("top")))
		{
			L.TopType = FName(*ReadString(Top, TEXT("type")));
			L.TopColor = ReadColor(Top, TEXT("color"), L.TopColor);
		}
		if (const TSharedPtr<FJsonObject> Vest = ReadObject(C, TEXT("vest")))
		{
			L.bHasVest = true;
			L.VestType = FName(*ReadString(Vest, TEXT("type")));
			L.VestColor = ReadColor(Vest, TEXT("color"), L.VestColor);
		}
		const TArray<TSharedPtr<FJsonValue>>* Gloves = nullptr;
		if (C->TryGetArrayField(TEXT("gloves"), Gloves) && Gloves && Gloves->Num() >= 3)
		{
			L.bHasGloves = true;
			L.GlovesColor = ReadColor(C, TEXT("gloves"), L.GlovesColor);
		}

		// Повязка: цвет — от фракции, рука и номер — от персонажа
		const TSharedPtr<FJsonObject> FactionObj = ReadObject(Factions, FactionName);
		const TSharedPtr<FJsonObject> FactionBand = ReadObject(FactionObj, TEXT("armband"));
		const TSharedPtr<FJsonObject> Band = ReadObject(C, TEXT("armband"));
		if (FactionBand.IsValid() && Band.IsValid())
		{
			L.bHasArmband = true;
			L.ArmbandColor = ReadColor(FactionBand, TEXT("color"), L.ArmbandColor);
			L.ArmbandStripe = ReadColor(FactionBand, TEXT("stripe"), L.ArmbandStripe);
			L.bArmbandLeft = ReadString(Band, TEXT("arm"), TEXT("left")) != TEXT("right");
			L.ArmbandText = ReadString(Band, TEXT("text"));
			if (const TSharedPtr<FJsonObject> Extra = ReadObject(Band, TEXT("extra_band")))
			{
				L.bHasExtraBand = true;
				L.bExtraBandLeft = ReadString(Extra, TEXT("arm"), TEXT("right")) == TEXT("left");
				L.ExtraBandColor = ReadColor(Extra, TEXT("color"), L.ExtraBandColor);
			}
		}
		Cache.Add(L.Id, L);
	}
	UE_LOG(LogTemp, Log, TEXT("OGRoster: загружено персонажей: %d"), Cache.Num());
}

bool UOGRoster::FindLook(FName Id, FOGLook& OutLook)
{
	EnsureLoaded();
	if (const FOGLook* Found = Cache.Find(Id))
	{
		OutLook = *Found;
		return true;
	}
	return false;
}

TArray<FName> UOGRoster::GetIds(EOGFaction Faction)
{
	EnsureLoaded();
	TArray<FName> Out;
	for (const TPair<FName, FOGLook>& P : Cache)
	{
		if (P.Value.Faction == Faction)
		{
			Out.Add(P.Key);
		}
	}
	return Out;
}
