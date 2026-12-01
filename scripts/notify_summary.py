# -*- coding: utf-8 -*-
"""抓取任务收尾汇总通知。

整个 job 跑完后只发一条 Telegram 消息，格式与 scrape 那套保持一致：

    ✅ 抓取任务成功

    sub_all_clash  10000 个 · 3.55 MB
    sub_all        317 个 · 0.02 MB
    sub_store       28 个 · 0.00 MB

    🕒 开始：2026-12-01 15:45:12（UTC+8）
    ⏱ 耗时：33 分 42 秒

    运行详情                ← 四个字即超链接

中间步骤的推送由 TELEGRAM_SILENT=1 关掉，见 notification.py / send_to_telegram.py。
高质量节点、可用率、订阅链接不进入消息；运行详情不显示裸网址。

用法：
    python ./scripts/notify_summary.py            # 正常发送
    python ./scripts/notify_summary.py --dry-run  # 只打印消息，不发送
"""

import base64
import datetime
import html
import os
import re
import sys
import time

import requests

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CST = datetime.timezone(datetime.timedelta(hours=8))

# (显示名, 相对路径, 是否 Base64 编码)
PRODUCTS = (
    ('sub_all_clash', 'sub/sub_all_clash.txt', True),
    ('sub_all', 'sub/sub_all.yaml', False),
    ('sub_store', 'sub/sub_all_sub_store.txt', False),
)


def count_links(path, is_base64):
    """数订阅产物里的条目数；Base64 文件先解码。取不到返回 None。"""
    if not os.path.exists(path):
        return None
    try:
        with open(path, 'rb') as f:
            raw = f.read()
        if is_base64:
            raw = base64.b64decode(raw)
        text = raw.decode('utf-8', 'ignore')
    except Exception:
        return None
    return sum(1 for line in text.splitlines() if re.search(r'://', line))


def human_size(num_bytes):
    return f'{num_bytes / 1024 / 1024:.2f} MB'


def human_duration(seconds):
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f'{hours} 小时 {minutes} 分 {secs} 秒'
    if minutes:
        return f'{minutes} 分 {secs} 秒'
    return f'{secs} 秒'


def product_rows():
    rows = []
    for name, rel, is_b64 in PRODUCTS:
        path = os.path.join(BASE, rel)
        if not os.path.exists(path):
            rows.append(f'<code>{name}</code> 未生成')
            continue
        count = count_links(path, is_b64)
        size = human_size(os.path.getsize(path))
        if count is None:
            rows.append(f'<code>{name}</code> {size}')
        else:
            rows.append(f'<code>{name}</code> {count} 个 · {size}')
    return rows


def build_message():
    status = os.getenv('JOB_STATUS', 'unknown').strip().lower()
    icon, title = {
        'success': ('✅', '抓取任务成功'),
        'failure': ('❌', '抓取任务失败'),
        'cancelled': ('⚠️', '抓取任务被取消'),
    }.get(status, ('ℹ️', '抓取任务结束'))

    lines = [f'{icon} <b>{title}</b>', '']
    lines += product_rows()

    start_raw = os.getenv('JOB_START_EPOCH', '').strip()
    if start_raw.isdigit():
        started = datetime.datetime.fromtimestamp(int(start_raw), CST)
        elapsed = int(time.time()) - int(start_raw)
        lines += [
            '',
            f'🕒 开始：{started:%Y-%m-%d %H:%M:%S}（UTC+8）',
            f'⏱ 耗时：{human_duration(elapsed)}',
        ]

    # 整行文字即超链接，点开直达 Actions run，消息里不出现裸网址
    run_url = os.getenv('RUN_URL', '').strip()
    if run_url:
        lines += ['', f'<a href="{html.escape(run_url, quote=True)}">运行详情</a>']

    return '\n'.join(lines)


def send_message(text):
    token = os.getenv('TELEGRAM_BOT_TOKEN', '').strip()
    chat_id = os.getenv('TELEGRAM_CHAT_ID', '').strip()
    if not token or not chat_id:
        print('[skip] 未配置 TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID，跳过汇总通知')
        return True

    api = f'https://api.telegram.org/bot{token}/sendMessage'
    payload = {
        'chat_id': chat_id,
        'text': text,
        'parse_mode': 'HTML',
        'disable_web_page_preview': True,
    }

    for attempt in range(1, 4):
        try:
            resp = requests.post(api, json=payload, timeout=15)
            if resp.status_code == 200 and resp.json().get('ok'):
                print(f'✅ 汇总通知已发送（{len(text)} 字符）')
                return True
            # HTML 解析失败时降级为纯文本，保证通知至少发得出去
            if resp.status_code == 400 and 'parse' in resp.text.lower():
                print('⚠️ HTML 解析被拒，降级为纯文本重发')
                payload = {
                    'chat_id': chat_id,
                    'text': re.sub(r'<[^>]+>', '', text),
                    'disable_web_page_preview': True,
                }
                resp = requests.post(api, json=payload, timeout=15)
                if resp.status_code == 200 and resp.json().get('ok'):
                    print('✅ 汇总通知已发送（纯文本降级）')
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
