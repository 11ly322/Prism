<div align="center">

<img src="Prism.png" width="96" alt="Prism">

# Prism 11.0.0

**Studio 数字暗房 · BigScreen 大屏演示**

<sub>Windows x64 · 单文件夹安装 · 石墨 / 钛银两套配色</sub>

[![CI](https://github.com/11ly322/Prism/actions/workflows/ci.yml/badge.svg)](https://github.com/11ly322/Prism/actions/workflows/ci.yml)
[![Pages](https://github.com/11ly322/Prism/actions/workflows/pages.yml/badge.svg)](https://github.com/11ly322/Prism/actions/workflows/pages.yml)

</div>

<div align="center">

![version](https://img.shields.io/badge/version-11.0.0-b54435?style=flat-square)
![platform](https://img.shields.io/badge/platform-Windows%20x64-2b2f36?style=flat-square)
![python](https://img.shields.io/badge/python-3.12-3776ab?style=flat-square&logo=python&logoColor=white)
![license](https://img.shields.io/badge/license-MIT-3ddc84?style=flat-square)

</div>

## 下载 · Windows x64

**[下载 Windows x64 安装包（推荐）](https://github.com/11ly322/Prism/releases/download/v11.0.0/Prism-11.0.0-Setup-x64.exe)**

[便携 ZIP](https://github.com/11ly322/Prism/releases/download/v11.0.0/Prism-11.0.0-Portable-x64.zip) · [双端源码](https://github.com/11ly322/Prism/releases/download/v11.0.0/Prism-11.0.0-source.zip) · [SHA-256](https://github.com/11ly322/Prism/releases/download/v11.0.0/SHA256SUMS.txt)

[发行说明](https://github.com/11ly322/Prism/releases/tag/v11.0.0) · [官网](https://11ly322.github.io/Prism/?lang=zh) · [English](https://11ly322.github.io/Prism/en/) · [日本語](https://11ly322.github.io/Prism/ja/) · [源码目录](https://github.com/11ly322/Prism/tree/main/studio11)

## 安装 · 一个文件夹

**Studio 用于修图，BigScreen 用于演示。** Setup 要求选择非系统盘上的独立文件夹，默认是第一个非 C 固定盘上的 `D:\Prism11`。它不写注册表、不写 AppData、不创建开始菜单或桌面快捷方式，也不登记默认应用。升级保留 `Data`；卸载默认也保留，只有显式 `/Purge` 才删除数据。

```text
Prism11/
  Studio/                     Studio 11.0.0
  BigScreen/                  BigScreen 11.0.0
  Data/Studio/                设置、recipes-v7.sqlite、预览与备份
  Data/BigScreen/
  Data/Temp/  Data/Cache/
  Licenses/
  Start Prism Studio.cmd
  Start Prism BigScreen.cmd
  Uninstall-Prism11.exe
  INSTALL.txt
```

静默安装：

```bat
Prism-11.0.0-Setup-x64.exe /S /Dir="D:\Prism11"
```

安装包与便携 ZIP 未签名；请用 PowerShell `Get-FileHash` 对照 `SHA256SUMS.txt`。Windows 系统自己的文件选择器可能更新「最近使用文件」，这不是 Prism 写入的。

## 这一版

- **新的界面基线**：Studio 一级导航为「工作台 / 图库 / 调整 / 胶片」，右侧保留「导出 / 设置」；高级工具按任务收进右侧抽屉。BigScreen 为「工作台 / 展示 / 画板」，只保留一条主栏。
- **原始两套配色**：石墨与钛银，来自 Prism 11 原版色板。
- **字体与图标**：Noto Sans SC、IBM Plex Sans、IBM Plex Mono（OFL）；Lucide 图标（ISC）。
- **桌面动效**：启动渐显、工作台两栏错峰入场、按钮与滑杆反馈、右侧抽屉滑入、主题色过渡。150–300 ms，OutCubic；无弹簧、回弹、循环闪烁。应用内关闭「动效」后立即到位。参数见 [`../studio11/MOTION.md`](../studio11/MOTION.md)。
- **功能保留**：RAW 与浮动管线、曝光/曲线/HSL/三色轮/LUT、裁切、离线人像、24 款胶片与 24 盒 Carton、图库与虚拟副本、局部蒙版、底片与印放、计算摄影、批量交付、客户选片、联机、系统中心；BigScreen 双指缩放、标注、黑白板各 64 页。
- **本次没有新增**：登录/注册、引导页、移动端信息流、底部导航、下拉刷新等移动 App 功能；24 项交互中桌面没有对应功能的部分在 `MOTION.md` 中明确标注。

## 源码

- [`../studio11/`](../studio11/) 对应 11.0.0 正式版。Windows x64、Python 3.12；安装 `requirements.txt` 后可在目录内运行 `python main.py` 或 `python main.py --bigscreen`。
- 源码包解压后执行 `python build.py Studio`、`python build.py BigScreen`，再执行 `python build_setup.py`，产物在上一级 `Release11UI/`。
- 旧版本：[Prism 10.0.1](https://github.com/11ly322/Prism/releases/tag/v10.0.1) · [经典版 9.16.1](https://github.com/11ly322/Prism/releases/tag/v9.16.1) · [插件指南](plugins/README.md)。
- 10.0.1 的源码仍在 [`studio10/`](studio10/)，9.16.1 在历史 tag 中；它们与 11 的源码目录不混用。

## 许可

Prism MIT；Noto Sans SC / IBM Plex 为 SIL OFL（`design/fonts/OFL-*.txt`）；Lucide 图标 ISC（`icons/LICENSE.lucide`）；LibRaw 与模型许可见 `LICENSE.LibRaw`、`RAW-LICENSE.txt`、`models11/`、`segment_models/`、`extensions11/`。
