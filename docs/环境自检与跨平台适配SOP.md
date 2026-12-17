# 环境自检与跨平台适配 SOP（给 AI/使用者）

## 目标
不假设当前机器与作者环境相同。先**探测环境 → 读配置要求 → 安装 → 自检 → 小样验证**；未通过就不要声称已复现。

## 1. AI 开场先探测（只读）
```bash
python --version
python -c "import platform,sys; print(platform.platform()); print(sys.executable)"
python -c "import importlib.util as u; print({m: bool(u.find_spec(m)) for m in ['numpy','PIL','cv2','fitz','yaml','rapidocr_onnxruntime','torch','openpyxl']})"
dictocr --help
```
把结果与仓库要求对照：
- 目标解释器：**Python 3.13**（仓库按 3.13 测试；pyproject 要求 ≥3.10，但其他版本未验证）。
- 目标系统：Windows（当前仅 Windows 实测）；Linux/macOS 未验证，需要按下方步骤自行验证并如实标注。
- 依赖版本：根目录 `requirements.txt`（numpy、Pillow、opencv-python、PyMuPDF、PyYAML、rapidocr_onnxruntime、rapidocr、onnxruntime、torch、openpyxl 等）。

## 2. 识别差异并自行配环境

| 观测 | 处理 |
|---|---|
| `python` 不是 3.13 / 没有 venv | 建独立虚拟环境再用 3.13：`python -m venv .venv` 后激活（Windows `.venv\Scripts\activate`；Linux/macOS `source .venv/bin/activate`），再装依赖 |
| 无 `dictocr` 命令 | 在仓库根目录 `python -m pip install -e ".[cli]"` |
| `doctor` 报某模块 MISSING | `python -m pip install -r requirements.txt`；不要只装错的那个包 |
| 没有 GPU / torch CPU | 只需 CPU 版 torch（`requirements.txt` 的版本即 CPU 测试环境）；不要默认装 CUDA |
| `pdf` 路径找不到 | 注意 `project.yaml` 中相对路径相对**配置文件所在目录**；给绝对路径最稳 |
| 页面文件名不匹配 | `pages_dir` 需含 `pdf{n+47}_printed{n}.png`（n 为原书印刷页）；先渲染小样页 |
| `doctor` 缺 `scripts` | `engine_dir` 应指向仓库自带 `engine/pilot`（或实际引擎脚本目录） |
| Linux/macOS 路径/字体问题 | 代码用 pathlib，但未实机验证；先跑 `python -m unittest discover -s tests -q` 和两页小样，任何失败都要修/报告，不可直接宣称兼容 |

## 3. 配置 `project.yaml` 的顺序
1. `cp project.example.yaml project.yaml`。
2. 可直接不建配置文件：`dictocr doctor --pdf /abs/book.pdf`（或 `--pages-dir /abs/pages`）使用安装包内置引擎；若要自定义引擎/路径，再填 `project.yaml` 的 `engine_dir`/`output_dir`。
3. 有渲染页：`pages_dir: /abs/path/to/pages`；只有 PDF：`pdf: /abs/path/to/book.pdf`（render 阶段会生成到 `pages_dir`）。
4. 安装（一行）：`python -m pip install "dict-tone-ocr-kit @ git+https://github.com/nana-no-lab/dict-tone-ocr-kit.git"`（或 Release wheel）。
5. `dictocr doctor --pdf /abs/book.pdf`（或 `--pages-dir ...`）必须显示 `RESULT: OK`，并检查打印出的 `os`/`python` 是否是你以为的环境。

## 4. 必做的验收闸门
```bash
python -m unittest discover -s tests -q        # 期望 17 项通过
dictocr doctor --config project.yaml           # 期望 RESULT: OK
# 把 A-B 换成你的书里连续样例页
dictocr run --pages A-B --name check --pdf /abs/book.pdf --no-overlay
dictocr verify --draft runs/check/check_draft.csv
dictocr export --draft runs/check/check_draft.csv --outdir runs/check/export
```
- 期望：`run` 退出 0、`manifest.json` 全阶段 `ok`、`draft.csv` 有合理行数、`export/` 三本 Excel 生成；抽 3–5 条与原页对照。
- 若当前机器不是 Windows+3.13，以上任意一项失败都要记录；不要用“未报错”替代成功判据。
- 环境问题、路径问题、依赖问题优先按本 SOP 处理；不要通过改阈值、跳过检查或改代码掩盖环境失败。

## 5. 汇报模板（给使用者）
- 环境：OS / Python / 是否新建 venv / 依赖安装结果 / torch 是否 CPU。
- 运行：`doctor` 结果、测试结果、两页 `run` 的阶段状态与行数、导出的文件。
- 未验证项与任何失败/警告原文；不把另一系统/版本的结果说成已验证。

## 6. 当前尚未完成的环境验证
- Linux、macOS、其他 Python 版本、全新虚拟环境、无 GPU 的其他 Windows 机器：**均未由作者实机验证**。
- 真实原书 PDF 的渲染效果只验证了配置链路与合成 PDF；具体书页以使用者环境为准。
- 若需要正式支持多平台：应在对应平台按第 4 节跑通并记录结果，再更新 README 的支持声明。
