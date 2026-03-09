import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.connection import ConnectionHandler

TAG = __name__
EMOJI_MAP = {
    "😂": "funny",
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
ACTION_STATE_CN_MAP = {
    "idle": "静止",
    "wave": "挥手",
    "happy": "开心",
    "shake_head": "摇头",
    "fear": "害怕",
    "neutral": "中性",
}
ACTION_STATE_EMOTION_MAP = {
    "idle": "neutral",
    "wave": "winking",
    "happy": "happy",
    "shake_head": "confused",
    "fear": "shocked",
}

GREETING_KEYWORDS = (
    "你好",
    "hi",
    "hello",
    "早上好",
    "下午好",
    "晚上好",
    "在吗",
    "嗨",
)
HAPPY_KEYWORDS = (
    "开心",
    "高兴",
    "太好了",
    "很好",
    "不错",
    "赞",
    "棒",
    "happy",
    "great",
    "nice",
    "good",
)
SHAKE_HEAD_KEYWORDS = (
    "不行",
    "不能",
    "不可以",
    "无法",
    "抱歉",
    "不建议",
    "不是",
    "失败",
    "拒绝",
    "can't",
    "cannot",
    "sorry",
    "no ",
)
FEAR_KEYWORDS = (
    "害怕",
    "恐惧",
    "危险",
    "小心",
    "警告",
    "紧急",
    "崩溃",
    "panic",
    "danger",
    "scared",
    "afraid",
)
POSITIVE_EMOTIONS = {"happy", "loving", "laughing", "relaxed", "confident", "cool"}
NEGATIVE_EMOTIONS = {"crying", "angry", "sad", "shocked", "confused"}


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


async def get_emotion(conn: "ConnectionHandler", text):
    """获取文本内的情绪消息"""
    emoji, emotion = infer_emotion(text)
    try:
        await conn.websocket.send(
            json.dumps(
                {
                    "type": "llm",
                    "text": emoji,
                    "emotion": emotion,
                    "session_id": conn.session_id,
                }
            )
        )
    except Exception as e:
        conn.logger.bind(tag=TAG).warning(f"发送情绪表情失败，错误:{e}")
    return


def infer_emotion(text):
    emoji = "😶"
    emotion = "neutral"
    for char in text or "":
        if char in EMOJI_MAP:
            emoji = char
            emotion = EMOJI_MAP[char]
            break
    return emoji, emotion


def infer_action_state(query, response_text):
    q = (query or "").lower()
    t = (response_text or "").lower()
    if not t.strip():
        return "idle"

    if any(k in q for k in GREETING_KEYWORDS):
        return "wave"
    if any(k in q or k in t for k in FEAR_KEYWORDS):
        return "fear"
    if any(k in q or k in t for k in SHAKE_HEAD_KEYWORDS):
        return "shake_head"

    _, emotion = infer_emotion(response_text or "")
    if emotion in NEGATIVE_EMOTIONS:
        return "fear"
    if emotion in POSITIVE_EMOTIONS:
        return "happy"

    if any(k in q or k in t for k in HAPPY_KEYWORDS):
        return "happy"
    return "idle"


async def send_action_state(conn: "ConnectionHandler", query, response_text):
    """发送动作状态，不参与TTS，仅供下位机调试/控制使用"""
    action_state = infer_action_state(query, response_text)
    try:
        await conn.websocket.send(
            json.dumps(
                {
                    # 兼容旧固件：复用已支持的 llm 消息类型，避免出现“未知消息类型”
                    "type": "llm",
                    "text": ACTION_STATE_CN_MAP.get(action_state, "静止"),
                    "emotion": "neutral",
                    "sub_type": "action_state",
                    "action_state": action_state,
                    "session_id": conn.session_id,
                    "source": "rule_v1",
                    "no_tts": True,
                }
            )
        )
        conn.logger.bind(tag=TAG).info(
            f"发送动作状态: {action_state}, 文本预览: {(response_text or '')[:60]}"
        )
    except Exception as e:
        conn.logger.bind(tag=TAG).warning(f"发送动作状态失败，错误:{e}")


def is_emoji(char):
    """检查字符是否为emoji表情"""
    code_point = ord(char)
    return any(start <= code_point <= end for start, end in EMOJI_RANGES)


def check_emoji(text):
    """去除文本中的所有emoji表情"""
    return "".join(char for char in text if not is_emoji(char) and char != "\n")
