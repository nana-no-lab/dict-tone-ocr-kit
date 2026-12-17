# dict-ocr-kit

面向中文方言词典正文的可审计 OCR 草稿工具包：把印刷页批量转成五字段词条表（序号、页数、首字音节、词语音标、词语中文），并生成详细底稿、按首调分类的读表工作簿和可选人工复核清单。

当前实现针对两栏、带调符/IPA 的示例词典正文版式；它不是通用 OCR，换书、换字体或版式前需按 `skills/yue-dict-ocr-pipeline/SKILL.md` 做样例校准。

## 包含什么

| 路径 | 内容 |
|---|---|
| `src/dict_ocr_kit/` | 纯函数库与 `dictocr` 命令行 |
| `engine/pilot/` | OCR 引擎脚本（渲染、行/词条切分、词目/IPA/调符、汇总、QA） |
| `engine/pilot/output/templates/` | 派生 IPA 原型与模板缓存（不含原页扫描图） |
| `ToneGlyph/` | 调符小块分类器运行所需代码与权重 |
| `音节表识别/output/` | 该词典的音系约束表（示例 profile） |
| `skills/yue-dict-ocr-pipeline/SKILL.md` | 给零基础 AI/使用者的逐步操作手册 |
| `docs/使用说明.md` | 配置、阶段、产物、故障排查详细说明 |
| `docs/SOP_换书与不同版式适配.md` | 换书/不同版式/字体的检查表、适配与验收 SOP |
| `docs/环境自检与跨平台适配SOP.md` | 不同系统/Python/依赖下让 AI 先探测环境、配置并验证的步骤 |
| `docs/验收清单与报告.md` | 验收项目、已通过/未验证项、复验命令 |
| `docs/数据版权与发布边界.md` | 包含/不包含数据、发布前版权与许可清单 |
| `tests/` | 单元测试（安装、API、CLI、导出） |

本仓库不包含原书 PDF、页面图、原书裁图或词典正文；运行时需要使用者提供自己的 PDF 或已渲染页面。

## 安装

Windows / Python 3.13 实测；依赖版本见 `requirements.txt`。

```bash
python -m pip install -r requirements.txt
python -m pip install -e ".[cli]"
dictocr --help
```

## 快速开始

```bash
cp project.example.yaml project.yaml
# 编辑 project.yaml：填 pdf（原书 PDF）或 pages_dir（已渲染页面目录）
dictocr doctor --config project.yaml

# 把 A-B 换成你的书里连续样例页；先跑小段（渲染→行→词条→…→QA）
dictocr run --config project.yaml --pages A-B --name demo --no-overlay

# 产出详细表、纯净全表/首调分类/音节表/复核清单到 runs/demo/export/
dictocr export --draft runs/demo/demo_draft.csv --outdir runs/demo/export
dictocr verify --draft runs/demo/demo_draft.csv
```

- `project.yaml` 中相对路径相对配置文件所在目录解析。`pages_dir` 默认 `engine/pages`；页面文件名为当前示例引擎约定的 `pdf{n+47}_printed{n}.png`（n 为原书印刷页码）。**页码偏移是示例 profile 的参数，不同书起始页/PDF 偏移不同，按 `docs/SOP_换书与不同版式适配.md` 核对和调整，不要假定固定的正文起始页。**
- 没有 `pages_dir` 图时，`run` 的 render 阶段用 `pdf` 调 PyMuPDF 渲染；原书不在仓库中，需自备。
- 中断后加 `--resume` 续跑；`--dry-run` 只打印引擎命令。
- 大范围请一次传连续页段（`--pages A-B`，按你的书实际页码范围）以保证跨页续文正确；耗时长，建议后台运行并定期看 `runs/<name>/logs/` 与 `manifest.json`。**不要为提速把连续页段拆成互不相连的小段跑上游**，跨页词条会断。

## 命令行

| 命令 | 作用 |
|---|---|
| `dictocr doctor --config project.yaml` | 检查引擎脚本、依赖、`pdf`/`pages_dir` |
| `dictocr run --config ... --pages A-B --name NAME [--resume] [--from-stage ... --to-stage ...] [--no-overlay]` | 调用引擎跑全流程，输出到 `output_dir/NAME/` |
| `dictocr export --draft X.csv [--tokens tokens.json] [--outdir DIR]` | 生成 `draft.xlsx`、`clean_tone.xlsx`、`review.xlsx` |
| `dictocr verify --draft X.csv` | 输出条数、状态分布、空音标条数供快速核对 |

导出规则：`✓` 表示自动门通过，不等于人工确认；`✗` 表示仍有待核项，不等于错；自动未通过写 `?`，不用参考值补齐。`clean_tone.xlsx` 含纯净全表、按首调值分组小表、首调待核、音节表（首字音节/首字调值/页数）。`review.xlsx` 只是可选人工队列（P1 首字待核 / P2 后续或中文待核 / P3 可选抽查），不让使用者从头全核。

## Python 库

```python
from dict_ocr_kit import token_display, complete_auto, status_from_sides, classify_review_priority
from dict_ocr_kit.geometry import find_close_bracket_candidates, recover_tiny_ipa_end
from dict_ocr_kit.workbook import write_table, write_notes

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
- **发布状态**：已建公开仓库 `https://github.com/nana-no-lab/dict-ocr-kit` 并推送；已通过包安装、17 项单元测试、干净副本两页端到端与合成 PDF 渲染验证。尚未做整本干净重跑、其他操作系统验证与许可证选择；使用/再分发前请核对版权与许可边界（见 `docs/数据版权与发布边界.md`）。
