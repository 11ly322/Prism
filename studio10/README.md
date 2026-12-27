# Prism 10.0.1 Studio / BigScreen · Industrial Darkroom · Windows x64

**[下载 Windows x64 安装包（推荐）](https://github.com/11ly322/Prism/releases/download/v10.0.1/Prism-10.0.1-Setup-x64.exe)**

[Studio 便携版 · EXE](https://github.com/11ly322/Prism/releases/download/v10.0.1/Prism-10.0.1-Studio-x64.exe) · [BigScreen 便携版 · EXE](https://github.com/11ly322/Prism/releases/download/v10.0.1/Prism-10.0.1-BigScreen-x64.exe) · [双端源码 · ZIP](https://github.com/11ly322/Prism/releases/download/v10.0.1/Prism-10.0.1-source.zip) · [SHA-256](https://github.com/11ly322/Prism/releases/download/v10.0.1/SHA256SUMS.txt)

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

## 正式版 · 导出与人像

两端分别记忆设置。点击「设置」或 Ctrl+,，指定 JPEG 质量、PNG 压缩级别（不改变画质）、默认格式、输出长边、后缀和位置。可选原图旁、上次使用位置或固定文件夹。导出成功才记录实际选择的格式和目录。目录失效回退到原图目录或图片文件夹。每次仍能改名和确认，不后台覆盖原片。PNG/JPEG 只缩小不放大；16 位 TIFF 始终保持裁切后的全部像素。导出开始后修改设置不影响已提交任务。

在显影中开启 AI 美颜，先用总强度调节整体，再按需要调整细腻磨皮、瑕疵淡化、肤色均匀、眼下淡纹、柔光提亮和纹理保留。所有参数随照片记录，按 C 查看原片。人脸检测由 YuNet 完成，后续修饰是局部图像算法，不是生成式换脸。

### 八项交互 · 可直接运行

启动 Studio，打开照片。源码版也可用 `python main.py` 直接操作。可在设置中关闭动效。

1. Shift+F 后按压胶片卡并移动，观察俯仰、高光和松手复位。
2. 点击设置，观察胶囊从按钮展开为控制面板，再关闭。
3. 点击胶片盒放大入口，展开详情并返回原位。
4. 按 H 打开光线分析，沿亮度折线滑动查看吸附游标与滚动数值。图表反映当前画面采样分布，不是传感器测量。
5. 拖动光线抽屉手柄，快速上下甩动或越界后放手。
6. 在光线面板观察渐变边框和呼吸光晕。
7. 打开胶片库观察交错弹入。
8. 按住工具按钮再释放，观察微缩、阴影和回弹；不是硬件振动。

## 快速开始

- Studio：按 R 在完整画面上重新构图，拖角调整、拖内部移动，Enter 确认，Esc 取消。重置裁切后确认可恢复完整画幅。按 E 进入显影，自动曝光按当前裁切的未调色画面测光，覆盖曝光值（±2 EV），不会反复叠加。夜景、雪景可再手调。
- AI 美颜默认关闭。YuNet 在本机 CPU 检测人脸和五官，随后用自适应肤色蒙版、局部细节与光色调整处理脸部，不换脸、不上传。远景、侧脸、遮挡可能漏检，未检出不改图；预览和全尺寸会各自检测。模型来源与许可见 models 目录。裁切、曝光和美颜均可撤销；动图调整对整份文件生效，导出当前帧。胶片批量操作不复制这些设置。
- BigScreen：白板和黑板各可开 64 页，Ctrl+S 导出当前页为长边最多 3840 像素 PNG/JPEG，不含界面。画板笔迹只在本次会话保留，请在关闭前逐页导出，图片不能恢复为可编辑笔迹。

## 胶片暗房 · Film Lab

打开图片后按 Shift+F。左侧用「胶片盒」或「试片」切换。悬停临时试片，单击正式应用。右侧调节强度、亮度相关颗粒、红橙光晕、黑柔/白柔、印放相纸。旁路只关闭胶片，分割线左侧为原片，双击分隔线归中。胶片效果位于现有调色与 LUT 后；如已有创意 LUT，请根据需要手动移除以避免叠加。24 款为 PRISM 原创 RGB 参数模型，不是厂商曲线或光谱还原。

「保存配方」写出 .prismfilm（新版十二项，兼容七项旧配方，不包含原片、基础显影或外部 LUT），载入后可以撤销。导出只采用已提交设置；试片不是导出结果，检查颗粒请用 1:1。BigScreen 支持双指同向平移、移动中缩放、第二触点打断未完成笔迹；仍需在目标触控硬件验收。

### 胶片精调

搜索片名、编号或感光度，按片种筛选。使用胶片盒放大入口检查单独包装。可改变 135 / 120 / 4×5 模拟画幅、迫冲或欠冲（−2 到 +2）、颗粒尺寸、彩色颗粒和相纸反差。画幅控制质感，不裁切原图；迫冲为风格模拟，不改变拍摄 ISO。

选择胶片后按「批量套用」，多选目标并确认。只写入本机编辑库，跳过来源照片和相同参数，保留目标照片独立的曝光、LUT、评级及其他显影参数。不会批量输出图片。「撤销批次」只撤销本次会话最近一次有效同步，之后有修改的照片会跳过，以免覆盖编辑。需要长期复用，请保存 .prismfilm。

## RAW 使用与引擎边界

打开原片后，Studio 按 E 显示 RAW 处理、白平衡来源与可用拍摄参数，按 1 请求全尺寸。Ctrl+S 选择 16 位 TIFF 保存显影结果（默认，无压缩、嵌入 sRGB ICC）。PNG/JPEG 和屏幕显示为 8 位。大屏端支持显影和展示，不导出调色文件。内嵌预览只用于缩略图，颜色可能与显影不同；主画布不支持的机型将报错，不会将 JPEG 当成 RAW。相机 LUT、图片风格不一定能通过传感器数据还原。

处理顺序：rawpy 0.28.0 / LibRaw 0.22.2 → 去马赛克、相机白平衡（缺失时自动）、线性 sRGB 16 位 → Float32 分块曝光与相对白平衡 → sRGB 编码、分区光线、对比度、自然饱和、曲线、HSL、分级及三线性 LUT → 16 位整数输出。未启用自动提亮；已剪切的高光不保证恢复。不是宽色域全浮点 RAW 或 Adobe/厂商色彩复刻。色温为相对偏移。缓存当前原片和一档预览，导出另行解码；高像素相机使用时请留足内存与磁盘空间。Prism 本版生成的 RGB 16 位 TIFF 可重新高精度打开，普通 TIFF 仍走原查看器。

支持尝试 NEF/NRW、CR2/CR3/CRW、ARW/SR2/SRF、RAF、RW2、ORF/ORI、PEF、DNG、SRW、3FR/FFF、IIQ/MOS、MRW、ERF、X3F、MEF、RWL、KDC/DCR 等。此为识别入口，不是所有机型、压缩变体和多帧合成模式保证。每个 RAW 文件仅显影默认图像。见随包 RAW 验证清单。未附相机样片。

依赖许可见 RAW-LICENSE.txt 和 LICENSE.LibRaw；源代码：https://github.com/letmaik/rawpy 和 https://www.libraw.org/ 。

两个独立单文件程序，可与 9 版、初版 10 Alpha 并存。双击运行或把文件/文件夹拖入窗口。首次启动需临时解包。显卡驱动异常时可先在 PowerShell 设置 `$env:QT_QUICK_BACKEND='software'` 再运行。

## Studio · 照片工作区

按 E 进入显影；基础、曲线、HSL、色轮之间可以切换。曲线在固定输入 0/64/128/192/255 上分别调整输出，先主曲线，再 R/G/B；HSL 八色区软过渡，色轮按阴影、中间调、高光着色。拖动松手提交一次历史。处理顺序：基础 → 曲线 → HSL → 分级 → 创意 LUT。分组重置不影响其他组。

LUT 区的「预览管理」打开独立窗口。添加多个 .cube 或一个目录（不递归，最多 48 个），基于当前帧、当前调整与 LUT 强度生成小图；点击应用，× 仅从列表移除。选择无 LUT 可关闭效果。未读取成功的文件不可应用。

- Ctrl+O 打开图片，Ctrl+Shift+O 打开目录，←/→ 翻图，滚轮缩放，拖动平移，1 原始尺寸，F 适应，Tab 专注，F11 全屏。E 切换显影，C 对比原片。调节滑杆松手提交，双击数值重置。Ctrl+Z/Y 撤销重做。
- 从评级、预设和历史开始。RGB 直方图基于当前渲染图。色温为相对值，不是 RAW 色温。支持 2–65 阶红通道变化最快的 .cube；LUT 引用原路径，移动后须重新选择。预设替换整组参数，撤销可恢复。
- 评级、参数与最多 60 步撤销历史自动写入当前用户本机的 %LOCALAPPDATA%/Prism10/Studio/recipes-v6.sqlite。首次使用 v6 时从已有 v5、v4、v3、v2 或 v1 复制旧记录，之后两个版本分别保存。以绝对路径、文件大小和修改时间识别照片；移动或替换后不自动迁移。未保存时是内存草稿，关闭前请导出。
- Ctrl+S 导出当前帧或照片的 PNG/JPEG；JPEG 透明区合成白底。导出使用独立解码器，切图不影响已提交的导出。对比时仍导出调色结果。不会自动改动原片，请另选文件名以免覆盖其他照片。

## BigScreen · 演示工作区

- 打开文件夹，G 切图库，F11 全屏，Tab 显隐控制，Esc 返回。适应状态横滑切图；放大后拖动平移。可用触控捏合、双击或滚轮缩放。真实多点触摸仍需现场验证。
- 画笔、荧光笔、箭头、矩形、整笔擦、激光指示；擦除、清空和载入均可撤销。窄屏看「笔色 / 存取」。笔迹按文件和帧保留在本次会话中，退出前请选择「保存标注」。下次打开同名、同尺寸、相同帧号的图片，用「载入标注」恢复 .prism.json。该文件只含矢量数据。另用合成导出按钮可另存原图尺寸的 PNG/JPEG，动图导出当前帧，原片不覆盖。新增直线、椭圆工具。黑板和白板供临时书写，笔迹不与照片混合。轮播可切换 3/5/10/15/30 秒。媒体播放与文件轮播分开；空格优先停止正在进行的轮播。
- 大屏版不读取 Studio 草稿。需要展示调色结果时请在 Studio 导出副本，再打开副本目录。

## 共用与限制

GIF、WebP、APNG 播放，P 播放/暂停，逗号/句号逐帧，时间轴选帧。MPO、多页 TIFF 默认主图。普通图片保留原 8 位工作流，RAW 走独立 16 位路径。缩略图不代表显影结果。当前不含完整显示器 ICC 管理、元数据保留保证、局部蒙版、全参数批同步或旧版插件。大图完整解码需要足够内存。请保留原片。

## 开发与验证

使用 Windows x64 和 Python 3.12，进入源码 ZIP 解压后的 `Prism101/`（仓库中为 `studio10/`）。在独立虚拟环境运行以下命令；先构建两款便携程序，确认输出后再生成安装包。

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -v
python check_stable.py
python check_stockmotion.py --demo  # 交互 1、3、7、8
python check_drawer.py --demo  # 交互 4、5、6
python test_settings.py  # 交互 2、设置与编码
python check_session.py  # 可追加测试人像路径
python check_cropui.py
python check_boards.py
python check_release.py
python check_gui.py
python check_stage.py
python check_lab.py
python check_touch.py
python check_next.py
python check_raw.py  # 也可以在命令后指定相机原片路径
python main.py
python main.py --bigscreen
python build.py Studio
python build.py BigScreen
python build_setup.py
```

构建输出在上层 `Release101/`，包括两款便携 EXE 和 `Prism-10.0.1-Setup-x64.exe`。项目沿用 MIT 许可，依赖各自遵循其许可。Qt / PySide6 / Shiboken 6.9.3 动态组件源码及许可：https://download.qt.io/archive/qt/6.9/6.9.3/ 、https://download.qt.io/official_releases/QtForPython/ 、https://www.gnu.org/licenses/lgpl-3.0.html 。可替换兼容版本后重新构建。Pillow https://python-pillow.org/ 。
