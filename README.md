# 中文隐形水印工具 (Chinese Invisible Watermark)

**A local Chinese invisible watermark tool (TrustMark + LSB) that embeds and detects
watermarks in image files — no original image required.**

完全本地运行的隐形水印工具，支持中文内容、抗 JPEG 压缩、盲检测（无需原图）。

> ## ℹ️ 关于本项目
>
> 这是一个**个人兴趣项目**。现在 AI 发展得很快，我想借这个机会做一个小工具练练手，
> 一方面尝试一下"隐形水印"这个有意思的方向，另一方面也熟悉一下怎么用 AI 辅助开发，
> 方便以后自己做东西。
>
> 本项目**大部分代码是在 AI 的帮助下完成和调试的**，核心算法基于 [Adobe TrustMark](https://github.com/adobe/trustmark)。
> 代码已经过本地实测验证，但**未经过专业安全审计**，请自行评估后再用于正式/生产环境。
>
> 有问题可以提 [Issues](../../issues)，但因为这是个人兴趣项目，**不一定能及时回复或解决**，请见谅。

基于 [Adobe TrustMark](https://github.com/adobe/trustmark)（ICCV 2025）深度水印模型。
用途是为图片添加**人眼看不见的版权标记与溯源信息**；图片不上传任何服务器，全部处理在本机完成。

**关键词 / Keywords**：隐形水印 · 盲水印 · 数字水印 · 中文水印 ·
invisible watermark · blind watermark · digital watermarking · image provenance ·
copyright protection · TrustMark · LSB steganography

## 功能

| 模式 | 说明 | 容量 | 抗压缩 |
|---|---|---|---|
| **模式A · ID映射** | 图片存短ID，中文存本地库 | 中文不限量 | ✅ 抗JPEG/截图/缩放 |
| **纯数字 · 抗压缩** | 直接嵌数字（带魔数+校验） | 11 位 | ✅ 抗JPEG/缩放/裁剪/噪声/模糊 |
| **纯数字 · 大容量** | 直接嵌数字（带魔数+校验） | 20 位 | ✅ 抗JPEG/缩放 |
| **模式B · LSB文字** | 整段中文藏进像素 | 数万字 | ❌ 仅PNG无损 |

另外支持：**自动旋转校正**（0/90/180/270°）、**本地中文库管理**。

## 安装

需要 Python 3.10+。

```bash
# 1. 安装依赖（有 NVIDIA 显卡可用 GPU 版，速度快约2倍）
pip install -r requirements.txt

# 2. 启动
python scripts/watermark_gui_v2.py
```

浏览器会自动打开 http://127.0.0.1:7860

### 关于模型权重（重要）

TrustMark 的模型权重（约 62MB）**不在 PyPI 包里**，首次运行时会自动从 Adobe 官方服务器
（`https://cai-watermark.adobe.net`）下载，下载后缓存到本地，之后完全离线可用。

- 这次下载是**单向的**：只从 Adobe 下载模型文件，**你的图片不会上传**到任何地方
- 若需**绝对零联网**（隔离内网环境），请先在一台联网机器上完成首次运行，再把
  `site-packages/trustmark/models/` 整个目录拷贝到目标机器

## 使用说明

### 模式A（推荐用于版权保护）

1. 上传图片，输入中文内容（如"摄影师张三 版权所有 2026"）
2. 点"嵌入ID"，中文会存进本地数据库 `data/watermark.db`，图片里只嵌一个 6 位数字ID
3. 保存图片（PNG / JPEG 均可，水印抗 JPEG 压缩）
4. 别人盗用后，你上传他的图就能提取ID，查出原始中文

⚠️ 换机器时**必须带上 `data/watermark.db`**，否则解出ID也查不到中文。

### 纯数字模式

- **较短数字（如订单号、编号、手机号）** → 11 位以内建议用「抗压缩」模式，带 BCH 纠错，最稳
- **较长数字（18-19 位等）** → 用「大容量」模式，最多 20 位，实测可抗 JPEG/缩放

### 模式B（大容量文字）

适合藏长段文字，但**必须存 PNG**。任何压缩、缩放、截图、改亮度都会让文字丢失。

## 安全性说明（重要）

**水印的作用是"证明归属"，不是"防止盗用"。**

- 模式A / 抗压数字：对方正常转发、发布，水印还在 → 你能证明
- 模式B：对方转个格式就没了 → 无法证明
- 任何水印都能被专门工具洗掉，这是数字水印的固有限制

**本工具只做"加水印"，不提供任何"去水印"功能**（不加载 Adobe 的移除模型），
以避免被用于抹除他人作品的内容标识。

> ⚠️ **请勿用于隐藏身份证号、银行卡号等敏感个人信息。**
> 本工具仅用于作品版权标记，请自行确保使用方式符合当地法律法规。

实测抗攻击能力：

| 攻击 | 模式A | 抗压数字(11位) | 大容量数字(20位) | 模式B |
|---|---|---|---|---|
| JPEG 压缩 | ✅ | ✅ | ✅ | ❌ |
| 缩放 | ✅ | ✅ | ✅ | ❌ |
| 裁剪 | ✅ | ✅ | — | ❌ |
| 噪声/模糊 | ✅ | ✅ | — | ❌ |
| 旋转 90°×N | ✅ | ✅ | — | — |
| 任意角度旋转 | ❌ | ❌ | ❌ | ❌ |

> 以上为 512×512 图片实测结果。模式B（LSB）仅 PNG 无损时有效，任何重编码都会丢失。

## 项目结构

```
chinese-invisible-watermark/
├── scripts/
│   ├── watermark_core.py     # 核心：TrustMark封装 + LSB + 中文库
│   └── watermark_gui_v2.py   # Gradio 图形界面
├── data/
│   └── .gitkeep              # 目录占位；watermark.db 由程序首次运行自动创建
├── requirements.txt
├── LICENSE
└── README.md
```

`data/watermark.db`（本地中文库）**不在仓库中**，首次运行程序时自动创建。

## 依赖

- [trustmark](https://github.com/adobe/trustmark) — Adobe 深度水印模型（MIT）
- [gradio](https://gradio.app) — 网页界面
- [PyTorch](https://pytorch.org) — 推理引擎
- Pillow, numpy

## 性能实测

CPU（6线程，1024×1024 图）：
- 嵌入：0.4 - 2 秒
- 提取：0.2 - 0.4 秒

GPU（RTX 2060）：约快 2 倍。代码会自动检测并优先用 GPU。

## 版本说明

- **v0.1**：首个版本。纯数字大容量模式早期上限为 23 位，但实测对未加水印的图片有约 6% 误报率；
  已为编码增加魔数与校验和，上限调整为 20 位，误报率降至 0。

## License

MIT
