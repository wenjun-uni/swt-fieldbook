# SWT 决策指南 · 9.0 试用版

把美国 **J-1 Summer Work Travel** 的 Job Offer 发到已安装本技能的对话中，说一句 **“帮我分析一下”**。

1. 有权限的账号登录后[下载 ZIP](https://github.com/wenjun-uni/swt-fieldbook/archive/refs/heads/main.zip)，解压。只安装含有 [SKILL.md](swt-fieldbook/SKILL.md) 的内层 `swt-fieldbook` 目录，保留其全部文件。可按[安装说明](#在-codex-中使用)操作。
2. 新开对话，上传已遮掉姓名、证件、电话、住址、签名和专属链接的 PDF、照片或岗位文字。若宿主没识别出附件是 SWT，明确输入 `$swt-fieldbook 帮我分析一下`。
3. 看开头的有条件建议，再打开本次生成的 15 项报告。检查原件页码、历年差异、住房、当地开销、资格要求和三条中英问题。用报告里的试算区调整工时、租金、周数和其他费用。试算区不改原文，打印保留原报告。
4. 想继续算个人回本，直接补充“我能做 11 周，机票加项目费共 2,400 美元，不能上夜班”。助手应沿用已确认条件，明确还缺什么，并说明判断变在哪里。

### 9.0 从原件到报告

- **读正文和脚注。** [条款核对](swt-fieldbook/scripts/narrative.py)检查跨页清洁扣费、最低工时与平均工时、首周培训、按班供餐、用品、接送时段、押金和附条件房费返还。
- **按工作日期算钱。** [分段工资与到账](swt-fieldbook/references/season-path.md)在可匹配的日期内逐周演算，拆开培训、变动时薪、小费补差与日周加班。对照每次发薪、首薪延迟、少排班、餐费上浮及押金损失。未给个人费用时只列可覆盖其他开支的金额。
- **新雇主也有调查步骤。** [独立调查](swt-fieldbook/references/investigate.md)按岗位、地点和年份生成 11 个核查主题。经允许联网可从公开目录比对同岗和异岗。助手核查当季原件、往年资料、适用规则、通勤和当地开销，分开列出可核实的来源与缺口。
- **可以保存和复算。** 交互报告可切换工时、检查每周工资和每笔扣租。附条件返款、押金和免费餐用独立开关对照。若本机有可运行的 Chrome、Chromium 或 Edge，助手还能直接生成 PDF。离线固定时薪预算页单独计算，不会跟着上方日期切换。

### 住宿、岗位和收入

1. [分期与雇主补贴](swt-fieldbook/scripts/installments.py)会核对每期金额、次数、均摊、首款及个人合同总价。直接承担、代垫、附条件返还和事后报销分别处理。普通周租也检查补贴是否已含在报价内。
2. [小费与加班](swt-fieldbook/scripts/earnings.py)把现金报价、个人留存、条件补差和加班拆开。内置[工资参考](swt-fieldbook/scripts/wage_reference.py)覆盖 40 州和 DC 的一般情景，部分仅为联邦参考。快照日期为 2026-11-05，须核实工作当季当地规则。
3. [单份报告](swt-fieldbook/references/pay-review.md)按可用证据展示不同的租金解释、单周收入和首薪前垫款。切换选项不改变原件和个人预算。冲突没有解除时不输出唯一结余。
4. [岗位职责](swt-fieldbook/scripts/duties.py)区分主要工作、辅助和安全责任。若涉及电话接单、收银、迎宾和清洁，优先核对实际接单和结账要求，另列支援任务。

例如一份合同写明整季 $2,400，入住时交首期 $600 和押金 $200，此后三期各 $600。入住付款是 $800，租金合计仍是 $2,400。提前离开是否减免、押金能否退回需查合同。不能把 $2,400 填进周租框，也不能把四期再扣一次。

只用本地脚本就能生成初稿。新雇主调查、当前政策和班次还需要能联网的助手。扫描件、混乱表格、非标准英语或其他语言仍可能漏读。未命中档案时保留空白，不评估履约概率。

季租、分期与岗位职责复核使用对话附件入口。旧的离线决策台与多岗预算页仍按周租设计，遇到整季合同请使用本次生成的报告。

### 9.0 如何工作

| 环节 | 交付内容 |
| --- | --- |
| 读本人文件 | [原件解析](swt-fieldbook/scripts/offer_reader.py)结合助手逐页复核，分开列明同页/跨页冲突、时薪和周薪、季节变化、混岗、培训与计价单位 |
| 查相同岗位 | [历史对照](swt-fieldbook/scripts/history.py)按场所和职责分组。174 份公开 PDF 有逐页文字指纹，133 份可查表列周薪和页码。重复模板与异价版单独标记 |
| 查当季新证据 | [对话流程](swt-fieldbook/references/automatic.md)要求助手主动查官网、不同招募渠道、当地交通和适用规则。来源带年份、查询日、链接和适用限制 |
| 试算与取舍 | [收入及风险](swt-fieldbook/scripts/stress.py)按预计高低工时、不同周薪、时长、无薪周、交通、餐费、旅行、预扣、押金和发薪时间分别测算。缺个人费用时先看还可覆盖多少开支 |
| 保存本次结果 | [报告入口](swt-fieldbook/scripts/analyze_offer.py)整合 15 项、三条双语问法、可调预算、回本门槛、工时敏感性图与现金流。区分已确认日期与发薪假设 |

**运行条件**　需要能使用技能和读取附件的助手。可运行 Python 3.9+ 时能生成独立 HTML。文字 PDF 优先使用已有 PyMuPDF、pypdf 或 pdftotext，扫描件需本地 Tesseract 或宿主视觉识别并复核。实时调查依赖宿主提供搜索和网页访问。脚本的 `--online` 限量检查已收录的招聘链接以及 Orange 英文公开招聘目录，最多读取 3 个候选招聘页。其他网站由有联网能力的助手核对。无相应能力时改为对话正文或离线资料，标注未核实部分。报告和补充文件是明文，分享前须自行复核。

暂限美国 SWT。每个人的排班、签证和体验不同，未核实资料不作为收入保证。没有个人工资单时，只能比较公开招聘条件。仅有一份雇主材料也照样分析，绝不拼凑四年记录。

## 也可以用离线决策台手动试算

[下载私有仓库 ZIP](https://github.com/wenjun-uni/swt-fieldbook/archive/refs/heads/main.zip)，解压后在浏览器打开 **swt-fieldbook/assets/index.html** 进入手动试算。无需安装或登录其他服务。GitHub 源码预览不能运行页面。也可安装到 Codex，用中文直接问。

1. **点“试算 Juneau 前台”**，再点“查看 15 项分析报告”。[Aviator Suites 的 2027 岗位表](https://orange-bg.fra1.cdn.digitaloceanspaces.com/pdfs/PC1697272.pdf)列时薪 $16、平均每周 32 小时和预计周租 $140。其余条件由演练设置。把首薪前预付房租从 0 周改成 2 周，首薪前缺口从 $250 变为 $530，整季结余不变。改工时、改租金看看何时回本。演练不代表岗位仍在招。
2. **点“查雇主与开销”，选“跨年示例 · Cedar Point”**。比较四个年份的救生员招募说明，点击年份看原文。换成 Housekeeping Attendant 查看同季不同报价。点“用这份公告演练”后补入自己的假设。历史平均不能当作保底。
3. **选居住县和自付餐数**。按实际住宿地查当地餐费、整户租金、班车和价格实例。输入个人费用后可确认带回首页。往返查询会按州、城市和雇主在当前页面内保留草稿，刷新即清除。
4. **选“带入逐周精算”**，补齐发薪日和扣租方式。可模拟淡旺季、最短租期、小费、加班溢价、另外一份工作的净增及自选汇率。详细精算独立于首页简算，调整后单独导出 JSON。
5. **选“带入个人画像”**，设定英语与硬性限制，锁定并下载计划。回来后导入同一份文件核对实际结果。旧版档案首次载入会提示复核预付房租。

~~~text
$swt-fieldbook 完整分析 Juneau AK 的 Aviator Suites 前台。我希望练英语且不能上夜班。区分原始招聘文件、个人假设和待确认的部分。
$swt-fieldbook 比较 Myrtle Beach SC 的 WonderWorks Exhibits Attendant 在 2024 与 2025 两版的住宿、押金与计租条款。列出我最该向雇主问的三句话。
$swt-fieldbook 查 Sandusky OH 的 Cedar Point Lifeguard，指出哪些年份可能沿用旧表，哪些数据不足以证明实际工时。
~~~

## 数据覆盖与局限

| 模块 | 9.0 试用版 | 证据边界 |
| --- | --- | --- |
| [招聘档案](swt-fieldbook/references/employers.md) | 259 份，2023–2027 年，32 州、89 个城镇组合、157 个场所原名。131 份带上年工时栏 | 45 组跨年对照中，16 组招聘地址一致，11 组地图点相同，18 组仅同州同城同名同岗。均为招募材料 |
| [当地开销](swt-fieldbook/references/data.md) | 3,144 个县及同级地区 2023–2025 餐费模型，[ACS 整户租金](swt-fieldbook/references/costs.md)中 3,137 个有全户型中位数。9 地阿拉斯加租金调查、27 组票制、54 条当地价格或使用提醒 | [Urban Institute 数据](https://datacatalog.urban.org/dataset/snap-meal-gap-2025)依 [ODC-BY 1.0](https://opendatacommons.org/licenses/by/1-0/)改编。家庭模型不能替代个人收据，4 条提醒无明确金额 |
| [收入与周转](swt-fieldbook/references/money.md) | 区分预付、周付、工资扣租，模拟按日到账与额外收入 | 预扣、二工及计划工时均由使用者设定 |
| [15 项报告](swt-fieldbook/references/report.md) | 查看、打印存为 PDF 或下载文本。按本人目标列出改变结论的条件、缺失信息与来源 | 离线使用内置资料和表单。对话模式另可核对本人原件及联网核实 |

资料整理日为 2026-12-29。数据不会在后台自行更新。公开资料覆盖不均，未附真实学生工资单。 [个人计划与复盘](swt-fieldbook/references/profile.md)保存在你手中。

## 一分钟试用离线表单

1. 登录有权限的 GitHub 账号，[下载整个仓库](https://github.com/wenjun-uni/swt-fieldbook/archive/refs/heads/main.zip)并解压。双击 **[swt-fieldbook/assets/index.html](swt-fieldbook/assets/index.html)**，用浏览器打开本地文件。GitHub 的源码预览不能执行页面。已拿到单文件试用版的读者直接打开即可。
2. 不改数字，依次选“攒钱”“练英语”“生活便利”“控制风险”。同一个岗位的结余保持不变，关注的风险和要问雇主的问题会改变。
3. 选择“填写我的岗位”清空示例。只有时薪和参考工时也可以先看税前周薪。未知项留空，明确免费才填 0。想保留结果，点“下载当前判断和待核清单”。刷新页面会重置。
4. 有英文 Offer 可到“看 Offer”，先清空再贴已脱敏的逐行文字，核对标注的原文和差异后选择“核对后带入岗位判断”。回到首页后复查小费、保证工时、计费单位和未识别行。两份岗位用“双岗精算”，这个工具有独立的演练数据。

### 用同一份虚构 Offer 试出差别

| 你最看重 | 应该看到什么 | 能改变决定的证据 |
|---|---|---|
| 攒钱 | 每周 32 小时时，全季结余 $608，离 $1,000 差 $392 | 在其余假设不变时，每周约 34.73 小时，或周租降到 $100.80 |
| 练英语 | 洗衣房的实际交流机会少 | 新人能否轮岗，通常和谁说英语 |
| 生活便利 | 按每周 5 天举例，往返约 4.2 小时 | 晚班能否接上跨桥末班车取决于住处与下班时间 |
| 控制风险 | 每周只有 24 小时会亏 $544。另一种情况是按 32 小时少一个有薪周且押金不退，会亏 $102.80 | 书面最低工时、首薪日期、退款条款和备用住宿 |

[逐项复算这个例子](swt-fieldbook/examples/walkthrough.md) · [判断依据与局限](swt-fieldbook/references/decision.md) · [17 项公开样本和 HowTo SWT 专项对照](docs/coverage.md)

## 在 Codex 中使用

只安装 [swt-fieldbook](swt-fieldbook) 子目录，保留其中的 SKILL.md、agents、assets、references、scripts 和 examples。已装过同名技能时只保留一个有效版本，升级前备份你改过的内容。可在 Codex 打开解压目录后发送以下请求。

> 检查本地 swt-fieldbook 子目录，只安装这个技能到个人技能目录。升级时保留我的本地改动。验证入口与资料可以读取。

也可复制到个人的 `~/.agents/skills/swt-fieldbook/`，确保下一层直接是 `SKILL.md`。安装后新开对话，输入 `$swt-fieldbook` 可检查入口，列表没刷新时重启 Codex。[Codex Skills 说明](https://developers.openai.com/codex/skills/)。

试试以下三句话，每次用一个新对话。

> $swt-fieldbook 我只有州名 Maine，最担心没车。请先告诉我查什么，不要猜我的工资和房租。

> $swt-fieldbook 以下是虚构练习。A 是酒店洗衣房，时薪 16，预计每周 32 小时。B 是前台，时薪 15，书面最低每周 28 小时。都没写租金。我想练英语，怎么选？先分清能确定和不能确定的部分。

> $swt-fieldbook 我收到了第一张工资单。两周打卡 57 小时，工资单写 54 小时。请帮我列核查顺序和一封英文询问信，先不要断定雇主少付。

## 能查到哪里

- [报名、退款、面签与时间](swt-fieldbook/references/prepare.md) · [住房、雇主与通勤](swt-fieldbook/references/choose.md) · [十地线路核查](swt-fieldbook/references/towns.md)
- [50 州与华盛顿特区](swt-fieldbook/references/regions.json)有劳动、工资、税务、车管等查询入口。具体工资适用条件、班表、岗位许可和办事时间要按本人文件、地点和当季官网核验。未逐州审查当地法律。
- [英语练习](swt-fieldbook/references/rehearse.md) · [落地与紧急求助](swt-fieldbook/references/living.md) · [工作以外的生活](swt-fieldbook/references/afterwork.md) · [工资核对](swt-fieldbook/references/settle.md) · [预算与实际差异](swt-fieldbook/references/money.md)
- [个人记录](swt-fieldbook/references/journal.md)与[授权案例](swt-fieldbook/references/cohorts.md)分开。当前没有随包发布真人工资单或个人实绩。只有本人明确提供已授权、脱敏、口径一致的数据才进入比较。同州、同城、同店、同季、同岗且去重核实，每个指标至少 5 组才展示观察范围。这个门槛不能保证代表性或匿名性。

## 隐私和边界

离线表单在浏览器中计算，不自动上传或保存。只有主动启用录音才请求麦克风，能否录音取决于浏览器权限。导出的报告和私人数据库未加密，保存在仓库外。不要将证件、原始合同、账号、门牌或工资单提交到仓库或公开讨论。提交给对话助手的内容受宿主的数据设置约束，请先手动脱敏。规则式识别可能漏读，PDF、截图和条件复杂的条款需核对原件。

本版限美国 SWT，不覆盖 Intern 或 Trainee。没有在线招聘、订房、社群、代办和报税服务。资料整理日为 2026-12-29。[如何更新和核实](swt-fieldbook/references/evidence.md) · [开发和回归测试](docs/testing.md)
