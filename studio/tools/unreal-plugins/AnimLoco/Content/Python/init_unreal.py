# Auto-executed by Unreal Editor's PythonScriptPlugin on startup when AnimLoco is enabled.
import unreal
from animloco import toolsets

if toolsets._registration.register():
    unreal.log("AnimLoco MCP Toolsets (T0-T7 + AgentSkills) registered with ToolsetRegistry.")
else:
    unreal.log_warning("AnimLoco: ToolsetRegistry was not available during init_unreal.py.")
