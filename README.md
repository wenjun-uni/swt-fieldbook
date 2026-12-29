# SWT Fieldbook · 美国暑期带薪项目选岗指南

**收到美国 J-1 Summer Work Travel（SWT）的 Job Offer，想知道值不值得去？** 把岗位文件交给装好这个 Skill 的助手，说一句 **“帮我分析一下”**。它会用中文帮你读条款、算收支，并列出签约前最该向雇主确认的三件事。

[**下载最新版 ZIP**](https://github.com/wenjun-uni/swt-fieldbook/archive/refs/heads/main.zip) · [安装到 Codex](#安装到-codex) · [不安装，先试算](#离线试算) · [第一次使用](#第一次使用) · [常见问题](#常见问题)

**仓库已公开，下载不需要 GitHub 账号。** 当前为 11.0 试用版。第一次用，选下面一条路就行。

| 你想做什么 | 用哪种方式 | 需要准备什么 |
| --- | --- | --- |
| 交给 AI 读文件、查雇主、做报告 | [安装到 Codex](#安装到-codex) | 支持本地技能的 Codex，能读取你的文件。查最新资料还需要联网 |
| 先看看效果，或自己比较两个岗位 | [离线试算](#离线试算) | 电脑和浏览器。下载解压后就能用，不需要安装 Codex 或 Python |

## 它能帮你看什么

- **这份工作到底做什么？** 看实际职责、体力要求、英语交流机会和晚班时间。核对最早开工、最晚离岗，以及是否必须做到某个节假日。
- **时薪高，最后能剩多少？** 分开算普通工时、加班、小费、奖金、住宿和生活费。对比旺季、淡周、少工作一周的结果。
- **第一张工资到账前要带多少钱？** 查押金、预付房租、工资代扣、交通和餐费。分清暂时占用的钱和最终花掉的钱。
- **雇主往年怎么样？** 查同地点、同岗位的公开招聘记录，标出有出处的差异。找不到同岗材料时，会说明查到了什么、还缺什么。
- **两份 Offer 怎么选？** 告诉它你更在意攒钱、练英语、生活便利还是控制风险，它会解释哪些条件会改变选择。

**举个例子。** 一份虚构的洗衣房岗位时薪 16 美元，预计每周 32 小时，周租 140 美元。周税前工资是 512 美元，扣完房租还剩 372 美元，接下来还要考虑税费、吃饭、交通和前期投入。假如一周只排 24 小时，税前就少了 128 美元。此时最值得问雇主的是 **“32 小时是预计值，还是书面保证的最低工时？”**

## 安装到 Codex

Codex 是能在电脑上读文件、运行工具的 AI 助手。这个 Skill 给它提供 SWT 分析步骤、参考资料和计算工具。还没用过 Codex？可以先[在浏览器里试算](#离线试算)，或参考 [Codex 入门指南](https://developers.openai.com/codex/quickstart/)。

**以下两种安装方法任选一种**，已经装好就直接看[第一次使用](#第一次使用)。

### 方法一　让 Codex 帮你装

如果你已经在用 Codex，打开一个本地对话，把下面整段复制到**对话输入框**里发送。无需自己下载 ZIP。

```text
$skill-installer 请从 https://github.com/wenjun-uni/swt-fieldbook/tree/main/swt-fieldbook 安装 swt-fieldbook 到我的个人技能目录。只安装这个子目录。如果已有同名版本，请先告诉我，不要覆盖我的修改。装好后请检查 SKILL.md 和 scripts/analyze_offer.py 是否可读。
```

等 Codex 提示安装完成，再新开一个对话。如果当前环境找不到安装器，或无法直接访问 GitHub，用下面的手动方法。

### 方法二　下载 ZIP，手动复制

1. 用电脑[下载 ZIP](https://github.com/wenjun-uni/swt-fieldbook/archive/refs/heads/main.zip)，也可以在仓库首页点绿色 **Code → Download ZIP**。
2. 找到下载的 `swt-fieldbook-main.zip`。Windows 右键选“全部解压”，Mac 双击解压。打开解压出来的 `swt-fieldbook-main`。
3. 找到里面的 **`swt-fieldbook` 文件夹**。打开它，能直接看到 `SKILL.md`、`agents`、`assets`、`examples`、`references` 和 `scripts`。退回一层，复制这个完整的 `swt-fieldbook` 文件夹。
4. 按下表打开个人技能目录，粘贴刚才复制的文件夹。如果提示找不到路径，先按表中最后一列创建目录。

| 系统 | 打开个人技能目录 | 找不到路径时 |
| --- | --- | --- |
| Windows | 打开文件资源管理器，在地址栏粘贴 `%USERPROFILE%\.agents\skills`，按回车 | 先在地址栏打开 `%USERPROFILE%`，新建 `.agents` 文件夹，再在里面建 `skills` |
| macOS | 在访达按 `Command + Shift + G`，输入 `~/.agents/skills`，按回车 | 在“终端”运行 `mkdir -p ~/.agents/skills`，再回到访达打开刚才的路径 |
| Linux 或 WSL | 在运行 Codex 的 Linux 环境中打开 `~/.agents/skills` | 在该环境的终端运行 `mkdir -p ~/.agents/skills` |

手动安装成功后，文件层级应当是 **`.agents/skills/swt-fieldbook/SKILL.md`**。如果看到两层 `swt-fieldbook`，或把最外层的 `swt-fieldbook-main` 一起复制进去了，请调整目录。

### 怎么知道装好了

新开一个对话。在 Codex 命令行或编辑器扩展里输入 `$`，选择 `swt-fieldbook`，也可以用 `/skills` 检查列表。若使用支持本地技能的 ChatGPT 桌面端，输入 `@` 查找 **SWT 决策指南 11.0**。找不到时先重启客户端，再查[常见问题](#常见问题)。[OpenAI 官方技能说明](https://learn.chatgpt.com/docs/build-skills)

没有自己的 Offer 也能试。把下面这段发给助手，桌面端也可以先选中技能再发送正文。

```text
$swt-fieldbook 这是一份虚构的 SWT 岗位。马里兰州 Ocean City，酒店洗衣房，时薪 16 美元，预计每周 32 小时，周租 140 美元。帮我分析一下，并算算淡季只有 24 小时会怎样。
```

你可以用上面例子的 **512 美元周税前工资** 和 **少排 8 小时少赚 128 美元** 复核结果。

## 第一次使用

### 1. 交给助手一份岗位材料

先遮住姓名、出生日期、证件号、签名、电话、个人住址、二维码和私人链接。保留英文雇主名、工作城市和州、岗位、日期、工时、工资以及住宿条款。

把脱敏的 PDF、清晰截图或照片发到支持附件的对话里。也可以把文件放进 Codex 打开的工作文件夹，告诉它文件名，或直接粘贴英文原文。住宿合同另有附件时可以一起提供。

> 帮我分析一下。

如果没有触发技能，先在技能列表选中它，或在 Codex 里发送 `$swt-fieldbook 帮我分析一下这份美国 SWT Job Offer。`

### 2. 看懂报告

先看开头的建议、影响选择的条件和还没确认的事项。完整报告分为 [15 项](swt-fieldbook/references/report.md)，可以按自己的问题跳着看。

| 你最关心的问题 | 重点看 |
| --- | --- |
| 能不能按时去、按时回来？ | 第 1、2、5 项。开工和结束窗口、校假、个人项目日期 |
| 雇主和工作内容靠不靠谱？ | 第 3、4 项。历年招聘、实际职责、培训和岗位分配 |
| 房租怎么算，晚班怎么回家？ | 第 6–8 项。住房合同、通勤、当地生活费 |
| 能回本吗？哪一周最缺钱？ | 第 9、10、13 项。工资到账、资金缺口、低工时和押金风险 |
| 想做第二份工作或练英语？ | 第 11、12 项。兼职审批、排班冲突、对客交流 |
| 签约前还要问什么？ | 第 14、15 项。三条中英双语问题、原件页码和外部来源 |

**“待核实”表示资料不够。** 如果还没告诉助手机票和项目费，报告中的“可覆盖其他费用”仍要拿来支付这些开销。预计工时、小费、加班和二工收入都可能变化。

### 3. 在同一对话里补充条件

不用重新填表。挑一句改成你的情况即可。

- **算个人回本**　“我只能做 11 周，项目费和机票共 2,400 美元。每周只有 28 小时还能回本吗？”
- **核对住宿**　“月租 800 美元，6 月 15 日入住，9 月 6 日搬走。按天收和收四个整月各要多少钱？”
- **比较岗位**　“请把两份 Offer 用相同工作周数比较。我没有车，不能上夜班，更想练英语。”
- **核对工资**　“我两周打卡 57 小时，工资单只列 54 小时。帮我列出核对步骤，写一封英文询问信。”

## 离线试算

**只想体验一下？** [下载 ZIP](https://github.com/wenjun-uni/swt-fieldbook/archive/refs/heads/main.zip) 并解压，依次打开 **swt-fieldbook-main → swt-fieldbook → assets → index.html**。双击 `index.html`，用浏览器打开。看到“这份 Offer，适合你吗？”就对了。

1. **先看示例。** 首页预填的是虚构岗位。点“试试虚构岗位”，在“攒钱”目标下，参考档每周 32 小时，全季结余 608 美元。低工时档每周 24 小时，全季亏损 544 美元。[查看完整假设和算式](swt-fieldbook/examples/walkthrough.md)
2. **再填自己的数据。** 点“填写我的岗位”清空示例。先填基础时薪和参考工时。不知道的金额留空，确认免费再填 0。只有英文文字时，可以点“看英文 Offer”→“清空全部”，粘贴脱敏原文，逐行检查后点“核对后带入岗位判断”。
3. **保存结果。** 点“查看 15 项分析报告”，再选“下载文字报告”或“打印或存为 PDF”。刷新会重置表单，请先保存。
4. **想比较两个岗位**，点“两份岗位精算”。这个页面有独立的演练数据，请逐项替换。表单按周租设计，整季合同或分期付款请交给对话助手单独核算。

<details>
<summary>为什么全季结余没变，出发前却要多带 280 美元？</summary>

点“试算 Juneau 前台”，再点“查看 15 项分析报告”。在示例条件下，首薪前缺口为 250 美元。点“← 调整输入”，把“首薪前预付几周房租”从 0 改成 2，缺口会增至 530 美元，全季结余仍是 437 美元。两周房租只是提前支付了一次。

还可以点“查雇主与开销”查看 Cedar Point 跨年招聘示例，或选择“带入逐周精算”调整发薪日和扣租方式。个人试算不会改写原件或另一张表的数值。

</details>

## 常见问题

**没有 GitHub 账号，能用吗？**

可以直接下载和使用离线表单。使用对话分析时，你需要能使用相应的 AI 客户端。下载 ZIP 后，把它作为聊天附件发送并不会自动安装技能。

**装完找不到技能怎么办？**

确认复制的是含 `SKILL.md` 的完整文件夹，且安装在实际运行 Codex 的用户环境里。重启客户端后再查技能列表。如果安装器提示已有同名版本，先找到原来的安装位置，备份自己的修改，再更新那一份。避免同时放两份同名技能。

**为什么只看到代码，或者没生成 PDF？**

GitHub 预览显示的是源文件，离线试算请打开解压后的 `assets/index.html`。对话中生成的交互报告通常叫 `report.html`，可以用浏览器打开。没有自动生成 PDF 时，用浏览器的“打印 → 另存为 PDF”。

**附件读不出来，或报告没有雇主历史怎么办？**

扫描件可换成清晰图片，或把工资、日期和住宿页的原文粘贴进对话。查新雇主和最新政策需要助手能联网。有些雇主没有公开的同岗历史。实际工资和工时仍要看本人的书面约定、打卡和工资单。

## 数据、隐私与使用范围

本项目面向美国 **J-1 Summer Work Travel**，暂不覆盖 Intern 和 Trainee。它帮助你比较条件，不能保证获签、排班、收入或回本。具体岗位、日期及第二份工作，请向项目指定的 Sponsor（项目担保机构）核实。

离线表单在本地浏览器计算，数据不会自动提交到 GitHub。对话上传的文件受你所用客户端的数据设置约束。报告和导出文件是明文，请放在个人文件夹，分享前再次检查。**不要把个人合同、证件或工资单发到公开的 GitHub Issues。**

<details>
<summary>11.0 的资料覆盖、运行条件和核查方法</summary>

资料整理于 2026 年 12 月 29 日，随版本更新。旧资料可能过期，使用时请核实适用年份与地点。

| 资料 | 能查到什么 | 使用限制 |
| --- | --- | --- |
| [招聘档案](swt-fieldbook/references/employers.md) | 2023–2027 年共 259 份公开招聘材料，覆盖 32 州、89 个州与城镇组合、157 个场所名称 | 45 组跨年资料中，16 组招聘地址一致，11 组地图点相同，18 组仅同州同城同名同岗。未收录真实学生工资单 |
| [当地开销](swt-fieldbook/references/data.md) | 3,144 个县及同级地区 2023–2025 年餐费模型，[ACS 租金](swt-fieldbook/references/costs.md)有 3,137 个地区的整户中位数 | 县级餐费只作参考，整户租金不能当成学生床位价。[Urban Institute 数据](https://datacatalog.urban.org/dataset/snap-meal-gap-2025)依 [ODC-BY 1.0](https://opendatacommons.org/licenses/by/1-0/)改编 |
| [项目日期](swt-fieldbook/references/country-window.md) | 2027 季内置 125 个国家和地区、130 个窗口 | 须结合本人适用地区、学校假期和项目授权日期 |
| [薪资](swt-fieldbook/references/pay-components.md)及[轮班](swt-fieldbook/references/rotation.md) | 区分不同工位、分段班、跨日班、小费、服务费、奖金及加班 | 缺班表时只能按假设比较。特殊工制、多个工作地和复杂租约要另行核实 |

- 运行[报告脚本](swt-fieldbook/scripts/analyze_offer.py)需要 Python 3.9 或更高版本。文字 PDF 可用 PyMuPDF、pypdf 或 pdftotext。扫描件可用 Tesseract 或助手的图像识别能力。生成 PDF 依赖可用的 Chrome、Chromium 或 Edge。环境不支持时，可以让助手直接在对话里给出分析。
- 脚本的 `--online` 只查指定来源和有限的公开目录。[独立调查](swt-fieldbook/references/investigate.md)、[雇主与运营方](swt-fieldbook/references/employer-evidence.md)及[多语对照](swt-fieldbook/references/source-compare.md)需要能搜索和阅读网页的助手。个人信息不应放进搜索词。
- 进一步了解[住宿与分期](swt-fieldbook/references/lease.md)、[逐周收入](swt-fieldbook/references/season-path.md)、[工资核对](swt-fieldbook/references/settle.md)、[个人计划与复盘](swt-fieldbook/references/profile.md)、[资料核实](swt-fieldbook/references/evidence.md)与[开发测试](docs/testing.md)。
- 其他用法包括[准备面签](swt-fieldbook/references/prepare.md)、[练英语](swt-fieldbook/references/rehearse.md)、[抵美与求助](swt-fieldbook/references/living.md)和[记录自己的经历](swt-fieldbook/references/journal.md)。想了解项目设计，可以读[公开样本与 HowTo SWT 对照](docs/coverage.md)。

</details>
