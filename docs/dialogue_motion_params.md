Dialogue Motion Params

Purpose
This document consolidates all dialogue motion timing and trigger parameters in one place for debugging.

Config Entry Points
1. config.yaml
   - dialogue_motion
   - companion_action
2. Manager console (sys_params)
   - dialogue_motion.* overrides config.yaml when present

Configurable Params (Recommended for tuning)
| Param | Default | Scope | Effect |
| --- | --- | --- | --- |
| dialogue_motion.enabled | true | Motion | Master switch for motion inference. |
| dialogue_motion.emit_action_label | true | Motion | Send action label text (挥手/开心/静止) via llm message. |
| dialogue_motion.emit_llm_text | false | Motion | Send full llm text via llm message (avoid duplicate with tts). |
| dialogue_motion.action_label_cooldown_seconds | 6 | Motion label | Suppress repeated same action label within window. |
| dialogue_motion.trigger_companion_action | false | Device | Allow MCP/device action trigger. |
| companion_action.cooldown_seconds | 1.2 | Device | Device action cooldown (MCP). |

Hardcoded Thresholds (Need code change to adjust)
File: main/xiaozhi-server/core/utils/textUtils.py
| Name | Default | Meaning |
| --- | --- | --- |
| WAVE_RETRIGGER_SECONDS | 45.0 | Wave re-trigger window (greeting). |
| NON_IDLE_COOLDOWN_SECONDS.wave | 22.0 | Cooldown after wave before non-idle actions. |
| NON_IDLE_COOLDOWN_SECONDS.happy | 18.0 | Cooldown after happy before non-idle actions. |
| suppress_seconds (non-idle) | 6.0 | Same-state suppression window (non-idle). |
| suppress_seconds (idle) | 8.0 | Same-state suppression window (idle). |
| MOTION_PROBE_MIN_LEN | 12 | Min effective length before early motion probe. |
| COMFORT_KEYWORDS | - | Comfort phrases (e.g. "别怕/别担心") map to fear, and suppress denial. |

Notes for Debugging
1. If you see frequent idle, check LLM first chunk and motion probe timing in server.log.
2. For stability, avoid emoji as the first character in the model response.
3. If you need all timings configurable, promote hardcoded thresholds above into dialogue_motion.*
