// Registers the ALSAgentBridge toolsets with the ToolsetRegistry (and thereby the MCP server) for the editor's lifetime.

#pragma once

#include "CoreMinimal.h"
#include "EditorSubsystem.h"

#include "ALSBridgeSubsystem.generated.h"

UCLASS()
class UALSBridgeSubsystem : public UEditorSubsystem
{
	GENERATED_BODY()

public:
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;

private:
	bool bRegistered = false;
};
