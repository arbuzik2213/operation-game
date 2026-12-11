using UnrealBuildTool;

public class OperationGameTarget : TargetRules
{
	public OperationGameTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Game;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("OperationGame");
	}
}
