"""程序入口"""

import sys
import os

# 把 src 目录加入 Python 路径，使 import 语句能找到本项目模块
sys.path.insert(0, os.path.dirname(__file__))

from app import run

if __name__ == "__main__":
    run()
