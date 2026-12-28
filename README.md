<div align="center">

<img src="src/Prism.png" width="96" alt="Prism">

# Prism 10.0.1

**Studio 数字暗房 · BigScreen 大屏演示**

<sub>Windows x64 · 安装包与便携版 · 本地处理</sub>

[![CI](https://github.com/11ly322/Prism/actions/workflows/ci.yml/badge.svg)](https://github.com/11ly322/Prism/actions/workflows/ci.yml)
[![Pages](https://github.com/11ly322/Prism/actions/workflows/pages.yml/badge.svg)](https://github.com/11ly322/Prism/actions/workflows/pages.yml)

</div>

<div align="center">

![version](https://img.shields.io/badge/version-10.0.1-b54435?style=flat-square)
![platform](https://img.shields.io/badge/platform-Windows%20x64-2b2f36?style=flat-square)
![python](https://img.shields.io/badge/python-3.12-3776ab?style=flat-square&logo=python&logoColor=white)
![license](https://img.shields.io/badge/license-MIT-3ddc84?style=flat-square)

</div>

## 下载 · Windows x64

**[下载 Windows x64 安装包（推荐）](https://github.com/11ly322/Prism/releases/download/v10.0.1/Prism-10.0.1-Setup-x64.exe)**

[Studio 便携版 · EXE](https://github.com/11ly322/Prism/releases/download/v10.0.1/Prism-10.0.1-Studio-x64.exe) · [BigScreen 便携版 · EXE](https://github.com/11ly322/Prism/releases/download/v10.0.1/Prism-10.0.1-BigScreen-x64.exe) · [双端源码 · ZIP](https://github.com/11ly322/Prism/releases/download/v10.0.1/Prism-10.0.1-source.zip) · [SHA-256](https://github.com/11ly322/Prism/releases/download/v10.0.1/SHA256SUMS.txt)

[发行说明](https://github.com/11ly322/Prism/releases/tag/v10.0.1) · [中文官网](https://11ly322.github.io/Prism/?lang=zh) · [English](https://11ly322.github.io/Prism/en/) · [日本語](https://11ly322.github.io/Prism/ja/) · [构建与使用](https://github.com/11ly322/Prism/tree/main/studio10)

## 安装与升级

**Studio 用于修图，BigScreen 用于大屏演示。** 安装包可选任一应用或两款同时安装。与 9.16.1 经典版可共存，不需要安装 Python。安装包和两个便携 EXE 均未签名，请使用 PowerShell 的 `Get-FileHash` 对照发布页的 `SHA256SUMS.txt` 核验下载。

1. 保存工作并自行退出 Studio 和 BigScreen，再安装或升级。若使用临时画板，请先导出需要保留的页面。
2. 安装到当前用户，无需管理员权限。默认目录为 `%LOCALAPPDATA%\Programs\Prism10`，也可选择其他有写入权限的目录。
3. 按需创建开始菜单或桌面快捷方式。安装模式支持登记卸载项和图片「打开方式」；如需更改默认应用，请在 Windows「设置 → 应用 → 默认应用」中确认。卸载请使用 Windows 设置中的应用列表。
4. 不希望安装程序登记注册表时，请选择「仅解压」，或直接下载单个应用的便携 EXE。此选项不改变应用运行时的偏好和照片编辑记录保存位置。

### 静默部署

在安装包所在目录打开命令提示符。以下两个命令分别演示静默安装 Studio 和仅解压两款应用：

```bat
Prism-10.0.1-Setup-x64.exe /S /Studio /NoDesktop /NoStartMenu
Prism-10.0.1-Setup-x64.exe /S --portable /Studio /BigScreen /Dir="%USERPROFILE%\Prism Portable"
```

`/S` 静默安装，`/S --portable` 静默解压。`/Studio`、`/BigScreen` 可以单独或同时指定。`/NoDesktop` 与 `/NoStartMenu` 分别跳过桌面、开始菜单快捷方式；`/Dir="..."` 指定目标目录。

## Studio：从原片到成片

1. **打开与选片**：`Ctrl+O` 打开照片，`Ctrl+Shift+O` 打开目录。左右键切图，`F` 适应窗口，`1` 查看细节。GIF、WebP、APNG 可用 `P` 暂停，`,` / `.` 逐帧选择。
2. **构图与曝光**：按 `R`，拖动边角或选比例，`Enter` 确认，`Esc` 取消。按 `E` 进入显影，自动曝光对裁切范围内的未调色画面测光，重复点击不叠加。按 `H` 展开光线分布，沿曲线查看各亮度区间。
3. **人像精修**：开启 AI 美颜，从较低总强度开始。细腻磨皮和瑕疵淡化分别控制整体柔化与局部修饰；肤色均匀、眼下淡纹、柔光提亮可单独调整。保留皮肤细节时，降低磨皮或提高纹理保留。按 `C` 对比原片。
4. **调色与胶片**：支持曲线、HSL、三色轮和 `.cube` LUT。`Shift+F` 打开 24 款原创胶片，悬停试片，单击应用。胶片配方和批量套用不复制照片的裁切、曝光、美颜或评级。
5. **导出**：`Ctrl+S` 另存当前照片或所选帧。PNG/JPEG 是 8 位；支持的 RAW 和本程序生成的高精度 TIFF 可导出 16 位 sRGB TIFF。导出不会改写当前原片。

YuNet 在本机检测人脸和五官，局部算法再依据每张脸的肤色与光线调整，不上传照片。远景、遮挡或侧脸可能漏检，未检测到人脸时不做美颜。预览和全尺寸输出分别检测，细节可能不同。RAW 兼容性取决于 LibRaw、机型和压缩方式。

## BigScreen：演示、标注与画板

- `G` 显示图库，`F11` 全屏，`Tab` 隐藏控制条。双指可平移、缩放；按空格控制轮播。
- 在照片或暂停帧上画线、箭头、矩形和椭圆。保存标注可保留矢量笔迹；导出标注会把笔迹合成到 PNG/JPEG。
- 黑板和白板各支持 64 页。`Ctrl+N` 新建，左右键翻页，`Ctrl+S` 导出当前页，长边最多 3840 像素。**退出前逐页导出**，画板不会跨会话保留。
- 大屏版不读取 Studio 的本机草稿。需要展示修图结果时，先在 Studio 导出副本。

## 设置、记忆与动效

两端的「设置」（`Ctrl+,`）分别记住默认格式、JPEG 质量、PNG 无损压缩级别、长边上限、命名后缀及保存位置。可选择原图目录、上次使用的位置或指定文件夹。PNG/JPEG 只缩小不放大；16 位 TIFF 始终保留裁切后的全部像素。

Studio 的调整、评级和最多 60 步历史保存在 `%LOCALAPPDATA%/Prism10/Studio/recipes-v6.sqlite`。首次启动会从旧版编辑库复制记录，不修改旧库。移动或替换原片后可能无法自动匹配。`Ctrl+Z` / `Ctrl+Y` 撤销和重做。

按住胶片盒体验 3D 倾斜与镜面高光，点放大入口原位展开，切换筛选观察交错弹入。按 `H` 体验磁吸游标、滚动码表、阻尼抽屉和渐变光晕。设置面板使用胶囊形变，按钮按压缩至 0.96。可在设置中关闭动效。

## 源码与版本

- [Prism 10 使用、构建与动效演示](https://github.com/11ly322/Prism/blob/main/studio10/README.md) · [更新日志](CHANGELOG.md) · [贡献指南](https://github.com/11ly322/Prism/blob/main/CONTRIBUTING.md) · [MIT 许可](https://github.com/11ly322/Prism/blob/main/LICENSE)
- 仓库中的 `studio10/` 对应正式版。Windows x64、Python 3.12，在该目录运行 `python -m pip install -r requirements.txt`，再执行 `python main.py` 或 `python main.py --bigscreen`。直接下载双端源码 ZIP 时，进入解压后的 `Prism101/`。依次执行 `python build.py Studio`、`python build.py BigScreen` 和 `python build_setup.py`，输出在上层 `Release101/`。
- [Prism 9.16.1 经典版](https://github.com/11ly322/Prism/releases/tag/v9.16.1) · [旧版说明书](https://github.com/11ly322/Prism/blob/v9.16.1/README.md) · [旧版插件接口](https://github.com/11ly322/Prism/blob/v9.16.1/docs/plugin-api.md)。旧版查看器、Tkinter 插件和其他平台预览包不属于 Prism 10。两代可并存，不要把旧版插件复制到新版目录。
