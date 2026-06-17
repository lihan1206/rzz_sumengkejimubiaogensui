# 溯盟科技目标跟随算法软件

桌面端视觉目标连续跟踪工具，面向科研与工业视觉场景。

## 环境要求

- Windows 10 1903 及以上（64位）
- Python 3.10 及以上

## 安装依赖

```bash
pip install -r requirements.txt
```

## 启动

```bash
python src/main.py
```

## 主要功能

- 支持视频文件、图像序列、摄像头等多种输入源
- 鼠标框选目标，支持多目标同时跟踪
- 集成 CSRT / KCF / MOSSE / MIL / Boosting 五种跟踪算法
- 实时轨迹绘制与坐标统计
- 轨迹坐标 CSV 导出、带框视频导出、截图导出
- 深色科技主题 GUI，操作直观

## 版本

v1.0.0
