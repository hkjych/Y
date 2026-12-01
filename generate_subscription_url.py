#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""

订阅URL生成工具

功能：将高质量节点转换为可订阅的URL链接

"""

import os

import base64

import requests

from loguru import logger

# 只保留运行开始后的第一条 Telegram 通知（main.py 的汇总消息）。
# 把 TELEGRAM_ONLY_FIRST 设为 0 可恢复后续推送。
TELEGRAM_ONLY_FIRST = os.getenv('TELEGRAM_ONLY_FIRST', '1').strip().lower() not in ('0', 'false', 'no', 'off')

# TELEGRAM_SILENT=1 时跳过所有 Telegram 推送，由 workflow 收尾统一发送一条汇总。
TELEGRAM_SILENT = os.getenv('TELEGRAM_SILENT', '0').strip().lower() in ('1', 'true', 'yes', 'on')

class SubscriptionURLGenerator:

    def __init__(self):

        self.github_token = os.getenv('GITHUB_TOKEN')

        self.telegram_bot_token = os.getenv('TELEGRAM_BOT_TOKEN')

        self.telegram_chat_id = os.getenv('TELEGRAM_CHAT_ID')

    def create_or_update_github_gist(self, nodes_file, description="High Quality Proxy Nodes"):

        """

        创建或更新GitHub Gist并返回订阅URL

        优先更新已有的Gist,如果不存在则创建新的

        Gist ID 保存在 .gist_id 文件中

        Args:

            nodes_file: 节点文件路径

            description: Gist描述

        Returns:

            订阅URL（raw内容URL）

        """

        if not self.github_token:

            logger.warning('⚠️ 未配置 GITHUB_TOKEN，无法创建/更新Gist')

            return None

        try:

            # 读取节点内容并Base64编码

            with open(nodes_file, 'r', encoding='utf-8') as f:

                nodes_content = f.read()

            # Base64编码（订阅格式）

            b64_content = base64.b64encode(nodes_content.encode('utf-8')).decode('utf-8')

            headers = {

                'Authorization': f'token {self.github_token}',

                'Accept': 'application/vnd.github.v3+json'

            }

            # 检查是否存在已保存的 Gist ID

            # 优先级: 环境变量(Secrets) > 本地文件

            gist_id_file = os.path.join(os.path.dirname(nodes_file), '.gist_id')

            existing_gist_id = os.getenv('GIST_ID')

            if not existing_gist_id and os.path.exists(gist_id_file):

                try:

                    with open(gist_id_file, 'r', encoding='utf-8') as f:

                        existing_gist_id = f.read().strip()

                    logger.info(f'📝 发现本地 Gist ID: {existing_gist_id[:8]}...')

                except:

                    pass

            elif existing_gist_id:

                logger.info(f'📝 使用环境变量 GIST_ID: {existing_gist_id[:8]}...')

            # 尝试更新已有的 Gist

            if existing_gist_id:

                update_url = f'https://api.github.com/gists/{existing_gist_id}'

                update_data = {

                    'description': description,

                    'files': {

                        'subscription.txt': {

                            'content': b64_content

                        }

                    }

                }

                response = requests.patch(update_url, json=update_data, headers=headers, timeout=10)

                if response.status_code == 200:

                    result = response.json()

                    gist_url = result['html_url']

                    raw_url = result['files']['subscription.txt']['raw_url']

                    # 🔧 修复：转换为永久链接（去掉版本 hash）

                    # 原格式: https://gist.githubusercontent.com/用户名/gist_id/raw/版本hash/文件名

                    # 新格式: https://gist.githubusercontent.com/用户名/gist_id/raw/文件名

                    # 永久链接会自动指向最新版本，不会因更新而失效

                    permanent_url = raw_url.split('/raw/')[0] + '/raw/subscription.txt'

                    logger.info(f'✅ Gist更新成功 (复用已有链接)')

                    logger.info(f'   Gist页面: {gist_url}')

                    logger.info(f'   订阅URL（永久）: {permanent_url}')

                    return permanent_url

                else:

                    logger.warning(f'⚠️ Gist更新失败 (HTTP {response.status_code})，将创建新的Gist')

                    existing_gist_id = None  # 标记为无效,创建新的

            # 创建新的 Gist

            if not existing_gist_id:

                create_url = 'https://api.github.com/gists'

                create_data = {

                    'description': description,

                    'public': False,  # 私密Gist

                    'files': {

                        'subscription.txt': {

                            'content': b64_content

                        }

                    }

                }

                response = requests.post(create_url, json=create_data, headers=headers, timeout=10)

                if response.status_code == 201:

                    result = response.json()

                    gist_id = result['id']

                    gist_url = result['html_url']

                    raw_url = result['files']['subscription.txt']['raw_url']

                    # 🔧 修复：转换为永久链接（去掉版本 hash）

                    permanent_url = raw_url.split('/raw/')[0] + '/raw/subscription.txt'

                    # 保存 Gist ID 以便下次更新

                    try:

                        with open(gist_id_file, 'w', encoding='utf-8') as f:

                            f.write(gist_id)

                        logger.info(f'💾 已保存 Gist ID 到 {gist_id_file}')

                    except Exception as e:

                        logger.warning(f'⚠️ 保存 Gist ID 失败: {e}')

                    logger.info(f'✅ Gist创建成功')

                    logger.info(f'   Gist ID: {gist_id}')

                    logger.info(f'   Gist页面: {gist_url}')

                    logger.info(f'   订阅URL（永久）: {permanent_url}')

                    return permanent_url

                else:

                    logger.error(f'❌ Gist创建失败: HTTP {response.status_code}')

                    logger.error(f'   {response.text}')

                    return None

        except Exception as e:

            logger.error(f'❌ Gist操作异常: {e}')

            return None

    def create_subscription_with_converter(self, nodes_file):

        """

        使用订阅转换API创建订阅URL

        Returns:

            订阅转换URL列表

        """

        try:

            # 读取节点并Base64编码

            with open(nodes_file, 'r', encoding='utf-8') as f:

                nodes_content = f.read()

            b64_content = base64.b64encode(nodes_content.encode('utf-8')).decode('utf-8')

            # 订阅转换后端列表

            converters = [

                'https://api.dler.io',

                'https://sub.xeton.dev',

                'https://api.v1.mk'

            ]

            subscription_urls = []

            for converter in converters:

                # 构建订阅URL

                # 格式: converter/sub?target=clash&url=base64content

                sub_url = f"{converter}/sub?target=clash&url={b64_content}"

                subscription_urls.append({

                    'backend': converter,

                    'clash_url': sub_url,

                    'surge_url': f"{converter}/sub?target=surge&url={b64_content}",

                    'v2ray_url': f"{converter}/sub?target=v2ray&url={b64_content}"

                })

            return subscription_urls

        except Exception as e:

            logger.error(f'❌ 订阅URL创建失败: {e}')

            return []

    def send_subscription_urls_to_telegram(self, nodes_file):

        """

        生成订阅URL并发送到Telegram

        如果未配置Telegram，则只生成文件（降级方案）

        Args:

            nodes_file: 节点文件路径

        """

        logger.info('='*60)

        logger.info('🔗 生成订阅URL')

        logger.info('='*60)

        # 检查文件是否存在

        if not os.path.exists(nodes_file):

            logger.error(f'❌ 节点文件不存在: {nodes_file}')

            return

        # 检查Telegram配置

        has_telegram = bool(self.telegram_bot_token and self.telegram_chat_id)

        if has_telegram and (TELEGRAM_ONLY_FIRST or TELEGRAM_SILENT):

            has_telegram = False

            logger.info('[skip] only-first: 跳过订阅URL推送（URL 文件照常生成）')

        if not has_telegram:

            logger.warning('⚠️ 未配置Telegram Bot，将只生成订阅URL文件（降级模式）')

        # 统计节点数

        with open(nodes_file, 'r', encoding='utf-8') as f:

            node_count = len([line for line in f if line.strip()])

        logger.info(f'📊 节点总数: {node_count} 个')

        message_parts = []

        if has_telegram:

            message_parts = [

                "🔗 *订阅URL已生成*\n",

                f"📊 节点总数: {node_count} 个\n",

                "━━━━━━━━━━━━━━━━━━━━\n"

            ]

        # 方案1: GitHub Gist（推荐）

        logger.info('\n📌 方案1: 创建/更新GitHub Gist订阅...')

        gist_url = self.create_or_update_github_gist(nodes_file)

        if gist_url:

            message_parts.append("\n*方案1: GitHub Gist订阅* ⭐推荐\n")

            message_parts.append(f"`{gist_url}`\n")

            message_parts.append("\n💡 *使用方法*:\n")

            message_parts.append("直接复制上方URL到代理客户端订阅\n")

            message_parts.append("• 私密链接，不公开可见\n")

            message_parts.append("• 稳定快速，GitHub CDN加速\n")

            message_parts.append("• 支持所有客户端\n")

        # 方案2: 订阅转换

        logger.info('\n📌 方案2: 生成订阅转换URL...')

        sub_urls = self.create_subscription_with_converter(nodes_file)

        if sub_urls:

            message_parts.append("\n━━━━━━━━━━━━━━━━━━━━\n")

            message_parts.append("\n*方案2: 订阅转换服务*\n")

            message_parts.append("\n🔸 *Clash订阅*:\n")

            for i, item in enumerate(sub_urls, 1):

                # URL太长，只发送短链接说明

                backend_name = item['backend'].split('//')[1].split('/')[0]

                message_parts.append(f"{i}. 后端: `{backend_name}`\n")

            message_parts.append("\n💡 *提示*:\n")

            message_parts.append("URL过长，已保存到文件\n")

            message_parts.append("请下载附件查看完整链接\n")

        # 方案3: Base64原始订阅

        logger.info('\n📌 方案3: 生成Base64订阅...')

        with open(nodes_file, 'r', encoding='utf-8') as f:

            nodes_content = f.read()

        b64_content = base64.b64encode(nodes_content.encode('utf-8')).decode('utf-8')

        message_parts.append("\n━━━━━━━━━━━━━━━━━━━━\n")

        message_parts.append("\n*方案3: Base64订阅*\n")

        message_parts.append("已生成Base64编码文件\n")

        message_parts.append("可配合任意订阅转换使用\n")

        # 发送消息到Telegram（如果已配置）

        if has_telegram:

            message = ''.join(message_parts)

            self._send_telegram_message(message)

        # 创建订阅URL文件（始终生成）

        output_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'runtime')
        os.makedirs(output_dir, exist_ok=True)
        urls_file = os.path.join(output_dir, 'high_quality_nodes_urls.txt')

        with open(urls_file, 'w', encoding='utf-8') as f:

            f.write("=" * 60 + "\n")

            f.write("高质量节点订阅URL清单\n")

            f.write("=" * 60 + "\n\n")

            if gist_url:

                f.write("【方案1】GitHub Gist订阅（推荐）\n")

                f.write("-" * 60 + "\n")

                f.write(f"订阅URL: {gist_url}\n\n")

                f.write("优势:\n")

                f.write("  ✓ 私密链接，只有知道URL的人才能访问\n")

                f.write("  ✓ GitHub CDN加速，全球访问快速\n")

                f.write("  ✓ 支持所有代理客户端\n")

                f.write("  ✓ 直接使用，无需转换\n\n")

            if sub_urls:

                f.write("【方案2】订阅转换服务\n")

                f.write("-" * 60 + "\n\n")

                for i, item in enumerate(sub_urls, 1):

                    backend_name = item['backend'].split('//')[1].split('/')[0]

                    f.write(f"后端 {i}: {backend_name}\n")

                    f.write(f"  Clash订阅: {item['clash_url']}\n")

                    f.write(f"  Surge订阅: {item['surge_url']}\n")

                    f.write(f"  V2Ray订阅: {item['v2ray_url']}\n\n")

            f.write("\n【方案3】Base64订阅内容\n")

            f.write("-" * 60 + "\n")

            f.write("Base64内容（可配合任意订阅转换API使用）:\n\n")

            f.write(b64_content[:100] + "...\n")

            f.write(f"\n完整内容字符数: {len(b64_content)}\n\n")

            f.write("使用方法:\n")

            f.write("  将Base64内容作为订阅链接或配合转换API使用\n")

        logger.info(f'💾 订阅URL文件已保存: {urls_file}')

        # 发送订阅URL文件到Telegram（如果已配置）

        if has_telegram:

            self._send_telegram_file(urls_file, "📋 *完整订阅URL清单*")

        else:

            logger.info('💡 提示: 配置 TELEGRAM_BOT_TOKEN 和 TELEGRAM_CHAT_ID 可自动推送到Telegram')

        logger.info('='*60)

        if has_telegram:

            logger.info('✅ 订阅URL已发送到Telegram')

        else:

            logger.info('✅ 订阅URL文件生成完成（未配置Telegram推送）')

        logger.info('='*60)

    def _send_telegram_message(self, message):

        """发送文本消息到Telegram"""

        if TELEGRAM_ONLY_FIRST or TELEGRAM_SILENT:

            logger.info('[skip] only-first: 跳过 Telegram 文本推送')

            return

        try:

            url = f'https://api.telegram.org/bot{self.telegram_bot_token}/sendMessage'

            data = {

                'chat_id': self.telegram_chat_id,

                'text': message,

                'parse_mode': 'Markdown',

                'disable_web_page_preview': True

            }

            response = requests.post(url, json=data, timeout=10)

            if response.status_code == 200:

                logger.info('✅ Telegram消息发送成功')

            else:

                logger.warning(f'⚠️ Telegram消息发送失败: {response.status_code}')

        except Exception as e:

            logger.error(f'❌ Telegram消息发送异常: {e}')

    def _send_telegram_file(self, file_path, caption=""):

        """发送文件到Telegram"""

        if TELEGRAM_ONLY_FIRST or TELEGRAM_SILENT:

            logger.info(f'[skip] only-first: Telegram file skipped: {os.path.basename(file_path)}')

            return

        try:

            url = f'https://api.telegram.org/bot{self.telegram_bot_token}/sendDocument'

            with open(file_path, 'rb') as f:

                files = {'document': f}

                data = {

                    'chat_id': self.telegram_chat_id,

                    'caption': caption,

                    'parse_mode': 'Markdown'

                }

                response = requests.post(url, data=data, files=files, timeout=30)

            if response.status_code == 200:

                logger.info(f'✅ 文件已发送: {os.path.basename(file_path)}')

            else:

                logger.warning(f'⚠️ 文件发送失败: {response.status_code}')

        except Exception as e:

            logger.error(f'❌ 文件发送异常: {e}')

def main():

    """主函数"""

    import sys

    logger.remove()

    logger.add(sys.stdout, colorize=True, 

               format="<green>{time:HH:mm:ss}</green> | <level>{message}</level>")

    # 默认路径

    base_dir = os.path.dirname(os.path.abspath(__file__))

    nodes_file = os.path.join(base_dir, 'sub', 'high_quality_nodes.txt')

    # 生成并发送订阅URL

    generator = SubscriptionURLGenerator()

    generator.send_subscription_urls_to_telegram(nodes_file)

if __name__ == '__main__':

    main()
