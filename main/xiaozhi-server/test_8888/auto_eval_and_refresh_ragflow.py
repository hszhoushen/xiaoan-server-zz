#!/usr/bin/env python3
import argparse
import json
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Set

import requests
from bs4 import BeautifulSoup


def ts() -> str:
    return datetime.now().strftime('%Y%m%d_%H%M%S')


def run_batch_test(workdir: Path, ota_url: str, count: int, out_dir: str, timeout_per_q: float, idle_break: float) -> int:
    cmd = [
        'python3', 'batch_ws_test.py',
        '--ota-url', ota_url,
        '--count', str(count),
        '--timeout-per-question', str(timeout_per_q),
        '--idle-break-sec', str(idle_break),
        '--output-dir', out_dir,
    ]
    print('[STEP] run batch test:', ' '.join(cmd))
    proc = subprocess.run(cmd, cwd=str(workdir))
    return proc.returncode


def latest_file(directory: Path, pattern: str) -> Path:
    files = list(directory.glob(pattern))
    if not files:
        raise FileNotFoundError(f'No file matched: {pattern} in {directory}')
    return max(files, key=lambda p: p.stat().st_mtime)


def load_jsonl(path: Path) -> List[Dict]:
    rows = []
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line:
            continue
        rows.append(json.loads(line))
    return rows


def evaluate(rows: List[Dict]) -> Dict:
    total = len(rows)
    succ = sum(1 for r in rows if r.get('success'))
    text_succ = sum(1 for r in rows if r.get('has_text'))
    audio_only = sum(1 for r in rows if r.get('audio_only'))
    success_rate = (succ / total) if total else 0.0
    text_rate = (text_succ / total) if total else 0.0

    poor = []
    for r in rows:
        if (not r.get('success')) or r.get('audio_only') or (not r.get('has_text')):
            poor.append(r.get('question', '').strip())
    poor = [q for q in poor if q]

    return {
        'total': total,
        'success': succ,
        'text_success': text_succ,
        'audio_only_success': audio_only,
        'success_rate': success_rate,
        'text_success_rate': text_rate,
        'poor_questions': poor,
    }


def sanitize_filename(text: str, max_len: int = 80) -> str:
    text = re.sub(r'[^\w\-\u4e00-\u9fff]+', '_', text, flags=re.UNICODE)
    text = text.strip('_') or 'doc'
    return text[:max_len]


def read_sources(path: Path) -> List[str]:
    urls = []
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        urls.append(line)
    return urls


def crawl_to_txt(urls: List[str], out_dir: Path, timeout: int = 15) -> List[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = []

    for i, url in enumerate(urls, 1):
        try:
            resp = requests.get(url, timeout=timeout, headers={
                'User-Agent': 'Mozilla/5.0 (compatible; xiaozhi-rag-refresh/1.0)'
            })
            resp.raise_for_status()
            resp.encoding = resp.apparent_encoding or resp.encoding or 'utf-8'
            html = resp.text
            soup = BeautifulSoup(html, 'html.parser')

            for tag in soup(['script', 'style', 'noscript']):
                tag.decompose()

            title = (soup.title.string.strip() if soup.title and soup.title.string else f'source_{i}')
            body = '\n'.join(s.strip() for s in soup.get_text('\n').splitlines() if s.strip())
            body = re.sub(r'\n{3,}', '\n\n', body)

            content = f"标题: {title}\n来源: {url}\n抓取时间: {datetime.now().isoformat()}\n\n{body}\n"
            fname = sanitize_filename(f'{i:03d}_{title}') + '.txt'
            fpath = out_dir / fname
            fpath.write_text(content, encoding='utf-8')
            outputs.append(fpath)
            print(f'[CRAWL] OK {url} -> {fpath.name}')
        except Exception as e:
            print(f'[CRAWL] FAIL {url} | {type(e).__name__}: {e}')
    return outputs


def extract_ids(obj, keys=('id', 'doc_id', 'document_id')) -> List[str]:
    found: List[str] = []

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k in keys and isinstance(v, (str, int)):
                    found.append(str(v))
                walk(v)
        elif isinstance(x, list):
            for item in x:
                walk(item)

    walk(obj)
    # 去重保持顺序
    seen: Set[str] = set()
    uniq = []
    for x in found:
        if x not in seen:
            seen.add(x)
            uniq.append(x)
    return uniq


def upload_docs(rag_base_url: str, rag_api_key: str, dataset_id: str, files: List[Path]) -> List[str]:
    headers = {'Authorization': f'Bearer {rag_api_key}'}
    url = f"{rag_base_url.rstrip('/')}/api/v1/datasets/{dataset_id}/documents"
    doc_ids: List[str] = []

    for fp in files:
        with fp.open('rb') as f:
            resp = requests.post(url, headers=headers, files={'file': (fp.name, f, 'text/plain')}, timeout=30)
        if resp.status_code >= 400:
            print(f'[UPLOAD] FAIL {fp.name} status={resp.status_code} body={resp.text[:300]}')
            continue
        try:
            data = resp.json()
        except Exception:
            print(f'[UPLOAD] FAIL {fp.name} non-json: {resp.text[:200]}')
            continue

        if data.get('code', -1) != 0:
            print(f"[UPLOAD] FAIL {fp.name} code={data.get('code')} msg={data.get('message')}")
            continue

        ids = extract_ids(data)
        if ids:
            doc_ids.extend(ids)
            print(f'[UPLOAD] OK {fp.name} doc_ids={ids[:3]}')
        else:
            print(f'[UPLOAD] OK {fp.name} but no document_id parsed')

    # 去重
    uniq: List[str] = []
    seen: Set[str] = set()
    for x in doc_ids:
        if x not in seen:
            seen.add(x)
            uniq.append(x)
    return uniq


def parse_docs(rag_base_url: str, rag_api_key: str, dataset_id: str, doc_ids: List[str]) -> bool:
    if not doc_ids:
        print('[PARSE] skip: empty document ids')
        return False

    headers = {'Authorization': f'Bearer {rag_api_key}', 'Content-Type': 'application/json'}
    url = f"{rag_base_url.rstrip('/')}/api/v1/datasets/{dataset_id}/chunks"

    payload_candidates = [
        {'document_ids': doc_ids},
        {'doc_ids': doc_ids},
        {'ids': doc_ids},
    ]

    for payload in payload_candidates:
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=30)
            if resp.status_code >= 400:
                print(f'[PARSE] try payload={list(payload.keys())[0]} status={resp.status_code}')
                continue
            data = resp.json()
            if data.get('code', -1) == 0:
                print(f'[PARSE] OK payload={list(payload.keys())[0]}')
                return True
            print(f"[PARSE] FAIL payload={list(payload.keys())[0]} code={data.get('code')} msg={data.get('message')}")
        except Exception as e:
            print(f'[PARSE] EX payload={list(payload.keys())[0]} {type(e).__name__}: {e}')

    return False


def write_poor_questions(poor: List[str], out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f'poor_questions_{ts()}.txt'
    lines = []
    for i, q in enumerate(poor, 1):
        lines.append(f'{i}. {q}')
    path.write_text('\n'.join(lines), encoding='utf-8')
    return path


def main():
    parser = argparse.ArgumentParser(description='Run batch test; if quality poor, crawl and refresh RAGFlow dataset.')
    parser.add_argument('--workdir', default='.', help='Directory containing batch_ws_test.py')
    parser.add_argument('--ota-url', default='http://106.52.20.17:8002/xiaozhi/ota/')
    parser.add_argument('--count', type=int, default=100)
    parser.add_argument('--timeout-per-question', type=float, default=28)
    parser.add_argument('--idle-break-sec', type=float, default=2.5)
    parser.add_argument('--batch-out', default='automation_reports')

    parser.add_argument('--success-threshold', type=float, default=0.90)
    parser.add_argument('--text-threshold', type=float, default=0.20)

    parser.add_argument('--sources-file', default='', help='URLs list file, one URL per line')
    parser.add_argument('--crawl-out', default='crawl_docs')

    parser.add_argument('--rag-base-url', default='')
    parser.add_argument('--rag-api-key', default='')
    parser.add_argument('--dataset-ids', default='', help='Comma-separated dataset IDs')
    parser.add_argument('--skip-refresh', action='store_true')

    args = parser.parse_args()

    workdir = Path(args.workdir).resolve()
    batch_out_dir = (workdir / args.batch_out).resolve()

    rc = run_batch_test(workdir, args.ota_url, args.count, args.batch_out, args.timeout_per_question, args.idle_break_sec)
    if rc != 0:
        print(f'[ERROR] batch test failed with return code={rc}')
        raise SystemExit(rc)

    latest_jsonl = latest_file(batch_out_dir, 'ws_batch_result_*.jsonl')
    rows = load_jsonl(latest_jsonl)
    metric = evaluate(rows)

    print('[METRIC]', json.dumps({
        'total': metric['total'],
        'success_rate': round(metric['success_rate'], 4),
        'text_success_rate': round(metric['text_success_rate'], 4),
        'audio_only_success': metric['audio_only_success'],
    }, ensure_ascii=False))

    poor_path = write_poor_questions(metric['poor_questions'], batch_out_dir)
    print(f'[OUTPUT] poor questions saved: {poor_path}')

    poor_quality = (metric['success_rate'] < args.success_threshold) or (metric['text_success_rate'] < args.text_threshold)
    if not poor_quality:
        print('[GATE] quality is good enough; skip crawling refresh')
        return

    print('[GATE] quality below threshold; start crawling + ragflow refresh')

    if args.skip_refresh:
        print('[SKIP] --skip-refresh enabled')
        return

    if not args.sources_file:
        print('[ERROR] sources-file is required when refresh is enabled')
        raise SystemExit(2)

    if not args.rag_base_url or not args.rag_api_key or not args.dataset_ids:
        print('[ERROR] rag-base-url/rag-api-key/dataset-ids are required when refresh is enabled')
        raise SystemExit(2)

    sources_file = Path(args.sources_file).resolve()
    if not sources_file.exists():
        print(f'[ERROR] sources file not found: {sources_file}')
        raise SystemExit(2)

    urls = read_sources(sources_file)
    if not urls:
        print('[ERROR] no valid URLs in sources file')
        raise SystemExit(2)

    crawl_dir = (workdir / args.crawl_out / ts()).resolve()
    files = crawl_to_txt(urls, crawl_dir)
    if not files:
        print('[ERROR] no crawled files generated')
        raise SystemExit(3)

    datasets = [x.strip() for x in args.dataset_ids.split(',') if x.strip()]
    all_ok = True

    for ds in datasets:
        print(f'[RAGFLOW] dataset={ds} uploading {len(files)} files')
        doc_ids = upload_docs(args.rag_base_url, args.rag_api_key, ds, files)
        ok = parse_docs(args.rag_base_url, args.rag_api_key, ds, doc_ids)
        all_ok = all_ok and ok

    if all_ok:
        print('[DONE] ragflow refresh completed')
    else:
        print('[DONE] ragflow refresh partially completed (check logs)')


if __name__ == '__main__':
    main()
