# 拿到岗位以后，怎样做出选择

先问会改变结论的那个问题。有人最担心现金周转，有人只想多练口语，有人夜班结束必须回到住所。让对方选一项无法妥协的条件和一项可交换的条件。涉及正在发生的安全问题，先用[生活与求助](living.md)。

## 把广告翻译成可以核对的承诺

保留每份 Offer 的版本、页码和计价单位。表里只填与本次决定有关的字段，冲突单列。读不清的截图不要用相邻岗位的值替代。

| 容易混淆的说法 | 建议问法 | 怎样影响决定 |
|---|---|---|
| 预计工时、旺季上限、最低保证 | Does this range refer to hours offered, hours actually worked, or a written minimum? What did the quietest weeks look like? | 没有下限则模拟减少班次，不把“最多”当平均 |
| 工资含小费、培训期间工资 | What is the base rate before tips? How are training shifts paid, and when do tips appear on the pay stub? | 保底与波动项分开，小费池或现金小费区别入账 |
| “包住”或“提供住宿” | How much does each person pay per week, including utilities and any payroll deductions? | 费用按人、床或房，按周还是按月。发薪扣房租避免重扣 |
| 押金“可退”、提前离开 | Could you send the deduction rules, inspection process, refund date and payment method in writing? | 不确定时计算全退和不退两种；关注离境后能否收款 |
| 有班车、几分钟可达 | When do closers actually leave after cleanup? Which bus gets me back on a Sunday night? | 核对末班、换乘和停运周；必要时把替代车费加入通勤 |
| 班少能换店、可做第二份工 | Who is my contact if shifts drop, and what needs to be confirmed with my sponsor before any change? | 不把未落实收入写进预算；按[生活模块](living.md)核实流程 |
| 可以“练英语” | How many hours are usually customer-facing? Can I rotate duties? | 用具体职责与互动场景判断，避免按岗位名称打分 |

## 分三次给答案

1. **当场能判断的**。只给时薪和预期工时也可先算税前周收入。写清还缺哪些费用才能比较，别为填满表格编数字。只给区间时可先给上下限；中值是场景假设。成本口径同币种、同期间。人民币按真实购汇成交或用户认可的日期、来源和“每美元多少元”换算，另计手续费，保留原值。缺汇率就分币种列。
2. **最值得补问的**。对比时让两份岗位分别遇到低工时，查结果能否反转。若首薪前资金不足、无法回家、住宿未落实，把它们放在总收入之前。对四份以上方案也可一次跑[预算脚本](money.md)，先筛硬条件再展示仍有竞争力的选项。别把置信不足的条件转成精确排名。加班、阶梯时薪、大小周或轮岗区别列式，不用单价工具给确定结论。
3. **反过来想**。问“如果让你放弃每周 30 美元，换一个走路能到的住处或更长的英语交流时间，你愿意吗？”这里 30 是提问示例。用对方自己的取舍给条件式建议。输出一句能改变结论的条件、一条书面确认请求，保留拒绝所有方案的选择。

## 核对一条真实的下班路线

只用道路交叉口、车站或公共地标，不要求家庭门牌。先查[目的地卡](towns.md)和[当地交通机构](https://www.transit.dot.gov/ntd/transit-agency-profiles)，再查运营方当季日历、方向、站点、末班和例外。首班、末班、周末与季末分别核实，确认住宿是否与雇佣绑定。新到达时如果末班车赶不上，先核对入住截止、钥匙、临时住宿和次日去雇主处的方式。

**纯虚构演练**。排班结束 23:30，收尾 15 分钟，步行 12 分钟，提前 5 分钟候车，次日 00:10 末班，另试延误 10 分钟。按当地民用时间，不跨夏令时切换、时区。多段换乘从最晚一段往回算。
 
```sh
python3 scripts/commute.py --end "2027-07-02 23:30" --last "2027-07-03 00:10" --close 15 --walk 12 --buffer 5 --late 10
```

正常在发车前 13 分钟到站，比候车目标多 8 分钟。晚 10 分钟则在发车前 3 分钟到，距预留 5 分钟的目标差 2 分钟，仍可能赶上。若排班结束已含清场，收尾填 0。若未核实可用班次，只给这一条件式时间差。问雇主能否调整离岗、是否有备用接送，并估计每周错过次数乘实际替代费用。

## 住房、口碑与城市

- 查具体门店、同名地址、岗位和年份。顾客对服务的评价只能提示忙闲和位置，不能证明员工工时。把论坛原帖与截图转载合并，同一雇主多名员工的独立经历才分开计数。说明实际看到了几条、哪几季、最常见的异议与反例。评论区说法缺日期或位置，则作为追问线索，不给商家定性。
- 对照[住房清单示例](https://www.ciee.org/in-the-usa/work/work-travel-usa/next-steps/living/housing)，索取床位数、房东身份核实方式、合同、押金退还、接送及提前搬离条件。查雇主书面信息和本人的 Sponsor 回复。没有看过房或对方催付时先保留通信和付款说明，请 Sponsor 独立协助核实。
- 以同一工作地核对[各州入口](states.md)、[SSA 网点](https://www.ssa.gov/locator)、可到达的食品店、药店、银行、医保网络内服务和返程交通。区分地图直线距离、营业时间与公交可达。具体门店不明时提供查法，不虚构最近网点。
- 比较实际总成本时，可用 [InterExchange 预算分类](https://www.interexchange.org/programs/work-travel-usa/international-staff/resources/cost-of-living/) 提醒漏项；其样本不能充当某镇报价。两笔一次性费用若按周摊，只用于看单周负担，现金流仍按实际日期记。
