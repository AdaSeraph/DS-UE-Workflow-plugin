# Lyra Ranged Weapons — Fire Flow & Spread Model

Location: `Source/LyraGame/Weapons/`

## Fire flow (client-predicted, server-confirmed)

```
[owning client]
GA (ULyraGameplayAbility_RangedWeapon subclass) activates
→ ActivateAbility binds AbilityTargetDataSetDelegate; WeaponData->UpdateFiringTime()
→ BP calls StartRangedWeaponTargeting()
   → PerformLocalTargeting (locally-controlled only)
      → GetTargetingTransform: camera-towards-focus (shot starts at camera,
        converges on crosshair focal point, reconciled with muzzle)
      → TraceBulletsInCartridge: per bullet
         ActualSpread = GetCalculatedSpreadAngle() × GetCalculatedSpreadAngleMultiplier()
         dir = VRandConeNormalDistribution(aim, halfAngle, SpreadExponent)  // exponent clusters center
         DoSingleBulletTrace: line trace first; if no pawn hit → sweep with SweepRadius
                              (soft aim-assist toward pawns, still respects walls)
         channel = Lyra_TraceChannel_Weapon, bReturnPhysicalMaterial=true
   → package hits as FLyraGameplayAbilityTargetData_SingleTargetHit (shared random CartridgeID)
   → TargetData.UniqueId = WeaponStateComponent->GetUnconfirmedServerSideHitMarkerCount()
   → AddUnconfirmedServerSideHitMarkers (predicted hit markers, screen-projected)
   → OnTargetDataReadyCallback (direct local call)
→ OnTargetDataReadyCallback: FScopedPredictionWindow;
   if local && !authority → CallServerSetReplicatedTargetData(...)

[server — same callback fires when replicated data arrives]
→ WITH_SERVER_CODE: inspect hits, gather bHitReplaced indices
→ WeaponStateComponent->ClientConfirmTargetData(UniqueId, bValid, HitReplaces)  // Client RPC
   (bValid currently hard-coded true — THIS is the hook for lag-comp/rewind validation)
→ CommitAbility → ULyraAbilityCost_ItemTagStack::ApplyCost spends ammo
   → success: WeaponData->AddSpread(); BP event OnRangedWeaponTargetDataReady(TargetData)
              → BP applies damage GE (with LyraDamageExecution) to each hit
   → fail (no ammo): K2_EndAbility
```

Hit markers: `AddUnconfirmedServerSideHitMarkers` projects to screen, `bShowAsSuccess` from team check (`CanCauseDamage`), zone tags from `UPhysicalMaterialWithTags` (`Gameplay.Zone.*` — headshot feedback). `ClientConfirmTargetData` moves confirmed hits into `LastWeaponDamageScreenLocations`, read by `SHitMarkerConfirmationWidget`.

## Spread / heat model (`ULyraRangedWeaponInstance`)

State: `CurrentHeat` → `CurrentSpreadAngle` via curves. Three `FRuntimeFloatCurve`s:
- `HeatToSpreadCurve` — heat → spread angle (X range defines min/max heat).
- `HeatToHeatPerShotCurve` — heat added per shot (as function of current heat).
- `HeatToCoolDownPerSecondCurve` — cooldown rate; applies only after `SpreadRecoveryCooldownDelay` since last shot.

`Tick` (pumped by `ULyraWeaponStateComponent` on the controller — a UObject can't tick itself) updates heat + four `FInterpTo`-blended multipliers:
- standing-still (mapped from pawn speed range), crouching, jumping/falling — each a configurable multiplier + blend rate;
- aiming — read from the **camera-mode blend weight** of the `Lyra.Weapon.SteadyAimingCamera` tag.

`bHasFirstShotAccuracy = bAllowFirstShotAccuracy && all multipliers at min && spread at min` → `GetCalculatedSpreadAngleMultiplier()` returns 0 (perfect shot).

Also on the instance: `BulletsPerCartridge`, `MaxDamageRange`, `SweepRadius`, `DistanceDamageFalloff` curve, `MaterialDamageMultiplier` map (physmat tag → multiplier), damage-interface implementation (`ILyraAbilitySourceInterface::GetDistanceAttenuation/GetPhysicalMaterialAttenuation` — consumed by `ULyraDamageExecution`).

## Tuning cheat sheet

| Goal | Knob |
|---|---|
| Tighter base accuracy | `HeatToSpreadCurve` min value ↓ |
| Faster bloom | `HeatToHeatPerShotCurve` ↑ |
| Faster recovery | `HeatToCoolDownPerSecondCurve` ↑, `SpreadRecoveryCooldownDelay` ↓ |
| Reward ADS | aiming multiplier ↓ (with SteadyAimingCamera mode) |
| Punish jumping | jumping/falling multiplier ↑ |
| Headshot damage | `MaterialDamageMultiplier` + physmat with `Gameplay.Zone.WeakSpot` |
| Range falloff | `DistanceDamageFalloff` curve |
| Shotgun | `BulletsPerCartridge` ↑ |
| Forgiveness vs precision | `SweepRadius` |

## Server-side validation

The shipped code trusts client hits (`bIsTargetDataValid = true`). For competitive games, implement rewind validation inside the `WITH_SERVER_CODE` block of `OnTargetDataReadyCallback` before confirming — you have the full `FGameplayAbilityTargetDataHandle`, cartridge ID, and timestamps (`UpdateFiringTime`/`GetTimeSinceLastInteractedWith` on the weapon instance).
