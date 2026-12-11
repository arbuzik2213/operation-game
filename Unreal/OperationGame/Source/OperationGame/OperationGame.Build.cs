using UnrealBuildTool;

public class OperationGame : ModuleRules
{
	public OperationGame(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PublicDependencyModuleNames.AddRange(new string[]
		{
			"Core", "CoreUObject", "Engine", "InputCore", "PhysicsCore", "Json", "JsonUtilities"
		});
	}
}
