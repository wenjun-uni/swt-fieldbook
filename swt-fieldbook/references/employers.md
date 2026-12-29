# 查一家雇主过去写过什么

本地目录收录 30 份公开 SWT 招募材料，覆盖 13 州、16 个城镇和 29 个不同场所名称。2023–2026 招募季共 22 份，2027 招募季共 8 份。核对日为 2026-12-29。没有代入学生个人档案，也没有任何一份经独立核验的个人工资单。覆盖范围受公开渠道、地区和语言影响，不能据此给雇主排名。

## 用具体岗位查找

提供英文门店名、工作市州、岗位和年份即可。先确认具体工作地，再按年份查。同一集团、相邻分店、同名城市或不同职责应分开。目录只保存少量事实、核对说明、来源网址、页码或栏目，见 references/employers.json。用 Python 3.9 以上在 Skill 目录运行。

~~~sh
python3 scripts/employers.py --state MD --city "Ocean City" --employer "Dunes Suites"
python3 scripts/employers.py --state AK --city Juneau --role "front" --year 2027
python3 scripts/employers.py --state AK --city Juneau --year 2026
~~~

未命中时明确说“目录没有可核实的对应资料”。如可联网，检索具体场所英文名称、年份和 SWT 岗位原文，优先雇主、Sponsor 或原始岗位表。姓名、号码、住址和完整文件不要发给搜索服务。还找不到时改问雇主索取脱敏后的淡季排班例子。

## 看懂依据

- **历史公告**只说明资料写了什么。19 份是 CIEE 格式的岗位表，由 Speedwing、United Towers 或 Business Travel Club 公开转载。它们的招募年份取自文件名，原件并未逐一写明年份。另含一份 Speedwing 转发的 2024 岗位表、两份 IEO 2026 招募网页和八份 Orange 所链接的 2027 岗位表。转载或招聘页不能证明本人获批、当前有空缺或分店仍在合作。
- **历史工时线索**来自这 19 份表中的上一年季节员工周均工时栏。previousYear 按文件名年份减一推定。previousHours 为资料方填报，人数、工作周口径、是否同岗或均为 SWT 学生未知。多份表可能沿用同一数字，不能合并当作独立样本。禁止用此字段推断保底、填充个人预算、计算兑现率或混入[个人案例筛选](cohorts.md)。
- **招募条件**按美元记录基础时薪 rate、预计平均周工时 hours、预计上下界 hoursLow 和 hoursHigh。tips 表示是否列有小费资格。rent 为可明确折算的周费用，必须同时看 rentBasis。区间、找房估价和租期限制写在说明里，单值留空。费用可能含不同服务。最低工资、培训、小费抵扣、押金、退款和加班应按本人当季材料核查。
- **实际结果**只在对方授权的真实、脱敏资料中核对。给出“同一性、公告条件、上年填报、证据局限、现在要核实的一句话”。不推断口碑、歧视、薪资违法、未来工时或赚钱概率。

## 三个会改变选择的问题

1. [Ocean City 的 Holiday Inn Hotel & Suites 2027 表，p.5](https://orange-bg.fra1.cdn.digitaloceanspaces.com/pdfs/PC1648517.pdf#page=5)写到住宿每周 $180–210、最少计 14 周。若实际住 12 周仍按 14 周收费，额外两周为 $360–420。先问自己是否适用相同合约。
2. [Juneau 的 Aviator Suites 前台 2027 表，p.1–5](https://orange-bg.fra1.cdn.digitaloceanspaces.com/pdfs/PC1697272.pdf)列时薪 $16、平均每周 32 小时、预计住宿 $140/周。内容还涉及客房工作。请问新人实际负责哪些前台班次、是否轮岗。这个例子不能直接套给 Juneau 的另一家酒店。
3. [Sitka 的 Mangiare 招募表，p.2–3](https://stany.pl/pl/wp-content/uploads/2025/06/Mangiare-Front-of-the-House-2025-Summer.pdf#page=2)中，预计平均工时为 35，上年一栏为 32。没有依据认定雇主少给 3 小时。应问淡季、天气和邮轮抵港分别如何影响班表。该店工作地址在 Sitka，别按邻近城市字段归入 Juneau。

## 更新与复核

~~~sh
python3 scripts/employers.py --check
python3 scripts/employers.py --city Juneau --role "front" --recheck
~~~

默认离线。--check 核实格式与字段一致性。--recheck 才访问匹配的公开链接，比较 28 份 PDF 所对应的原始字节摘要。两条动态网页只检查能否连接。文件未改也不代表信息仍适用。内容变化、重定向或连接失败时暂停引用变动字段，人工打开对应来源复核，保留旧季和修订记录。新年度、门店、职责、住宿和工时应逐一复核再添加。脚本不自动改写目录，不收录联系方式或源文件。
