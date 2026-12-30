# 中文简化 · 实验版本

## 110 版 · 同一批 100 句，10 种方案

[完整对照](http://127.0.0.1:8786/report?version=110) · [微调对比](http://127.0.0.1:8786/report?version=110&arms=EFG) · [词汇方案](http://127.0.0.1:8786/report?version=110&arms=DHIJK) · [第 49 句](http://127.0.0.1:8786/report?version=110&q=K49)

查词页的逐句报告链接打开 110 版。勾选要显示的方案，可按题材、篇目、编号和不合格情况筛选。汇总表始终对同一批筛选出的原句计算所有方案。选择“只看不合格”时，选中的方案只要有一种不合格就保留整组对照。A 原文不打分。

* B 用 DeepSeek Flash 逐篇理解、改写和自检，保留自检提示。C 是 Qwen3.5-4B 原始基模。E、F、G 分别载入 108 版的继续 SFT、DPO、GRPO 适配器，并核对 SHA-256。四组共用上下句和同一提示，独立贪心解码。
* H 是传统 NLP + BERT + 规则。I 由本地 Qwen 生成候选，J 对有提示的词位增加小学词表参考，用本地 8B 双向复核候选。这三组按 100 句重新运行，复用相同输入的候选缓存，关闭中文词网。与历史版资源有差异。D 和 K 逐字沿用 109 版的人工词典与按需补词结果。
* 1000 条输出按同一套规则评分。DeepSeek Flash 按文本评审，复用已评过的相同输入，B 和评审模型同源，结果可能存在偏差。已确认的语义错误按原句和输出复核，页面保留初评变动。语义不合格不计综合分，目标命中计零，目标分母不变。目标仅做字面匹配，可能漏掉合理表达。综合分只对合格句求均值，需结合不合格数和原文未改数解读。未逐条人工核验。

在 GPU 机上按顺序用项目虚拟环境执行以下模块。使用现有 MySQL 和原模型环境，教师和评审入口只通过标准输入接收后端密钥。

1. `python -m backend.compare_run`、`python -m backend.compare_teacher`、`python -m backend.compare_nlp`、`python -m backend.compare_score` 运行和缓存推理、评审。仅教师和评分需要 DeepSeek 凭据。更换输入、词表、权重或算法时应同步更换缓存标识。
2. `python -m tests.compare_e2e` 在隔离 MySQL 重放真实结果，校验错位、缺行、改写篡改、错误分数、重复发布、数据库重启和版本隔离。Chrome 核对 1100 行、1000 条评分、10 组汇总、筛选、刷新、移动端宽度、C21/E21、K49 和句法详情。
3. `python -m backend.publish_compare` 校验来源和评分后事务发布。110 版初次发布摘要为 `15c6c374685f5da1930670ed850a889387296c999a566798e473b6ed1b7500b2`。已发布的 108、109 版各自保留。再次运行相同结果不增加代次，禁止无条件覆盖不同结果。

## 109 版 · 按需查词评测

[全部 100 句](http://127.0.0.1:8786/report?version=109) · [新增 64 句](http://127.0.0.1:8786/report?version=109&scope=新增) · [复核提示](http://127.0.0.1:8786/report?version=109&scope=复核) · [108 版原报告](http://127.0.0.1:8786/report?version=108)

前 36 句保留 108 版原文和顺序。第 37–100 句新增 32 句模拟新闻、16 句古文和 16 句古诗。全量共 46 句新闻、18 句古文、36 句古诗。清单与参考表达在 `backend/eval_cases.py` 中，发布前核对规范化原句，检查新增项是否与已登记训练和验证原句相同。此检查不能排除近义改写或基模预训练见过的名篇。

A 为原文。D 只从人工词典选词。K 在 D 无可用候选时用 GPU 上的 Qwen3.5-4B 补词。两组共用分词、规则、小学词表及 BERT 排序，均不查中文词网。逐词取首选回填，不重新训练或调用原有整句模型。49 句触发补词。149 个预设目标的字面命中由 43 个增至 54 个，逐句平均小学词库覆盖率从 64.92% 提至 69.28%。这些指标无法证明语义正确。18 句带复核提示，保留实际输出和原始统计，未标注也可能有错。

在 GPU 机项目根目录、MySQL 服务已启动时，用项目虚拟环境执行以下命令。

1. `python -m backend.eval_run` 运行评测，独立缓存存入 MySQL。更换模型、词表或排序规则后先更新评测缓存标识 EDITION。
2. `python -m tests.eval_e2e` 用隔离 MySQL 重放，检查拒绝缺项和乱序、重复发布、重启读取、300 行正文、题材筛选、K49 复核提示、刷新、移动端宽度和跨版切换。
3. `python -m backend.publish_eval` 发布 109 版。相同快照重复执行保持代次不变。初次发布摘要为 `2ae3a06b6d6d034d47a009d909f6fd90950619c3179cdf10099e4c950d62d653`。
4. `python -c "from backend.db import Store; from tests.version_check import live; live(Store(),'http://127.0.0.1:8786')"` 对运行中的各版本逐行核对 MySQL 和网页，检查旧版评分、筛选保留和刷新。

## 按需查词

[打开查词页](http://127.0.0.1:8786/words)。在项目目录执行 `.\start-words.ps1` 会通过 SSH 启动远端本地模型服务并打开网页。保留启动窗口，按 Ctrl+C 结束。这个入口不需要 DeepSeek 密钥。服务运行期间，原有逐句报告也可在同端口查看。

输入原句，选中目标词或让 LTP 自动找词。程序保护引文、专名和数字，优先使用人工词典，按小学词表、规则及 BERT 相似度筛选。有候选可用就返回。否则只查同一原句、词位、词性、题材和算法配置的 MySQL 记录。未命中时才将缺词合为一次请求，使用 GPU 上的 Qwen3.5-4B 和 BERT 提取的小学词表提示生成候选。按需入口不查中文词网，不读取批量试验候选，也不启动 8B 复核。仅提供放回原句的预览，相似度不能证明同义。

React 使用 POST /api/words 和 GET /api/words/{id}。MySQL 表 live_syn_cache 保存缺词查询结果，live_syn_result 保存完整查词记录。模型或校验出错不提交。GPU 与分词进程空闲约三分钟后释放，首次加载会比连续查词慢。原有 H、I、J 历史实验保留各自流程。

在 GPU 项目根目录用 .venv 运行 `python -X utf8 -m unittest tests.test_demand tests.test_j tests.test_i tests.test_h_news tests.test_nlp_h tests.test_precision tests.test_report_words tests.test_quality`，35 项通过。路由测试使用模型替身，覆盖同句合并、跳过词网、受保护词、上下文隔离、并发查词和失败重试。正式服务启动后，`python -X utf8 -m tests.words_e2e` 从正式库只读小学词表，使用独立测试数据库，在真实 Chrome、FastAPI、LTP、BERT 和 Qwen 上验证“前往”走词典、“修缮”首次生成、重复查询命中缓存、移动布局、刷新和数据库重启。三次查词的生成模型调用数分别为 0、1、0。截图保存在 GPU 主机 tmp/pdfs/demand.png。

## 实验 108 · 生成前给 Qwen 小学词表

[逐句报告](http://127.0.0.1:8786/report?version=108) · [J19 的数量表达](http://127.0.0.1:8786/report?version=108&q=J19) · [J36 的错误候选](http://127.0.0.1:8786/report?version=108&q=J36)

以 107 为只读基线，沿用 36 句、73 个词位及原有 A 至 I 各行。先从人工词典取参考表达，无条目时按词性查中文开放词网。与 11,677 条小学词表比对，将整词和可完全用表内词拼出的短语分开交给本地 Qwen3.5-4B。提示允许提出表外说法或放弃。39 个词位匹配到提示，另外 34 个沿用 I 的候选。未给词表的分支复用 107 的同一模型原始生成，两边提示文本和批次组成有差异。

两边都合并人工词典、词网和 4B 建议，再用本地 Qwen3-8B 在原句里交换词对顺序，要求两次同义选项的输出分值均高于不同义选项。两次判断共享模型，不能当作两份独立证据。新闻中原有受保护的事件词保持不变，补查名词需要词网支持。新闻中仅有词网支持的候选也需满足掩码命中和 0.89 相似度。两边执行相同的规则检查、BERT 排序、词频和小学词库筛选、句法改写。只在输出后用测试卡做字面匹配。

| 指标 | 未提供词表 | 提供词表 |
|---|---:|---:|
| 39 个词位的 4B 候选总数 | 82 | 43 |
| 整词收录 | 50 | 31 |
| 可完全用表内词组成，含整词收录 | 67 / 82 | 41 / 43 |
| 至少一个表内可组成的 4B 候选通过 8B 判别 | 32 / 39 | 31 / 39 |
| 全部 36 句平均小学词覆盖率 | 70.47% | 70.20% |
| 全部预设目标命中 | 23 / 53 | 23 / 53 |
| 新闻 14 句平均小学词覆盖率 | 82.21% | 81.52% |
| 新闻预设目标命中 | 12 / 19 | 12 / 19 |

生成前给参考词使候选更集中，36 句中的 6 句发生变化。H 组全部目标命中 29 / 53，I 组 15 / 53，J 组 23 / 53。H 有针对此批句子的人工规则。预设目标只认示例表达，词表能拼出一个词也不能说明读者理解了它。整组语义和真实读者理解均未独立评分。

初试用 BERT 检索近邻时出现“老者 → 老鼠”，正式版去掉了近邻提示。用整句蕴含判断时会错放“复工”，过严的判别提示又误删“伐薪 → 砍柴”。正式版改用带正反例的词对判断。它能拒绝“养蚕 → 养蜂”和“运营 → 复工”，也会错放“科学馆 → 科技馆”，由新增名词规则拦截。测试集已用于调试，结果只反映这批样本。

### 复现和验收

在 cs5478 的项目根目录使用现有 107 快照、MySQL 实例、.venv、.venv-h、.qlora 和本地权重。生产实验不需要外部模型 API。MySQL 表 j_local_cache 按模型、输入和提示摘要隔离缓存。以下命令使用 .venv 的 Python。

```powershell
python -X utf8 -m backend.publish_j --preview
python -X utf8 -m backend.publish_j
python -X utf8 -m tests.j_pairs
python -X utf8 -m unittest tests.test_j tests.test_i tests.test_h_news tests.test_nlp_h tests.test_precision tests.test_report_words tests.test_quality
python -X utf8 -m tests.report_e2e
```

正式快照 108 第 2 代摘要为 f3c05ee66db3d9bb989df0c3dfe735b7571ee123c8d0ff119974dfe27988f5ed。正式 GPU 用本地 4B 和 8B，单独设计的 12 对同义例和 12 对反例均通过。31 项单元和回归测试通过。隔离 MySQL 的 tests.report_e2e 使用模拟 4B 与 8B、真实 BERT，最初发现纯词网候选可能缺少掩码支持。改在排序前检查，重跑完整测试通过，正式指标不变。正式 Chrome 只读 tests.version_check.live 核对版本切换、搜索、刷新、移动布局与 MySQL 回读。示例截图见 [J19](tmp/pdfs/j108-guided.png)。

## 实验 107 · 本地 Qwen 提供候选，BERT 和规则选择

[逐句报告](http://127.0.0.1:8785/report?version=107) · [查看 I18](http://127.0.0.1:8785/report?version=107&q=I18)

I 组通过 SSH 在 cs5478 的 RTX 5070 上运行。先按 106 准备模型与词表，再使用项目 .qlora 环境和 weights/Qwen3.5-4B 本地原始权重。使用 NF4 量化、贪心解码、关闭思考，不挂载 LoRA。每个词位仅输入原句、位置、题材、词性和目标词，不提供其他行的答案。生成失败时不回退到外部 API。试验初期有 8 次 Flash 请求，旧候选与本地缓存表隔离，未用于 107 的 I 行。B 等原有组沿用 106 的快照。

```powershell
.\run-i.ps1 -WarmOnly
.\run-i.ps1 -Offline
.\run-i.ps1 -Text "何时恢复运营，尚未确定。" -Details
```

默认查 MySQL 表 i_qwen_candidate，以模型修订、提示词和词位上下文区分缓存。只对未命中项调用本地模型。-Offline 禁止重新生成候选，仍会运行本地 BERT。文本模式按新闻处理，不发布版本。批量模式依赖 106 的 36 组数据，默认追加 I 到独立版本 107。可指定 -Version 另存，覆盖变更须提供 -ReplaceGeneration 和当前代数。

程序保留 H 的词位、LTP 分析、BERT 排序和句法规则。40 个共有词位收到 83 个候选，经过额外的指代、时间、否定等检查后参与排序。33 个补查词位的 69 个候选仅展示，以免生造无关表达。共实际替换 30 处。网页可展开查看候选、模型给出的词义、排除原因、相似度与最终句式。

| 相同输入 | H 平均小学词覆盖率 | I 平均小学词覆盖率 | H → I 词库外词次 | H → I 预设目标命中 |
|---|---:|---:|---:|---:|
| 新闻 14 句 | 82.64% | 81.34% | 22 → 23 | 16 → 8 / 19 |
| 全部 36 句 | 71.14% | 68.39% | 73 → 78 | 29 → 15 / 53 |

按 backend.precision.card 的示例词做字面匹配，目标表达须出现在输出且未出现在原句，多字原词须已消失。该统计会漏掉其他可接受表达。未复核整组语义，规则曾针对本组样例调整，不能据此推断新数据上的表现。

验收记录覆盖 26 项单元及回归测试（tests.test_i、tests.test_h_news、tests.test_nlp_h、tests.test_precision、tests.test_report_words、tests.test_quality），tests.report_e2e 使用隔离 MySQL 和模拟候选验证缓存缺失、数据不完整、版本创建与切换、刷新及布局。正式环境使用真实本地 Qwen 生成 73 个词位，离线重读 73 项命中。tests.version_check.live 验证 Chrome、FastAPI、MySQL 快照回读和移动端布局，截图在 GPU 主机 tmp/pdfs/i107-real.png。正式 107 第一代摘要为 887d43ececd8d2feee14668d1d5739372ad4cfab17b5b1a49a17cc02f66d6a81。

## 实验 106 · 只改进 H 组新闻

[看 H18 两版对照](http://127.0.0.1:8785/report?version=106&q=H18) · [查看整份报告](http://127.0.0.1:8785/report?version=106)

在 GPU 主机安装下文的 H 组依赖后，用 `.\.venv\Scripts\python -X utf8 -m backend.h_wordnet` 获取 [Chinese Open Wordnet](https://github.com/omwn/omw-data/tree/406bf83b3c507a3d1f26e88252d5d66893fd36bf/wns/cow)（Francis Bond、Shan Wang）。程序核对摘要，在 weights/nlp/cow 保留原始数据库和 LICENSE。前端更新后执行 `npm --prefix frontend run build`。运行时只读本地权重、词网和项目 MySQL。

```powershell
.\run-h.ps1 -News -Text '若明天下雨，比赛将取消。' -Details
.\run-h.ps1 -News
```

文本模式处理自选新闻。批量模式要求有 105 快照，以 104 为共同来源，默认发布到 106。新闻的篇目由固定测试集的题材清单筛选，算法只接收原文与小学词表。保留其余 22 句 H 结果和全部原模型配置、正文、评分。若需另存可以使用空闲的 `-Version` 编号。没有 `-News` 时仍运行原来的 H 程序。

- `backend/h_news.py` 先匹配短语及词性，保护引文、数量和实体，按搭配检查范围、否定和条件。只允许明确保留否定的词组转换。数量前移、说明原因、条件、时间、办理要求和人数比较有各自的句法条件。
- `backend/news_bert.py` 生成单字和双字掩码建议，双字用首字约束次字。词网自动扩展需要词性一致、BERT 预测命中、更高词频、小学词覆盖和相似度至少 0.89。人工词典中的候选也按语境评分，最低相似度 0.56。候选排序使用上下文相似度、平均对数概率、词频、词库内外变化和长度。生成后重放规则并核对数字和保护内容。所有掩码分都只表示语言模型预测，不能代替语义正确性。
- H 行显示 105 旧句与本次结果。阅读难度只提供词库覆盖、差异度和替换记录。报告使用的 14 句新闻已在开发时查看，不能用作独立泛化证据。语义未评分，不能将 H 的保留原句或未标红理解为通过。

### 106 回归

用项目 .venv 运行 `python -X utf8 -m unittest tests.test_h_news tests.test_nlp_h tests.test_precision tests.test_report_words tests.test_quality`（词频在两项规则单测中使用固定值）、`python -X utf8 -m tests.test_h_news --real`（16 句额外新闻，真实 LTP、词频和 GPU BERT）和 `python -X utf8 -m tests.report_e2e`（隔离 MySQL，先前的 G 行用模拟数据，H 行真实推理）。正式服务用下文的 tests.version_check.live 只读复核。以上测试都不会请求生成式模型。

实测记录（106 首次发布，摘要 649189674463e126ff9ca2fbd0a65b271f6095707e3ef48c9a8f2a87148c1fec）。22 项单元测试、16 句模型回归、隔离库网页流程及正式服务七个版本的只读浏览器复核通过。对比 105，14 句新闻逐句平均词库覆盖率从 80.54% 到 82.64%，词库外词次从 25 到 22，句法调整从 0 到 9 句。按 precision.card 的固定短语在输出中做字面检查，19 项中匹配数从 12 到 16，不含语义评判。词网产生 4 个额外候选，最终均未采用。不能将提升单独归因于词网或 BERT。原有 216 行和非新闻的 22 行 H 数据与 105 一致。

## 实验 105 · 独立 H 组

[打开 H1](http://127.0.0.1:8785/report?version=105&q=H1) · [全部 36 句](http://127.0.0.1:8785/report?version=105)

在已连接工作台服务的项目目录运行下列 PowerShell 命令。脚本通过 SSH 在 cs5478 上计算。新稿通过标准输入传输，只有批量发布模式写入实验记录。

```powershell
.\run-h.ps1 -Text '校方尚未决定是否在下周购置新设备。若明天有雨，活动可能改为线上举行。'
.\run-h.ps1 -Text '小区将增设座椅。' -Details
.\run-h.ps1
```

默认从 104 的 MySQL 快照提取 A 行，由程序生成 H1 至 H36。A 至 G、训练数据和已有评分逐项保留。重复发布同一快照不增加代数。若算法变化，使用空闲的 `-Version` 创建新版本，或显式传入 `-ReplaceGeneration` 和目标当前代数更新同一 H 实验。来源版本及其他实验不能被覆盖。运行时需启动项目的 MySQL 服务。文本模式每次最多 100 句，单句最多 400 字符。

1. `backend/nlp_h.py` 用 LTP 分词、词性、实体和依存关系，按词界从人工编写的 76 个词及短语中匹配候选。保护实体、数量和部分限定词。词典覆盖有限，开发时已查看固定测试集，结果不代表独立泛化能力。
2. `backend/h_bert.py` 在 GPU 上对原句和单处替换句编码，按字符位置取词段均值向量，计算余弦相似度。低于 0.50 的候选淘汰，其他候选结合词频差与小学词形组合情况排序。这只是上下文相似度，不能证明同义。
3. S1 尝试前移句尾地点，S2 尝试拆分有独立主谓关系的分句，S0 保留句式。先在原句上确定词段，再执行合并和语序调整。现代汉语分析器处理古文可能误判。
4. `backend/publish_h.py` 重放检查、复核数字及保护词，计算覆盖率和差异度，再按版本发布。候选、分数、词性、依存关系和规则写入同一份 MySQL 实验快照。未评语义的 H 行不参与综合分及不合格统计。H 不读取其他模型答案或事实卡来生成改写，也不请求生成式模型。

### 远端安装和验收

现有 .venv 负责数据库和发布，.qlora 仅提供 PyTorch、CUDA、Transformers 及 safetensors 运行库。单独安装 LTP 的环境，避免更改大模型依赖。以下为首次安装命令。

```powershell
uv venv --python 3.11 .venv-h
uv pip install --python .venv-h torch==2.6.0 --index-url https://download.pytorch.org/whl/cpu
uv pip install --python .venv-h ltp==4.2.14 transformers==4.49.0 huggingface-hub==0.29.3 wordfreq==3.1.1 jieba==0.42.1 setuptools==75.8.2
.\.venv\Scripts\python -X utf8 -m backend.fetch_nlp
npm --prefix frontend run build
```

在 cs5478 复查可运行 `.\.venv\Scripts\python -X utf8 -m unittest tests.test_nlp_h tests.test_precision tests.test_report_words tests.test_quality` 与 `.\.venv\Scripts\python -X utf8 -m tests.report_e2e`。后者在临时测试 MySQL 中使用模拟 G 数据和真实 LTP、中文 BERT，检查 H 行、筛选、详情、刷新、窄屏、旧版本隔离及错误处理。正式网页按下文的 tests.version_check.live 复查。首次发布 105 生成 36 行，忽略标点有 23 句变化，38 处词汇替换，3 句应用语序或拆句规则。

## 实验 104 · 语义评分校准与逐句复核

[104 逐句报告](http://127.0.0.1:8785/report?version=104) · [103 对照](http://127.0.0.1:8785/report?version=103)（需先启动服务）

- **模型分工**　A 是原文。B 为 DeepSeek Flash（`deepseek-flash`），提供改写示范并参与复核和奖励评分。C 为 Qwen3.5-4B 基模。E 与 F 从同一份输出蒸馏权重分别做继续 SFT 和 DPO，G 从实验 100 的 E 权重开始做 GRPO。工作台的可选本地对照仍加载 V1，与网页实验的选择独立。
- **小学词库**　11,677 个词形用于标黄和统计覆盖率，也参与 GRPO 的基础奖励及难词替换奖励。词库允许模型保留必要的词库外表达。第 9 句把“使者”改成“人”虽然覆盖率高，但角色信息丢失，语义不合格。代码见 `backend/primary_lex.py`、`backend/grpo_reward.py` 和 `backend/replace_reward.py`。
- **本轮改动**　103 与 104 共用起始权重、100 条专项训练句、20 条验证句和 36 条固定测试句。104 在 Flash 的训练评分提示中增加 12 组正反示范，未另训奖励网络。另用 24 组盲测，漏判反例由 2 个降到 1 个，两版均未误拒正例。详见 `backend/semantic_pairs.py` 与 `backend/calibration.py`。
- **报告口径**　104 可切换原评分与事实和简化评分。`backend/precision.py` 为 36 句列出关键事实和 53 个简化目标。严重语义错误不计综合分。合格句的词汇简单度由词库外负担和通俗表达命中各占一半。目标匹配依赖固定短语，可能漏掉其他合理说法。
- **效果边界**　按同一规则复算，103 和 104 的 G 组都通过 31/36 句，命中 37/53 个简化目标。新闻 14/14，古文 2/2，古诗 15/20。只有一篇两句古文，5 个错误均来自《卖炭翁》。这次校准尚未提升主测试通过数。

### 104 验收与复查

在 GPU 主机的项目目录执行下列只读复查。需要该实验的 MySQL 数据、模型归档和已启动的网页服务。仓库不包含真实凭据、数据库和训练权重。

```powershell
.\.venv\Scripts\python -X utf8 -m unittest tests.test_calibration tests.test_cycle tests.test_focus tests.test_grpo_reward tests.test_precision tests.test_primary tests.test_process tests.test_quality tests.test_replacement tests.test_report_words tests.test_zh
.\.qlora\Scripts\python -X utf8 -m unittest tests.test_grpo tests.test_dpo_loss
.\.venv\Scripts\python -X utf8 -m tests.grpo_audit --semantic
.\.venv\Scripts\python -X utf8 -c "from backend.db import Store; from tests.version_check import live; live(Store(), 'http://127.0.0.1:8785')"
```

提交前复核通过 51 项后端测试和 5 项训练测试。奖励审计复算 400 条训练及 40 条验证记录。正式网页只读检查通过版本切换、评分、筛选、窄屏和刷新。复用已保存的真实模型结果，本次提交前未重新训练或请求云模型。

## 早期版本

[100 同条件实验](http://127.0.0.1:8785/report?version=100) · [101 增加 GRPO](http://127.0.0.1:8785/report?version=101) · [原始对照](http://127.0.0.1:8785/report?version=original)

## 实验管理

- backend/experiments.py 的 CURRENT 为默认实验号 100。全局实验号关联训练与验证样本、训练配置、基模修订号、适配器归档、逐句测试输出和评审结果。编号独立于样本数和工作台新闻的编辑版本号。工作台生成仍用原有权重。
- 选择实验编号后，网页可新增版本。目标编号已存在时按钮会明确提示覆盖。请求带来源指纹和目标当前代数，冲突时返回 409。相同编号重新发布时原子切换，新编号独立存在。版本 101 起初由 100 复制创建，第二次发布加入独立训练的 G 行。复制只创建指向已校验快照的独立记录。
- 业务数据在 cs5478 的 MySQL。experiment_version 为当前指向，experiment_history 保存历次发布，experiment_run 存配置，experiment_item 按训练或验证样本、测试组逐条保存。weights/published 下按 SHA-256 存放适配器和配置。切换版本或创建副本不会触发训练或调用模型。版本 100 首次发布指纹为 152536a3db16df50ba69dcf5c1a7ce0a003dbf88924830ef244b43b291c50690。
- 远端服务运行时，在 .venv 运行 python -m backend.publish_control --version 100 发布当前已完成的对照实验。同一结果重复发布保持不变。已存在且结果改变时附带 --replace-generation 和目标当前代数。GET /api/report/latest?version=100 返回配置、报告和版本目录，POST /api/experiments 复制版本，页面关闭不影响已完成的事务。

## 101 · SFT 后追加 GRPO

[逐句报告](http://127.0.0.1:8785/report?version=101) · [第 21 组](http://127.0.0.1:8785/report?version=101&q=G21) · [第 12 组](http://127.0.0.1:8785/report?version=101&q=G12)

- 101 第 2 次发布指纹 bcd88a77edf397034950c404bef05284f8c579381cf1a83cd89ca8ac1b6c7bec。100 未变，101 保留其全部五行，G 从 E 的适配器出发再训练一轮。模型、配置和测试结果关联 experiment_run，后端 grpo_record 记录本轮采样、逐条奖励、验证与原始解码。模型适配器 SHA-256 为 c555d5f7a658731b1df3dfc65713e72371b86e01ca46386fa2feb355202e76f2。工作台默认推理不变。
- 远端 RTX 5070 实测。100 个训练原句每句采样 4 个答案，91 组有不同奖励。按句组内标准化，同批做两次策略更新，共 26 次。学习率 5e-6，裁剪 0.2，KL 系数 0.025，固定 E 权重作参照。用时 341.2 秒（含前后验证，不含最后 36 句测试），峰值 9528 MiB。
- 先对格式、数字和新增专名做规则检查，再用 DeepSeek Flash 对照当前原句、语境和已有优选答案判断忠实度和可读性。严重语义错误为负奖励，其余用忠实度、可读性、固定分母下的词汇简单度及超长惩罚计算。验证集中 10 对事实反例预检均能排序。20 条贪心验证的平均奖励 0.769864 → 0.849797，5 升、7 平、8 降。均值变化主要来自不再把成群候鸟缩小为成群小天鹅。
- 保持原来的网页评审规则，真实 Flash 初评及 Codex 逐句复核。36 句中 E、F、G 语义不合格分别为 5、9、3 句。忽略标点和方括号后，未改动的分别有 3、1、7 句。G5、G10、G11 仍有语义错误。E12 和 E21 的错误在 G 消失，但这两句都是保留原文字词。G 的平均用词覆盖率 75.30%，低于 E 的 76.63%。14 句新闻通知中 G 没有判定为严重语义错误的句子，仍有 29 个词库外词次。测试集较小且重复使用，G 的训练预算更多，不能据此认定 GRPO 更优。
- 远端 .venv 的 python -m backend.grpo_run 从后端标准输入取得凭据，启动 .qlora 的 backend.grpo_gpu。训练结束后运行 python -m backend.publish_grpo --judge 评测，语义复核完成后 --publish 发布。重试校验已有权重并复用记录，禁止覆盖其他实验。首次写入时发现 MySQL JSON 浮点末位舍入，修正为只对统计元数据保留十位小数，完整精度仍在权重目录 complete.txt。复用权重重新解码后入库。python -m tests.grpo_audit 已复算 400 个训练奖励及 40 个验证奖励，并核对原五行、权重与实验记录。
- .venv 的 python -m unittest tests.test_grpo_reward tests.test_quality tests.test_report_words tests.test_zh tests.test_process tests.test_primary tests.test_cycle 通过 35 项。.qlora 的 python -m unittest tests.test_grpo tests.test_dpo_loss 通过 5 项。tests.report_e2e 在隔离 MySQL 下用模拟评审与 G 行测试缺行、起点错误、搜索、刷新、代数和跨版本隔离。正式服务 tests.version_check.live 验证 100 的 180 行和 101 的 216 行、评分、筛选、移动端布局及 G21 刷新。截图 tmp/pdfs/grpo-101.png。

## 100 实验及评审

- 两组从同一 E 蒸馏适配器开始，使用同一模板、100 条训练原句和 20 条验证原句，种子 314，有效批量 4，学习率 1e-5，两轮各自按验证损失选取第 2 轮。E 继续 SFT，仅优化优选答案。F 采用 DPO，beta 为 0.15。训练集保留 44 对表达偏好和 56 对事实反例，验证集各 10 对。训练和验证各自配平优选答案长短方向。共 57 条反例由 Codex 补写，样本冻结在 MySQL 中。
- 远端 .venv 的 python -m backend.controlled --train 调用 .qlora 训练与推理，已完成的中间权重及记录会复用。python -m backend.control_review --judge 对新增输出调用真实 Flash，密钥通过后端标准输入提供。评审分两次请求，忠实度看原文和上下文，自然度与简洁度只看改写。复核记录按输入及初评摘要写入 review_audit。python -m backend.control_review --publish 需要已有逐句复核，无匹配记录拒绝发布。发布指纹必须与当前分词和真实结果匹配。
- 语义忠实度 0 至 2 判不合格，显示理由且不计综合分。其余按忠实度 45%、词汇简单度 25%、自然度 20%、简洁度 10% 计算。简单度用原句词数作固定分母，至少 6，词库外词次数作扣分项。用词分仍为覆盖率。评审为 DeepSeek Flash 初评和 Codex 语义复核，未经过人工双盲标注，36 句也未用于独立学校实测。
- 本次 36 组不合格数 B 3、C 26、E 5、F 9。E 和 F 平均覆盖率分别为 76.63% 与 80.77%。100 的 F20 去掉了“可能”，原始对照的 F28 把未到场改成未上课。评估对语义仍有主观判断。
- 复测命令为 .venv 下 python -m unittest tests.test_quality tests.test_report_words tests.test_zh tests.test_process tests.test_primary tests.test_cycle（33 项），.qlora 下 python -m unittest tests.test_dpo_loss（2 项），以及 .venv 下 python -m tests.report_e2e。隔离 MySQL 使用固定模拟评审和版本数据，覆盖重新评分、故障回滚、重复发布、创建 101、覆盖 100 后 101 保持原结果、过期更新拒绝、页面确认覆盖、重启后读取。初次建表的外键权限问题已改为事务内校验，无需提升账户权限。
- 正式版本使用真实模型输出和真实 Flash 初评。tests.version_check.live 与 tests.report_e2e.chrome 已通过 Chrome 操作、刷新、跨版本筛选、窄屏、正文和分数复核。核验两个编号的数据及权重指纹，原 324 条正文、差异度、原 PDF 和工作台历史保持一致。截图在 tmp/pdfs/report-100.png 和 tmp/pdfs/report-f28.png。

## 原始对照与历史验收记录

[网页五行报告](http://127.0.0.1:8785/report) · [四行存档](output/distillation-comparison.html) · [打印版和架构说明](output/pdf/chinese-simplification-v1.0.pdf)

## 固定输出

同一编号始终指向同一条原句。模型名和编号独立占一行，报告正文在下方。

|行|模型|含义|
|---|---|---|
|A|原文|逐句编号，输入中的方括号转成中文双引号|
|B|DeepSeek Flash|全文提取事实、逐句简化、核对语义和可读性，只重写问题句一次|
|C|Qwen3.5-4B|NF4 基模，不加载适配器，完整保留重复、串句和空标记|
|E|Qwen3.5-4B 输出蒸馏|同一基模加载 compare-v1-4b-answer，显示提取的改写正文，数据库保留完整回复|

## 工作台

双击“启动中文新闻简化.cmd”。React 通过 SSH 本机转发连接 cs5478 的 FastAPI，远端项目专用 MySQL 是业务数据源。前端默认勾选本机对照，POST /api/news 发送 compare=true。关闭对照时仅生成 A 和 B。GET /api/news 读取历史，PUT /api/news/{id} 复核 B，POST /api/check 仅预览分句。保留旧记录最初的标签和结果。完备性检查失败不写入半份结果。

B 使用后端私有配置访问 DeepSeek。C 与 E 在同一 GPU 进程先后运行，读取相同的原句和相邻原句，不接收 B 的答案。人工复核状态只针对 B。小学六年级为目标阅读水平，没有词表认证。部分模型输出有事实错误。历史报告仅供查阅，未作为当前输出基线。

## 版本与复现

- 项目主环境 .venv 用 Python 3.13、requirements.txt 和 MySQL 8。配置字段见 backend/.env.example。前端在 frontend 中运行 npm ci 和 npm run build。
- GPU 环境 .qlora 用 Python 3.13、torch 2.11.0+cu128、bitsandbytes 0.51.0、transformers 5.27.1、peft 0.22.0、accelerate 1.16.0。原始大权重未打包，使用 .venv 下 python -m backend.fetch_qlora 4b 按版本获取，脚本检查每个分片的大小和校验值。版本 851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a。
- 输出蒸馏学习 73 条 Flash 最终答案，4 位 QLoRA，秩 8，alpha 16，种子 314，微批量 1，有效批量 4，固定 2 轮。E 的适配器、配置和实验元数据在 weights/compare-v1-4b-answer。重新训练请在数据库空闲时用 .venv 运行 python -m backend.process_data 新版本号，依赖站点 MySQL 的 flash_lessons 教师记录。已完成的权重受写入保护。
- 报告含 36 条独立评测原句。快照中的 CSV 为评测导出，供离线重建报告，不充当工作台数据库。命令 python -m tests.process_report 校验并生成 HTML。打印版用 .venv 安装 pypdf 后运行 python -m tests.baseline_pdf。PDF 包含 18 页对照和第 19 页架构附录。重新调用云模型可能改变结果，应在副本中实验。

## 验收

真实远端 RTX 5070。python -m unittest tests.test_zh tests.test_process 通过 11 个用例。python -m tests.e2e 使用隔离 MySQL、真实 Chrome、Flash 和 4B GPU 模型验证生成、顺序、复核、版本冲突和刷新。模型失败用模拟响应测试。移除退役运行环境后重复通过。HTML 在 320 至 1200 像素的 7 种宽度检查了 144 行正文；PDF 逐页提取全部文本，与原始输出核对并抽查渲染。

## V2 循环训练验收记录

2026-12-22 在 cs5478 的 RTX 5070 上完成。工作台仍使用 V1。打开 output/cycle-v2.html 可按篇目与轮次查看数据、36 条测试结果和抽查意见。

- 500 个新训练句对分五批，每批使用不同的 100 条。每批含时事 15、模拟新闻 37、古诗 42、文言文 6。来自同一篇的句子可以分布在不同训练批。20 个验证句对来自另外 4 篇，五轮复用，不参与梯度更新。原有 73 条训练样本未混入 V2。新闻和时事共 25 篇，403 至 498 字。模拟稿是虚构情境，时事稿按公开材料重写，来源链接见报告。教师输出经过自动复核，未逐条人工审定。
- 数据由远端专用 MySQL 的 reading_pool_v2、reading_release_v2 保存。候选由 backend.reading_pool 和 backend.reading_repair 调用真实 DeepSeek Flash 生成与复核。前者的 classics、news 读取标准输入第一行密钥，current 另读第二行 Base64 编码的 UTF-8 JSON 数组，每项为篇名、公开链接、参考材料。请通过后端私有配置注入密钥。重跑生成可能产生不同结果，已冻结集合只从数据库复读。
- 项目数据库空闲时，在远端 .venv 运行 python -X utf8 -m backend.cycle_data，按版本指纹复核并导出 train、valid JSONL。已重启 MySQL 复读，指纹一致。末尾加 --train 调用 .qlora 训练，仅用于不存在已完成 V2 的环境。微批量 2，有效批量 4，共 125 步，学习率从 0.00005 起每批后乘 0.85，LoRA 秩 8，种子 314。验证集逐句平均损失依次为 1.69756（基模）、0.66798、0.63932、0.62131、0.59841、0.62086。保留第 4 轮，实际使用前 400 条。训练循环计时 156.7 秒，显存分配峰值 4532 MiB。
- 适配器在远端 weights/compare-v2-4b-answer，adapter_model.safetensors 的 SHA256 为 AE8AD0D754098DDD00D1837A5D66F8397DAA6F64D08FD4FD99D6B3AE39CE6571。用 .qlora 的 python -X utf8 -m tests.cycle_eval 单独重载并生成 36 条，格式合规 36 条。V2 在《卖炭翁》第 4、11 句仍有明显语义错误，自动规则未发现这两处。V1、基模和教师的对照使用先前封存的实测 CSV。
- 在 .venv 运行 python -X utf8 -m unittest -v tests.test_zh tests.test_process tests.test_cycle 通过 18 项，含模拟响应测试、发布指纹、错位、缺失、重复、上下文泄漏和批次错误。python -X utf8 -m tests.cycle_report 在真实 Chrome 离线检查 320 和 980 像素的测试、验证、训练筛选，五轮数量，铁路原文展开，《卖炭翁》抽查和重置。已核对本机四份 cycle-v2 导出与远端 SHA256 一致。此次仅修改训练链路和离线报告，未重新验收工作台 React 与 FastAPI 的线上流程。

## 纯正文提示复测

工作台 C、E 和报告 C、E、F 现在只要求输出改写正文，训练目标也直接使用教师答案。本次没有重训，保留 V1 与 V2 的训练元数据。旧版适配器仅额外接受已知旧提示指纹。工作台保留 c_raw、e_raw，正文只去除首尾独立格式标记，多行回复会提示核对。旧数据库记录、历史 PDF 和压缩包保持原样。旧 HTML 在本机 output/previous-prompt 中。

- 远端 .qlora 运行 python -X utf8 -m tests.plain_eval。36 条同题，三组生成所用完整提示指纹均为 7b0fc4f906a456cd86050376d0422b197a310fa2012c92a939d9398988888134。output/plain-base.csv、plain-v1.csv、plain-v2.csv 各 36 条。108 条原始回复均与展示正文一致，基模第 12、34 句为多行。基模仍会串句，V2 第 11 句仍有主体错误。
- 远端 .venv 运行 python -X utf8 -m unittest tests.test_process tests.test_zh tests.test_cycle，21 项通过。python -X utf8 -m tests.e2e 在隔离 MySQL 中使用真实 Chrome、React、FastAPI、DeepSeek Flash 及 RTX 5070 检查提交、原始回复、正文、人工复核与刷新。另用模拟响应验证错误和冲突。
- .venv 运行 python -X utf8 -m tests.cycle_report 和 python -X utf8 -m tests.process_report，Chrome 通过原文逐句对照、首句正文、筛选、重置和窄屏布局检查。两份 HTML 及三份 CSV 已核对本机与远端 SHA256 一致。

## 小学毕业词库试验

独立于工作台，无权重更新。大陆口径参考厦门大学 https://ncl.xmu.edu.cn/info/1017/2844.htm 发布说明。第三方电子版 https://github.com/zispace/hanzi-words-cycb 固定版本 712fb0f0c420f6ceca0778ca46eb3cc3cbc5a9d8。收录与原书统计略有差异。远端 .venv 运行 python -X utf8 -m backend.primary_lex 可导入 MySQL compulsory_lex 并导出 output/primary-1-6.txt 和同名 TSV。原始文件 17079 条记录，15003 个词形，取最早学段为小学的 11677 个词形，111 个兼有第四级信息。不对同形异义自动判义。

在远端项目数据库空闲时依次运行以下 Python 模块。初次生成需要联网和模型环境，真实密钥从后端私有配置通过标准输入传给需要调用 Flash 的模块。数据库已有结果时按试验版本复读。
- backend.word_pilot 与 backend.word_trial、backend.word_audit 为先导实验，按香港教育局字词表抽查 50 项。后两个模块需要 Flash。仅复用先导实验的无词表教师基线。
- backend.primary_trial 需要 Flash。大陆三组试验共用 20 句，两句为一篇。按 jieba 0.42.1 分词，四级词作提示，短语组增补基于场景的人工建议。短语按试验句设计，不能据此推断新文章的整体效果。真实 Qwen V1 在 .qlora 上运行，真实 DeepSeek Flash 负责教师输出与事后自动复核。初版学生复制了提示中的场景注释，已将场景判断移到程序并重跑，保留两版 MySQL pilot_runs 数据。最终试验 bf4d47e541249c4c8722220887e5f7895ac4fe7941a27d3bcfe141a7735e5bf5。
- python -X utf8 -m tests.primary_report 复读数据库，导出 output/primary-lexicon.html 并在真实 Chrome 的 360、1000 像素宽度检查查询、模型切换和篇目筛选。python -X utf8 -m unittest tests.test_primary tests.test_zh tests.test_process tests.test_cycle 通过 25 项。三个导出文件的 SHA256 已核对本地与远端一致。未改工作台 React、FastAPI，未重跑工作台端到端测试。

## 逐句网页与黄色词库标记

output/distillation-comparison.html 默认展示 19 页 PDF 存档，可切换到纯正文复测版。原版回复和附录以 PDF 为准，用词分和标黄由网页补充。分词按 tests/sentence_diff.py 的设置，原文仅标黄，B、C、E 显示原文差异、命中数和词库外比例。专名和古文存在误分风险。

在远端项目 .venv 运行 python -X utf8 -m tests.process_report。使用原 PDF、历史和复测 CSV、词库导出及 tmp/pdfs/lib 中的 pypdf。已逐页匹配存档 144 条正文与第 19 页附录，真实 Chrome 核对两版各 144 行正文及黄色标记，验证版本和篇目切换、正文搜索、附录跳转、重置及 320 至 1200 像素共 7 种宽度布局。原 PDF 保持不变。

## 网页第五行 F · SFT + DPO

只在网页测试报告中添加 F。E 使用 Flash 最终答案的监督微调，F 从 E 的适配器继续训练。工作台生成和旧 PDF 保持原样。

- cs5478 的 MySQL 中 dpo_pair 保存候选、偏好和理由。DeepSeek Flash 提供候选，再打乱顺序交给同一模型另一次请求评选，部分候选回退到既有教师答案。偏好是模型判断，人工抽查不覆盖全部数据。dpo_manifest 的 screened1 冻结 100 对训练、20 对验证。与 36 句测试集隔离。服务开启时用 .venv 的 python -X utf8 -m backend.dpo_data 核对清单。仅首次准备时用 --generate 并从后端标准输入提供密钥。
- 初次训练加 --train，由 .qlora 加载 E 并预计算每个回答的参考对数概率，beta 0.15、学习率 1e-5、有效批量 4、两轮，按验证损失选第 2 轮。耗时记录 89.6 秒，显存峰值 9367 MiB。结果在 weights/compare-v1-4b-dpo，拒绝覆盖。用 .qlora 的 python -X utf8 -m tests.dpo_eval 按 E 的相同提示、顺序和贪心解码导出 output/plain-dpo.csv。该命令会重新生成导出，复测请在副本中进行。
- 已有四行报告、模型和导出后，服务运行时用 .venv 的 python -X utf8 -m backend.import_dpo 追加。report_dpo 在一个事务中保存 36 条原始输出、正文、词段、分数和来源指纹。重复导入校验一致，错序、缺失、冲突均拒绝。初次导入时的网页报告摘要 524dcdc539ca2e6fb5f4a91774de2b19f5dd9d8a7f986f699403a9d58a3860a0。旧报告和新闻记录重启前后指纹一致。
- 本轮通过 .qlora 的 python -m unittest tests.test_dpo_loss 两项损失测试、下列 .venv 的 25 项单测及 tests.report_e2e。隔离库验证损坏时返回 503，原 PDF 仍可读。正式服务通过 Chrome 只读复测，逐项核对 180 行正文与 144 组评分，首组截图 tmp/pdfs/report-f1.png。错误重试使用模拟 HTTP 故障。
- 修正分词后，逐句用词分均值 E 77.29、F 79.73。F 提高 16 句，持平 5 句，降低 15 句。E 共 380 词次，F 共 488 词次，词库外分别为 79、90 词次。第 28 句 F 添加了“上课”的情境，不能据词库覆盖率判定语义更准确。

## 分词修正及验收

- backend/report_metrics.py 中的 word_spans 统一提供评分和标黄的词界。处理部分数词和量词组合，以及“月光照下来”等明确动词语境。保留“光照充足”“月光照射”和固定词。规则未覆盖所有古诗和歧义词。原词库、模型输出、差异度和 PDF 文件不变。
- 已导入的数据库在远端服务运行期间用 .venv 的 python -X utf8 -m backend.rescore 原子重算。先验指纹，校验失败回滚，重复执行无变化。两个接口共核对 324 条，62 条评分或标黄有变化，其中网页 180 行中 31 条模型评分和 3 条原文标黄变化。当前网页指纹 72100bfed754cd062dba6755e47b42405604ee954c426fa40b0d7826726ef7c4。
- 修复前 tests.test_report_words 复现 2 项失败和 1 项标黄异常。修复后 python -X utf8 -m unittest tests.test_report_words tests.test_zh tests.test_process tests.test_primary tests.test_cycle 通过 29 项。python -X utf8 -m tests.report_e2e 在隔离 MySQL 下重建旧分词，测试写后失败回滚、重复升级、重导、重启和 Chrome 操作。正式服务另用 tests.report_e2e.chrome 复测。选《静夜思》搜索 F13 后刷新，E13 为 8/8，F13 为 11/11，均无标黄。截图在远端 tmp/pdfs/report-f13.png。

## React 逐句测试报告

入口为 http://127.0.0.1:8785/report 。双击“启动中文新闻简化.cmd”，在原工作台点“逐句测试报告”，也可在项目目录运行 .\start.ps1 -Report。连接由启动脚本持有，若断线可重新运行。已有同版服务时复用本机转发。FastAPI 和 MySQL 仍在 cs5478 运行，只监听回环地址。网页查阅不触发模型调用。

- React 组件 frontend/report.jsx。页面统一显示纯正文结果，篇目和关键词保存在网址查询参数中。旧链接中的 edition 自动移除，保留搜索条件。GET /api/report/pdf 和 GET /api/report/latest 返回固定报告的两版数据，GET /api/report/source.pdf 返回原件。后端不依赖静态报告或浏览器存储。A 只显示标黄和原文，B、C、E、F 直接显示用词分、原文差异度和词库内外统计。
- 初次迁移在远端服务停止时运行 .venv\Scripts\python -X utf8 -m backend.import_report。准备原始 PDF、历史及复测导出、旧版测试组件和 pypdf，按已有项目配置读取 MySQL 词库。核对 19 页 PDF，按固定版本的词库在后端生成分数和标黄位置。report_source、report_sentence、report_line 由导入命令初始化，重算只更新词段、指标和指纹。报告源文件、附录、两版各 36 组共 288 条记录统一提交。相同导入可重复执行，版本冲突拒绝覆盖。原有 news 表不做变更。前端在 frontend 下 npm run build。
- 正式导入前后 1 条既有新闻的 ID、复核状态、版本及内容指纹一致。报告摘要 eb4f1ffcc8d54f41805d41ebc1abbca42ade2aca9185141b049dad98de3db795。两版均已通过本机 SSH 转发检查，页面、脚本、样式、两个数据接口及 735785 字节的原始 PDF 均返回 200。
- 远端 .venv 的 python -X utf8 -m tests.report_e2e 使用隔离 MySQL，验证空库、导入缺失、重复导入、冲突、重启、接口、真实 Chrome 操作，以及 320、390、720、1080 像素宽度布局。接口核对两套存档的正文和黄色标记。Chrome 验证统一报告入口及两种旧链接、A 不评分、144 个可见分数和明细、检索 F1 和 E1、筛选保存、空结果、重置、附录及模拟 HTTP 503 后重试。相同 Chrome 只读流程已在正式服务复测，截图在远端 tmp/pdfs/react-report.png。
- python -X utf8 -m tests.e2e 已另跑隔离工作台，真实 Flash、RTX 5070、Qwen 基模和蒸馏版通过生成、人工复核及刷新，服务故障分支使用模拟响应。python -X utf8 -m unittest tests.test_primary tests.test_zh tests.test_process tests.test_cycle 已通过 25 项。

## 实验 102 · GRPO 难词替换奖励

[101 对照](http://127.0.0.1:8785/report?version=101) 和 [102 报告](http://127.0.0.1:8785/report?version=102) 分别从 100 的 E 组 Qwen3.5-4B SFT 权重出发。保持同样的 100 条训练、20 条验证、36 条测试、提示、学习率和随机种子。每个训练输入采样 4 个候选，共 26 次更新。仅 G 行变更。保留 100、101 的 MySQL 快照和权重，默认仍打开 100。

101 的基础奖励已经包含 30% 的词表项，按原句词数归一化。102 在此基础上使用 backend/replace_reward.py 对齐原句中的词库外词和候选中的小学词或短语。候选必须通过硬检查，DeepSeek Flash 评定的忠实度和可读性均至少为 3/4，并通过词义对齐。额外奖励为 0.24 × 已匹配的不同难词数 / 可替换的不同难词数。无可用替换时加零。每个难词每句只计一次，目标词段不可重叠。训练时仍可能误奖仅插入虚词的改写。报告的综合分公式未改。

测试时 backend/lex_audit.py 对两版的相同输入、相同候选去重，隐藏版本号并打乱顺序，保留 DeepSeek Flash 提议和 Codex 复核记录。复核排除了“遍身 → 穿着”等含义不符的提议，也补上两版相同的漏标，如“欲 → 想”。补标同样受词典、边界和去重规则限制。语义不合格的句子不计替换。词库和分词边界会漏掉有用的改写。

| G 组，36 句 | 101 | 102 |
| --- | ---: | ---: |
| 经复核的替换 | 16 | 17 |
| 至少一处替换的句子 | 12 | 13 |
| 忽略标点空格后照抄 | 7 | 5 |
| 小学词覆盖率逐句均值 | 75.30% | 75.09% |
| 词库外词次 | 76 | 78 |
| 语义不合格 | 3 | 3 |

14 句新闻的两版平均覆盖率均为 77.17%，词库外词次均为 29，语义不合格均为 0。新增的有效替换来自《卖炭翁》第 12 句“充 → 当作”。第 5、10、11 句仍有视角或动作错误。400 个训练候选中 99 个获加分，40 组内部加分不同，11 组最高分候选集合发生变化。样本有限，仅跑一个种子，未做小学生阅读实测，无法证明整体更易懂。

### 远端验收记录

- 训练由 cs5478 的 .venv 运行 python -X utf8 -m backend.grpo_run --version 102，通过 .qlora 调用 GPU。真实 Flash 评估由后端读取凭据。MySQL grpo_record 的 run_id 为 1a3908b240046324e4c75497f26fc1d258a764983abce589fe5c1bd73ca78259。最终 102 快照为 6c014cafdf3b3812db4f4d6565b6f3844907238cd708cda73a4f25a85111185d。
- .venv 中 python -X utf8 -m unittest tests.test_primary tests.test_zh tests.test_process tests.test_cycle tests.test_report_words tests.test_grpo_reward tests.test_quality tests.test_replacement 通过 40 项，含模拟打分。另在 .qlora 中 python -X utf8 -m unittest tests.test_grpo tests.test_dpo_loss 通过 5 项。
- .venv 中 python -X utf8 -m tests.grpo_audit 和 python -X utf8 -m tests.grpo_audit --align 分别检查 101、102 的权重、对照行、400 条训练和 40 条前后验证奖励。均通过。102 去掉额外奖励后的验证均值从 0.769864 到 0.8504403。
- .venv 中 python -X utf8 -m tests.report_e2e 通过隔离 MySQL、接口和 Chrome 操作，测试数据模拟 G 行。正式库只读复查可运行 python -X utf8 -c "from tests.version_check import live; from backend.db import Store; live(Store(),'http://127.0.0.1:8785')"。核实 100、101、102 全部正文、综合分、语义标记、替换对、搜索与刷新、320 至 1080 像素布局。截图在远端 tmp/pdfs/grpo-102.png。通过本机 SSH 转发读取三个版本的接口，快照与服务器一致。

## 实验 103 · 更换 GRPO 训练语料

[网页报告](http://127.0.0.1:8785/report?version=103)　[专项训练样本](output/专项语料103.md)　[额外 20 句逐句对照](output/专项对照102-103.md)

在 cs5478 使用同一起点的 E 组权重。保留 102 的奖励、训练量、学习率、提示和随机种子。103 的 G 组单独使用 100 条新训练句，包含 80 条模拟短讯和 20 条仿古练习，共 50 个两句段落，覆盖 67 个不同目标词。原 100 条独立保留。两个训练集共 200 条不同原句，本次没有混合训练。训练只向策略提供原句和上下文。参考句供奖励评估，词对标签供入库校验和复查。方案沿用在线 GRPO。未修改小学词库、E 和 F 权重或 100 至 102 的发布快照。

- 语料导入由 backend.focus 完成。远端命令为 `python -X utf8 -m backend.focus output/focus-103.md`，从后端标准输入提供凭据。focus_verdict 保存初审，focus_example 保存已验收的样本与判断。初审拦下了“签到 → 签名”“读数 → 数字”等问题，修订后回读确认 100 条忠实度为 4，99 条可读性为 4，1 条为 3。第 80 句等部分措辞仍有改进空间。仅目标替换要求小学词，未做儿童阅读实验。
- 远端训练 `python -X utf8 -m backend.grpo_run --version 103`。每条生成 4 个候选。含加分候选的组数由 44 上升到 84，加分候选由 99 上升到 217。其中 132 个候选恰好匹配新语料的指定词对。奖励加分不等于测试通过。20 句验证的训练前输出完全一致，教师两次给分稍有浮动。103 训练前后奖励均值 0.8103 → 0.7791，训练后有 1 条负分，102 训练后有 0 条负分。
- 同一批 36 个测试输入，评估命令为 `python -X utf8 -m backend.publish_grpo --focus --judge` 和 `python -X utf8 -m backend.lex_audit --focus`。经 Codex 对照原文复核，沿用 102 已确认词对，相同答案沿用相同语义判定。发布使用 `python -X utf8 -m backend.publish_grpo --focus --publish`。快照为 767796faf19e7042931c7225fd076769105f1470ed0fcbf1a4e9d4ea69281d91。

| 指标 | 102 | 103 |
|---|---:|---:|
| 36 句小学词覆盖率均值 | 75.09% | 78.75% |
| 词库外词次 | 78 | 76 |
| 有效替换 | 17 | 20 |
| 至少有一处替换的句子 | 13 | 13 |
| 忽略标点和空格后照抄 | 5 | 2 |
| 语义不合格 | 3 | 5 |
| 新闻 14 句覆盖率均值 | 77.17% | 79.10% |
| 新闻 14 句不合格 | 0 | 0 |

新增不合格均在《卖炭翁》。G9 漏掉使者身份，G12 凭空加入“我”和交付动作。新闻的用词指标提高，但字数、题材比例与上下文长度也有变化，仅一轮实验，不能把改善都归因于标注。补充 20 句预设词对命中 7 → 12，逐句见独立对照。

验收使用 102 同组单元测试加 tests.test_focus，.venv 44 项、.qlora 5 项通过。tests.report_e2e 在隔离 MySQL 通过模拟语料显示、版本创建、同号覆盖、跨版本隔离、错误重试和浏览器刷新。tests.grpo_audit --align 与 --focus 均通过，分别复算 400 条训练与 40 条前后验证奖励。正式 Chrome 只读验收 tests.version_check.live 通过全部四个版本、搜索、评分、替换、移动布局和刷新。浏览器截图位于远端 tmp/pdfs/grpo-103.png。
