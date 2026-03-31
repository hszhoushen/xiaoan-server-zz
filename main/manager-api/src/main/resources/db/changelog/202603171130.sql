-- 对话动作文案/文本可观测性相关参数
DELETE FROM `sys_params` WHERE param_code IN (
  'dialogue_motion.emit_action_label',
  'dialogue_motion.emit_llm_text',
  'dialogue_motion.action_label_cooldown_seconds',
  'dialogue_motion.trigger_companion_action'
);

INSERT INTO `sys_params` (id, param_code, param_value, value_type, param_type, remark) VALUES
  (124, 'dialogue_motion.emit_action_label', 'true', 'boolean', 1, '是否向前端发送动作文案'),
  (125, 'dialogue_motion.emit_llm_text', 'false', 'boolean', 1, '是否发送LLM文本到前端（提升文本可观测性）'),
  (126, 'dialogue_motion.action_label_cooldown_seconds', '6', 'number', 1, '同动作文案最小展示间隔（秒）'),
  (127, 'dialogue_motion.trigger_companion_action', 'false', 'boolean', 1, '是否允许触发设备动作（MCP工具调用等）');
