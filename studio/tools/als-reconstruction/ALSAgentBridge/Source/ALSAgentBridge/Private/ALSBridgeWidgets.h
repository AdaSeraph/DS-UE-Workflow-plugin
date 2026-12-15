// Widget Blueprint hierarchy reconstruction through UMG's own APIs (WidgetTree::ConstructWidget, PanelWidget::AddChild),
// so parent/slot/content links and widget variables are registered the way the UMG designer registers them.

#pragma once

#include "CoreMinimal.h"
#include "Dom/JsonObject.h"

class UObject;
struct FALSBridgeResult;

namespace UE::ALSBridge::Widgets
{
	/** Tree is the Widget Blueprint's WidgetTree; TreeRecipe is the recipe's "widget_tree" (as exported). */
	void BuildWidgetTree(FALSBridgeResult& Result, UObject* Tree, const TSharedPtr<FJsonObject>& TreeRecipe, const FString& Context);
}
