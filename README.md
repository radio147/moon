# 农历九段 · 四季桌面小组件（Windows 10 版）

严格遵循极简设计：**透明背景、横向 9 个圆点、仅亮起当前段位、四季自动换色，无任何文字与装饰。**

## 环境要求与启动

需要 Python 3.10+（仅依赖两个库，安装一次即可）：

```bash
pip install -r requirements.txt
```

启动方式：

- 双击 `启动小组件.vbs`（无黑框静默运行，已自动开启单实例保护）
- 或双击 `launch.bat`

## 交互与设置

桌面本身只显示 9 个圆点；**右键点击圆点区域**或**右键点击右下角系统托盘彩色圆点图标**可打开设置菜单：

- **拖动位置**：直接按住圆点条拖动到桌面任意位置，自动保存坐标
- **圆点尺寸**：`小` / `中（推荐）` / `大`
- **壁纸适配**：`自适应壁纸` / `深色壁纸` / `浅色壁纸`（浅色壁纸下冬季冰白色自动带柔和微边框）
- **四季切换依据**：`传统节气（立春/立夏/立秋/立冬）`（默认）或 `公历月份`
- **窗口层级**：`嵌入桌面（推荐，Win+D 显示桌面时保留）` / `普通底层` / `始终置顶`
- **锁定位置（鼠标穿透）**：开启后彻底像壁纸一样不拦截鼠标点击（通过托盘图标随时解锁）
- **开机自动启动**：一键写入/移除 Windows 启动项
- **自动更新**：每 30 秒及系统唤醒/改时自动校对日期，跨日或跨农历月自动刷新

## 核心文件

- [lunar_logic.py](file:///C:/Users/Administrator/.gemini/antigravity/scratch/lunar-nine-dots/lunar_logic.py) — 基于 `lunar_python` 的农历日数、大小月/闰月天数、九段与节气计算
- [renderer.py](file:///C:/Users/Administrator/.gemini/antigravity/scratch/lunar-nine-dots/renderer.py) — 4 倍超采样抗锯齿 RGBA 与柔和光晕渲染
- [widget.py](file:///C:/Users/Administrator/.gemini/antigravity/scratch/lunar-nine-dots/widget.py) — Windows 10 `UpdateLayeredWindow` 真透明桌面窗口与系统托盘菜单
- [test_lunar_nine_dots.py](file:///C:/Users/Administrator/.gemini/antigravity/scratch/lunar-nine-dots/test_lunar_nine_dots.py) — 单元测试
