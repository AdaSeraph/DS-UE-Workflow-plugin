<#
.SYNOPSIS
    Resolve <ENGINE> by the project's documented ladder instead of a hardcoded path.

.DESCRIPTION
    Implements the <ENGINE> resolution ladder, descending one level at a time and
    validating Engine/Build/Build.version at every level. A level that fails
    validation is treated as "no answer" and is NOT carried into later commands.

      1. Explicit -EngineRoot argument
      2. $env:UE_SOURCE_PATH
      3. Project-local pin file (default: docs/engine-reference/unreal/engine-path.local)
      4. .uproject EngineAssociation
         - GUID    -> HKCU:\Software\Epic Games\Unreal Engine\Builds  (source build)
         - version -> HKLM:\SOFTWARE\EpicGames\Unreal Engine\<ver>    (launcher install), then
                      %PROGRAMDATA%\Epic\UnrealEngineLauncher\LauncherInstalled.dat
         Measured 2026-08-25: on this machine the HKLM key held only a stale 4.0 entry and
         the real UE_5.8 install was recorded ONLY in LauncherInstalled.dat. Probe both.
      5. Throw, telling the caller to pass -EngineRoot

    Dot-source this file, then call Resolve-UnrealEngineRoot.

.NOTES
    The engine tree is READ-ONLY. Nothing in this skill writes under <ENGINE>.
#>

function Test-UnrealEngineRoot {
    [CmdletBinding()]
    param([string]$Candidate)

    if ([string]::IsNullOrWhiteSpace($Candidate)) { return $null }
    if (-not (Test-Path -LiteralPath $Candidate)) { return $null }
    $full = (Resolve-Path -LiteralPath $Candidate).Path.TrimEnd('\')
    $versionFile = Join-Path $full 'Engine\Build\Build.version'
    if (-not (Test-Path -LiteralPath $versionFile)) { return $null }
    try {
        $version = Get-Content -Raw -LiteralPath $versionFile | ConvertFrom-Json
    } catch {
        return $null
    }
    if ($null -eq $version.MajorVersion) { return $null }
    return [pscustomobject]@{
        Root    = $full
        Major   = [int]$version.MajorVersion
        Minor   = [int]$version.MinorVersion
        Patch   = [int]$version.PatchVersion
        Version = "$($version.MajorVersion).$($version.MinorVersion).$($version.PatchVersion)"
        Branch  = [string]$version.BranchName
    }
}

function Resolve-UnrealEngineRoot {
    [CmdletBinding()]
    param(
        [string]$EngineRoot,
        [string]$ProjectFile,
        [string]$PinFileRelativePath = 'docs\engine-reference\unreal\engine-path.local'
    )

    $tried = [System.Collections.Generic.List[string]]::new()

    # 1. explicit argument
    if ($EngineRoot) {
        $resolved = Test-UnrealEngineRoot -Candidate $EngineRoot
        if ($resolved) { return $resolved }
        $tried.Add("argument -EngineRoot '$EngineRoot'")
    }

    # 2. environment
    if ($env:UE_SOURCE_PATH) {
        $resolved = Test-UnrealEngineRoot -Candidate $env:UE_SOURCE_PATH
        if ($resolved) { return $resolved }
        $tried.Add("`$env:UE_SOURCE_PATH '$($env:UE_SOURCE_PATH)'")
    }

    # 3. project-local pin file (absence is not an error)
    if ($ProjectFile -and (Test-Path -LiteralPath $ProjectFile)) {
        $projectRoot = Split-Path -Parent (Resolve-Path -LiteralPath $ProjectFile).Path
        $pinFile = Join-Path $projectRoot $PinFileRelativePath
        if (Test-Path -LiteralPath $pinFile) {
            $pinned = (Get-Content -LiteralPath $pinFile |
                Where-Object { $_.Trim() -and -not $_.TrimStart().StartsWith('#') } |
                Select-Object -First 1)
            if ($pinned) {
                $resolved = Test-UnrealEngineRoot -Candidate $pinned.Trim()
                if ($resolved) { return $resolved }
                $tried.Add("pin file '$pinFile' -> '$($pinned.Trim())'")
            }
        }
    }

    # 4. EngineAssociation
    if ($ProjectFile -and (Test-Path -LiteralPath $ProjectFile)) {
        $descriptor = Get-Content -Raw -LiteralPath $ProjectFile | ConvertFrom-Json
        $association = [string]$descriptor.EngineAssociation
        if ($association) {
            $candidate = $null
            if ($association -match '^\{?[0-9A-Fa-f-]{36}\}?$') {
                $buildsKey = 'HKCU:\Software\Epic Games\Unreal Engine\Builds'
                if (Test-Path -LiteralPath $buildsKey) {
                    $builds = Get-ItemProperty -LiteralPath $buildsKey
                    foreach ($name in $builds.PSObject.Properties.Name) {
                        if ($name.Trim('{', '}') -ieq $association.Trim('{', '}')) {
                            $candidate = [string]$builds.$name
                            break
                        }
                    }
                }
            } else {
                $installedKey = "HKLM:\SOFTWARE\EpicGames\Unreal Engine\$association"
                if (Test-Path -LiteralPath $installedKey) {
                    $candidate = (Get-ItemProperty -LiteralPath $installedKey).InstalledDirectory
                }
                if (-not (Test-UnrealEngineRoot -Candidate $candidate)) {
                    # The HKLM key is often stale or missing; the Launcher's own manifest is
                    # the live record. Match AppName exactly -- plugin rows such as
                    # "QuixelBridge_5.8" / "FabPlugin_5.8" point at unrelated directories.
                    if ($candidate) { $tried.Add("HKLM EngineAssociation '$association' -> '$candidate'") }
                    $candidate = $null
                    $launcherDat = Join-Path $env:ProgramData 'Epic\UnrealEngineLauncher\LauncherInstalled.dat'
                    if (Test-Path -LiteralPath $launcherDat) {
                        try {
                            $installed = Get-Content -Raw -LiteralPath $launcherDat | ConvertFrom-Json
                            $match = @($installed.InstallationList) |
                                Where-Object { $_.AppName -eq "UE_$association" } |
                                Select-Object -First 1
                            if ($match) { $candidate = [string]$match.InstallLocation }
                        } catch {
                            $tried.Add("LauncherInstalled.dat unreadable")
                        }
                    }
                }
            }
            if ($candidate) {
                $resolved = Test-UnrealEngineRoot -Candidate $candidate
                if ($resolved) { return $resolved }
                $tried.Add("EngineAssociation '$association' -> '$candidate'")
            } else {
                $tried.Add("EngineAssociation '$association' (no registry entry)")
            }
        }
    }

    # 5. give up loudly
    $detail = if ($tried.Count) { " Levels tried and rejected: $($tried -join '; ')." } else { '' }
    throw "Could not resolve an Unreal engine root with a readable Engine/Build/Build.version.$detail Pass -EngineRoot explicitly."
}
