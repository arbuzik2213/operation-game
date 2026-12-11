#include "OGGameMode.h"

#include "OGPlayerCharacter.h"

AOGGameMode::AOGGameMode()
{
	DefaultPawnClass = AOGPlayerCharacter::StaticClass();
}
