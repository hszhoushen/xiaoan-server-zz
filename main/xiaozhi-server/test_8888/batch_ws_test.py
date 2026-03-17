#!/usr/bin/env python3
import argparse
import csv
import json
import random
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List
from urllib.parse import urlencode, urlparse, parse_qsl, urlunparse

import requests
import websocket


def now_ts() -> str:
    return datetime.now().strftime('%Y%m%d_%H%M%S')


def gen_mac() -> str:
    return ':'.join(''.join(random.choice('0123456789ABCDEF') for _ in range(2)) for _ in range(6))


def build_question_bank() -> List[str]:
    base_questions = [
        '你好，请先简单介绍一下学校招生情况。',
        '今年本科招生计划大概是多少？',
        '贵校有哪些热门专业？',
        '新高考选科要求怎么查？',
        '历年录取分数线在哪里看？',
        '录取时更看总分还是位次？',
        '志愿填报有什么避坑建议？',
        '冲稳保志愿怎么搭配更合理？',
        '服从调剂到底要不要勾选？',
        '转专业政策严格吗？',
        '大一有机会申请转专业吗？',
        '学费一年大概多少？',
        '住宿费和生活费大概多少？',
        '有哪些奖学金可以申请？',
        '家庭经济困难有哪些资助渠道？',
        '助学贷款办理流程是什么？',
        '入学后可以申请勤工助学吗？',
        '学校的就业率和升学率如何？',
        '毕业生主要去哪些行业就业？',
        '考研支持政策有哪些？',
        '学校有国际交流项目吗？',
        '交换生项目申请门槛高吗？',
        '英语基础一般会不会跟不上？',
        '零基础能学好计算机相关专业吗？',
        '学校实习资源多不多？',
        '是否有校企合作项目？',
        '校园环境和宿舍条件怎么样？',
        '食堂情况和周边生活便利吗？',
        '新生报到一般要准备哪些材料？',
        '开学前要完成哪些线上流程？',
        '如果被调剂到不喜欢的专业怎么办？',
        '专科升本科通道怎么规划？',
        '中外合作办学值得报吗？',
        '艺术类招生和普通类有何区别？',
        '面试类专业通常考察什么？',
        '如果分数在边缘，怎么提高录取概率？',
        '平行志愿投档规则能举例说明吗？',
        '退档风险主要来自哪些情况？',
        '体检受限专业在哪里查？',
        '色弱色盲会影响哪些专业录取？',
        '女生报工科有哪些建议？',
        '男生报护理类专业有优势吗？',
        '家长最常见的误区有哪些？',
        '你建议先选城市还是先选专业？',
        '如果未来想出国，大学阶段怎么规划？',
    ]

    majors = [
        '计算机科学与技术', '人工智能', '数据科学与大数据技术', '电子信息工程',
        '自动化', '机械工程', '金融学', '法学', '英语', '临床医学'
    ]

    patterns = [
        '请介绍一下{major}专业的培养方向和核心课程。',
        '{major}专业近三年的就业去向怎么样？',
        '如果我想报{major}，高考志愿应该怎么排？',
        '{major}专业女生报考比例高吗？',
        '{major}专业读研和就业各自有什么优势？',
        '{major}专业对数学和英语要求高吗？',
    ]

    bank = list(base_questions)
    for m in majors:
        for p in patterns:
            bank.append(p.format(major=m))

    uniq = []
    seen = set()
    for q in bank:
        key = q.strip()
        if key and key not in seen:
            seen.add(key)
            uniq.append(key)
    return uniq


def load_questions(path: str = '') -> List[str]:
    if path:
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f'questions file not found: {path}')
        items = []
        for line in p.read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            items.append(line)
        if items:
            return items
    return build_question_bank()


def fetch_ota(ota_url: str, device_id: str, client_id: str, device_name: str, device_mac: str) -> Dict:
    headers = {
        'Content-Type': 'application/json',
        'Device-Id': device_id,
        'Client-Id': client_id,
    }
    payload = {
        'version': 0,
        'uuid': '',
        'application': {
            'name': 'xiaozhi-web-test',
            'version': '1.0.0',
            'compile_time': '2025-04-16 10:00:00',
            'idf_version': '4.4.3',
            'elf_sha256': '1234567890abcdef1234567890abcdef1234567890abcdef',
        },
        'ota': {'label': 'xiaozhi-web-test'},
        'board': {
            'type': device_name,
            'ssid': 'xiaozhi-web-test',
            'rssi': 0,
            'channel': 0,
            'ip': '192.168.1.1',
            'mac': device_mac,
        },
        'flash_size': 0,
        'minimum_free_heap_size': 0,
        'mac_address': device_mac,
        'chip_model_name': '',
        'chip_info': {'model': 0, 'cores': 0, 'revision': 0, 'features': 0},
        'partition_table': [{'label': '', 'type': 0, 'subtype': 0, 'address': 0, 'size': 0}],
    }
    resp = requests.post(ota_url, headers=headers, json=payload, timeout=12)
    resp.raise_for_status()
    data = resp.json()
    ws_info = data.get('websocket') or {}
    ws_url = ws_info.get('url') or data.get('websocket_url')
    ws_token = ws_info.get('token') or data.get('websocket_token') or ''
    if not ws_url:
        raise RuntimeError(f'OTA response missing websocket.url: {json.dumps(data, ensure_ascii=False)[:400]}')
    return {'ota': data, 'ws_url': ws_url, 'ws_token': ws_token}


def build_ws_url(base_ws_url: str, device_id: str, client_id: str, token: str) -> str:
    parsed = urlparse(base_ws_url)
    q = dict(parse_qsl(parsed.query, keep_blank_values=True))
    q['device-id'] = device_id
    q['client-id'] = client_id
    if token:
        q['authorization'] = token if token.startswith('Bearer ') else f'Bearer {token}'
    final_q = urlencode(q)
    return urlunparse((parsed.scheme, parsed.netloc, parsed.path, parsed.params, final_q, parsed.fragment))


def send_json(ws, obj: Dict):
    ws.send(json.dumps(obj, ensure_ascii=False))


def clean_text(text: str) -> str:
    return (text or '').strip()


def wait_hello(ws, timeout_sec: float = 4.0):
    start = time.perf_counter()
    while time.perf_counter() - start < timeout_sec:
        try:
            raw = ws.recv()
        except websocket.WebSocketTimeoutException:
            continue
        except Exception:
            return
        if isinstance(raw, (bytes, bytearray)):
            continue
        try:
            msg = json.loads(raw)
        except Exception:
            continue
        if msg.get('type') == 'hello':
            return


def run_one_question(ws, question: str, timeout_sec: float, idle_break_sec: float) -> Dict:
    begin = time.perf_counter()
    send_json(ws, {'type': 'listen', 'mode': 'manual', 'state': 'detect', 'text': question})

    texts: List[str] = []
    seen = set()
    first_reply_at = None
    end_reason = 'timeout'
    events: Dict[str, int] = {}
    last_msg_at = begin
    binary_bytes = 0

    while True:
        now = time.perf_counter()
        if now - begin > timeout_sec:
            end_reason = 'timeout'
            break
        try:
            raw = ws.recv()
        except websocket.WebSocketTimeoutException:
            if texts and (time.perf_counter() - last_msg_at) > idle_break_sec:
                end_reason = 'idle_break'
                break
            continue
        except Exception as e:
            end_reason = f'recv_error:{type(e).__name__}'
            break

        last_msg_at = time.perf_counter()

        if isinstance(raw, (bytes, bytearray)):
            events['binary'] = events.get('binary', 0) + 1
            binary_bytes += len(raw)
            continue

        try:
            msg = json.loads(raw)
        except Exception:
            events['non_json'] = events.get('non_json', 0) + 1
            continue

        t = msg.get('type', 'unknown')
        events[t] = events.get(t, 0) + 1

        if t == 'llm':
            text = clean_text(msg.get('text', ''))
            if text and text not in seen:
                seen.add(text)
                texts.append(text)
                if first_reply_at is None:
                    first_reply_at = time.perf_counter()
        elif t == 'tts':
            state = msg.get('state', '')
            if state == 'sentence_start':
                text = clean_text(msg.get('text', ''))
                if text and text not in seen:
                    seen.add(text)
                    texts.append(text)
                    if first_reply_at is None:
                        first_reply_at = time.perf_counter()
            elif state == 'stop':
                end_reason = 'tts_stop'
                break
        elif t in ('error', 'exception'):
            end_reason = f'server_{t}'
            break

    done = time.perf_counter()
    first_ms = int((first_reply_at - begin) * 1000) if first_reply_at else -1
    total_ms = int((done - begin) * 1000)
    answer = '\n'.join(texts)
    has_text = len(texts) > 0
    audio_only = (events.get('binary', 0) > 0 and events.get('tts', 0) > 0 and end_reason in ('tts_stop', 'idle_break'))
    success = has_text or audio_only
    if (not answer) and audio_only:
        answer = '[audio_only_reply]'

    return {
        'success': success,
        'has_text': has_text,
        'audio_only': audio_only,
        'question': question,
        'answer': answer,
        'first_reply_ms': first_ms,
        'total_ms': total_ms,
        'end_reason': end_reason,
        'events': events,
        'binary_bytes': binary_bytes,
    }


def connect_ws_via_ota(ota_url: str, device_id: str, client_id: str, device_name: str, device_mac: str, ws_timeout: float):
    info = fetch_ota(ota_url, device_id, client_id, device_name, device_mac)
    ws_url = build_ws_url(info['ws_url'], device_id, client_id, info['ws_token'])
    ws = websocket.create_connection(ws_url, timeout=ws_timeout)
    ws.settimeout(1.0)
    send_json(ws, {
        'type': 'hello',
        'device_id': device_id,
        'device_name': device_name,
        'device_mac': device_mac,
        'token': '',
        'features': {'mcp': True},
    })
    wait_hello(ws, timeout_sec=3.0)
    return ws, ws_url


def ensure_connected(ws, ota_url: str, device_id: str, client_id: str, device_name: str, device_mac: str, ws_timeout: float):
    if ws is not None:
        try:
            ws.ping('ping')
            return ws, None
        except Exception:
            try:
                ws.close()
            except Exception:
                pass
    ws, ws_url = connect_ws_via_ota(ota_url, device_id, client_id, device_name, device_mac, ws_timeout)
    return ws, ws_url


def save_reports(records: List[Dict], out_dir: Path, meta: Dict):
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = now_ts()
    jsonl_path = out_dir / f'ws_batch_result_{ts}.jsonl'
    csv_path = out_dir / f'ws_batch_result_{ts}.csv'
    summary_path = out_dir / f'ws_batch_summary_{ts}.md'

    with jsonl_path.open('w', encoding='utf-8') as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')

    fields = ['index', 'success', 'has_text', 'audio_only', 'binary_bytes', 'first_reply_ms', 'total_ms', 'end_reason', 'question', 'answer']
    with csv_path.open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in records:
            row = {k: r.get(k, '') for k in fields}
            w.writerow(row)

    total = len(records)
    ok = sum(1 for r in records if r.get('success'))
    fail = total - ok
    valid_first = [r['first_reply_ms'] for r in records if r.get('first_reply_ms', -1) >= 0]
    valid_total = [r['total_ms'] for r in records if r.get('success')]
    text_ok = sum(1 for r in records if r.get('has_text'))
    audio_only_ok = sum(1 for r in records if r.get('audio_only'))

    def avg(vals):
        return round(sum(vals) / len(vals), 2) if vals else -1

    lines = [
        f'# WebSocket Batch Test Summary ({ts})',
        '',
        f'- total: {total}',
        f'- success: {ok}',
        f'- fail: {fail}',
        f'- success_rate: {round(ok * 100 / total, 2) if total else 0}%',
        f'- text_success: {text_ok}',
        f'- audio_only_success: {audio_only_ok}',
        f'- avg_first_reply_ms: {avg(valid_first)}',
        f'- avg_total_ms: {avg(valid_total)}',
        f'- ota_url: {meta.get("ota_url", "")}',
        f'- ws_url_last: {meta.get("ws_url", "")}',
        f'- device_id: {meta.get("device_id", "")}',
        f'- client_id: {meta.get("client_id", "")}',
        '',
        '## First 10 Failures',
    ]

    failures = [r for r in records if not r.get('success')][:10]
    if not failures:
        lines.append('- none')
    else:
        for r in failures:
            lines.append(f"- [{r.get('index')}] {r.get('question')} | reason={r.get('end_reason')}")

    summary_path.write_text('\n'.join(lines), encoding='utf-8')
    return jsonl_path, csv_path, summary_path


def main():
    parser = argparse.ArgumentParser(description='Batch test xiaozhi websocket with 100+ common questions.')
    parser.add_argument('--ota-url', default='http://106.52.20.17:8002/xiaozhi/ota/', help='OTA URL')
    parser.add_argument('--questions-file', default='', help='Optional question file, one question per line')
    parser.add_argument('--count', type=int, default=100, help='How many questions to test')
    parser.add_argument('--timeout-per-question', type=float, default=28.0, help='Per question timeout seconds')
    parser.add_argument('--idle-break-sec', type=float, default=2.5, help='No-msg idle break after got answer')
    parser.add_argument('--ws-timeout', type=float, default=10.0, help='Websocket connect timeout')
    parser.add_argument('--output-dir', default='automation_reports', help='Output directory')
    parser.add_argument('--device-id', default='', help='Device id, default random MAC')
    parser.add_argument('--device-mac', default='', help='Device MAC, default same as device-id')
    parser.add_argument('--client-id', default='', help='Client id')
    parser.add_argument('--device-name', default='Web自动化测试设备', help='Device name')
    parser.add_argument('--seed', type=int, default=42, help='Random seed')

    args = parser.parse_args()
    random.seed(args.seed)

    bank = load_questions(args.questions_file)
    if not bank:
        raise RuntimeError('question bank is empty')

    count = max(1, args.count)
    if count > len(bank):
        ext = []
        i = 0
        while len(bank) + len(ext) < count:
            ext.append(f"{bank[i % len(bank)]}（扩展轮次{i // len(bank) + 2}）")
            i += 1
        questions = bank + ext
    else:
        questions = bank[:count]

    device_id = args.device_id.strip() or gen_mac()
    device_mac = args.device_mac.strip() or device_id
    client_id = args.client_id.strip() or f'auto_test_{int(time.time())}'

    out_dir = Path(args.output_dir)
    records: List[Dict] = []
    last_ws_url = ''

    print(f'[INFO] total questions={len(questions)}')
    print(f'[INFO] ota_url={args.ota_url}')
    print(f'[INFO] device_id={device_id} client_id={client_id}')

    for idx, q in enumerate(questions, 1):
        ws = None
        started = time.perf_counter()
        try:
            ws, ws_url = connect_ws_via_ota(
                args.ota_url, device_id, client_id, args.device_name, device_mac, args.ws_timeout
            )
            last_ws_url = ws_url or last_ws_url
            result = run_one_question(ws, q, args.timeout_per_question, args.idle_break_sec)
        except Exception as e:
            result = {
                'success': False,
                'question': q,
                'answer': '',
                'first_reply_ms': -1,
                'total_ms': int((time.perf_counter() - started) * 1000),
                'end_reason': f'exception:{type(e).__name__}',
                'events': {},
            }
        finally:
            try:
                if ws is not None:
                    ws.close()
            except Exception:
                pass

        result['index'] = idx
        records.append(result)

        status = 'OK' if result['success'] else 'FAIL'
        ans_preview = (result['answer'] or '').replace('\n', ' ')[:50]
        print(
            f"[{idx:03d}/{len(questions):03d}] {status} first={result['first_reply_ms']}ms "
            f"total={result['total_ms']}ms reason={result['end_reason']} | Q={q[:28]} | A={ans_preview}"
        )
        time.sleep(0.15)

    jsonl_path, csv_path, summary_path = save_reports(records, out_dir, {
        'ota_url': args.ota_url,
        'ws_url': last_ws_url,
        'device_id': device_id,
        'client_id': client_id,
    })

    print('[DONE] reports generated:')
    print(f' - {jsonl_path}')
    print(f' - {csv_path}')
    print(f' - {summary_path}')


if __name__ == '__main__':
    main()
