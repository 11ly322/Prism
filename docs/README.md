<div align="center">

<img src="Prism.png" width="96" alt="Prism">

# Prism 10.0.0

**Studio 数字暗房 · BigScreen 大屏演示**

<sub>Windows x64 · 独立便携程序 · 本地处理</sub>

[![CI](https://github.com/11ly322/Prism/actions/workflows/ci.yml/badge.svg)](https://github.com/11ly322/Prism/actions/workflows/ci.yml)
[![Pages](https://github.com/11ly322/Prism/actions/workflows/pages.yml/badge.svg)](https://github.com/11ly322/Prism/actions/workflows/pages.yml)

</div>

<div align="center">

![version](https://img.shields.io/badge/version-10.0.0-b54435?style=flat-square)
![platform](https://img.shields.io/badge/platform-Windows%20x64-2b2f36?style=flat-square)
![python](https://img.shields.io/badge/python-3.12-3776ab?style=flat-square&logo=python&logoColor=white)
![license](https://img.shields.io/badge/license-MIT-3ddc84?style=flat-square)

</div>

## Prism 10.0.0 正式版

[下载 Studio · EXE](https://github.com/11ly322/Prism/releases/download/v10.0.0/Prism-10.0.0-Studio-x64.exe) · [下载 BigScreen · EXE](https://github.com/11ly322/Prism/releases/download/v10.0.0/Prism-10.0.0-BigScreen-x64.exe) · [双端源码 · ZIP](https://github.com/11ly322/Prism/releases/download/v10.0.0/Prism-10.0.0-source.zip) · [SHA-256](https://github.com/11ly322/Prism/releases/download/v10.0.0/SHA256SUMS.txt)

[发行说明](https://github.com/11ly322/Prism/releases/tag/v10.0.0) · [中文官网](https://11ly322.github.io/Prism/?lang=zh) · [English](https://11ly322.github.io/Prism/en/) · [日本語](https://11ly322.github.io/Prism/ja/) · [构建与使用](https://github.com/11ly322/Prism/tree/main/studio10)

**Studio**：按 `R` 裁切，`E` 进入显影，按裁切范围自动测光。离线 AI 检测人脸，可分别调整磨皮、瑕疵、肤色、眼下、柔光和纹理。用 `Shift + F` 比较 24 款原创胶片风格，`Ctrl + S` 导出当前照片或选中帧，记住 JPEG 画质与保存位置。RAW 可导出 16 位 TIFF。

**BigScreen**：双指缩放与平移，给照片或暂停帧添加标注。黑板与白板各支持 64 页，`Ctrl + N` 新建一页，`Ctrl + S` 导出当前画板。画板是会话临时数据，退出前请逐页保存。

**设置与动效**：两款应用分别记住格式、JPEG 画质、PNG 压缩、长边上限、保存位置和文件名后缀。Studio 可按压胶片盒、展开包装详情，或拉起光线分布面板并滑动查看亮度区间。可在设置中关闭动效。

两款应用均为 Windows x64 未签名便携版，可以和经典版并存。请先核对校验值。RAW 机型与压缩格式支持依赖 LibRaw。应用使用 Qt Quick，源码包内附依赖清单、模型及许可说明。

---

## Prism 9.16.1 经典版

[旧版发布与下载](https://github.com/11ly322/Prism/releases/tag/v9.16.1) · [经典版帮助](https://11ly322.github.io/Prism/?lang=zh#classic)

以下为 9.16.1 版本文档，含旧版插件、独立查看器、安装包及 macOS / Linux 源码预览说明，不适用于上面的 Prism 10。

> **MIT 协议开源**，见 [LICENSE](https://github.com/11ly322/Prism/blob/main/LICENSE)。插件请只安装你信任的：它们以完整权限运行（[说明](https://github.com/11ly322/Prism/blob/main/docs/plugin-api.md)）。
>
> **插件文档（三语）**：
> 指南 [中文](https://github.com/11ly322/Prism/blob/main/plugins/README.md) · [English](https://github.com/11ly322/Prism/blob/main/plugins/README.en.md) · [日本語](https://github.com/11ly322/Prism/blob/main/plugins/README.ja.md)；
> API [中文](https://github.com/11ly322/Prism/blob/main/docs/plugin-api.md) · [English](https://github.com/11ly322/Prism/blob/main/docs/plugin-api.en.md) · [日本語](https://github.com/11ly322/Prism/blob/main/docs/plugin-api.ja.md)。

---

## 这是什么

> 一个不啰嗦的看图工具：双击就开，左右键翻页，要调色也够用。
> 只用 Python + Pillow + Tkinter，没有 Electron、没有浏览器内核。

Prism 服务两种场景 ——

| 场景 | 你会用到 |
| :--- | :--- |
| **只想快点看图** | 双击打开、滚轮缩放、左右翻页、胶片条、网格浏览。4000 万像素照片半秒出图——按可见区域渲染，不算看不见的像素 |
| **想做点正经调色** | 曝光对比、高光阴影、色调曲线、8 段 HSL、色调分离、径向与渐变滤镜。全程非破坏式，随时撤销回原图 |

取舍很明确：**不做图库、不做液化、不做 AI 抠图**。只把「看」和「调」做快做稳。

---

## 能力一览

| | |
| :--- | :--- |
| **格式** | JPEG · PNG · WebP · TIFF · BMP · GIF · ICO · 尼康 **NEF**（直开，无需 RAW 解码库）|
| **看图** | 缩放平移 · 旋转翻转 · 幻灯片 · 胶片条 · 网格 · 分屏对比原图 |
| **调色** | 基本面板 · 曲线 · HSL 八通道 · 色调分离 · 暗角 · 颗粒 · 水印 |
| **镜头/胶片/人像** | 径向畸变矫正 · 胶片模拟（柯达/富士/黑白/宝丽来）· 肤色柔化与提亮 |
| **局部** | 径向滤镜 · 渐变滤镜 · 主体/高对比自动选区 |
| **插件** | 一个 .py 即插件，**自带 12 个**，内置模板一键生成；可从网址安装 |
| **一致性** | 预览与导出走同一套渲染管，实测平均逐像素差 **0.000** |
| **色彩管理** | 读 ICC 转 sRGB 预览，导出写入 sRGB profile；Display P3 / AdobeRGB 不再被当 sRGB；可选 ICC 软打样 |
| **默认应用** | 安装器注册默认应用候选；安装完成页「一键设为默认」登记全部支持格式，Windows 10 确认一次，Windows 11 按格式确认；完整版/看图版/大屏版各自独立 |
| **拖入打开** | 图片或文件夹拖到窗口主要区域；多文件按文件打开，文件夹自动载入第一张 |
| **Windows 10** | 先显示窗口再加载拖放；tkdnd 加载失败只关拖放、不拖垮启动；窗口按工作区收缩，1366×768 与 125%/150% 缩放不裁底部按钮 |
| **主题** | 10 套配色：深色 / 浅色 / 高对比 / 炭橙 / 深海 / 森林 / 玫瑰 / 极夜 / 霓虹 / 暖纸；另有 2px 高对比描边开关，可叠加在任意主题上 |
| **动效与反馈** | 悬停渐变、按压回弹、点击涟漪和状态过渡都可一键关闭；设置里的开关本身也带缓动；关闭后立即响应、不做动画 |
| **右侧栏** | 六个分类标签（调整/颜色/细节/效果/预设/工具）；直方图与底栏固定，工具与历史独立分类，面板默认 260px 可拖宽 |
| **大屏版** | 纯看图 · 底部大按钮 · 双指缩放 · 三档画笔 · 区域橡皮 · 无快捷键 · 无调色面板，装完即用，适合展陈/会议室大屏 |

---

## 下载经典版 9.16.1

| 平台 | 文件 | 说明 |
| :--- | :--- | :--- |
| Windows | `Prism-Setup-9.16.1.exe` | 安装包 · 含修图面板与插件 · 40.7 MB |
| Windows | `Prism-Viewer-9.16.1.zip` | 纯看图版 · 便携免安装 · 30.6 MB |
| Windows | `Prism-BigScreen-Setup-9.16.1.exe` | **大屏版**安装包 · 底栏大按钮 · 双指缩放 · 画笔标注 · 无快捷键 |
| Windows | `Prism-BigScreen-9.16.1.zip` | 大屏版 · 便携免安装 |
| macOS | `Prism-macOS-9.16.1.zip` | 源码运行 · 需 Python 3 + Pillow + tkinterdnd2 · 256 KB |
| Linux | `Prism-Linux-9.16.1.zip` | 源码运行 · 带 `.desktop` · 256 KB |

> **Windows 10 打不开？** 先试 `Prism-Viewer-*.zip` 便携版：解压后直接运行 `PrismViewer.exe`。
> 仍然没有窗口时，在命令行运行 `Prism.exe --safe-mode`（跳过拖放）并把
> `%TEMP%\prism_boot.log` 发到 Issue；安装包无反应时同样可先用便携版。

<div align="center">

**官网 → <https://11ly322.github.io/Prism/>**

</div>

---

### 大屏 / 展陈版

同一份源码编出的第三个版本：`PrismBigScreen.exe`。

- 纯看图：没有修图面板、没有插件、没有调色功能。
- 工具栏在**底部**，大按钮、适合触摸/远距离操作。
- **双指缩放**：触控板双指捏合（Windows/Linux 为 Ctrl+滚轮）以指针为中心缩放；
  macOS 支持触控板原生捏合。单指拖动平移，Shift+滚轮水平移动。
- **画笔标注**：底栏「画笔」进入标注，画布底部横向工具条提供 6 色、4/10/20 三档
  粗细、区域橡皮、撤销、清空；笔迹跟随图片缩放/平移，换图自动清空。橡皮按圆形区域
  擦除并显示擦除圆环，一次拖动只占一个撤销点。
- **没有键盘快捷键**；打开、翻页、缩放、旋转、幻灯片、网格、全屏、退出全部点按钮。
- 启动按工作区填满屏幕，底栏不会越界；全屏由底栏「全屏」按钮切换，再点一次退出。
- 与完整版一样提供自解压 exe 安装器（可选安装目录/开始菜单/桌面快捷方式）。

## 运行

```bash
# Windows  —— 双击安装包，装完从开始菜单或桌面启动

# macOS    —— 源码包，不是编译好的 .app
./启动\ Prism.command

# Linux
chmod +x prism.sh
./prism.sh 照片.jpg
```

依赖只有 **Python 3 + Pillow**（Linux 另需 `python3-tk`）；拖入打开额外需要
`tkinterdnd2`（Windows 安装包已内置）：

```powershell
python -m pip install tkinterdnd2
```

## 拖入打开

把一张图片、多张图片或一个文件夹直接拖进 Prism 窗口即可打开，不需要先点「打开」。

- 拖到图片区、工具栏、右侧面板、状态栏都可以，整个窗口都是落点。
- 多文件以第一张所在目录建立浏览序列；文件夹自动打开其中第一张图片。
- 文件名含空格、中文或括号也能识别。
- 拖动悬停时状态栏会提示「松开以打开文件」。
- 没装 `tkinterdnd2` 时功能自动隐藏；安装后无需额外设置。

---

## 人像美化

> 纯算法实现，**不依赖任何模型文件**、不联网、不上传照片。
> 50 轮质量台架迭代重写了肤色蒙版、磨皮、祛斑、眼周、嘴部与瘦脸路径。

### 怎么找到它

工具栏「工具 → 人像美化…」；或按 `E` 打开面板，在「调整」分类中展开「人像美化」。
面板顶部常驻一行状态，会告诉你当前情况：

```
人像美化：检出 1 张脸 · 磨皮42 祛斑40 瘦脸8
人像美化：本图不适用（黑白照片）
```

**按住 `B`** 可以临时关闭美颜看效果对比，松开恢复。

### 50 轮重写后的主要变化

- **肤色蒙版**：YCbCr 肤色区间之外，再加 HSV 饱和度下限与 `Cr-Cb` 色度差；
  深棕头发、木纹和低饱和天空不再被当成皮肤。
- **人脸框**：连通域仍保留，但按列密度与逐行宽度切掉肩膀、脖子和背景；
  脸框只包住脸部主瓣，不再把整块上半身当成一张脸。
- **磨皮**：三段频率分离。保留大尺度脸型光影，只压中频色块，毛孔高频按强度回加；
  旧版“把更模糊的低频加回去”的写法已删除。
- **祛斑**：DoG 只找小尺度暗点，另用 Cr 局部升高找红痘印；斑点做面积过滤与肤色腐蚀，
  修补背景只从肤色像素采样，靠近脸缘也不会吸进背景色。
- **眼周 / 嘴部**：眼睛改用左右对称暗区定位，眼下只提亮比周围暗的窄带；
  嘴唇和牙齿按嘴部自身的红绿差分布取阈值，不再用固定矩形。
- **提亮 / 去油光 / 冷暖 / 柔光**：提亮走亮度曲线并保护高光；去油光只压局部高光；
  冷暖在 YCbCr 上偏移，柔光只让高光泛开。
- **瘦脸 / 大眼**：瘦脸从颧骨下方开始，不挤眼睛；变形蒙版用肤色支撑，背景不跟着弯。

### 主要效果

| 效果 | 范围 | 原理 |
| :--- | :--- | :--- |
| 肤色柔化（磨皮）| 0–100 | 三段频率分离：保留脸型光影，压中频色块，回加毛孔细节 |
| 磨皮范围 | 0–100 | 低频半径，越大越均匀 |
| 肤色提亮 | 0–100 | 亮度曲线提亮暗部，高光区自动减量 |
| 肤色均匀 | 0–100 | 只均匀 Cb/Cr 色度，亮度细节不动 |
| 祛斑 / 痘印 | 0–100 | DoG 暗点 + Cr 红点，小面积过滤后从肤色邻域修补 |
| 斑点大小 | 2–15 | 暗点检测尺度与修补半径 |
| 眼周提亮 | 0–100 | 眼下暗部提亮并压蓝，正常肤色不跟着变白 |
| 牙齿美白 | 0–100 | 嘴部内「亮、低饱和、低红绿差」的像素去黄提亮 |
| 唇色增强 | 0–100 | 嘴部自适应红绿差阈值，提升饱和与红调 |
| 瘦脸 | 0–100 | 颧骨下方向中线挤压，眼睛区域不动 |
| 大眼 | 0–100 | 对称眼位定位后局部放大，半径与幅度都做了收敛 |

去油光、肤色冷暖、柔光、分区强度都收在同一个「人像美化」分区里。
分区强度现在是额头 / 双眼 / 两颊 / 下巴的椭圆权重，不再是四条硬横带。

### 一键预设

| 预设 | 磨皮 | 祛斑 | 眼周 | 牙齿 | 瘦脸 | 大眼 | 与原图差 |
| :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: |
| 素颜 | 0 | 0 | 0 | 0 | 0 | 0 | 0.00 |
| 自然 | 24 | 20 | 0 | 10 | 0 | 0 | 约 0.19 |
| 人像 | 42 | 40 | 28 | 28 | 8 | 8 | 约 0.52 |
| 网红 | 65 | 60 | 48 | 52 | 25 | 22 | 约 1.19 |

预设只改美颜参数，不碰曲线 / HSL / 胶片 / 畸变。

### 图片信息

`文件 → 图片信息`，或直接按 `I`。窗口显示尺寸、格式、文件大小、路径和 EXIF，支持一键复制。

### 它怎么找到脸

没有五官关键点模型，用三层近似：

1. **肤色蒙版**：YCbCr 的 Cb 72–132、Cr 130–181，加 `Cr-Cb ≥ 14`、HSV 饱和度 ≥ 26、
   亮度 34–249；先降到半分辨率算，再双线性放大。
2. **连通域 + 主瓣切分**：降采样到 160px 宽做标记；先按列肤色密度找脸部主列，
   再逐行看宽度，肩膀突然变宽、下巴后突然变窄就结束。最多保留 4 张脸。
3. **对称眼位**：在脸中段找左右对称的局部暗区，间距限制在脸宽的 0.28–0.55，
   眼位再用于眼下蒙版、大眼和分区权重。

### 边界与保护

- 所有磨皮 / 提亮 / 均匀只作用在「肤色 ∩ 人脸椭圆」内；背景、衣服、手臂保持原样。
- 没有检出脸时，脸专属效果（眼周、嘴部、瘦脸、大眼）直接跳过，只保留全肤色可做的保边磨皮。
- 图小于 32px、像素不足 4096、长宽比超过 8:1、肤色占比低于 0.2%、黑白照片都会跳过。
- 变形只覆盖人脸内圈与真实肤色支撑区域，背景不会被瘦脸拖弯。

### 已知局限

- 没有五官关键点，侧脸、低头、强遮挡时效果会减弱甚至跳过（**宁可不动，不乱涂**）
- 极端逆光下，肤色蒙版可能只覆盖受光半边脸
- 导出 12MP 全尺寸时美颜约需 6.2 秒（预览只算可见区域，不受影响）
- 低档磨皮刻意做得很轻，方便与其它效果叠加

完整 50 轮记录：[design/beauty-50rounds.md](https://github.com/11ly322/Prism/blob/main/design/beauty-50rounds.md)

### 回归测试

```
python tools/beautycheck.py     # 覆盖 50 轮迭代的材质、斑点、边界、预设与预览一致性
python tools/beautybench.py     # 四肤色 / 低光 / 12MP 质量台架（可 --json / --save）
python tools/plugincheck.py     # 6 项，插件异步路径
```

---

## 插件接口（api 2）

插件就是一个 .py 文件，放在插件目录里，重启 Prism 后出现在「工具 → 插件…」。
目录位置：与 Prism_settings.json 同层（源码运行时是 src/plugins）。

### 契约

~~~python
PLUGIN = {"id": "bw", "name": "黑白", "version": "2.0", "api": 2,
          "author": "Prism"}

PARAMS = [
    {"key": "contrast", "label": "对比增强", "min": 0, "max": 100,
     "default": 20, "step": 5},
]

def run(img, **params):
    from PIL import ImageEnhance
    out = img.convert("L").convert("RGB")
    k = float(params.get("contrast", 20)) / 100.0
    return ImageEnhance.Contrast(out).enhance(1.0 + 0.6 * k)
~~~

| 要点 | 说明 |
| :--- | :--- |
| 签名 | run(img, **params)，返回新的 PIL.Image；**不要原地改 img** |
| 参数 | params 的键就是 PARAMS 的 key，类型已转好（数值 float / 下拉 str / 开关 bool）|
| 控件 | slider（min/max/default/step）· select（options/default）· checkbox（default）· text（default 为字符串）；旧的 range/choice/bool 写法仍兼容 |
| 图像 | 交互预览拿到的是**代理图**（长边 ≤2048），点保存时按**原分辨率**重算；插件内仍建议用 _utils.preview_then_export 自行降采样 |
| 异常 | 直接抛，loader 会捕获、写 logs/plugins.log 并回退原图，主程序不退出 |
| 禁用 | 把 xxx.py 改名 xxx.py.disabled；改回来即启用 |
| 热重载 | **有**。保存后约 1.5 秒自动重载；插件窗口也有「重载插件」按钮 |

api 必须是 2（旧的 1 仍能加载）。版本更高的插件会被跳过并在插件窗口提示，
不会崩溃，也不会静默失败。完整字段与约束见 [docs/plugin-api.md](https://github.com/11ly322/Prism/blob/main/docs/plugin-api.md)，
提交上游见 [CONTRIBUTING.md](https://github.com/11ly322/Prism/blob/main/CONTRIBUTING.md)。

### 自带的 12 个插件

| id | 名称 | 参数 | 适用场景 |
| :--- | :--- | :--- | :--- |
| pixelate | 像素化 | 方块大小 · 取样方式 · 画方块边 | 马赛克、像素风头像 |
| sepia | 复古胶片 | 褐色强度 · 对比度 · 暗角 | 做旧、胶片感 |
| avatar | 圆形头像 | 输出边长 · 留白比例 · 背景 | 社交平台圆形头像 |
| border | 白边框 | 边框宽度 · 颜色 · 内侧细线 | 拍立得式白边 |
| sharpen | 锐化 | 半径 · 强度 · 阈值 | 收尾锐化 |
| bw | 黑白 | 对比增强 | 最简示例 |
| autolevel | 自动色阶 | 裁切比例 · 强度 | 灰蒙蒙的图快速拉正 |
| watermark | 加文字 | 署名 · 字号 · 边距 · 描边 | 右下角署名 |
| crop169 | 16:9 裁剪 | 目标比例 · 对齐 | 视频封面、PPT 配图 |
| god-rays | 丁达尔光 | 取光门槛 · 光束长度 · 角度 · 强度 | 逆光、树林光束 |
| tilt-shift | 移轴微缩 | 清晰带 · 虚化 · 饱和 · 位置 | 微缩模型效果 |
| glitch | 故障艺术 | 通道错位 · 切片 · 随机种子 · 扫描线 | 数字故障风 |

参数默认值以源码为准，逐个说明见 [plugins/README.md](https://github.com/11ly322/Prism/blob/main/plugins/README.md)；
模板见 [plugins/_template.py](https://github.com/11ly322/Prism/blob/main/plugins/_template.py)。

### 插件市场 / 从网址安装 / 参数记忆（9.6.0）

- 插件窗口 →「插件市场」：读官方清单 `plugins/index.json`（发布到网页），
  显示「未安装 / 已安装 / 可更新」，一键安装或更新；拉不到清单时用上次缓存，
  窗口里标明「离线缓存」。目前清单有 3 个：渐变减光、柔光、双色调。
- 市场支持搜索（id / 名称 / 说明 / 作者）；清单 id 与已装插件冲突时会标红并拒绝覆盖。
- 也可以「从网址安装…」：填 `.py` 的 http(s) 直链，可选填 SHA-256。
  下载后**只解析 AST、不执行代码**，先确认再写盘；单文件上限 2 MB。
  安装 id 只允许小写字母数字与 `-` `_`，且不能以 `_` 开头（本地手放插件不受限）。
- 插件自己的 `name` / `description` / `PARAMS.label` 可写 `{zh,en,ja}`，
  内置 12 个与清单 3 个已全部三语；`options` 可写 `{value,label}`，界面显示 label、
  传给 `run()` 的仍是 value。
- 清单与 README 索引共用一份数据：`tools/make_plugin_index.py` 从
  `plugins/index.json` + 插件源码生成三语表格，`--check` 接进发布门禁。
- 三语文档同时生成排版版 HTML：`docs/plugin-guide*.html`、`docs/plugin-api*.html`。
- 每个插件的参数按 `PLUGIN.id` 自动记住，重启后仍在；「恢复默认」会清空记忆。

### 调试

- 启动参数 --plugin-dev：日志记录每个插件的加载/执行耗时，界面提示「插件 X 执行耗时 Nms」，异常时提示插件名 + 异常类型 + 首行。
- 日志格式：[时间] plugin=<id> api=<n> <load|run> failed: <类型>: <首行>，写在 logs/plugins.log。
- 插件可声明 network / writes_files 两个能力字段，插件窗口会显示出来。

### 安全声明

插件以 **完整权限** 运行，没有沙箱。它能做 Pillow 能做的任何事，包括读写文件。
请只安装你信任的插件 —— 这条声明不会为了插件生态而弱化。

---

### 内存估算口径

单张图的内存估算（`ImageDoc.mem_bytes()`）= 解码后像素字节 +
**文件本身的字节数**。8.3.6 起非 RAW 不再把整个文件读进内存，
文件大小改由 `file_bytes`（os.path.getsize）记录，所以估算值不变，
但**常驻内存少了一整份文件**（40MP JPEG 可省 18~30MB）。

### bench 测试图

`tools/bench.py` 默认生成一张「低频块 + 高频噪声」的真实感 4000 万像素图（约 18MB）。
早期用纯色图（0.6MB、解码 30ms），解码与内存类优化在基准里体现不出来，已废弃。

## 外观与排版

界面在 8.5 系列做了一轮系统性整理，目标是「看起来不糙」，而不是换皮：

- **设计令牌**：间距统一为 4 的倍数（`SPACE_XXS`…`SPACE_3XL`），
  字号为 11 / 12 / 13 / 15 / 18 五档（`FONT_XS`…`FONT_XL`），
  圆角半径 `RADIUS_SM/MD/LG`。散落的魔法数字收敛到文件头部。
- **层级靠明度**：面板底 `#141414`、分区卡片 `#1c1c1c`，
  用明度差和 6px 外距分层，不用边框也不用色块。
- **圆角按钮**：`_QpeRoundButton` 是 Canvas 自绘控件（平滑多边形画圆角矩形），
  带 normal / hover / disabled 三态。面板 70 余处按钮与工具栏按钮统一使用。
- **对齐**：分区标题与滑杆内容对齐到同一列（实测差 1px），
  数值固定 6 字符宽，右边缘成一列。
- **开关有状态**：工具栏「面板」按钮在侧栏打开时高亮，不再看不出开/关。
- **插件列表两列**：12 个插件按两列卡片排布，信息密度与可读性平衡。
- **面板可拖宽**（9.8.0）：拖右栏左缘调宽度，双击恢复默认，宽度自动记住。
- **专注模式**（9.8.0）：按 Tab 收起工具条、状态栏和右侧面板，只留画布；
  再按 Tab 恢复，适合暗房式看图。
- **设置重排**（9.8.0）：语言 / 主题 / 性能 / 提示 / 配置分组，性能档位与低内存
  不再藏在命令行。
- **最近打开**（9.10.0）：文件菜单保留最近 10 张图，一键重开或清空；
  启动时默认中文不再做一遍无意义的全界面翻译，首屏更快。
- **批量导出异步**（9.11.1）：解码、渲染、保存都走后台线程（渲染用独立副本，
  不共享界面状态），主线程只更新进度；全分辨率载入显示已用时间，可 Esc 取消。
- **面板懒构建**（9.12.0）：面板默认隐藏，启动不构建；第一次打开才建，
  启动中位从 1.70 s 降到 **1.08 s**（numpy 也改成按需加载）。

改造前后的截图存放在 `design/before/` 与 `design/after/`。

## 性能基准

测试机：**AMD Ryzen 7 H 255（Radeon 780M）· 19.8 GB RAM · Windows 11 26200 · Python 3.12.14**。
数字用 python tools/bench.py 可复现，同一台机器连跑三次取中位数。

| 项目 | 8.3.0 | 8.3.1 | 8.3.2 / 9.3.0 |
| :--- | ---: | ---: | ---: |
| 启动到可交互 | 1677 ms | 1583 ms | **1530 ms** |
| **4000 万像素首帧** | 759 ms | 777 ms | **223~425 ms（< 1 秒）**，真实 18MB 图、3 轮标准差 2~30 ms |
| 滑杆预览延迟 | 77 ms | 80 ms | **77 ms** |
| 代理图生成（主线程）| 183 ms | 189 ms | **1 ms** |
| 内存（当前 / 峰值）| 154 / 241 MB | 155 / 242 MB | **179 / 211 MB** |
| 胶片条缩略图缓存 | 无上限 | 24 张 LRU | 24 张 LRU |

| 2 核限流 · proxy 3400（5 轮）| — | — | 首帧 1677±123 ms · 滑杆 267±29 ms · 峰值 227 MB |
| 2 核限流 · proxy 2800（5 轮）| — | — | 首帧 1782±125 ms · 滑杆 229±29 ms · 峰值 206 MB |

**代理上限 A/B 结论（2 核绑定、5 轮、标准差已标注）**：2800 与 3400 在首帧与滑杆上
**没有显著差异**（区间重叠），唯一可复现的收益是内存峰值 227 → 206 MB（−9%）。
因此**不调整默认值 3400**；内存吃紧的用户用 `--low-mem`（2048）或 `--proxy 2048`。
别拿「更小代理一定更快」当结论 —— 实测否掉了。


数据由 python tools/bench.py --repeat 3 取得，三轮取中位数，每轮独立子进程
（同进程连跑会让 Tk 资源累积、内存虚高 60% 以上）。


代理图长边可用 --proxy N 调整（512~6000），优先级 --proxy > --low-mem(2048) > 默认 3400；
预览、插件代理与 plugins/_utils.preview_then_export 共用同一套上限。

解码路径（同一台机器，tools/bench.py 实测）：

| 路径 | 耗时 | 输出 | Mpx/s |
| :--- | ---: | ---: | ---: |
| open + draft 到 1600 + load | 24 ms | 2000×1250 | 105 |
| open + 全量 load | 105 ms | 8000×5000 | 382 |
| reduce(4) + resize 1600 | 94 ms | 1600×1000 | 17 |
| 单步 resize 1600 | 409 ms | 1600×1000 | 3.9 |

原始数据见 tools/bench-results.json（含机器配置与版本号，可追加多轮对比）。

### 低内存模式

菜单「视图 → 低内存模式」、设置 → 性能，或命令行 --low-mem。开启后：

- 代理图长边从 3400 降到 **2048**（内存与缩放耗时都下降）
- 瓦片缓存从 3 张减到 2 张
- 参数保存在 Prism_settings.json


> **关于「首帧 < 1 秒」**：8.3.8 起这条重新成立，且有真实数据支撑 ——
> 两段式加载（大图先出 2000x1250 预览）实测 223 ms、标准差 2 ms；
> 单段解码 425 ms。两者都 < 1 秒；前者更快但有「糊→清晰」的跳变，
> 当前版本按用户反馈选择单段（无跳变）。

### 性能档位

设置 → 性能里直接选（立即生效、自动记住）；也仍支持启动参数 `--perf-profile`：

| 档位 | 首帧 | 拖动 | 适合 |
| :--- | ---: | ---: | :--- |
| **fast-slider**（默认） | 632 ms | **75 ms** | 边看边调，最常用 |
| fast-first | **346 ms** | 181 ms | 只想快速翻图 |
| auto | 346~632 ms | 75~181 ms | 让程序按图大小自己选 |

（实测数据：真实 18MB / 4000 万像素、2 核限制、3 轮中位。）

命令行显式传 `--perf-profile` 时以命令行为准，不会被设置文件覆盖。

后缀可强制 PhotoImage 更新方式：`--perf-profile fast-first-new`、
`--perf-profile fast-slider-paste`。不加后缀时按核数自动（≤4 核用 paste）。

配套参数：

- `--proxy N`：代理图长边（默认 3400，低内存 2048）
- `--low-mem`：低内存模式
- `PRISM_DEBUG_DECODE=1`：把每次解码的请求尺寸与实际解出尺寸写进 logs/plugins.log

### 全分辨率（9.8.0）

- 超过 **5000 万像素**的图默认按代理尺寸打开，避免一开图就吃几百 MB。
- 状态栏会出现「全分辨率」按钮，也可以按 **F5** 或「视图 → 载入全分辨率」。
- 本版修复：以前只有「自动降档」标记才允许取回，画布 draft 降档的图会被
  误报「已经是全分辨率」；现在只要当前不是原尺寸就能取回。
- 放大到 **1:1** 时也会自动在后台取回原图；取回后按钮自动消失。
- 批量导出始终读原图，不会把代理尺寸写进成品。

### 代理图与导出

**调色预览走代理图，导出走原图。** 预览时按屏幕可见区域与代理分辨率计算，
所以拖滑杆只要几十毫秒；保存/导出时用原始分辨率从头算一遍，
美颜、细节、暗角、水印都是全质量的。两者用同一套算法与参数，
不会出现「预览好看、导出不一样」（tools/beautycheck.py 里有逐像素校验）。

---

### 源码结构

- `src/Prism.pyw`：主程序（界面、渲染、插件、批处理）。
- `src/lang_data.py`：三语词典与帮助文本（13.8k → 12.3k 行的拆分）。
- `tools/`：回归、发版、文档生成；`tools/runall.py --fast` 一条命令跑完 13 套。

## 开发

```
src/Prism.pyw          主程序（单文件）
src/installer.pyw      自解压安装器
plugins/               自带插件
docs/                  GitHub Pages 站点
make_release.ps1       构建 Windows 安装包
make_platforms.py      构建看图版 + macOS + Linux 包
```

**发版约定**：每次更新必须同步全部四个平台包 —— `make_release.ps1` 结束时会自动调用 `make_platforms.py`，并删除旧版本文件。

---

## 已知情况

> 下载区正下方也有三行摘要：未签名 / 全屏为兼容模式 / macOS 与 Linux 为源码预览。

- macOS 与 Linux 版本为**源码运行包**，只在 Windows 上验证过，界面细节可能有差异。
- 安装包未做代码签名，Windows SmartScreen 可能提示「未知发布者」。
- 「打开所在文件夹」依赖 Windows 的 `os.startfile`，在 macOS / Linux 上无动作。
- **全屏功能已于 9.3.0 移除**（F11 全屏存在显示不全的问题，权衡后直接去掉）。
