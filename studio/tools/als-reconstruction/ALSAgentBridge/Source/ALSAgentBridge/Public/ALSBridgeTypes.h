// Result type shared by every ALSAgentBridge tool.

#pragma once

#include "CoreMinimal.h"

#include "ALSBridgeTypes.generated.h"

/**
 * Outcome of one bridge tool call. Tools never raise: a failure is Status=FAIL with the reasons in Issues.
 * PASS      the operation ran and its read-back matched the request.
 * FAIL      the operation did not run, or its read-back differs from the request.
 * NOT_ASSESSED  the operation ran but a part could not be read back or verified (each such part is an Issue).
 */
USTRUCT(BlueprintType)
struct FALSBridgeResult
{
	GENERATED_BODY()

	/** PASS | FAIL | NOT_ASSESSED */
	UPROPERTY(BlueprintReadWrite, Category = "ALSAgentBridge")
	FString Status = TEXT("PASS");

	/** One line per problem, most important first. */
	UPROPERTY(BlueprintReadWrite, Category = "ALSAgentBridge")
	TArray<FString> Issues;

	/** Small JSON payload (object text). Large payloads go to OutputFile instead. */
	UPROPERTY(BlueprintReadWrite, Category = "ALSAgentBridge")
	FString Data;

	/** Absolute path of a JSON file written by the tool, when the payload is large. */
	UPROPERTY(BlueprintReadWrite, Category = "ALSAgentBridge")
	FString OutputFile;
};
