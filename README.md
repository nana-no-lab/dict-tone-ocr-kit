# dict-tone-ocr-kit｜调符识别驱动的词典 OCR 工具包

[![安装 v0.1.1](https://img.shields.io/badge/install-v0.1.1-blue)](https://github.com/nana-no-lab/dict-tone-ocr-kit/releases/tag/v0.1.1) [![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE) [![Python 3.13](https://img.shields.io/badge/python-3.13-blue)](requirements.txt)

**→ [点击下载安装 v0.1.1（wheel 安装包）](https://github.com/nana-no-lab/dict-tone-ocr-kit/releases/tag/v0.1.1) ｜ [AI 操作手册 SKILL](skills/yue-dict-ocr-pipeline/SKILL.md) ｜ [验收与已知局限](docs/验收清单与报告.md)**

**核心能力：识别方言词典里特殊印刷的「调符」（五度调值符号），并联动 IPA 音节、中文词目，把印刷页整理成可审计的五字段表。**

面向中文方言词典正文：批量生成五字段词条表（序号、页数、首字音节、词语音标、词语中文）、按首调值分类的读表工作簿、音节表和可选人工复核清单。

当前实现针对两栏、带调符/IPA 的示例词典正文版式；它不是通用 OCR，换书、换字体或版式前需按 `skills/yue-dict-ocr-pipeline/SKILL.md` 做样例校准。

## 当前表现与局限（实测口径）

以 300dpi 扫描源重跑整本书的混版实测（**自动门通过率，不是人工确权准确率**）：

| 环节 | 自动通过 |
|---|---|
| 调符（本项目核心：五度调值符号） | 26,703 / 27,410（97.4%） |
| 基字（IPA 音标） | 20,484 / 27,410（74.7%） |
| 词目（中文，含繁体字） | 9,569 / 11,859（80.7%） |
| 全自动（三项全过） | 4,220 / 11,859（35.6%） |

- **强项是调符识别**（97.4%）；**短板在 IPA 音标的细小/特殊字形与繁体中文词目**，它们是主要拒识来源，也拉低了"三项全过"的联合通过率，是下一步主要改进方向。
- 自动通过 ≠ 正确；未通过也不等于错，而是进入复核清单交人工处理。本工具定位是"自动为主、人工复核为辅"的初稿生产流程，不是无人值守的成品 OCR。
- 以上数字来自单一示例词典、未经全量人工确权，不构成对其他书、字体或扫描质量的准确率承诺。

## 包含什么

| 路径 | 内容 |
|---|---|
| `src/dict_tone_ocr_kit/` | 纯函数库与 `dictocr` 命令行 |
| `engine/pilot/` | OCR 引擎脚本（渲染、行/词条切分、词目/IPA/调符、汇总、QA） |
| `engine/pilot/output/templates/` | 派生 IPA 原型与模板缓存（不含原页扫描图） |
| `ToneGlyph/` | 调符小块分类器运行所需代码与权重 |
| `src/dict_tone_ocr_kit/assets/` | 随安装包分发的运行副本（引擎/调符权重/模板/Skill/文档），由 `scripts/sync_assets.py` 同步 |
| `音节表识别/output/` | 该词典的音系约束表（示例 profile） |
| `skills/yue-dict-ocr-pipeline/SKILL.md` | 给零基础 AI/使用者的逐步操作手册 |
| `docs/使用说明.md` | 配置、阶段、产物、故障排查详细说明 |
| `docs/SOP_换书与不同版式适配.md` | 换书/不同版式/字体的检查表、适配与验收 SOP |
| `docs/环境自检与跨平台适配SOP.md` | 不同系统/Python/依赖下让 AI 先探测环境、配置并验证的步骤 |
| `docs/验收清单与报告.md` | 验收项目、已通过/未验证项、复验命令 |
| `docs/数据版权与发布边界.md` | 包含/不包含数据、发布前版权与许可清单 |
| `tests/` | 单元测试（安装、API、CLI、导出） |

本仓库不包含原书 PDF、页面图、原书裁图或词典正文；运行时需要使用者提供自己的 PDF 或已渲染页面。

## 一行安装（推荐；不用下源码）

Windows / Python 3.13 实测；依赖版本见 `requirements.txt`。安装包已包含调符模型、OCR 引擎、模板、Skill 和文档。

```bash
# 方式 A：从 GitHub 直接安装（需要本机有 git）
python -m pip install "dict-tone-ocr-kit @ git+https://github.com/nana-no-lab/dict-tone-ocr-kit.git"

# 方式 B：从 GitHub Release 安装现成 wheel（不需要源码）
python -m pip install https://github.com/nana-no-lab/dict-tone-ocr-kit/releases/download/v0.1.1/dict_tone_ocr_kit-0.1.1-py3-none-any.whl

dictocr --help
```

源码开发安装（维护者）：

```bash
python -m pip install -r requirements.txt
python -m pip install -e .
```

## 快速开始（无需配置文件）

```bash
# 准备：把自己的书 PDF 放在本机；原书数据不在仓库里
dictocr doctor --pdf /abs/path/your_book.pdf

# 把 A-B 换成你的书里连续样例页；先跑小段（渲染→行→词条→…→QA）
dictocr run --pages A-B --name demo --pdf /abs/path/your_book.pdf --no-overlay
# 已有渲染页面时，用 --pages-dir /abs/path/pages 代替 --pdf ...

# 产出详细表、纯净全表/首调分类/音节表/复核清单到 runs/demo/export/
dictocr export --draft runs/demo/demo_draft.csv --outdir runs/demo/export
dictocr verify --draft runs/demo/demo_draft.csv

# 给 AI 用的操作 Skill：打印全文 / 复制到指定目录
dictocr skill --print
dictocr skill --out ./my_ai_workspace
```

- 安装后**不需要源码目录**即可运行；引擎、调符权重、模板、Skill、文档都在安装包里。默认页面目录是当前目录 `pages/`（`--pages-dir` 可改），默认输出到 `runs/`（`--output-dir` 可改）。
- 高级用法仍可用 `project.yaml`（自定义引擎/路径/解释器）；字段见 `project.example.yaml` 与 `docs/使用说明.md`。相对路径相对配置文件目录解析；页面文件名是当前示例引擎约定的 `pdf{n+47}_printed{n}.png`（n 为原书印刷页码）。**页码偏移是示例 profile 的参数，不同书起始页/PDF 偏移不同，按 `docs/SOP_换书与不同版式适配.md` 核对调整，不要假定固定的正文起始页。**
- 没有页面图时，`run` 的 render 阶段用 `pdf` 调 PyMuPDF 渲染；原书不在仓库中，需自备。
- 中断后加 `--resume`；`--dry-run` 只打印引擎命令。
- 大范围请一次传连续页段（`--pages A-B`，按实际页码）以保证跨页续文正确；耗时长，建议后台运行并定期看 `runs/<name>/logs/` 与 `manifest.json`。**不要把连续页段拆成互不相连的小段跑上游**。

## 命令行

| 命令 | 作用 |
|---|---|
| `dictocr doctor [--pdf X | --pages-dir DIR] [--config project.yaml]` | 检查环境、内置引擎/模型、依赖与输入文件 |
| `dictocr run --pages A-B --name NAME [--pdf X | --pages-dir DIR] [--resume] [--from-stage ... --to-stage ...] [--no-overlay]` | 无需配置即可跑全流程；输出到 `runs/NAME/` 或 `--output-dir` |
| `dictocr export --draft X.csv [--tokens tokens.json] [--outdir DIR]` | 生成 `draft.xlsx`、`clean_tone.xlsx`、`review.xlsx` |
| `dictocr verify --draft X.csv` | 输出条数、状态分布、空音标条数供快速核对 |
| `dictocr skill [--print | --out DIR]` | 查看/复制安装包内的操作 Skill 与文档 |

导出规则：`✓` 表示自动门通过，不等于人工确认；`✗` 表示仍有待核项，不等于错；自动未通过写 `?`，不用参考值补齐。`clean_tone.xlsx` 含纯净全表、按首调值分组小表、首调待核、音节表（首字音节/首字调值/页数）。`review.xlsx` 只是可选人工队列（P1 首字待核 / P2 后续或中文待核 / P3 可选抽查），不让使用者从头全核。

## Python 库

```python
from dict_tone_ocr_kit import token_display, complete_auto, status_from_sides, classify_review_priority
from dict_tone_ocr_kit.geometry import find_close_bracket_candidates, recover_tiny_ipa_end
from dict_tone_ocr_kit.workbook import write_table, write_notes

assert token_display(True, "tsa", False, "") == ("tsa?", False)
assert complete_auto(0, []) is False       # 空 token 不算全自动
assert status_from_sides(True, False) == "中文✓ 音标✗"
assert classify_review_priority(False, "待核", "中文✓ 音标✗")[0] == "P1"
```

| 模块 | 主要 API |
|---|---|
| `geometry` | `find_opening_bracket_index`、`find_close_bracket_candidates`、`select_close_candidate`、`recover_tiny_ipa_end` |
| `safety` | `safe_call`、`safe_predict`、`complete_auto` |
| `status` | `token_display`、`first_tone`、`tone_sort_key`、`status_from_sides`、`build_syllable_index`、`classify_review_priority` |
| `workbook` | `write_table`、`write_notes` |
| `config` / `cli` | `load_config`；`dictocr` 入口 |

## 测试

```bash
python -m unittest discover -s tests -v
```

## 边界与人工介入

- 识别阈值与原型针对本词典刻法标定；不同字体/版式可能失效。新书先跑 3–5 页样例，人工看词目、首音节、调符；不通过时停下校准或缩小适用范围，**不要改低阈值或按 entry_id 写特例**。
- 全书自动通过率不是准确率。交付时保留 `?`/✗、说明状态口径，必要时抽检并向使用者说明局限。
- 人工核对是可选环节：优先看复核清单中的小类，或抽 20–30 条看原图；不要让使用者从头核完全书。
- 只公开代码、派生模板、合成示例、方法和指标；不公开扫描页、裁图、全量词典内容或私人 PDF。

## 文档导航与发布状态
- **给使用者/AI 按步骤操作**：`skills/yue-dict-ocr-pipeline/SKILL.md`，遇到问题查 `docs/使用说明.md`。
- **换一本书/另一种版式**：先按 `docs/SOP_换书与不同版式适配.md` 跑 3–5 页小样并决定是否校准；当前 profile 不是通用 OCR。
- **换机器/换系统/Python 版本不同**：按 `docs/环境自检与跨平台适配SOP.md` 先运行 `doctor` 探测，再建匹配环境、装 `requirements.txt`、跑测试和两页小样；其他平台未验证，不假设兼容。
- **发布前检查**：见 `docs/验收清单与报告.md` 与 `docs/数据版权与发布边界.md`。
- **发布状态**：公开仓库 `https://github.com/nana-no-lab/dict-tone-ocr-kit`；Release `v0.1.1` 提供可直接安装的完整 wheel。已通过 17 项单元测试、从 wheel 在独立目录运行两页样例端到端验证与合成 PDF 渲染验证。已完成全书重跑的实测（见 `docs/验收清单与报告.md`，混版成品，含已知局限，不作为未经人工确权的准确率承诺）；其他操作系统仍未验证。不是通用 OCR，换书或换扫描源前先按 `docs/SOP_换书与不同版式适配.md`（含第 7 节换高清扫描源实战经验）做样例校准。

## 许可证与数据边界
- **代码与文档：MIT**（见 `LICENSE`）。
- **ToneGlyph 权重、派生 IPA 模板缓存、示例音系约束表不适用 MIT**：权利保留，随本项目仅供运行使用，不单独开放再分发或转售；详见 `docs/数据版权与发布边界.md`。
- 仓库与安装包不包含原书 PDF、页面图、裁图或词典正文；使用者需自备并自行确认对输入资料有处理权限。
