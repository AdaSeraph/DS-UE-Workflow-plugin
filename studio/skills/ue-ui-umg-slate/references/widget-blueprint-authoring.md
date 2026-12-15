# Building Widget Blueprints in the editor — layout, preview, runtime updates, proving it shows

Authoring the widget asset itself (a HUD, a menu, any panel): containers and controls, anchors and
slots, design-time properties, exposing controls to Blueprint, previewing across aspect ratios, and
verifying a UI really appears in play. In a Lyra project the widget then lives in a UI layer —
`ue-lyra-ui` decides **where** it goes; this file covers **how it's built**.

> **Provenance.** Ported from `ueboxai/uebox` `resources/skills/ue-widget-umg-layout`, Apache-2.0,
> commit `dc7d643`, merged 2026-10-21. Upstream states it was verified against UE 5.5.4 by building
> a health-bar HUD end to end and looking at the rendered result, through its own plugin tools;
> rewritten here for Epic's `UMGToolSet` and editor Python. Upstream's "create the widget and
> AddToViewport on BeginPlay" step is replaced by the Lyra layer route. Not re-verified here.

## Driving it from this studio

Epic MCP (`ue5-mcp` §0): `UMGToolSet` (23 tools on 5.8) creates Widget Blueprints, adds controls and
sets properties; `SlateInspectorToolset` inspects live Slate UI; `EditorAppToolset` takes window
screenshots. Read their schemas with `describe_toolset` first. Runtime behaviour that the widget's
graph needs (updating text, input routing) is Blueprint graph work (`ue5-mcp`, its
blueprint-graph-editing reference) or C++ (`SKILL.md` §1–§4).

## Controls are not a short list

Any widget class works, not only the four containers you remember: `Button`, `TextBlock`,
`RichTextBlock`, `Image`, `CanvasPanel`, `VerticalBox`, `HorizontalBox`, `Overlay`, `Border`,
`ScrollBox`, `SizeBox`, `Spacer`, `ProgressBar`, `Slider`, `CheckBox`, `ComboBoxString`,
`EditableText`, `EditableTextBox`, `SpinBox`, `GridPanel`, `WrapBox`, `UniformGridPanel`, and the
project's own widget classes (CommonUI's in a Lyra project). A scrolling list is a `ScrollBox`, a text
field an `EditableTextBox`, an inventory grid a `UniformGridPanel` — don't fake them out of boxes.

## Layout: decide it on add, fix it in the slot

- **Slot settings depend on the parent.** CanvasPanel slots: anchors, position, size, alignment,
  z-order. Vertical / Horizontal box slots: size rule, padding, horizontal / vertical alignment.
  Children of ScrollBox or grids get those panels' own slot types.
- **Never delete and re-add a control to nudge it** — that discards its properties, bindings and
  variable flag. Edit the slot.
- **Anchors "Center" alone puts the control's top-left at the centre;** real centring also needs
  alignment (0.5, 0.5).
- **Position and size are different structs** — a size is width / height, not x / y.
- **Anchors decide what happens when the screen changes shape:** pin HUD elements to their corner
  (health bar top-left, hotbar bottom-centre), stretch backgrounds. `TopLeft` for everything breaks on
  any other aspect ratio.

## Properties

`Text`, `Visibility`, `IsEnabled`, `ToolTipText`, `Percent`, font size, `Justification`, and the colour
trio — `FillColorAndOpacity` (ProgressBar), `ColorAndOpacity` (TextBlock / Image), `BrushColor`
(Border). **Colours are linear 0..1 floats**, not 0..255. A CanvasPanel root reporting
`SelfHitTestInvisible` is correct — not something to fix. Values set in the designer are design-time
defaults, not what the game will show at runtime.

## Look at the rendered widget — the hierarchy can't tell you it's broken

A hierarchy read-back reports a sensible tree for a broken layout. Render the widget (designer preview,
or a window screenshot of the widget editor) after every layout change and read the picture:
overlapping controls, text running off the edge, a bar in the wrong colour. Whether it *looks good* is
the user's call; overlap, clipping and overflow are yours to catch.

- The designer runs **PreConstruct only** — not Construct or the event graph; runtime-filled content
  shows its design-time default.
- **Preview with the longest real content** — the longest score, the longest translation, a 16-character
  player name — then restore the default. "Score: 0" fits anything.
- **Vary the aspect ratio, not the resolution.** UMG's default DPI curve scales by the screen's short
  side, so 720p / 1080p / 4K at 16:9 lay out almost identically. Hold the height and vary the width:
  16:9 = 1920 × 1080, 21:9 = 2520 × 1080, 16:10 = 1728 × 1080, 4:3 = 1440 × 1080.

## Runtime updates: the control's own member function, never `Set…PropertyByName`

A value that changes during play (score, health) is set from the graph with the control's member —
`TextBlock.SetText`, `ProgressBar.SetPercent`, `Border.SetBrushColor` — on a control that is **exposed
as a variable** (only variables are reachable from the Widget Blueprint graph; renaming the variable
must carry the get / set nodes and bound events along). Node search may not list these members (they're
on the control class, not a library or the parent chain) and offers
`KismetSystemLibrary.SetTextPropertyByName` instead — a trap: it writes the field by reflection without
notifying Slate, so **the value changes and the screen never repaints**, while reading the property back
says it worked.

## Getting it on screen

In a Lyra project, game UI is pushed onto a **UI layer** (`ue-lyra-ui`: `PrimaryGameLayout`, activatable
widgets, UIExtension) — not added straight to the viewport. Bare `CreateWidget` + `AddToViewport` (and
manual input modes — `SKILL.md` §4) is for throwaway prototypes only. A menu also needs input routed to
it, or it draws while the game keeps the mouse; with CommonUI the activatable widget's input config does
that.

## Proving it shows during play

- **A scene-capture screenshot never contains UMG** — it renders the scene; UMG is drawn on top. A clean
  shot without the HUD proves nothing. Grab the **window** (PIE viewport plus HUD), or ask the user to
  press Play and read the screen.
- A HUD that appears, changes or disappears over time needs several frames across the run — one frame
  can't tell "never showed up" from "showed up and went away". Editor panels share those frames; read
  numbers off them only if large.
- **Reading a TextBlock's `Text` property back is not evidence the text is on screen** — that is exactly
  the false positive `Set…PropertyByName` produces. Say what you verified and how.

## Out of reach from scripted property edits

Border radius, brush textures and swapping the font asset are style / brush work (a style asset, or the
designer). Say so rather than reporting a half-styled widget as finished.
