# Emotion State Machine Handoff (2026-03-17)

## 1. 项目目标
- 在不改固件前提下，基于对话文本推断动作状态（`idle/wave/happy/shake_head/fear`）。
- 支持按参数开关启停，避免影响其他智能体。
- 前端测试页可观察动作标签，且尽量避免重复显示。

## 2. 核心实现进度
### 2.1 服务端动作状态机
- 文件：`main/xiaozhi-server/core/utils/textUtils.py`
- 已完成：
  - 定义动作与中文状态映射：`ACTION_META`。
  - 关键词+情绪惯性评分：问候、正向、恐惧、否定、用户负向共情。
  - `idle` 偏置与非 `idle` 冷却机制，降低“机器人一直动”的问题。
  - 同状态抑制，减少短时间重复动作。
  - `send_emotion` 通过 `type=llm` 下发动作文案（中文动作词），并做重复抑制。

### 2.2 连接层接入
- 文件：`main/xiaozhi-server/core/connection.py`
- 已完成：
  - 每连接初始化 `dialogue_motion_runtime`。
  - 读取参数开关：优先 `dialogue_motion.enabled`，兼容旧 `companion_action.enabled`。
  - LLM 流式输出中进行动作判定（含补偿判定）。
  - 根据开关决定是否发动作文案、是否触发 MCP 动作。
  - 关闭 `type=action` 事件通道（避免前端重复渲染），统一走 `llm` 动作文案展示。

### 2.3 管理后台开关
- 后端：
  - `main/manager-api/src/main/resources/db/changelog/202603091200.sql`
  - `main/manager-api/src/main/resources/db/changelog/db.changelog-master.yaml`
  - `main/manager-api/src/main/java/xiaozhi/modules/sys/service/impl/SysParamsServiceImpl.java`
- 前端：
  - `main/manager-web/src/views/ParamsManagement.vue`
- 已完成：
  - 增加 `dialogue_motion.enabled` 参数（boolean）。
  - 参数页支持布尔开关（`el-switch`）。
  - 参数更新后清理 `server_config` 缓存，避免改了不生效。

### 2.4 测试页联动与去重
- 文件：`main/xiaozhi-server/test/js/core/network/websocket.js` 等
- 已完成：
  - 前端对 assistant 消息增加去重窗口，降低双显示。
  - 兼容动作文案通过 `llm` 文本显示。

## 3. 自动化测试（已落地）
- `main/xiaozhi-server/test_8888/batch_ws_test.py`
  - 100+ 常见问题批量压测，输出 CSV/JSONL/Summary。
- `main/xiaozhi-server/test_8888/auto_eval_and_refresh_ragflow.py`
  - 质量门槛判断；低质量可触发“爬虫抓取 + RAGFlow 上传/解析”。
- `main/xiaozhi-server/test_8888/crawl_sources_example.txt`
  - 爬虫来源 URL 样例。

## 4. 最新实测结论（100题）
- 结果：链路成功率 100%，但 `text_success=0`，均为 `audio_only_reply`。
- 解释：当前链路主要返回音频分片，文本字段不足。
- 影响：可评估可用性（联通+延迟），但无法直接评估答案文本质量。

## 5. 当前风险与待办
### 风险
- 8888 端口测试服务对公网暴露，存在目录列出/攻击面风险。

### 待办（优先级）
1. 恢复或补齐“文本可观测”链路（便于质量评估和回归）。
2. 将动作状态文案展示与业务回答彻底解耦，继续压缩重复显示概率。
3. 为动作状态机补充回归测试用例（正向、负向、问候、连续输入、emoji干扰）。
4. 执行 RAGFlow 自动补库前，明确来源白名单与版权策略。

## 6. 交接运行命令
```bash
cd /home/ubuntu/xiaozhi-esp32-server/main/xiaozhi-server/test_8888
python3 auto_eval_and_refresh_ragflow.py --count 100 --skip-refresh
```

如需低质量自动补库：
```bash
python3 auto_eval_and_refresh_ragflow.py \
  --count 100 \
  --sources-file crawl_sources_example.txt \
  --rag-base-url http://<ragflow_host>:8008 \
  --rag-api-key <ragflow_api_key> \
  --dataset-ids <dataset_id>
```
