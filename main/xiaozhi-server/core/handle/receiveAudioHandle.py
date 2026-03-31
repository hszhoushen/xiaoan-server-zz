import time
import json
import asyncio
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.connection import ConnectionHandler
from core.utils.util import audio_to_data
from core.handle.abortHandle import handleAbortMessage
from core.handle.intentHandler import handle_user_intent
from core.utils.output_counter import check_device_output_limit
from core.handle.sendAudioHandle import send_stt_message, SentenceType
from core.providers.tts.dto.dto import TTSMessageDTO, ContentType
from core.utils.util import remove_punctuation_and_length

TAG = __name__


async def handleAudioMessage(conn: "ConnectionHandler", audio):
    # 当前片段是否有人说话
    have_voice = conn.vad.is_vad(conn, audio)
    # 如果设备刚刚被唤醒，短暂忽略VAD检测
    if hasattr(conn, "just_woken_up") and conn.just_woken_up:
        have_voice = False
        # 设置一个短暂延迟后恢复VAD检测
        if not hasattr(conn, "vad_resume_task") or conn.vad_resume_task.done():
            conn.vad_resume_task = asyncio.create_task(resume_vad_detection(conn))
        return
    # manual 模式下不打断正在播放的内容
    if have_voice:
        if conn.client_is_speaking and conn.client_listen_mode != "manual":
            await handleAbortMessage(conn)
    # 设备长时间空闲检测，用于say goodbye
    await no_voice_close_connect(conn, have_voice)
    # 接收音频
    await conn.asr.receive_audio(conn, audio, have_voice)


async def resume_vad_detection(conn: "ConnectionHandler"):
    # 等待2秒后恢复VAD检测
    await asyncio.sleep(2)
    conn.just_woken_up = False


async def startToChat(conn: "ConnectionHandler", text):
    # 检查输入是否是JSON格式（包含说话人信息）
    speaker_name = None
    language_tag = None
    actual_text = text

    try:
        # 尝试解析JSON格式的输入
        if text.strip().startswith("{") and text.strip().endswith("}"):
            data = json.loads(text)
            if "speaker" in data and "content" in data:
                speaker_name = data["speaker"]
                language_tag = data["language"]
                actual_text = data["content"]
                conn.logger.bind(tag=TAG).info(f"解析到说话人信息: {speaker_name}")

                # 直接使用JSON格式的文本，不解析
                actual_text = text
    except (json.JSONDecodeError, KeyError):
        # 如果解析失败，继续使用原始文本
        pass

    # 保存说话人信息到连接对象
    if speaker_name:
        conn.current_speaker = speaker_name
    else:
        conn.current_speaker = None

    if conn.need_bind:
        await check_bind_device(conn)
        return

    # 如果当日的输出字数大于限定的字数
    if conn.max_output_size > 0:
        if check_device_output_limit(
            conn.headers.get("device-id"), conn.max_output_size
        ):
            await max_out_size(conn)
            return
    # manual 模式下不打断正在播放的内容
    if conn.client_is_speaking and conn.client_listen_mode != "manual":
        await handleAbortMessage(conn)

    # 首先进行意图分析，使用实际文本内容
    # demo mode switch command first
    if await try_handle_demo_story_mode_command(conn, actual_text):
        return

    intent_handled = await handle_user_intent(conn, actual_text)

    if intent_handled:
        # 如果意图已被处理，不再进行聊天
        return

    # 意图未被处理，继续常规聊天流程，使用实际文本内容
    await send_stt_message(conn, actual_text)
    conn.executor.submit(conn.chat, actual_text)


async def no_voice_close_connect(conn: "ConnectionHandler", have_voice):
    if have_voice:
        conn.last_activity_time = time.time() * 1000
        return
    # 只有在已经初始化过时间戳的情况下才进行超时检查
    if conn.last_activity_time > 0.0:
        no_voice_time = time.time() * 1000 - conn.last_activity_time
        close_connection_no_voice_time = int(
            conn.config.get("close_connection_no_voice_time", 120)
        )
        if (
            not conn.close_after_chat
            and no_voice_time > 1000 * close_connection_no_voice_time
        ):
            conn.close_after_chat = True
            conn.client_abort = False
            end_prompt = conn.config.get("end_prompt", {})
            if end_prompt and end_prompt.get("enable", True) is False:
                conn.logger.bind(tag=TAG).info("结束对话，无需发送结束提示语")
                await conn.close()
                return
            prompt = end_prompt.get("prompt")
            if not prompt:
                prompt = "请你以```时间过得真快```未来头，用富有感情、依依不舍的话来结束这场对话吧。！"
            await startToChat(conn, prompt)


async def max_out_size(conn: "ConnectionHandler"):
    # 播放超出最大输出字数的提示
    conn.client_abort = False
    text = "不好意思，我现在有点事情要忙，明天这个时候我们再聊，约好了哦！明天不见不散，拜拜！"
    await send_stt_message(conn, text)
    file_path = "config/assets/max_output_size.wav"
    opus_packets = await audio_to_data(file_path)
    conn.tts.tts_audio_queue.put((SentenceType.LAST, opus_packets, text))
    conn.close_after_chat = True


async def check_bind_device(conn: "ConnectionHandler"):
    if conn.bind_code:
        # 确保bind_code是6位数字
        if len(conn.bind_code) != 6:
            conn.logger.bind(tag=TAG).error(f"无效的绑定码格式: {conn.bind_code}")
            text = "绑定码格式错误，请检查配置。"
            await send_stt_message(conn, text)
            return

        text = f"请登录控制面板，输入{conn.bind_code}，绑定设备。"
        await send_stt_message(conn, text)

        # 播放提示音
        music_path = "config/assets/bind_code.wav"
        opus_packets = await audio_to_data(music_path)
        conn.tts.tts_audio_queue.put((SentenceType.FIRST, opus_packets, text))

        # 逐个播放数字
        for i in range(6):  # 确保只播放6位数字
            try:
                digit = conn.bind_code[i]
                num_path = f"config/assets/bind_code/{digit}.wav"
                num_packets = await audio_to_data(num_path)
                conn.tts.tts_audio_queue.put((SentenceType.MIDDLE, num_packets, None))
            except Exception as e:
                conn.logger.bind(tag=TAG).error(f"播放数字音频失败: {e}")
                continue
        conn.tts.tts_audio_queue.put((SentenceType.LAST, [], None))
    else:
        # 播放未绑定提示
        conn.client_abort = False
        text = f"没有找到该设备的版本信息，请正确配置 OTA地址，然后重新编译固件。"
        await send_stt_message(conn, text)
        music_path = "config/assets/bind_not_found.wav"
        opus_packets = await audio_to_data(music_path)
        conn.tts.tts_audio_queue.put((SentenceType.LAST, opus_packets, text))


def _normalize_mode_command(text: str) -> str:
    _, cleaned = remove_punctuation_and_length(text or "")
    return (cleaned or "").strip()


def _normalize_command_set(commands):
    normalized = set()
    if not isinstance(commands, list):
        return normalized
    for cmd in commands:
        cmd_norm = _normalize_mode_command(str(cmd))
        if cmd_norm:
            normalized.add(cmd_norm)
    return normalized


def _contains_any_keyword(text: str, keywords) -> bool:
    if not text:
        return False
    for keyword in keywords:
        keyword_norm = _normalize_mode_command(str(keyword))
        if keyword_norm and keyword_norm in text:
            return True
    return False


def _is_demo_story_natural_request(text: str) -> bool:
    normalized_text = _normalize_mode_command(text)
    if not normalized_text:
        return False

    direct_phrases = _normalize_command_set(
        [
            "讲个故事",
            "讲一个故事",
            "分享个故事",
            "分享一个故事",
            "来个故事",
            "推荐个故事",
            "推荐一个故事",
            "讲篇文章",
            "讲个文章",
            "分享篇文章",
            "来篇文章",
            "推荐一篇文章",
            "讲篇散文",
            "来篇散文",
            "讲篇随笔",
            "来篇随笔",
        ]
    )
    if normalized_text in direct_phrases:
        return True

    request_keywords = [
        "讲",
        "说",
        "分享",
        "推荐",
        "来个",
        "来篇",
        "来段",
        "聊聊",
        "讲讲",
        "说说",
        "读读",
    ]
    content_keywords = ["故事", "文章", "散文", "随笔"]
    theme_keywords = [
        "教育",
        "人生",
        "成长",
        "家庭",
        "父母",
        "孩子",
        "朋友",
        "沟通",
        "理解",
        "包容",
        "文化",
        "书法",
        "艺术",
        "传统",
        "历史",
        "白马湖",
        "弘一法师",
        "丰子恺",
        "生活",
        "自然",
        "季节",
        "节日",
        "平衡",
        "简单",
    ]
    xu_keywords = ["徐校长", "徐扬生", "校长"]

    has_request = _contains_any_keyword(normalized_text, request_keywords)
    has_content = _contains_any_keyword(normalized_text, content_keywords)
    has_theme = _contains_any_keyword(normalized_text, theme_keywords)
    has_xu = _contains_any_keyword(normalized_text, xu_keywords)

    if has_xu and (has_request or has_content or has_theme):
        return True
    if has_content and (has_request or has_theme):
        return True
    if has_theme and has_request:
        return True
    return False


def _enable_demo_story_feature_temporarily(conn: "ConnectionHandler"):
    if conn.is_demo_story_feature_enabled():
        return
    try:
        cfg = conn._get_demo_story_mode_config() if hasattr(conn, "_get_demo_story_mode_config") else {}
        if not isinstance(cfg, dict):
            cfg = {}
        cfg["enabled"] = True
        cfg.setdefault("trigger", {})
        conn.config["demo_story_mode"] = cfg
        if hasattr(conn, "_init_demo_story_mode"):
            conn._init_demo_story_mode(reset_session=False)
    except Exception:
        pass


async def _speak_control_reply(conn: 'ConnectionHandler', text: str):
    if not getattr(conn, 'tts', None):
        return
    conn.client_abort = False
    conn.sentence_id = str(__import__('uuid').uuid4().hex)
    conn.tts.tts_text_queue.put(
        TTSMessageDTO(
            sentence_id=conn.sentence_id,
            sentence_type=SentenceType.FIRST,
            content_type=ContentType.ACTION,
        )
    )
    conn.tts.tts_one_sentence(conn, ContentType.TEXT, content_detail=text)
    conn.tts.tts_text_queue.put(
        TTSMessageDTO(
            sentence_id=conn.sentence_id,
            sentence_type=SentenceType.LAST,
            content_type=ContentType.ACTION,
        )
    )

async def try_handle_demo_story_mode_command(conn: "ConnectionHandler", text: str) -> bool:
    if not hasattr(conn, "_get_demo_story_mode_config"):
        return False

    cfg = conn._get_demo_story_mode_config()
    trigger = cfg.get("trigger", {}) if isinstance(cfg.get("trigger"), dict) else {}

    normalized_text = _normalize_mode_command(text)
    if not normalized_text:
        return False

    enter_commands = _normalize_command_set(trigger.get("enter_commands", []))
    exit_commands = _normalize_command_set(trigger.get("exit_commands", []))
    status_commands = _normalize_command_set(trigger.get("status_commands", []))

    # 兜底命令：避免远端私有配置覆盖后丢失 demo/exit 快捷词
    # 主题词（如 散文/文章/故事/随笔）不再作为进入命令；
    # 仅在已进入 xuyang_demo 后，作为普通查询内容交给 chat 处理。
    enter_commands.update(
        _normalize_command_set(
            [
                'demo',
                '进入徐扬生模式',
                '进入demo模式',
                '徐扬生模式',
                '徐校长故事模式',
                '进入徐校长故事模式',
            ]
        )
    )
    theme_only_commands = _normalize_command_set(
        [
            '故事',
            '讲故事',
            '讲个故事',
            '来个故事',
            '推荐故事',
            '推荐一个故事',
            '文章',
            '讲文章',
            '讲篇文章',
            '来篇文章',
            '推荐文章',
            '推荐一篇文章',
            '徐校长文章',
            '徐校长的文章',
            '讲讲徐校长的文章',
            '来一篇徐校长的文章',
            '散文',
            '讲散文',
            '来篇散文',
            '推荐散文',
            '随笔',
            '讲随笔',
            '来篇随笔',
            '推荐随笔',
        ]
    )
    # 兼容私有配置：即便 trigger.enter_commands 配了主题词，也不把它们当作切换命令。
    enter_commands.difference_update(theme_only_commands)
    exit_commands.update(_normalize_command_set(["exit", "退出徐扬生模式", "退出demo模式", "恢复普通模式"]))
    status_commands.update(_normalize_command_set(["当前模式"]))

    # 模糊进入仅接受显式 进入/切换 + 模式表达，避免把主题词误判为切换命令。
    fuzzy_enter = (
        _contains_any_keyword(normalized_text, ['徐校长', '徐扬生'])
        and _contains_any_keyword(normalized_text, ['模式', 'demo'])
        and _contains_any_keyword(normalized_text, ['进入', '切换', '进', '开'])
    )
    natural_story_enter = _is_demo_story_natural_request(normalized_text)

    if normalized_text in enter_commands or fuzzy_enter:
        await send_stt_message(conn, text)
        _enable_demo_story_feature_temporarily(conn)
        conn.set_demo_story_session_mode("xuyang_demo")
        reply = "好的，已切换到徐校长故事模式。你也可以直接说文章、散文、教育、人生或成长等主题。"
        await _speak_control_reply(conn, reply)
        return True

    if natural_story_enter and conn.get_demo_story_session_mode() != "xuyang_demo":
        _enable_demo_story_feature_temporarily(conn)
        conn.set_demo_story_session_mode("xuyang_demo")
        try:
            conn.logger.bind(tag=TAG).info(f"自然切换到徐校长故事模式: {text}")
        except Exception:
            pass
        return False

    if normalized_text in exit_commands:
        await send_stt_message(conn, text)
        conn.set_demo_story_session_mode("default")
        reply = "\u597d\u7684\uff0c\u5df2\u5207\u56de\u539f\u7248\u6570\u5b57\u4eba\u6a21\u5f0f\u3002"
        await _speak_control_reply(conn, reply)
        return True

    if normalized_text in status_commands:
        await send_stt_message(conn, text)
        mode = conn.get_demo_story_session_mode()
        enabled = conn.is_demo_story_feature_enabled()
        if not enabled:
            reply = "\u5f53\u524d\u5f90\u626c\u751fDemo\u529f\u80fd\u662f\u5173\u95ed\u72b6\u6001\uff0c\u6b63\u5728\u4f7f\u7528\u539f\u7248\u6570\u5b57\u4eba\u6a21\u5f0f\u3002"
        elif mode == "xuyang_demo":
            reply = "\u5f53\u524d\u662f\u5f90\u626c\u751f\u6545\u4e8b\u6a21\u5f0f\u3002"
        else:
            reply = "\u5f53\u524d\u662f\u539f\u7248\u6570\u5b57\u4eba\u6a21\u5f0f\u3002"
        await _speak_control_reply(conn, reply)
        return True

    return False
