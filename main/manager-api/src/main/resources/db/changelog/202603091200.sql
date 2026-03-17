-- 对话驱动动作联动开关
DELETE FROM `sys_params` WHERE param_code = 'dialogue_motion.enabled';
INSERT INTO `sys_params` (id, param_code, param_value, value_type, param_type, remark)
VALUES (123, 'dialogue_motion.enabled', 'false', 'boolean', 1, '是否开启根据对话触发动作事件');
