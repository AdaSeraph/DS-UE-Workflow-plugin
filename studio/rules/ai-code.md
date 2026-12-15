---
paths:
  - "Source/**/AI/**"
  - "Plugins/*/Source/**/AI/**"
  - "Source/**/Behavior/**"
  - "Plugins/*/Source/**/Behavior/**"
---

# AI Code Rules

- AI update budget: 2ms per frame maximum — profile to verify
- All AI parameters must be tunable from data files (behavior tree weights, perception ranges, timers)
- AI must be debuggable: implement visualization hooks for all AI state (paths, perception cones, decision trees)
- AI should telegraph intentions — players need time to read and react
- Prefer utility-based, Behavior Tree or State Tree approaches over hard-coded if/else chains — patterns in `/ue-ai-navigation`
- Group AI must support formation, flanking, and role assignment from data
- All AI state machines must log transitions for debugging
- Never trust AI input from the network without validation
