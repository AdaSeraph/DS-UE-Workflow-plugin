// Builds MetaSound sources and patches from an ALSR recipe's "metasound" section through the MetaSound document builder
// (the editor's own construction API): interfaces, graph inputs and outputs, variables, nodes by class name and version,
// template nodes (reroute, input), node input defaults and named edges. Recorded struct values (class inputs/outputs,
// literals, versions) are imported from their recorded text; no source document is copied.

#pragma once

#include "CoreMinimal.h"
#include "Dom/JsonObject.h"

class UObject;
class UClass;
struct FALSBridgeResult;

namespace UE::ALSBridge::MetaSound
{
	/** True for UMetaSoundSource / UMetaSoundPatch (classes implementing the MetaSound document interface). */
	bool IsMetaSoundClass(const UClass* Class);

	/** Creates the asset with the editor's MetaSound factory and builds its document from recipe["metasound"]. */
	UObject* BuildMetaSound(FALSBridgeResult& Result, const TSharedPtr<FJsonObject>& Recipe, const TSharedRef<FJsonObject>& Report);
}
