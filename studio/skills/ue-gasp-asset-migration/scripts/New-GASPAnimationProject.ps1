<#
.SYNOPSIS
    Build an animation-only GASP project from a read-only Game Animation Sample.

.DESCRIPTION
    Computes the Asset Registry dependency closure of the selected profile's entry
    assets in the SOURCE sample, copies exactly that closure (plus package sidecars)
    into a NEW target project preserving /Game package paths, writes a minimal
    .uproject + configs + agent instructions, installs the editor-only
    GASPAgentBridge toolset plugin, and runs the headless validation gate.

    The source sample is never modified. The target must be absent, empty, or hold
    only a previous run's .gasp-build recovery directory.

.EXAMPLE
    .\New-GASPAnimationProject.ps1 -SourceProject "<SOURCE_SAMPLE>\GameAnimationSample.uproject" -TargetDirectory "<PROJECT_PARENT>\MyGASPProject" -MovementProfile Mover
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$SourceProject,

    [Parameter(Mandatory = $true)]
    [string]$TargetDirectory,

    # Omit to resolve <ENGINE> by the ladder in Resolve-UnrealEngineRoot.ps1.
    [string]$EngineRoot,

    # NOT named $Profile: that collides with PowerShell's automatic $PROFILE variable.
    [ValidateSet('Mover', 'CMC')]
    [Alias('Profile')]
    [string]$MovementProfile = 'Mover',

    [ValidatePattern('^[A-Za-z][A-Za-z0-9_]*$')]
    [string]$ProjectName = 'GASPAnimationOnly',

    [switch]$SkipValidation
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Resolve-UnrealEngineRoot.ps1')

function Resolve-ExistingPath {
    param([string]$LiteralPath, [string]$Label)
    if (-not (Test-Path -LiteralPath $LiteralPath)) {
        throw "$Label does not exist: $LiteralPath"
    }
    return (Resolve-Path -LiteralPath $LiteralPath).Path
}

function Write-Utf8NoBom {
    param([string]$LiteralPath, [string]$Text)
    $parent = Split-Path -Parent $LiteralPath
    if ($parent) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    [IO.File]::WriteAllText($LiteralPath, $Text, [Text.UTF8Encoding]::new($false))
}

function Get-FreeTcpPort {
    $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 0)
    try {
        $listener.Start()
        return ([Net.IPEndPoint]$listener.LocalEndpoint).Port
    } finally {
        $listener.Stop()
    }
}

$sourceProjectPath = Resolve-ExistingPath -LiteralPath $SourceProject -Label 'Source project'
$engine = Resolve-UnrealEngineRoot -EngineRoot $EngineRoot -ProjectFile $sourceProjectPath
$engineRootPath = $engine.Root
Write-Verbose "Engine: $engineRootPath ($($engine.Version), branch $($engine.Branch))"
if ($MovementProfile -eq 'Mover' -and ($engine.Major -lt 5 -or ($engine.Major -eq 5 -and $engine.Minor -lt 8))) {
    throw "Mover profile needs UE 5.8+; resolved engine is $($engine.Version). Use -MovementProfile CMC or a 5.8+ engine."
}

$editorCmd = Resolve-ExistingPath -LiteralPath (Join-Path $engineRootPath 'Engine\Binaries\Win64\UnrealEditor-Cmd.exe') -Label 'UnrealEditor-Cmd.exe'
$sourceRoot = Split-Path -Parent $sourceProjectPath
$targetRoot = [IO.Path]::GetFullPath($TargetDirectory).TrimEnd('\')
$sourceRootNormalized = [IO.Path]::GetFullPath($sourceRoot).TrimEnd('\')

if ($targetRoot -eq $sourceRootNormalized) {
    throw 'Target directory cannot be the source project directory.'
}
if (($sourceRootNormalized + '\').StartsWith($targetRoot + '\', [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Target directory cannot contain the source project directory.'
}
if (Test-Path -LiteralPath $targetRoot) {
    $unexpected = @(Get-ChildItem -LiteralPath $targetRoot -Force | Where-Object { $_.Name -ne '.gasp-build' })
    if ($unexpected.Count -gt 0) {
        throw "Target directory must be absent or empty: $targetRoot. To seed an EXISTING project, generate the manifest only -- see SKILL.md section 4b."
    }
} else {
    New-Item -ItemType Directory -Path $targetRoot -Force | Out-Null
}

# --- 1. audit the source closure -------------------------------------------------
$workRoot = Join-Path $targetRoot '.gasp-build'
New-Item -ItemType Directory -Path $workRoot -Force | Out-Null
$manifestPath = Join-Path $workRoot 'manifest.json'
$auditScript = Join-Path $PSScriptRoot 'unreal_gasp_audit.py'
$previousManifestOutput = $env:GASP_MANIFEST_OUTPUT
$previousProfile = $env:GASP_PROFILE

try {
    $env:GASP_MANIFEST_OUTPUT = $manifestPath
    $env:GASP_PROFILE = $MovementProfile
    $auditPort = Get-FreeTcpPort
    & $editorCmd $sourceProjectPath '-run=pythonscript' "-script=$auditScript" "-ModelContextProtocolPort=$auditPort" '-unattended' '-nop4' '-nosplash' '-nullrhi' '-nosound' '-UTF8Output'
    $auditExitCode = $LASTEXITCODE
} finally {
    $env:GASP_MANIFEST_OUTPUT = $previousManifestOutput
    $env:GASP_PROFILE = $previousProfile
}

# The manifest is the contract, not the process exit code. Measured 2026-08-25: the
# editor exits 1 when its MCP server cannot bind its port, long after the Python
# script wrote a complete manifest. -ModelContextProtocolPort above avoids the common
# case; this keeps an unrelated shutdown failure from discarding good work.
if (-not (Test-Path -LiteralPath $manifestPath)) {
    throw "Audit did not produce a manifest (editor exit code $auditExitCode): $manifestPath"
}
if ($auditExitCode -ne 0) {
    Write-Warning "Audit editor exited $auditExitCode but wrote a manifest; validating it instead of aborting."
}
$manifest = Get-Content -Raw -LiteralPath $manifestPath | ConvertFrom-Json
if (@($manifest.missing_entry_assets).Count -gt 0) {
    throw "Source profile is incomplete: $($manifest.missing_entry_assets -join ', ')"
}
if (@($manifest.missing_package_files).Count -gt 0) {
    throw "Source dependency packages have no files: $($manifest.missing_package_files -join ', ')"
}

# --- 2. copy the closure, sidecars included, package paths preserved -------------
$copiedFiles = 0
foreach ($relativePrimaryFile in $manifest.files) {
    $relativePrimary = [string]$relativePrimaryFile
    $sourcePrimary = Join-Path $sourceRoot ($relativePrimary -replace '/', '\')
    $basePath = [IO.Path]::Combine(
        [IO.Path]::GetDirectoryName($sourcePrimary),
        [IO.Path]::GetFileNameWithoutExtension($sourcePrimary))
    $sidecars = @(Get-ChildItem -LiteralPath ([IO.Path]::GetDirectoryName($sourcePrimary)) -File |
        Where-Object { $_.FullName.StartsWith($basePath + '.', [StringComparison]::OrdinalIgnoreCase) })
    foreach ($sourceFile in $sidecars) {
        $relativeFile = [IO.Path]::GetRelativePath($sourceRoot, $sourceFile.FullName)
        $targetFile = Join-Path $targetRoot $relativeFile
        New-Item -ItemType Directory -Path (Split-Path -Parent $targetFile) -Force | Out-Null
        Copy-Item -LiteralPath $sourceFile.FullName -Destination $targetFile -Force
        $copiedFiles++
    }
}

# --- 3. minimal target descriptor ------------------------------------------------
$sourceDescriptor = Get-Content -Raw -LiteralPath $sourceProjectPath | ConvertFrom-Json
$pluginMap = [ordered]@{}
foreach ($plugin in @($sourceDescriptor.Plugins)) {
    if ($plugin.Enabled) {
        $pluginMap[[string]$plugin.Name] = $true
    }
}
foreach ($requiredPlugin in @('AllToolsets', 'GASPAgentBridge')) {
    $pluginMap[$requiredPlugin] = $true
}
$targetPlugins = @()
foreach ($pluginName in $pluginMap.Keys) {
    $targetPlugins += [ordered]@{ Name = $pluginName; Enabled = $true }
}
$targetDescriptor = [ordered]@{
    FileVersion       = 3
    EngineAssociation = "$($engine.Major).$($engine.Minor)"
    Category          = 'Animation'
    Description       = 'Animation-only GASP reconstruction generated by ue-gasp-asset-migration.'
    Plugins           = $targetPlugins
}
$targetProject = Join-Path $targetRoot ($ProjectName + '.uproject')
$newline = [Environment]::NewLine
Write-Utf8NoBom -LiteralPath $targetProject -Text (($targetDescriptor | ConvertTo-Json -Depth 10) + $newline)

# --- 4. configs: keep gameplay tags / netprediction, drop maps + packaging -------
$configRoot = Join-Path $targetRoot 'Config'
New-Item -ItemType Directory -Path $configRoot -Force | Out-Null
$sourceEngineConfig = Join-Path $sourceRoot 'Config\DefaultEngine.ini'
if (Test-Path -LiteralPath $sourceEngineConfig) {
    $engineConfig = Get-Content -Raw -LiteralPath $sourceEngineConfig
    $engineConfig = [regex]::Replace($engineConfig, '(?ms)^\[/Script/EngineSettings\.GameMapsSettings\]\r?\n.*?(?=^\[|\z)', '')
    $engineConfig = [regex]::Replace($engineConfig, '(?ms)^\[/Script/UnrealEd\.ProjectPackagingSettings\]\r?\n.*?(?=^\[|\z)', '')
    Write-Utf8NoBom -LiteralPath (Join-Path $configRoot 'DefaultEngine.ini') -Text $engineConfig
}
foreach ($configName in @('DefaultGameplayTags.ini', 'DefaultNetworkPrediction.ini')) {
    $sourceConfig = Join-Path $sourceRoot ('Config\' + $configName)
    if (Test-Path -LiteralPath $sourceConfig) {
        Copy-Item -LiteralPath $sourceConfig -Destination (Join-Path $configRoot $configName) -Force
    }
}
$sourceGameConfig = Join-Path $sourceRoot 'Config\DefaultGame.ini'
if (Test-Path -LiteralPath $sourceGameConfig) {
    $gameConfig = Get-Content -Raw -LiteralPath $sourceGameConfig
    $gameConfig = [regex]::Replace($gameConfig, '(?ms)^\[/Script/UnrealEd\.ProjectPackagingSettings\]\r?\n.*?(?=^\[|\z)', '')
    Write-Utf8NoBom -LiteralPath (Join-Path $configRoot 'DefaultGame.ini') -Text $gameConfig
}
$mcpDefaults = @(
    '[/Script/ModelContextProtocolEngine.ModelContextProtocolSettings]'
    'ServerUrlPath=/mcp'
    'ServerPortNumber=8000'
    'bAutoStartServer=True'
    'bEnableToolSearch=True'
) -join $newline
Write-Utf8NoBom -LiteralPath (Join-Path $configRoot 'DefaultEditorPerProjectUserSettings.ini') -Text ($mcpDefaults + $newline)

# --- 5. editor-only MCP bridge ---------------------------------------------------
$bridgeSource = Resolve-ExistingPath -LiteralPath (Join-Path (Split-Path -Parent $PSScriptRoot) 'assets\GASPAgentBridge') -Label 'GASPAgentBridge template'
$bridgeTarget = Join-Path $targetRoot 'Plugins\GASPAgentBridge'
New-Item -ItemType Directory -Path (Split-Path -Parent $bridgeTarget) -Force | Out-Null
Copy-Item -LiteralPath $bridgeSource -Destination $bridgeTarget -Recurse -Force

# --- 6. agent layer --------------------------------------------------------------
$agentTemplatePath = Join-Path (Split-Path -Parent $PSScriptRoot) 'assets\AGENTS.template.md'
$agentText = Get-Content -Raw -LiteralPath $agentTemplatePath
$agentText = $agentText.Replace('{{ENGINE_ROOT}}', $engineRootPath)
$agentText = $agentText.Replace('{{ENGINE_VERSION}}', $engine.Version)
$agentText = $agentText.Replace('{{SOURCE_PROJECT}}', $sourceProjectPath)
$agentText = $agentText.Replace('{{PROFILE}}', $MovementProfile)
Write-Utf8NoBom -LiteralPath (Join-Path $targetRoot 'AGENTS.md') -Text $agentText

$generatedDate = Get-Date -Format 'yyyy-MM-dd'
$contextLines = @(
    '# UE Project Context'
    ''
    "*Generated: $generatedDate by ue-gasp-asset-migration*"
    ''
    "**Engine:** $($engine.Version) at $engineRootPath (branch $($engine.Branch), read-only)"
    "**Project:** $ProjectName"
    "**Purpose:** Animation-only GASP $MovementProfile reconstruction"
    "**Reference source:** $sourceProjectPath (read-only)"
    "**Primary AnimBP:** $($manifest.entry_assets[0])"
    "**Target skeleton:** $($manifest.target_skeleton)"
    "**Dependency packages:** $($manifest.package_count)"
    '**Project modules:** None; Blueprint/content project'
    '**MCP:** Unreal MCP + AllToolsets + GASPAgentBridge, tool-search mode'
    '**Validation report:** Saved/GASPAgent/validation.json'
    '**Closure manifest:** .gasp-build/manifest.json'
) -join $newline
Write-Utf8NoBom -LiteralPath (Join-Path $targetRoot '.agents\ue-project-context.md') -Text ($contextLines + $newline)

$codexConfig = @(
    '[mcp_servers.unreal-mcp]'
    'url = "http://127.0.0.1:8000/mcp"'
) -join $newline
Write-Utf8NoBom -LiteralPath (Join-Path $targetRoot '.codex\config.toml') -Text ($codexConfig + $newline)

# --- 7. gate ---------------------------------------------------------------------
if (-not $SkipValidation) {
    & (Join-Path $PSScriptRoot 'Test-GASPProject.ps1') -Project $targetProject -EngineRoot $engineRootPath -MovementProfile $MovementProfile
}

[pscustomobject]@{
    Project         = $targetProject
    MovementProfile = $MovementProfile
    Engine          = $engine.Version
    Packages        = [int]$manifest.package_count
    CopiedFiles     = $copiedFiles
    Manifest        = $manifestPath
}
