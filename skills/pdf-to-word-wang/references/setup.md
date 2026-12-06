# 环境准备指南（含新机器从零安装）

本文件是 `convert-pdf-to-word` 技能的完整环境准备说明。SKILL.md 的 "Prepare tools" 一节是运行时的检查清单；本文件覆盖从零安装到验证的全部步骤，macOS 和 Windows 均适用。

## 本机环境（Windows, phzha，2026-11-28 已就绪并冒烟测试通过）

| 项 | 值 |
| --- | --- |
| Python 环境 | `D:\software\pdf2word-venv`（venv，Python 3.12.3；解释器 `Scripts\python.exe`） |
| mineru-kit | `D:\software\pdf2word-venv\Scripts\mineru-kit.exe`（来自 PyPI 包 `mineru` 4.2.3） |
| 已装依赖 | mineru 4.2.3、pymupdf、Pillow、python-docx、lxml、pypandoc_binary（Pandoc 在 `Lib\site-packages\pypandoc\files\pandoc`） |
| 模型 | standard 档就绪：`MinerU-4_models_onnx` + `MinerU2.5-Pro-2605-1.2B-GGUF`，存于 `C:\Users\phzha\.mineru\models\`，`models verify` 正常 |
| CJK 参考 DOCX | `D:\KimiData\daimon-share\daimon\runtime\kimi-code\home\plugins\managed\kimi-word\skills\kimi-word\assets\reference.docx` |

Git Bash 快速检查：

```bash
export PDF2WORD=/d/software/pdf2word-venv/Scripts
"$PDF2WORD/python.exe" -c "import pymupdf, PIL, docx, lxml, pypandoc; print(pypandoc.get_pandoc_path())"
"$PDF2WORD/mineru-kit.exe" models show    # standard 档两个仓库应显示"就绪"
```

### 本机踩坑记录

- **不要用本机 Conda 建环境**：`D:\software\Anaconda3`（conda 4.7.12 / Python 3.7.4）在 Git Bash 下报 `SSL module is not available`，`conda create` 无法联网。本环境是用 `D:\software\Anaconda3\envs\xtuner-py3123\python.exe -m venv D:\software\pdf2word-venv` 从已有 Python 3.12 建的 venv。
- **PyPI 包名是 `mineru` 不是 `mineru-kit`**：`mineru-kit` 命令由 `mineru>=4.0` 包提供。安装命令：`pip install "mineru>=4.0,<5" pymupdf Pillow python-docx lxml pypandoc_binary`。
- **网络**：`pypi.org` 直连超时；用默认配置的清华镜像 `https://pypi.tuna.tsinghua.edu.cn/simple` 即可（该镜像有 `mineru`，没有虚构的 `mineru-kit`）。模型下载走 `--source modelscope`，约 700 MB GGUF + 小模型，几分钟完成。
- **性能**：本机 CPU 推理，冒烟测试 2 页约 27 秒，属正常水平。

## 依赖总览

| 依赖 | 用途 | 安装方式 |
| --- | --- | --- |
| Python ≥ 3.10 环境（推荐 Conda） | 运行所有脚本 | 见下文 |
| `mineru-kit` | PDF 版面分析 + OCR/VLM 识别 | pip |
| MinerU standard 档本地模型 | 高质量识别（手写、公式、表格） | `mineru-kit models download` |
| `pymupdf` | 读取 PDF、渲染页面图 | pip |
| `Pillow` | 图像处理 | pip |
| `python-docx`、`lxml` | DOCX 处理与结构校验（lxml 为硬性要求） | pip |
| `pypandoc_binary` | 自带 Pandoc，Markdown → DOCX（LaTeX → OMML） | pip |
| CJK 友好参考 DOCX（可选） | Pandoc `--reference-doc` 排版模板 | 安装了 kimi-word 技能则用其 `assets/reference.docx`；没有可省略该参数 |

## macOS 从零安装

### 1. 安装 Conda（如已有 Python ≥ 3.10 环境可跳过）

```bash
curl -L -o /tmp/miniconda.sh https://repo.anaconda.com/miniconda/Miniconda3-latest-MacOSX-arm64.sh
bash /tmp/miniconda.sh -b -p "$HOME/miniconda3"
"$HOME/miniconda3/bin/conda" init "$(basename "$SHELL")"
```

### 2. 创建环境并安装 Python 包

```bash
conda create -n pdf2word python=3.12 -y
conda activate pdf2word
pip install "mineru>=4.0,<5" pymupdf Pillow python-docx lxml pypandoc_binary
```

也可以装进 base 环境；本技能只要求能找到这些包，不挑剔环境名。注意 PyPI 上没有名为 `mineru-kit` 的包——`mineru-kit` 命令由 `mineru` 4.x 提供。

## Windows 从零安装

### 1. 安装 Conda

下载并运行 [Miniconda Windows 安装包](https://docs.conda.io/en/latest/miniconda.html)（64-Bit，Python 3.x）。安装后打开 "Anaconda Prompt" 或 PowerShell。

### 2. 创建环境并安装 Python 包（PowerShell）

```powershell
conda create -n pdf2word python=3.12 -y
conda activate pdf2word
pip install "mineru>=4.0,<5" pymupdf Pillow python-docx lxml pypandoc_binary
```

### 3. Windows 使用注意

- SKILL.md 中的命令片段是 bash 语法。推荐安装 [Git for Windows](https://git-scm.com/download/win) 后用 Git Bash 执行；或在 PowerShell 中把 `export VAR=...` 换成 `$env:VAR = "..."`，把 `"$SKILL_ROOT/scripts/xxx.py"` 换成 `"%SKILL_ROOT%/scripts/xxx.py"`（CMD）或 `"$env:SKILL_ROOT/scripts/xxx.py"`（PowerShell），反斜杠续行 `\` 换成反引号 `` ` ``。
- 所有 Python 脚本均为跨平台实现（pathlib），无需修改。
- Windows 上没有 Apple Silicon GPU 加速：VLM 走 CPU，速度约为 GPU 的 1/3–1/5；有 NVIDIA 显卡时 llama.cpp 可利用 CUDA，仍明显快于纯 CPU。

## 下载 standard 档模型（两个平台相同）

```bash
mineru-kit models download --tier standard --vlm-engine llama-cpp --source modelscope
```

standard 档包含两个仓库（总计约数 GB，首次下载耗时取决于网络）：

- `MinerU-4_models_torch` — 版面分析等小模型（basic 档也用它）
- `MinerU2.5-Pro-2605-1.2B-GGUF` — 约 1.2B 视觉语言模型，经 llama.cpp 本地运行

默认存放于 `~/.mineru/models/`（Windows 为 `C:\Users\<用户名>\.mineru\models\`），可用配置文件中的 `model.base_dir` 改路径。huggingface 源不可达时保持 `--source modelscope`（国内更快）。

## 验证安装

```bash
mineru-kit models show      # standard 档两个仓库都应显示"就绪"
mineru-kit models verify    # 校验本地资源完整性
python -c "import pymupdf, PIL, docx, lxml, pypandoc; print(pypandoc.get_pandoc_path())"
```

全部通过后做一次冒烟测试：对任意 1–2 页 PDF 运行 `mineru-kit parse <pdf> -o out.md --tier standard --pages 1-2 --ocr-mode ocr --disable-image-analysis`，能产出 Markdown 即就绪。

## 运行时检查清单（每次任务开始时）

1. 优先使用项目自带环境（`.venv`/Poetry 等），否则用用户授权的 Conda 环境；不要默认系统 Python 有这些包。
2. 用 `command -v mineru-kit`（Windows PowerShell 用 `Get-Command mineru-kit`）和 import 检查逐项确认，不要凭路径猜测。
3. 用 `mineru-kit models show` 确认 standard 档"就绪"；缺失时必须先获得用户授权再下载（数 GB）。
4. 模型只能用 basic 档时，产出的只是草稿，必须在交付说明中注明。

## 性能说明

- Apple Silicon Mac 上会自动选用 GPU（Metal/MPS）与 llama.cpp 原生后端；10 页以内的讲义通常 1–2 分钟完成。
- 纯 CPU 环境（多数 Windows 机器）约慢 3–5 倍，属正常现象；长文档按 ≤ 20 页分批识别即可。
- 识别全程本地运行，不联网、不上传文档。

## 常见问题

- **`mineru-kit models show` 显示某个仓库"缺失"**：重跑下载命令；下载中断后再跑会续传。
- **`import pymupdf` 报 `No module named 'fitz'`/`pymupdf`**：包装进了别的环境；用 `which python`（Windows：`Get-Command python`）确认当前环境后重装。
- **VLM 报 GGUF 加载错误**：运行 `mineru-kit models verify`，按提示重新下载 GGUF 仓库。
- **lxml 装不上（校验硬性依赖）**：换用 Conda 环境通常可解决（`conda install lxml`）；实在装不上时在交付说明中声明结构校验未能运行，照常交付。
- **Windows 上路径含中文或空格报错**：给路径加引号；尽量把临时工作目录放在纯英文路径下。
