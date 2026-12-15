<#
.SYNOPSIS
    Headless acceptance gate for a migrated GASP animation stack.

.DESCRIPTION
    Runs unreal_gasp_validate.py inside UnrealEditor-Cmd (-run=pythonscript, -nullrhi)
    against the target project and fails unless the JSON report says PASS.

    Checks, in one pass:
      - profile entry assets present (AnimBP / UEFN mesh / post-process ABP)
      - Asset Registry dependency closure has no missing /Game package
      - AnimSequence / PoseSearchDatabase / PoseSearchSchema counts are non-zero
      - the AnimBlueprint loads AND compiles
      - GASPAgentBridge Python module imports (when the bridge is installed)

    A PASS here is necessary, not sufficient. Foot sliding, pose pops, root/capsule
    drift, attack masks and warp alignment are only visible in PIE -- see
    references/validation-gates.md.

.EXAMPLE
    .\Test-GASPProject.ps1 -Project "<PROJECT>\<UPROJECT>" -MovementProfile Mover
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Project,

    # Omit to resolve <ENGINE> by the ladder in Resolve-UnrealEngineRoot.ps1.
    [string]$EngineRoot,

    # NOT named $Profile: that collides with PowerShell's automatic $PROFILE variable.
    [ValidateSet('Mover', 'CMC')]
    [Alias('Profile')]
    [string]$MovementProfile = 'Mover',

    [string]$ReportPath
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Resolve-UnrealEngineRoot.ps1')

function Get-FreeTcpPort {
    $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 0)
    try {
        $listener.Start()
        return ([Net.IPEndPoint]$listener.LocalEndpoint).Port
    } finally {
        $listener.Stop()
    }
}

$projectPath = (Resolve-Path -LiteralPath $Project).Path
$engine = Resolve-UnrealEngineRoot -EngineRoot $EngineRoot -ProjectFile $projectPath
Write-Verbose "Engine: $($engine.Root) ($($engine.Version), branch $($engine.Branch))"
if ($engine.Major -lt 5 -or ($engine.Major -eq 5 -and $engine.Minor -lt 8)) {
    Write-Warning "Engine is $($engine.Version); the Mover profile assumes 5.8+. Expect asset-name drift."
}

$editorCmd = Join-Path $engine.Root 'Engine\Binaries\Win64\UnrealEditor-Cmd.exe'
if (-not (Test-Path -LiteralPath $editorCmd)) {
    throw "UnrealEditor-Cmd.exe not found: $editorCmd"
}

$projectRoot = Split-Path -Parent $projectPath
if (-not $ReportPath) {
    $ReportPath = Join-Path $projectRoot 'Saved\GASPAgent\validation.json'
} else {
    $ReportPath = [IO.Path]::GetFullPath($ReportPath)
}

$validationScript = Join-Path $PSScriptRoot 'unreal_gasp_validate.py'
$previousOutput = $env:GASP_VALIDATION_OUTPUT
$previousProfile = $env:GASP_PROFILE

try {
    $env:GASP_VALIDATION_OUTPUT = $ReportPath
    $env:GASP_PROFILE = $MovementProfile
    # Bind MCP to a free port so this run never collides with the editor the user has open.
    $validationPort = Get-FreeTcpPort
    & $editorCmd $projectPath '-run=pythonscript' "-script=$validationScript" `
        "-ModelContextProtocolPort=$validationPort" `
        '-unattended' '-nop4' '-nosplash' '-nullrhi' '-nosound' '-UTF8Output'
    $editorExitCode = $LASTEXITCODE
} finally {
    $env:GASP_VALIDATION_OUTPUT = $previousOutput
    $env:GASP_PROFILE = $previousProfile
}

# The JSON report is the contract, not the process exit code. Measured 2026-08-25: the
# editor exits 1 when its MCP server cannot bind its port, long after the validation
# script wrote a complete report. No report at all is still a hard failure.
if (-not (Test-Path -LiteralPath $ReportPath)) {
    throw "Validation did not produce a report (editor exit code $editorExitCode): $ReportPath"
}
if ($editorExitCode -ne 0) {
    Write-Warning "Validation editor exited $editorExitCode but wrote a report; judging by the report."
}
$report = Get-Content -Raw -LiteralPath $ReportPath | ConvertFrom-Json
if ($report.status -ne 'PASS') {
    throw "GASP validation failed: $($report.issues -join '; ')"
}
$report
