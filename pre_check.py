# -*- coding: utf-8 -*-

import os

from loguru import logger

sub_path = 'sub'  # 默认存放订阅源的文件夹名称

sub_all_yaml = os.path.join(sub_path, 'sub_all.yaml')

# 当日抓取结果只作临时中转：不按日期归档、不提交仓库（runtime/ 已在 .gitignore）
runtime_path = 'runtime'

path_yaml = os.path.join(runtime_path, 'today.yaml')

@logger.catch

def pre_check():

    os.makedirs(runtime_path, exist_ok=True)

    logger.info('初始化完成')

    return path_yaml

@logger.catch

def get_sub_all():

    return sub_all_yaml
