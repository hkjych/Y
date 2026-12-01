# -*- coding: utf-8 -*-
"""抓取任务收尾汇总通知。

整个 job 跑完后只发一条 Telegram 消息，格式与 scrape 那套保持一致：

    ✅ 抓取任务成功

    来源  317 个
    节点  10000 个 · 2.66 MB

    🕒 开始：2026-12-01 15:45:12（UTC+8）
    ⏱ 耗时：33 分 42 秒

    运行详情                ← 四个字即超链接

来源数取自 sub/sub_all.yaml 的订阅链接条数，节点数与体积取自
sub/collected_nodes.txt。中间步骤的推送由 TELEGRAM_SILENT=1 关掉，
见 notification.py / send_to_telegram.py。高质量节点、可用率、订阅链接
不进入消息；运行详情不显示裸网址。

用法：
    python ./scripts/notify_summary.py            # 正常发送
    python ./scripts/notify_summary.py --dry-run  # 只打印消息，不发送
"""

import datetime
import html
import os
import re
import sys
import time

import requests

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CST = datetime.timezone(datetime.timedelta(hours=8))

# 汇总消息里的两行指标：(显示名, 相对路径, 计数方式)
# sources：sub_all.yaml 里的订阅链接条数；nodes：collected_nodes.txt 的节点行数 + 文件体积
SOURCES_FILE = 'sub/sub_all.yaml'
NODES_FILE = 'sub/collected_nodes.txt'


def count_sources(path):
    """数 sub_all.yaml 里的订阅链接条数；取不到返回 None。"""
    if not os.path.exists(path):
        return None
    try:
        with open(path, 'r', encoding='utf-8', errors='ignore') as f:
            return sum(1 for line in f if '://' in line)
    except Exception:
        return None


def count_nodes(path):
    """数 collected_nodes.txt 里的非空节点行数；取不到返回 None。"""
    if not os.path.exists(path):
        return None
    try:
        with open(path, 'r', encoding='utf-8', errors='ignore') as f:
            return sum(1 for line in f if line.strip())
    except Exception:
        return None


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


def metric_rows():
    rows = []

    src_path = os.path.join(BASE, SOURCES_FILE)
    sources = count_sources(src_path)
    if sources is None:
        rows.append('<code>来源</code> 未生成')
    else:
        rows.append(f'<code>来源</code> {sources} 个')

    nodes_path = os.path.join(BASE, NODES_FILE)
    nodes = count_nodes(nodes_path)
    if nodes is None:
        rows.append('<code>节点</code> 未生成')
    else:
        rows.append(f'<code>节点</code> {nodes} 个 · {human_size(os.path.getsize(nodes_path))}')

    return rows


def build_message():
    status = os.getenv('JOB_STATUS', 'unknown').strip().lower()
    icon, title = {
        'success': ('✅', '抓取任务成功'),
        'failure': ('❌', '抓取任务失败'),
        'cancelled': ('⚠️', '抓取任务被取消'),
    }.get(status, ('ℹ️', '抓取任务结束'))

    lines = [f'{icon} <b>{title}</b>', '']
    lines += metric_rows()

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
