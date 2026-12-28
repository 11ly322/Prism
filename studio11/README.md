# Prism 11 Studio / BigScreen · 11.0.0

**Studio 数字暗房 · BigScreen 大屏演示 · Windows x64**

正式版（11.0.0）。界面基线、配色、单文件夹安装与桌面动效已完成；使用 Prism 11 原版石墨 / 钛银两套色板。

## 界面入口

Studio 一级导航：**工作台 / 图库 / 调整 / 胶片**，右侧是全局「导出」「设置」；**工具**打开按任务分组的右侧抽屉。

BigScreen 一级导航：**工作台 / 展示 / 画板**，顶部保留一条主栏，底部只保留当前画面的上下文工具；「工具」打开选片评审与系统中心。

- **工作台**：冷启动默认页。左侧当前照片或画板、文件名、编辑库状态与主要动作；右侧下一步和最近文件/文件夹。从资源管理器打开照片后直接进入调整。
- **图库**：当前目录文件列表与胶片条；完整目录、筛选与虚拟副本通过「工具 → 图库与选片」进入右侧停靠面板。
- **调整**：光线、白平衡、色彩、曲线、HSL、色轮、裁切、LUT、人像检查器。LUT 浏览器已改为右侧抽屉。
- **胶片**：24 款胶片、24 盒 Carton 详情、试片、分割对比、配方与批量。胶片盒详情和 3D 外观在右侧抽屉查看；去掉卡片倾斜、弹入交错和放大弹簧图标。
- **导出 / 设置**：统一使用右侧 `ExportDrawer.qml`；导出设置与主题/动效/数据目录集中在同一面板的两个视图。
- **工具抽屉**：`Workspaces.qml` 改为按任务分组的单列右抽屉；高级工具以无标题栏的右侧面板停靠到主窗口，不再作为散落窗口。

旧快捷键继续有效：`E` 调整、`Shift+F` 胶片、`R` 裁切、`C` 原片对比、`J` 剪切警告、`H` 光线分析、`Ctrl+,` 设置、`Ctrl+S` 导出；F2–F12 继续映射到对应工具。导出与设置按钮改为通用 `UiButton` 与 token。

## 视觉系统

- 颜色唯一来源：`design/tokens.json`（OKLCH，值对应 Prism 11 原版石墨与钛银两套色板）。`python design/build_tokens.py` 生成 `LabPalette.qml`（QML 可用的 sRGB 值）和 `design/design-tokens.css`（官网/文档用）。QML 不能直接解析 CSS `oklch()`。
- 字体：Noto Sans SC、IBM Plex Sans、IBM Plex Mono，位于 `design/fonts/`（OFL）；`load_bundled_fonts()` 在启动时注册。中文界面字号通过 `typeSize(role, width)` 流体计算。
- 图标：Lucide 本地 SVG，`icons/dark`、`icons/silver` 两套（ISC）。没有 emoji 功能图标。
- 圆角：控件 8px、面板 10px、大视图 12px；无胶囊、无毛玻璃、无装饰投影。
- 动效：150–260ms 的颜色/透明度/必要位移，工作台两栏 300ms 错峰入场；无弹簧、回弹、3D 倾斜、光晕描边或循环闪烁。启动、抽屉、胶片详情、按钮按压和主题切换均可在 `studio.state.motion` 关闭后立即到位。参数和 24 项映射见 [`MOTION.md`](MOTION.md)。旧 `Welcome.qml`、`MotionExport.qml`、`MotionDrawer.qml`、`MotionGlow.qml`、`MotionChart.qml` 不再被新界面引用。
- 共享组件：`UiButton.qml`、`Chip.qml`、`StageKey.qml`、`Workbench.qml`、`ExportDrawer.qml`、`ScopeDrawer.qml`；Studio 与 BigScreen 共用。

## 单文件夹安装（11.0.0）

Setup 要求选择**非系统盘**上的独立文件夹（默认选第一个非 C 固定盘，如 `D:\Prism11`）。安装后：

```text
Prism11/
  Studio/                     onedir 应用、模型、字体、图标
  BigScreen/                  onedir 应用与运行时
  Data/Studio/                设置、recipes-v7.sqlite、预览/备份等
  Data/BigScreen/
  Data/Temp/
  Data/Cache/
  Licenses/
  Start Prism Studio.cmd
  Start Prism BigScreen.cmd
  Uninstall-Prism11.exe
  INSTALL.txt
```

- 不写注册表、`%LOCALAPPDATA%`、开始菜单、桌面快捷方式或默认应用关联。
- `portable.py` 在 frozen 模式下把安装根作为数据根；开发模式使用源码目录，可用 `PRISM_DATA_ROOT` 指向其他非系统盘目录。
- 启动早期将 `TMP/TEMP/TMPDIR`、`QML_DISK_CACHE_PATH` 与 `tempfile.tempdir` 指向 `Data/Temp`、`Data/Cache`。
- QSettings 使用根目录中的显式 INI 文件；测试传入的临时目录继续隔离。
- 升级只替换应用目录与启动器，保留 `Data`；失败会回滚已替换的应用目录。安装器从自身资源直接展开文件，不用系统临时目录解包。
- 卸载器默认保留 `Data`，可在确认框选择同时删除；静默 `/S`，附加 `/Purge` 删除数据。
- Windows 自带文件选择器可能更新系统「最近使用文件」；这是系统行为，不由 Prism 应用代码控制。应用数据和安装文件只在安装根目录内。

构建：

```bat
python design\build_tokens.py
python build.py Studio
python build.py BigScreen
python build_setup.py
```

输出在仓库上一级 `Release11UI/`：两个 onedir 应用、`Prism-11.0.0-Setup-x64.exe`、`Prism-11.0.0-Portable-x64.zip`。安装包与便携包未签名；发布前请核验 SHA-256。

静默安装示例：

```bat
Prism-11.0.0-Setup-x64.exe /S /Dir="D:\Prism11"
```

## 正式版功能与限制

保留：RAW/浮动管线、曝光、曲线、HSL、三色轮、LUT、裁切、自动曝光、YuNet 人像、节剖面修复、24 款胶片及 Carton、批量配方、图库与虚拟副本、专业显影/光学、局部蒙版、底片与印放、计算摄影/CNN/全景/焦点堆叠、批量交付、客户选片、联机与扩展、系统中心、BigScreen 触控/标注/64 页画板。

实现说明：

- 高级工具（图库与选片、专业显影、局部、底片、计算、交付、选片、联机、系统）使用 Prism 11 原有 QWidget 面板，但已从独立窗口改为停靠在主界面右侧的抽屉，并带统一标题与关闭按钮；内部仍是 QWidget 实现，不是 QML ListPageLayout 重写。
- 胶片详情已改为右侧 Drawer；LUT、导出、设置、光线分析也使用右侧 Drawer。
- 旧的 `Welcome.qml`、`MotionDrawer/Export/Glow/Chart.qml` 已删除。
- 已发布：GitHub [v11.0.0](https://github.com/11ly322/Prism/releases/tag/v11.0.0)，官网已同步为 [Prism 11](https://11ly322.github.io/Prism/)。

本目录及后续构建以 Prism11 为准。官方仓库中对应源码目录为 `studio11/`；Prism 10.0.1 保留在 `studio10/`，经典 9.16.1 保留在历史 tag。

## 许可

Prism MIT；字体 Noto Sans SC / IBM Plex 为 SIL OFL（`design/fonts/OFL-*.txt`）；Lucide 图标 ISC（`icons/LICENSE.lucide`）；LibRaw 与模型许可见 `LICENSE.LibRaw`、`RAW-LICENSE.txt`、`models11/`、`segment_models/`、`extensions11/`。
