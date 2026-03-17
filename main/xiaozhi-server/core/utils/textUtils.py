import json

TAG = __name__
EMOJI_MAP = {
    "😂": "laughing",
    "😭": "crying",
    "😠": "angry",
    "😔": "sad",
    "😍": "loving",
    "😲": "surprised",
    "😱": "shocked",
    "🤔": "thinking",
    "😌": "relaxed",
    "😴": "sleepy",
    "😜": "silly",
    "🙄": "confused",
    "😶": "neutral",
    "🙂": "happy",
    "😆": "laughing",
    "😳": "embarrassed",
    "😉": "winking",
    "😎": "cool",
    "🤤": "delicious",
    "😘": "kissy",
    "😏": "confident",
}
EMOJI_RANGES = [
    (0x1F600, 0x1F64F),
    (0x1F300, 0x1F5FF),
    (0x1F680, 0x1F6FF),
    (0x1F900, 0x1F9FF),
    (0x1FA70, 0x1FAFF),
    (0x2600, 0x26FF),
    (0x2700, 0x27BF),
]

ACTION_META = {
    "idle": {"emoji": "😶", "emotion": "neutral", "state_cn": "静止"},
    "wave": {"emoji": "🙂", "emotion": "happy", "state_cn": "挥手"},
    "happy": {"emoji": "😆", "emotion": "happy", "state_cn": "开心"},
    "shake_head": {"emoji": "🙄", "emotion": "sad", "state_cn": "摇头"},
    "fear": {"emoji": "😱", "emotion": "sad", "state_cn": "害怕"},
}

# 状态词典（轻量规则版）
GREETING_KEYWORDS = (
    "你好",
    "您好",
    "嗨",
    "hello",
    "hi",
    "早上好",
    "晚上好",
    "在吗",
    "哈喽",
)
HAPPY_KEYWORDS = (
    "开心",
    "高兴",
    "太好了",
    "真棒",
    "喜欢",
    "哈哈",
    "哈哈哈",
    "愉快",
    "谢谢",
    "感谢",
    "赞",
    "不错",
    "有趣",
)
FEAR_KEYWORDS = (
    "害怕",
    "恐惧",
    "担心",
    "紧张",
    "焦虑",
    "可怕",
    "危险",
    "吓",
    "救命",
    "慌",
)
DENIAL_KEYWORDS = (
    "不行",
    "不对",
    "不能",
    "不可以",
    "别",
    "不要",
)
USER_NEGATIVE_EMOTION_KEYWORDS = (
    "失望",
    "难受",
    "伤心",
    "委屈",
    "沮丧",
    "讨厌",
    "生气",
    "烦",
    "痛苦",
    "糟糕",
)

# 动作触发阈值（偏保守，默认以idle为主）
HAPPY_STRONG_THRESHOLD = 2.0
MOOD_HAPPY_THRESHOLD = 2.6
WAVE_RETRIGGER_SECONDS = 45.0
NON_IDLE_COOLDOWN_SECONDS = {
    "wave": 22.0,
    "happy": 18.0,
}


def init_dialogue_motion_runtime():
    """每个连接独立动作状态"""
    return {
        "turn_count": 0,
        "mood_score": 0.0,
        "last_state": "idle",
        "last_emit_ts": 0.0,
        "last_non_idle_ts": 0.0,
        "greeted": False,
    }


def should_finalize_motion_probe(text, chunk_count):
    """控制何时用当前文本做动作判定，避免首个分片过短导致误判"""
    if not text or not text.strip():
        return False
    if any(p in text for p in ("。", "！", "？", ".", "!", "?", "\n")):
        return True
    if len(text.strip()) >= 28:
        return True
    return chunk_count >= 3


def _count_matches(text_lower, keywords):
    score = 0.0
    for kw in keywords:
        if kw in text_lower:
            score += 1.0
    return score


def infer_dialogue_action(text, runtime_state=None):
    """根据文本和会话状态推断动作，返回统一结构"""
    now = __import__("time").time()
    runtime = runtime_state if isinstance(runtime_state, dict) else None
    if runtime is None:
        runtime = init_dialogue_motion_runtime()

    runtime["turn_count"] = int(runtime.get("turn_count", 0)) + 1

    text = (text or "").strip()
    text_lower = text.lower()

    # 1) 显式emoji优先
    explicit_emoji = None
    explicit_emotion = None
    for char in text:
        if char in EMOJI_MAP:
            explicit_emoji = char
            explicit_emotion = EMOJI_MAP[char]
            break

    # 2) 语义打分
    greeting_score = _count_matches(text_lower, GREETING_KEYWORDS)
    happy_score = _count_matches(text_lower, HAPPY_KEYWORDS)
    fear_score = _count_matches(text_lower, FEAR_KEYWORDS)
    denial_score = _count_matches(text_lower, DENIAL_KEYWORDS)
    user_negative_score = _count_matches(text_lower, USER_NEGATIVE_EMOTION_KEYWORDS)

    # 情绪惯性（正负轻量衰减），使状态具备“持续性”
    total_negative_score = denial_score * 0.7 + user_negative_score
    delta = happy_score - total_negative_score - (fear_score * 1.2)
    mood_score = float(runtime.get("mood_score", 0.0)) * 0.65 + delta
    mood_score = max(-4.0, min(4.0, mood_score))
    runtime["mood_score"] = mood_score

    action_state = "idle"
    confidence = 0.55
    reason = "default_idle"

    last_non_idle_ts = float(runtime.get("last_non_idle_ts", 0.0))
    can_wave_on_greeting = (
        not runtime.get("greeted", False)
        or (now - last_non_idle_ts) > WAVE_RETRIGGER_SECONDS
    )
    if greeting_score > 0 and can_wave_on_greeting:
        action_state = "wave"
        confidence = 0.92
        reason = "greeting"
        runtime["greeted"] = True
    elif fear_score >= 1.0:
        action_state = "fear"
        confidence = 0.9
        reason = "fear_keywords"
    elif denial_score >= max(1.0, happy_score + 0.4):
        action_state = "shake_head"
        confidence = 0.84
        reason = "denial_keywords"
    elif user_negative_score >= 1.0:
        # 用户在表达负面情绪时，优先共情而非“反驳式”摇头
        action_state = "idle"
        confidence = 0.8
        reason = "user_negative_emotion"
    elif happy_score >= HAPPY_STRONG_THRESHOLD:
        action_state = "happy"
        confidence = 0.8
        reason = "happy_keywords_strong"
    else:
        # 明显语义不足时，强偏idle
        if mood_score >= MOOD_HAPPY_THRESHOLD and happy_score >= 1.0:
            action_state = "happy"
            confidence = 0.66
            reason = "mood_positive_strong"
        elif mood_score <= -1.5:
            # 连续负向语境默认回归静止，避免频繁摇头破坏陪伴感
            action_state = "idle"
            confidence = 0.66
            reason = "mood_negative_idle"
        else:
            action_state = "idle"
            confidence = 0.7
            reason = "idle_bias"

    # 显式emoji仅作弱信号，不再直接强覆盖（避免“🙂/😆”导致频繁动作）
    has_explicit_emoji = explicit_emoji is not None
    if has_explicit_emoji:
        if explicit_emotion in (
            "happy",
            "laughing",
            "loving",
            "confident",
            "cool",
            "winking",
        ):
            # 正向emoji只有在文本语义也足够正向时才触发开心
            if happy_score >= HAPPY_STRONG_THRESHOLD:
                action_state = "happy"
                confidence = max(confidence, 0.82)
                reason = "explicit_emoji_positive_with_semantic"
            elif greeting_score > 0 and can_wave_on_greeting:
                action_state = "wave"
                confidence = max(confidence, 0.84)
                reason = "explicit_emoji_greeting"
        elif explicit_emotion in ("sad", "angry", "confused", "crying", "sleepy"):
            # 负向emoji仅在文本有否定/恐惧语义时才触发动作
            if fear_score >= 1.0:
                action_state = "fear"
                confidence = max(confidence, 0.84)
                reason = "explicit_emoji_negative_fear"
            elif denial_score >= 1.0:
                action_state = "shake_head"
                confidence = max(confidence, 0.82)
                reason = "explicit_emoji_negative_denial"
        elif explicit_emotion in ("shocked", "surprised") and fear_score >= 0.5:
            action_state = "fear"
            confidence = max(confidence, 0.86)
            reason = "explicit_emoji_shock_with_semantic"
        elif explicit_emotion == "neutral":
            action_state = "idle"
            confidence = max(confidence, 0.75)
            reason = "explicit_emoji_neutral"

    # 非idle动作冷却：动作触发后的一段时间默认回归idle，避免“连续动”
    if action_state in NON_IDLE_COOLDOWN_SECONDS:
        non_idle_cooldown = NON_IDLE_COOLDOWN_SECONDS.get(action_state, 12.0)
        if (now - last_non_idle_ts) < non_idle_cooldown:
            action_state = "idle"
            confidence = min(confidence, 0.72)
            reason = f"non_idle_cooldown({reason})"

    meta = ACTION_META.get(action_state, ACTION_META["idle"])
    emoji = meta["emoji"]
    emotion = meta["emotion"]

    # 同状态抑制：防止连续重复动作刷屏（如连续两次挥手）
    last_state = runtime.get("last_state", "idle")
    last_emit_ts = float(runtime.get("last_emit_ts", 0.0))
    suppress_seconds = 6.0 if action_state != "idle" else 8.0
    should_emit = not (action_state == last_state and (now - last_emit_ts) < suppress_seconds)

    if should_emit:
        runtime["last_state"] = action_state
        runtime["last_emit_ts"] = now
        if action_state != "idle":
            runtime["last_non_idle_ts"] = now

    return {
        "emoji": emoji,
        "emotion": emotion,
        "action_state": action_state,
        "state_cn": meta["state_cn"],
        "confidence": round(confidence, 3),
        "reason": reason,
        "should_emit": should_emit,
        "has_explicit_emoji": has_explicit_emoji,
    }


def get_string_no_punctuation_or_emoji(s):
    """去除字符串首尾的空格、标点符号和表情符号"""
    chars = list(s)
    # 处理开头的字符
    start = 0
    while start < len(chars) and is_punctuation_or_emoji(chars[start]):
        start += 1
    # 处理结尾的字符
    end = len(chars) - 1
    while end >= start and is_punctuation_or_emoji(chars[end]):
        end -= 1
    return "".join(chars[start : end + 1])


def is_punctuation_or_emoji(char):
    """检查字符是否为空格、指定标点或表情符号"""
    # 定义需要去除的中英文标点（包括全角/半角）
    punctuation_set = {
        "，",
        ",",  # 中文逗号 + 英文逗号
        "。",
        ".",  # 中文句号 + 英文句号
        "！",
        "!",  # 中文感叹号 + 英文感叹号
        "“",
        "”",
        '"',  # 中文双引号 + 英文引号
        "：",
        ":",  # 中文冒号 + 英文冒号
        "-",
        "－",  # 英文连字符 + 中文全角横线
        "、",  # 中文顿号
        "[",
        "]",  # 方括号
        "【",
        "】",  # 中文方括号
    }
    if char.isspace() or char in punctuation_set:
        return True
    return is_emoji(char)


async def get_emotion(conn, text):
    """获取文本内的情绪消息并发送给客户端"""
    emoji, emotion, _ = detect_emotion(text)
    await send_emotion(conn, emoji, emotion)
    return emoji, emotion


def detect_emotion(text, runtime_state=None):
    """从文本中提取情绪信息，返回(emoji, emotion, has_explicit_emoji)"""
    result = infer_dialogue_action(text, runtime_state)
    return result["emoji"], result["emotion"], result["has_explicit_emoji"]


def emotion_to_action_cn(emotion):
    mapping = {
        "happy": "开心",
        "fear": "害怕",
        "shake_head": "摇头",
        "wave": "挥手",
        "idle": "静止",
        "neutral": "静止",
    }
    return mapping.get(emotion, "")


async def send_emotion(conn, emoji, emotion, state_cn=None):
    """发送动作/情绪消息给客户端（前端默认展示动作用语）"""
    display_text = state_cn or emotion_to_action_cn(emotion) or emoji
    now = __import__("time").time()
    last_action_msg = getattr(conn, "_last_action_msg", None)
    last_action_ts = float(getattr(conn, "_last_action_ts", 0.0))
    # 防止极短时间内重复发送同一动作文案，导致前端出现双条动作
    if last_action_msg == display_text and (now - last_action_ts) < 1.8:
        return
    try:
        await conn.websocket.send(
            json.dumps(
                {
                    "type": "llm",
                    "text": display_text,
                    "emotion": emotion,
                    "session_id": conn.session_id,
                },
                ensure_ascii=False,
            )
        )
        setattr(conn, "_last_action_msg", display_text)
        setattr(conn, "_last_action_ts", now)
    except Exception as e:
        conn.logger.bind(tag=TAG).warning(f"发送情绪表情失败，错误:{e}")
    return


async def send_llm_text(conn, text):
    """发送LLM文本消息给客户端（用于前端显示）"""
    try:
        await conn.websocket.send(
            json.dumps(
                {
                    "type": "llm",
                    "text": text,
                    "session_id": conn.session_id,
                },
                ensure_ascii=False,
            )
        )
    except Exception as e:
        conn.logger.bind(tag=TAG).warning(f"发送LLM文本失败，错误:{e}")
    return


def is_emoji(char):
    """检查字符是否为emoji表情"""
    code_point = ord(char)
    return any(start <= code_point <= end for start, end in EMOJI_RANGES)


def check_emoji(text):
    """去除文本中的所有emoji表情"""
    return ''.join(char for char in text if not is_emoji(char) and char != "\n")
