# 中文简化 · 实验版本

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
