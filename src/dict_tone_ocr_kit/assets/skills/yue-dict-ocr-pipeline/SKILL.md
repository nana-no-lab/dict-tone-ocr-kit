---
name: yue-dict-ocr-pipeline
description: 调符识别驱动的中文方言词典正文 OCR：识别特殊印刷的调符（五度调值符号），并联动 IPA 音节、中文词目，批量生成可审计五字段词条表、调值分类表、音节表和复核清单。
---

# 调符识别驱动的词典正文 OCR 五字段流程

## 目标与输出
- **核心能力：调符识别。** 识别词典里特殊印刷的五度调符形状，输出首字调值（21/22/23/33/35/53/55 及连写），再联动 IPA 基字与中文词目。
- 输入：使用者自己的原书 PDF 或已渲染页面。页面命名与 PDF 页偏移采用当前 profile 的约定（当前引擎默认渲染为 1155×1896 灰度、文件名 `pdf{n+47}_printed{n}.png`，n 为原书印刷页码）；**不同书的正文起始页和 PDF 偏移不同，以当前 profile/SOP 为准，不假定固定的起始页**。
- 输出：`draft` 草稿 CSV/JSON；`export/` 下详细底稿 `draft.xlsx`、读表版 `clean_tone.xlsx`、可选人工复核清单 `review.xlsx`。
- 不包含原书数据、扫描页、裁图或模型训练；不替使用者公开发布原书内容。
- 当前引擎面向两栏、带调符/IPA 的词典版式。其他书/字体/版式先按下方“小样校准”处理，不可假设直接可用。

## 开始前检查
若不确定当前机器环境（非 Windows、非 Python 3.13、没有现成依赖），先按 `docs/环境自检与跨平台适配SOP.md` 探测并配置，不要盲目执行。
1. 一行安装（无需源码；已含调符模型/引擎/模板/Skill/文档）：
   ```bash
   python -m pip install "dict-tone-ocr-kit @ git+https://github.com/nana-no-lab/dict-tone-ocr-kit.git"
   # 或从 GitHub Release 安装 wheel：
   # python -m pip install https://github.com/nana-no-lab/dict-tone-ocr-kit/releases/download/v0.1.0/dict_tone_ocr_kit-0.1.0-py3-none-any.whl
   ```
2. 准备使用者自己的书 PDF 或已渲染页面（原书数据不在安装包中）。不需要下载/克隆源码。
3. 环境与输入检查（把路径换成实际路径；已有渲染页时用 `--pages-dir` 代替 `--pdf`）：
   ```bash
   dictocr doctor --pdf /abs/path/your_book.pdf
   ```
   必须 `RESULT: OK`；同时看第一行打印的 OS/Python 是否为预期环境。若 `MISSING`，按提示装依赖或改路径；若 Python 版本/系统不同，先按环境 SOP 验证；缺 PDF/页面先向使用者要文件，不要伪造。
4. 查看/复制操作手册与文档：`dictocr skill --print` 或 `dictocr skill --out ./my_ai_workspace`。

## 操作步骤

### 1. 小样试跑（先 3–5 页）
先把下文的 `A-B` 换成你书上 3–5 个有代表性的连续印刷页（例如某书可以是 `21-25`，以实际为准）。
```bash
dictocr run --pages A-B --name pilot --pdf /abs/path/your_book.pdf --no-overlay
# 已有渲染页时把 --pdf ... 换成 --pages-dir /abs/path/pages
dictocr verify --draft runs/pilot/pilot_draft.csv
dictocr export --draft runs/pilot/pilot_draft.csv --outdir runs/pilot/export
```
- 成功标志：命令退出码 0；`runs/pilot/manifest.json` 各阶段 `status: ok`；`pilot_draft.csv` 行数>0；`logs/` 无 Traceback。
- 人工/目视核对少量样本：打开 `pilot_draft.csv` 或 `export/clean_tone.xlsx`，从每页挑 3–5 条，与原页对照：①中文词目是否漏/多字、保留原书繁体；②首字音节；③首字调值是否与书上调符一致；④`?` 是否确实是没有识别出来的位置。
- 若版式/字体不同导致整页 0 条、条目严重错位、调符大量错认：停止，不要降阈值硬跑；按“新书校准”处理或告知使用者当前引擎不适用。

### 2. 连续页段运行
把 `A-B` 换成你要处理的连续页码范围（不是书里固定从哪页开始；只跑实际有正文的页）。
```bash
dictocr run --pages A-B --name fullbook --pdf /abs/path/your_book.pdf --no-overlay
# 已有渲染页时把 --pdf ... 换成 --pages-dir /abs/path/pages
```
- 连续页段一次跑，保证跨页续文正确；**不要把连续正文拆成互不相连的多个 `run` 做上游再硬拼**。
- 大范围耗时较长，放后台；定期看 `runs/fullbook/logs/` 与 `manifest.json`，不要反复重启已正常推进的任务。
- 中断后原命令加 `--resume`；只补某阶段用 `--from-stage` / `--to-stage`（阶段：render, lines, entries, structure, tokens, trim, probe, decode, headwords, assemble, qa）。
- 如中间发现个别页失败：看对应 `logs/NN_stage.log` 和 `manifest.json.error`，修环境/输入后 `--resume`；不要删除已完成分片。

### 3. 验收与导出
```bash
dictocr verify --draft runs/fullbook/fullbook_draft.csv
dictocr export --draft runs/fullbook/fullbook_draft.csv --outdir runs/fullbook/export
```
- 检查 `verify` 输出：总条数、状态分布、`empty_ipa`（首音节全空条目应接近 0，若异常多说明切分/识别有系统问题，回到日志排查）。
- 检查 `manifest.json` 所有阶段 `ok`；报告结果时说明：`✓`=自动门通过，**不等于人工确认**；`✗`=仍有待核项，不等于错；`?`=该处自动未通过；不把自动通过率说成准确率。
- 向使用者交付 `export/` 三本工作簿；详细底稿可留作审计，不先堆给使用者。

### 4. 人工复核（可选、按需、小步）
- 先说明 `review.xlsx` 是可选工作队列，不是让用户从头核全书。
- 优先级：P1 首字待核（影响调值分类表和音节表）→ P2 后续或中文待核 → P3 只是可选抽查；建议只挑一个最小子集（例如 P1 里首字音节已有、仅差首调值的几十/几百条，或一次 20–30 条抽查）。
- 人工对照原页图修改；若使用者填了修订，留独立修正列/文件，用脚本统一回填再导出，不让用户手工同步多份表。
- AI 目视原图成本高：不要逐条目视全书；只在规则改动后或最终抽检时，固定随机种子抽少量页，记录 `correct/wrong/unclear`，报告小样本/非盲测局限。

## 识别规则（AI 不要随意改）

- 手读 gold 只用于评测，不进入识别器；自动列不得用参考值补齐。
- 不降阈值、不改模型权重、不按页/entry_id 写特例；改规则必须回归小样 gold（若有）并核对改动边界。
- 三路 IPA 基字：整词模板 T（相似度≥0.82、margin≥0.06）、唯一安全粗读 S、字素组合 G（相似度≥0.77、margin≥0.04、onset≥4/5、coherent≥3/5）；T/G 都自动但候选不同时采纳 G。原型来自干净印刷音节表，已打包为 `engine/pilot/output/templates/` 缓存。
- 调符：ToneGlyph 分类器权重与置信门 0.90 固定；`tone_status=auto` 才采用 `tone_str`，低置信/未决留待核。尾裁剪只对未决 token 派生基字裁剪坐标；无充分证据保持拒识。
- 几何：检查标题括号候选、带头行 IPA/释义边界；自动回退只对异常窄区域生效；改动边界须用原页裁图核对。空 token 条目不得算自动完整：完整性用 `bool(tokens) and all(...)`。
- 中文词目：干净原页裁图多预处理 OCR+一致/置信/结构门；异常只降级待核或拒识，保留印刷繁体/异体/原形。

## 新书/新字体校准（如适用）
遇到与示例不同的书/版式/字体前，先读 `docs/SOP_换书与不同版式适配.md`；下面是其最小执行摘要。
1. 先准备 3–5 页样例与干净原页；跑小样并统计失败类型（0条、错位、调符误认、中文乱码）。
2. 不同版式/刻法不要直接套旧原型；需要从该书的干净音节表/参考页重建音系原型或调整图像预处理（需开发者操作并补测试）。
3. 校准后用留出页人工核对再扩大范围；无法达到可接受准确度时明确告知使用者当前工具不适用，不用自动结果冒充人工校订。

## 红线
- 只公开自有代码、派生模板、合成样例、方法和指标；不上传扫描页、原书裁图、全量词典内容、私人 PDF。
- 不承诺“全书准确”；交付必须带状态说明和局限，人工确认属可选质量提升而非默认用户作业。
