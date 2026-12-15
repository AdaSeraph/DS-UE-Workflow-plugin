# OSS Backend Configuration (NULL / EOS / Steam)

## How selection works

UE merges `Config/Custom/<CustomConfig>/DefaultEngine.ini` over `Config/DefaultEngine.ini` when the build target sets `CustomConfig`. Lyra ships four client target flavors (+ matching Server targets):

| Target | CustomConfig | Plugins enabled |
|---|---|---|
| `LyraGame` | — (base) | none extra → NULL OSS, `[OnlineServices] DefaultServices=Null` |
| `LyraGameEOS` | `EOS` | `OnlineServicesEOS`, `OnlineSubsystemEOS` |
| `LyraGameSteam` | `Steam` | Steam OSS (via uproject) |
| `LyraGameSteamEOS` | `SteamEOS` | both |

Note from `LyraGame.Target.cs`: dynamically enabling plugins/config in targets requires `BuildEnvironment = TargetBuildEnvironment.Unique` (or an installed-engine override) — copy `ApplySharedLyraTargetSettings` when adding your own flavors.

## EOS (`Config/Custom/EOS/DefaultEngine.ini`)

```ini
[OnlineSubsystem]
DefaultPlatformService=EOS

[OnlineServices]
DefaultServices=Epic

; OSSv1 settings
[OnlineSubsystemEOS]
bEnabled=true
; + artifact name, product/sandbox/deployment/client IDs (placeholders in Lyra — fill from EOS DevPortal)

; OSSv2 settings
[OnlineServices.EOS]
; + product/sandbox/deployment/client IDs

[/Script/SocketSubsystemEOS.NetDriverEOSBase]
bIsUsingP2PSockets=true
```

Also present: EOS lobby **schema descriptors** (`SchemaAttributeDescriptors`) — every custom session `SETTING_*` key you add must appear there or lobby creation/search drops it. Presence bridge: `[/Script/CommonUser.CommonUserBasicPresence] bEnableSessionsBasedPresence=true` + key names (`PresenceStatusInGame`, `PresenceKeyGameMode`, `PresenceKeyMapName`).

Dedicated servers: `LyraServerEOS` target; server login is best-effort via `TryDedicatedServerLogin` (see SKILL.md).

## Steam (`Config/Custom/Steam/DefaultEngine.ini`)

```ini
[OnlineSubsystem]
DefaultPlatformService=Steam

[OnlineSubsystemSteam]
bEnabled=true
SteamDevAppId=480          ; replace with your AppId
bUseSteamNetworking=true

[/Script/OnlineSubsystemSteam.SteamNetDriver]
NetConnectionClassName="OnlineSubsystemSteam.SteamNetConnection"

[/Script/CommonUser.CommonSessionSubsystem]
bUseBeacons=false          ; SteamSockets can't carry reservation-beacon connections
```

## Base session defaults (`Config/DefaultEngine.ini`)

```ini
[/Script/CommonUser.CommonSessionSubsystem]
bUseLobbiesDefault=true
bUseLobbiesVoiceChatDefault=true
```

## Checklist for a Lyra-based project

1. Duplicate the target flavors you need (`*EOS`, `*Steam`, `*Server*`), keeping `CustomConfig` + plugin enables.
2. Fill real IDs: EOS product/sandbox/deployment/client; Steam AppId.
3. Keep `SETTING_*` keys ↔ EOS schema descriptors in sync.
4. Presence: enable/adjust `CommonUserBasicPresence` keys per backend.
5. Test matrix: NULL (PIE/LAN) → backend standalone → packaged; remember OSSv1/v2 sessions don't cross-match (`SETTING_ONLINESUBSYSTEM_VERSION`).
6. Encryption: `ULyraGameInstance::ReceivedNetworkEncryptionToken` is the hook Lyra uses with `OnPreClientTravelToSession` — supply real keys for production.
