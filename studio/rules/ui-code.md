---
paths:
  - "Source/**/UI/**"
  - "Plugins/*/Source/**/UI/**"
  - "Source/**/Widgets/**"
  - "Plugins/*/Source/**/Widgets/**"
  - "Source/**/HUD/**"
  - "Plugins/*/Source/**/HUD/**"
---

# UI Code Rules

- UI must NEVER own or directly modify game state — display only, use commands/events to request changes
- All UI text must go through the localization system — `FText` / String Tables, never `FString` literals for user-facing text
- Support both keyboard/mouse AND gamepad input for all interactive elements
- All animations must be skippable and respect user motion/accessibility preferences
- UI sounds trigger through the audio event system, not directly
- UI must never block the game thread
- Scalable text and colorblind modes are mandatory, not optional
- Test all screens at minimum and maximum supported resolutions
