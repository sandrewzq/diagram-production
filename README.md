# Diagram Production

用一份 JSON 描述图的结构，坐标全部由代码算，画完立即自检。

在 JSON 中写清每个步骤由谁负责、属于哪一列、接到哪里。渲染器计算节点位置、泳道高度和连线路径，生成可直接嵌入汇报文档的单文件 HTML。修改流程时优先编辑 JSON。

零第三方依赖，纯 Python 标准库，macOS / Linux / Windows 都能跑。

---

## 支持哪些图

共支持 8 类图。时序图使用参与者和消息，其余图使用节点和连线。

| 图类型 | 什么时候用 | 主要元素 | 示例 |
| --- | --- | --- | --- |
| 流程图 Process flow | 读者要看清动作顺序和判断分支 | 处理节点、判断节点、出口 | 参考 `examples/swimlane.json` |
| 泳道图 Swimlane | 读者要知道每一步由谁、跨哪个边界完成 | 泳道、处理节点、跨泳道连线 | `examples/swimlane.json` |
| 系统关系图 System map | 读者要看清系统之间、系统与外部服务的关系 | 角色、系统、外部服务、依赖 | `examples/system-map.json` |
| 架构图 Architecture | 读者要看清分层、部署单元、逻辑边界 | 容器、组件、边界 | 参考 `examples/system-map.json` |
| 数据流图 Data flow | 读者要知道信息怎么流动、在哪被加工 | 数据源、加工、存储、消费方 | `examples/data-flow.json` |
| 生命周期 Lifecycle | 读者要知道状态和允许的流转 | 状态节点、带标签的流转 | `examples/lifecycle.json` |
| 时序图 Sequence | 读者要知道消息按时间先后怎么往返 | 参与者、按序的请求与响应 | `examples/sequence.json` |
| 概览图 Overview | 读者要一张紧凑的全景，看几个部分怎么关联 | 分组节点、连线、短标签 | 参考 `examples/system-map.json` |

`type: sequence` 或提供非空的 `participants`、`messages` 会启用时序布局。其他图可通过 `lanes` 表达责任或系统边界。

**连线规则**

- 不同列的矩形优先右出左进，回退时左出右进。折线尽量走列间中央，进出端口时垂直于边框。
- 双向连接发生交叉时，路由器会尝试成对调整两条线。还存在冲突时，优先重排回退、响应和依赖线，尝试其他端口和绕行通道，最多复查三轮。明确指定的 `route` 保持不动。
- 判断节点优先使用四个尖点。尖点全部占用时，额外入线可以垂直落在斜边中点。使用 `"primary": true` 指定主分支。

**什么时候该拆图**：一张图出现两个以上主要阅读方向、或者连线交叉多到看不清，就拆成几张各自聚焦的图。泳道只在「责任归属」或「系统边界」是这张图要讲的东西时才加。

---

## 环境要求

- **Python 3.9 或更高**。没有任何第三方包，不用 `pip install`，没有编译扩展。
- **浏览器（仅导出 PNG 时需要）**。`--png` 会调起 Chromium 系浏览器无头截图，查找顺序：
  1. 环境变量 `CHROME_BIN`（也认 `BROWSER_BIN`）
  2. PATH 里的 `google-chrome`、`google-chrome-stable`、`chromium`、`chromium-browser`、`chrome`、`msedge`、`microsoft-edge`、`microsoft-edge-stable`、`brave-browser`
  3. 各平台常见安装路径：macOS 的 Chrome / Chromium / Edge，Linux 的 `/usr/bin` 与 `/snap/bin/chromium`，Windows 的 `Program Files` 和 `Program Files (x86)` 下 Chrome 与 Edge

  一个都找不到时，HTML 照常写出，PNG 跳过，退出码 2 并提示设置 `CHROME_BIN`。装在非默认目录就手动指定：

  ```bash
  CHROME_BIN="/your/path/to/chrome" python3 scripts/diagram.py spec.json -o out.html --png out.png
  ```

- **字体不用装**。文字宽度按估算（中文 1.0 字宽、英文 0.52 字宽），布局不依赖具体字体；只有 PNG 里的字形会跟随浏览器实际解析到的字体。

---

## 快速开始

默认交付自包含的 HTML 和可编辑的 JSON。用户明确要求截图或 PNG 时，再用 `--png` 导出图片。检查版式所用的临时截图放在交付目录之外。

```bash
# 1. 画一张泳道图，同时跑校验
python3 scripts/diagram.py examples/swimlane.json -o build/swimlane.html --check

# 2. 只校验，不写文件
python3 scripts/diagram.py examples/swimlane.json --check

# 3. 只读诊断，打印端口、全部折点和校验结果
python3 scripts/diagram.py build/swimlane.html --diagnose --svg-index 0

# 4. 跑回归测试
python3 tests/test_roundtrip.py
python3 tests/test_quality.py
python3 tests/test_update.py
```

命令参数：

| 参数 | 作用 |
| --- | --- |
| `spec` | 输入的 JSON 文件（必填） |
| `-o` / `--output` / `--out` | 输出的 HTML 路径；不写且带 `--png` 时按 PNG 文件名推导 |
| `--png` | 用户明确要求截图或 PNG 时使用，额外导出图片 |
| `--check` | 校验失败返回 1。未指定输出路径时只校验 |
| `--diagnose` | 只读诊断，接受 JSON、HTML、SVG，禁止同时指定输出文件或 PNG |
| `--svg-index` | 诊断 HTML 时选择第几张内嵌 SVG，从 0 开始 |
| `-q` / `--quiet` | 不打印过程信息 |

---

## 检查更新

提交推送到默认分支后，用户就能检查更新。日常更新跟踪 Git 提交，无需维护版本号或创建 GitHub Release。

```bash
python3 scripts/check_update.py
```

- **Git 安装**从本地 `HEAD` 读取提交号。跟踪上游默认分支的检出可以手动运行 `git pull --ff-only`。
- **GitHub ZIP 安装**从归档自动填写的 `REVISION` 读取提交号。检查命令会给出对应提交的 ZIP 链接，下载后可手动替换原目录。
- **检查结果**只在本地提交落后时提示，并附上提交比较链接。分叉、联网失败和缺少可识别提交号时，检查静默退出。没有提交号的普通目录副本可以换用 Git 克隆或 GitHub 源码 ZIP。

结果默认缓存在 `~/.cache/diagram-production/` 下，有效期 24 小时。同一个上游提交只提示一次。用 `--always` 重复显示提示，`--ttl=0` 刷新缓存，`--quiet` 只检查和缓存，或用 `--repo=OWNER/NAME` 指定上游。设置 `DIAGRAM_PRODUCTION_NO_UPDATE_CHECK=1` 可关闭检查。

`v1.0.7` 是旧版检查器可以发现的过渡 Release。升级一次后，即可通过提交检查后续更新。

---

## 数据格式

### 泳道图 / 流程图 / 系统关系图等

```json
{
  "type": "swimlane",
  "title": "示例审批流",
  "subtitle": "一句话说明这张图讲什么",
  "lanes": [
    {"id": "people", "name": "业务方", "sub": "发起与确认", "style": "people"},
    {"id": "platform", "name": "平台", "sub": "系统处理", "style": "platform"}
  ],
  "nodes": [
    {"id": "submit", "lane": "people", "column": 0, "kind": "actor", "title": "提交申请", "sub": "补齐必填信息"},
    {"id": "check", "lane": "platform", "column": 1, "kind": "decision", "title": "校验通过？", "sub": "必填项检查"},
    {"id": "done", "lane": "platform", "column": 2, "kind": "state", "title": "已完成", "sub": "记录结果"}
  ],
  "edges": [
    {"from": "submit", "to": "check"},
    {"from": "check", "to": "done", "label": "通过"},
    {"from": "check", "to": "submit", "label": "不通过", "kind": "return"}
  ]
}
```

关键点：**`column` 决定横向阅读顺序，`lane` 决定纵向归属，坐标不要写**。渲染器按列宽和泳道内容自动排布。

字段说明：

- `lanes`（可选）：每条泳道有 `id`、可见的 `name`，可选 `sub`、`style`、`fill`、`stroke`。
- `nodes`：每个节点需要稳定的 `id`、可见的 `title`，可选 `sub`、`meta`、`tag`、`kind`、`lane`、`column`、`width`、`height`、`fill`、`stroke`。
- `columns`：手写紧凑格式，每列有可选 `stage` 和 `nodes` 列表，渲染器会转成带列号的节点。两种写法都接受。
- `edges`：需要 `from` 和 `to`，可选 `label`、`kind`、`color`、`primary`、`route`、`label_at`。优先使用自动走线。必要时只为受影响的边指定 `route`，用包含起点、折点和终点的坐标数组，每段必须水平或竖直。
- `legend`（可选）：`{label, color}` 列表，用来解释颜色约定。

**旧版布局兼容**　从 v1.0.12 开始，`columns`、`number`、`figure_meta` 和 `_viewbox` 不再触发旧版布局。希望保留旧版间距和样式时，在 JSON 顶层写入 `"_legacy_swimlane": true`，可参考 `examples/legacy-swimlane.json`。这个选项不会降低校验标准。仅对反解出的历史图，部分视觉和判断分支问题按警告报告。

节点样式 `kind` 决定配色。

| kind | 用途 |
| --- | --- |
| `actor` | 角色、人 |
| `process` | 普通处理步骤 |
| `decision` | 判断分支 |
| `system` | 系统 |
| `external` | 外部系统或外部方 |
| `state` | 状态 |
| `data` | 数据、存储 |
| `note` | 备注 |

连线样式 `kind` 可选值：`flow`（主路径）、`return`（回退）、`request`、`response`、`dependency`、`external`。后四种会用不同线型区分，并应在图例或注释里说明。

泳道配色 `style` 可选值：`people`、`platform`、`external`，以及旧版遗留的 `yc`（蓝）、`pf`（青）、`ext`（紫虚线）。

### 时序图

时序图不用 `lanes` + `nodes`，改用 `participants` + `messages`：

```json
{
  "type": "sequence",
  "title": "一次请求的往返",
  "participants": [
    {"id": "caller", "title": "调用方", "cls": "hm"},
    {"id": "service", "title": "服务", "cls": "pf"},
    {"id": "store", "title": "数据存储", "cls": "ext"}
  ],
  "messages": [
    {"from": "caller", "to": "service", "label": "请求"},
    {"from": "service", "to": "store", "label": "读数据"},
    {"from": "store", "to": "service", "label": "结果", "kind": "response"},
    {"from": "service", "to": "caller", "label": "响应", "kind": "response"}
  ],
  "annotations": [
    {"text": "响应里带着存储返回的结果。"}
  ]
}
```

参与者框、竖向生命线、消息行、箭头方向、响应线型、标签位置、注释框全部自动算。`kind` 用 `response` 或 `return` 时线变虚线并指回发起方。

`annotations` 不写 `y` 时自动排在对应消息行的下方，也可用 `after` 指定消息序号，从 1 开始。同一行的多条注释会向下堆叠，并给后续自动布局的消息行留出空间。

---

## 自动校验

每次渲染都会运行校验。使用 `--check` 时，校验失败会打印 FAIL 并以状态码 1 退出。旧图的视觉警告会显示在校验结果里。

**通用几何**

| 规则 | 拦什么 |
| --- | --- |
| `node-out-of-viewbox` / `edge-out-of-viewbox` | 节点或连线超出画布 |
| `non-orthogonal` | 路径中出现斜线，包含手工路线的中间段 |
| `edge-over-lane-text` / `label-over-lane-text` | 路径或标签压住泳道文字 |
| `node-overlap` | 两个节点框重叠 |
| `edge-cross` | 连线穿过无关节点的框 |
| `edge-crossing` | 两条连线在各自的线段内部交叉 |
| `edge-too-close` | 连线离节点框不到 10 像素 |
| `edge-through-node` | 连线穿过起点或终点节点内部，包括判断菱形 |
| `port-direction` | 矩形端口没有沿边框法线方向进出，而是贴着边框斜走或侧向拐出 |
| `decision-port-direction` | 连线沿菱形尖点侧向走，或离开尖点前预留的直段不足 |
| `decision-port-clearance` | 连线转弯后又贴到起点或终点的菱形 |
| `decision-branches-too-close` | 同一判断的独立分支有紧贴的平行线段 |
| `edge-overlap` | 不同关系的线段重合，或同一分叉的路线分开后又重叠 |
| `label-overlap` | 标签压住节点或其他标签 |
| `label-over-edge` | 标签压住连线 |
| `label-out-of-viewbox` | 标签超出画布 |
| `label-lane-boundary` | 标签压在泳道分隔线上 |
| `arrow-off-border` | 箭头落点不在目标节点边框上 |
| `arrow-runs-along-target-border` | 箭头沿着目标边框走，看起来像在挤压节点 |
| `arrow-short-approach` | 箭头最后一段短于 12 像素，指向不明 |
| `arrow-short-dogleg` | 箭头前一格里有个不到 20 像素的横向侧移，最后一段又不超过 30 像素，看起来像抖了一下 |
| `port-shared` | 同一个端口既有一支箭头进又有一支箭头出，两段线头重叠，出线看着像从空中开始 |
| `text-overflow` | 单个不可断的词宽过节点内宽 |
| `text-too-dense` | 折行数超过该位置上限，节点被撑高 |

**节点与判断**

| 规则 | 拦什么 |
| --- | --- |
| `lane-overflow` | 节点超出所属泳道带 |
| `lane-unnamed` | 泳道没有名字 |
| `decision-without-path` | 判断节点没有出口 |
| `decision-outcome-unlabeled` | 判断节点的出口没写结果标签 |

**时序图**

| 规则 | 拦什么 |
| --- | --- |
| `participant-out-of-viewbox` | 参与者框超出画布 |
| `participant-overlap` | 参与者框重叠 |
| `lifeline-out-of-viewbox` | 生命线超出画布 |
| `message-order` | 消息行没有自上而下递增 |
| `message-zero-length` | 消息起点终点重合 |
| `message-out-of-viewbox` | 消息超出画布 |
| `message-endpoint-misaligned` | 消息端点没落在生命线上 |
| `message-outside-lifelines` | 消息跨到了参与者之外 |
| `annotation-out-of-viewbox` | 注释框超出画布 |
| `annotation-text-overflow` | 注释框装不下文字 |
| `annotation-overlap` | 注释框压住参与者或其他注释 |
| `annotation-over-message` | 注释框遮住消息线 |

校验通过后仍需核对业务含义和实际显示效果。如果还有交叉，先用 `--diagnose` 查看两条线，再检查分支顺序、主路径和列。必要时可以局部指定路线。保留业务节点、判断结果和连线，避免为了通过校验改动业务逻辑。

---

## 反解已有的图

`extract_svg.py` 把一个现成的 HTML/SVG 图解析回 JSON，让你能在原图基础上改，而不是从零重画。

```bash
# 反解第 1 张图
python3 scripts/extract_svg.py old.html --svg-index 0 -o build/extracted.json

# 一个文件里有多张图时全部反解
python3 scripts/extract_svg.py report.html --all -d build/extracted

# 先重建原图，核对一致后再编辑 JSON
python3 scripts/diagram.py build/extracted.json -o build/rebuilt.html --check

# 比对新旧两张图的结构是否一致
python3 scripts/verify_render.py old.html build/rebuilt.html
```

SVG 用 `data-id`、`data-lane`、`data-kind`、`data-from`、`data-to` 和连线序号保存节点及关系。反解时保留换行文字和两点直线。老图缺少这些字段时，依据图形位置、箭头、颜色和虚线推断，需要人工核对。

`verify_render.py` 比较节点尺寸、菱形顶点、路径折点、时序线两端、线色、虚实线、箭头标记、文字位置和原图携带的关系标识。输出示例如下。

```
elements: source 35 / rendered 35
maximum coordinate drift: 1.00px
result: MATCH
```

参数 `--tolerance` 改容差，`--svg-index` 指定源图的第几张，`--rendered-svg-index` 指定渲染结果的第几张（默认跟源图一致，源图只有一张时用 0）。

反解出来的 JSON 带 `_legacy_extracted: true` 标记。有些信息（比如判断节点每个出口的文字）在像素和 SVG 文本里已经丢了，反解会打 `warning` 提示，不会假装恢复了。

---

## 退出码

| 脚本 | 0 | 1 | 2 |
| --- | --- | --- | --- |
| `diagram.py` | 成功 | `--check` 或 `--diagnose` 发现错误 | 读不了文件，或 spec 里没有任何可画的元素（仍会写出空图并打 warning） |
| `extract_svg.py` | 成功 | 参数或结构问题 | 读不了文件，或没识别出任何图形（写 `type: unknown`） |
| `verify_render.py` | 一致（MATCH） | 不一致（DIFFERENT） | — |

---

## 目录结构

```
SKILL.md                     agent 使用说明
README.md                    本文件
agents/openai.yaml           Codex skill 元数据
scripts/
  diagram.py                 命令行入口和只读诊断
  model.py                   输入格式转换和文字测量
  layout.py                  泳道、列和主路径布局
  geometry.py                端口和几何计算
  routing.py                 端口分配、路径选择和冲突重排
  labels.py                  连线标签定位
  validation.py              结构、几何和语义校验
  render_svg.py              HTML 与内联 SVG 输出
  sequence.py                时序图布局、校验和渲染
  extract_svg.py             从已有 HTML/SVG 反解出 JSON
  verify_render.py           比对两张图的结构
  check_update.py            检查上游提交，只提醒
examples/                    6 份可直接运行的示例
references/
  diagram-types.md           怎么选图类型
  spec-format.md             JSON 字段全集
  layout-rules.md            布局约定
  quality-gates.md           交付前的检查清单
  legacy-svg.md              旧格式判定规则
tests/
  test_roundtrip.py          渲染 → 反解 → 重渲染的一致性回归
  test_quality.py            文档示例、复杂回路、校验和比对
  test_update.py             更新检查（离线运行）
```

---

## 交付前的检查清单

1. 每条连线都指向存在的节点。
2. 节点 id 唯一且有语义。
3. 节点不重叠、不越出泳道。
4. 连线不穿过无关节点。
5. 每个判断节点都有出口标签，且每个有意义的结果都有路径。
6. 回退、响应、依赖、外部连线用了不同线型，并在图例或注释里解释。
7. 文字装得下节点，长解释挪到注释。
8. 主路径能顺着一个方向读完。
9. 在目标视口里实际看一眼，确认没有裁切、没有指不明白的箭头。

---

## 许可证

MIT，见 [LICENSE](LICENSE)。
