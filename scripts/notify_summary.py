# -*- coding: utf-8 -*-
"""抓取任务收尾汇总通知。

整个 job 跑完后只发一条 Telegram 消息，附上从开始步骤到现在的总耗时。
中间步骤的推送由 TELEGRAM_SILENT=1 关掉，见 notification.py / send_to_telegram.py。

用法：
    python ./scripts/notify_summary.py            # 正常发送
    python ./scripts/notify_summary.py --dry-run  # 只打印消息，不发送
"""

import datetime
import json
import os
import re
import sys
import time

import requests

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read_json(rel):
    path = os.path.join(BASE, rel)
    if not os.path.exists(path):
        return None
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def count_lines(rel):
    path = os.path.join(BASE, rel)
    if not os.path.exists(path):
        return 0
    total = 0
    try:
        with open(path, 'r', encoding='utf-8', errors='ignore') as f:
            for line in f:
                if line.strip():
                    total += 1
    except Exception:
        return 0
    return total


def human_duration(seconds):
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f'{hours}小时{minutes}分{secs}秒'
    if minutes:
        return f'{minutes}分{secs}秒'
    return f'{secs}秒'


def latest_failed_count():
    path = os.path.join(BASE, 'sub', 'failed_subscriptions.log')
    if not os.path.exists(path):
        return 0
    found = 0
    try:
        with open(path, 'r', encoding='utf-8', errors='ignore') as f:
            for line in f:
                match = re.search(r'失效订阅 \((\d+) 个\)', line)
                if match:
                    found = int(match.group(1))
    except Exception:
        return 0
    return found


def gist_subscription_url():
    # 本轮生成的清单在 runtime/（不入库）；sub/ 下那份是历史残留，只作兜底
    for rel in ('runtime/high_quality_nodes_urls.txt', 'sub/high_quality_nodes_urls.txt'):
        path = os.path.join(BASE, rel)
        if not os.path.exists(path):
            continue
        try:
            with open(path, 'r', encoding='utf-8', errors='ignore') as f:
                for line in f:
                    line = line.strip()
                    if line.startswith('订阅URL:'):
                        return line.split(':', 1)[1].strip()
        except Exception:
            continue
    return ''


def build_message():
    status = os.getenv('JOB_STATUS', 'unknown').strip().lower()
    icon = {'success': '✅', 'failure': '❌', 'cancelled': '⚪'}.get(status, 'ℹ️')
    title = {'success': '抓取完成', 'failure': '抓取失败', 'cancelled': '抓取被取消'}.get(status, '抓取结束')

    stats = read_json('runtime/stats.json') or {}
    report = read_json('sub/quality_report.json') or {}
    summary = report.get('summary') or {}

    start_raw = os.getenv('JOB_START_EPOCH', '').strip()
    duration = None
    start_text = ''
    if start_raw.isdigit():
        duration = int(time.time()) - int(start_raw)
        start_text = datetime.datetime.fromtimestamp(int(start_raw)).strftime('%m-%d %H:%M')

    lines = [f'{icon} SmartSub {title}']
    meta = []
    if start_text:
        meta.append(start_text)
    if duration is not None:
        meta.append(f'耗时 {human_duration(duration)}')
    if meta:
        lines.append(' · '.join(meta))
    lines.append('')

    if stats:
        lines.append(f"订阅源：有效 {stats.get('valid_count', 0)} · 失效 {stats.get('failed_count', 0)}")
    else:
        failed = latest_failed_count()
        if failed:
            lines.append(f'失效订阅：{failed} 个')

    if summary:
        lines.append(
            f"检查订阅：{summary.get('total_input', 0)} · 解析成功 {summary.get('parsed_success', 0)}"
        )

    nodes = count_lines('sub/high_quality_nodes.txt')
    lines.append(f'高质量节点：{nodes} 个')

    rate = summary.get('availability_rate')
    if rate:
        lines.append(f'可用率：{rate}')

    url = gist_subscription_url()
    if url:
        lines.extend(['', '订阅链接', url])

    run_url = os.getenv('RUN_URL', '').strip()
    if run_url:
        lines.extend(['', '运行详情', run_url])

    return '\n'.join(lines)


def send_message(text):
    token = os.getenv('TELEGRAM_BOT_TOKEN', '').strip()
    chat_id = os.getenv('TELEGRAM_CHAT_ID', '').strip()
    if not token or not chat_id:
        print('[skip] 未配置 TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID，跳过汇总通知')
        return True

    api = f'https://api.telegram.org/bot{token}/sendMessage'
    payload = {'chat_id': chat_id, 'text': text, 'disable_web_page_preview': True}

    for attempt in range(1, 4):
        try:
            resp = requests.post(api, json=payload, timeout=15)
            if resp.status_code == 200 and resp.json().get('ok'):
                print(f'✅ 汇总通知已发送（{len(text)} 字符）')
                return True
            print(f'⚠️ 第 {attempt} 次发送失败: {resp.status_code} {resp.text[:200]}')
        except Exception as exc:
            print(f'⚠️ 第 {attempt} 次发送异常: {exc}')
        if attempt < 3:
            time.sleep(5)
    return False


if __name__ == '__main__':
    message = build_message()
    print(message)
    if '--dry-run' in sys.argv:
        sys.exit(0)
    sys.exit(0 if send_message(message) else 1)
