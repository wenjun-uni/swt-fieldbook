# SWT 决策指南 · 3.0 试用版

拿到美国 J-1 Summer Work Travel 的 Job Offer 后，先想一想，**什么条件一变，我就会换个选择？**

用你自己的工时、租金、通勤和目标试算。可以只给州名，可以比较两份岗位，也可以带着第一张工资单回来复核。演练数字全部虚构。这里没有真实雇主评分，也不预测签证、排班、收入或个人体验。

## 新版先试这四步

打开下载包中的 [swt-fieldbook/assets/index.html](swt-fieldbook/assets/index.html)，用浏览器运行。GitHub 源码页仅供阅读。打开“查雇主与开销”试用真实公开数据，或在 Codex 用下方提示词。

| 试哪里 | 看什么 |
|---|---|
| **1 · Ocean City** | 选 MD 的 Ocean City，勾选“只看列出上一年季节员工平均工时的材料”，再搜 Dunes Suites。预计工时和原表内上年填报值分列。取消勾选后搜 Dunes Court，可见另一家场所的最短计租期。|
| **2 · Juneau** | 切到 AK 的 Juneau，岗位输入 front。先看该文件中的岗位职责，再核对住房县、公交和食品指标。只有主动确认的开销合计才带回首页。地点按钮将重置此页的费用草稿。 |
| **3 · 个人画像** | 在首页点“填写我的岗位”，输入真实条件后点“带入个人画像”。分别设置想练英语和最多接受的亏损，加入不能上晚班等限制。锁定并下载计划。 |
| **4 · 回国复盘** | 在“画像与复盘”载入原计划，填入实际结果，或直接点击虚构练习。检查例子中的结余如何从 $608 变成 −$200，以及每班英语对话时间变化。 |

~~~text
$swt-fieldbook 查 Ocean City MD 的 Harrison Group Dunes Suites 客房岗。把旧公告、表内上年工时和我的合同分开，告诉我哪三句最值得问雇主。
$swt-fieldbook 查 Juneau AK 的 Aviator Suites 前台。假设我每周通勤 5 天，每天付费 2 次，想练口语，不能上通宵班。结合公开岗位和当地开销分析，不要自动补房租。
$swt-fieldbook 我上传了自己保存的行前计划和实际记录。核对收支差额和英语交流机会，指出什么原因有证据，什么仍需核实。
~~~

### 数据从哪里来

- [雇主与岗位](swt-fieldbook/references/employers.md)收录 2023–2027 招募季 30 份公开材料，涉及 13 州、16 个城镇、29 个不同场所名称。19 份列有上一年季节员工平均周工时，属于材料方填报，样本、同岗和同项目情况不明。其中一些年份按文件名推定。公开资料条目不等于独立学生实绩。
- [当地开销](swt-fieldbook/references/data.md)包括 [ACS 县级整户月租](swt-fieldbook/references/costs.md) 3,144 个县和同级地区，3,137 个有全户型中位数，另有一卧、两卧及误差。食品为 USDA 月度自炊基准，部分城市另附食品杂货指数。8 组线路或票制仅适用于所列服务。
- [个人画像与复盘](swt-fieldbook/references/profile.md)独立于岗位目录，JSON 只保存固定选项与数字。私密文件保存到仓库之外。公开数据是 2026-12-29 整理的快照，带更新与重新核验工具。页面不会后台自动刷新，不是全美雇主实绩或实时超市价格库。

## 一分钟试用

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

也可复制到个人的 `~/.agents/skills/swt-fieldbook/`，确保下一层直接是 `SKILL.md`。安装后在新对话中输入 `$swt-fieldbook`，列表没刷新时重启 Codex。[Codex Skills 说明](https://developers.openai.com/codex/skills/)。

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
