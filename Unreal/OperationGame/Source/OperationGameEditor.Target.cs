using UnrealBuildTool;

public class OperationGameEditorTarget : TargetRules
{
	public OperationGameEditorTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Editor;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("OperationGame");
	}
}
