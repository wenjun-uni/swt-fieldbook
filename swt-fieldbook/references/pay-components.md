# 拆开小费、服务费、提成和加班

检查 `report.payComponents`。先看 `alerts` 和 `signals` 的原件页码。只有对照同季、同地点、同职责、同福利口径后才能解释官网与岗位表的差价。没有精确均值时，`comparisons` 按相同的 40 个普通小时对比单价，不得当作预计工时、承诺或补发金额。

- 核对价签对象。含浮动收入的总周薪可能与单列现金时薪并存。逐项检查时薪、周薪、小费和奖金的包含关系。无法确认基础时薪时在复核 `fields` 中将 `rate` 设为 null，停止把综合报价用于回本测算。
- 餐饮、客房、旅游、娱乐和活动服务岗位，查当店当季菜单、宴会条款、预订页面或行业合同。记录收费基数、适用人数、车厢或场次、分给员工的比例和结算日。团队分成与个人份额分开，核实自愿现金、刷卡、积分分池和按销售额分成。接送费、税、押金及住宿管理费不当作服务费收入。条件不明只列问题，不把菜单收费直接分给个人。
- 员工工资中来自强制服务费的部分与自愿小费分列。核对提成退单、奖金条件、是否真正由雇主酌情发放、是否已包含加班溢价。应计入正常工资率的跨周奖金需回溯归属周。遇多州、多费率、抵扣、豁免、加班规则冲突或重复归类时，逐周交给薪资部门核实，不自动给最终欠薪结论。

## 多工位算哪档

识别出多个独立时薪且原单价与其中一档相符时，先看原岗位名称。可匹配时按对应工位试算，标题同时匹配多个工位时按其中较低的基础报价试算。查看 `report.assignments.basis` 中的原读数、工位、页码与选择原因。它只代表一种情景。若给定了复核单价、小费条件或预算假设，以明确输入为准。标题含糊、同一工位多价或未能对应单价时须查合同，不能把默认表当作分配结果。

## 助手复核字段

以下为虚构演示，只在有适用依据或明确说明假设时由助手填写。所有款项以美元按**同一个工作周**填写，比例填 0 至 100 的百分数，未知项省略。只算一次，结果在 `scenario` 中单列，不改变主预算。

~~~json
{
  "payComponents": {
    "grossTips": 200, "tipKeepPct": 70,
    "eligibleSales": 1000, "chargePct": 18, "sharePct": 25,
    "commission": 25, "bonus": 20, "hours": 45, "overtimeHours": 5
  }
}
~~~

- `grossTips` 是分配前的自愿小费基数，`tipKeepPct` 是本人留存占该基数的比例。已知本人实留时直接用 `retainedTips`，不再填前两项。
- `eligibleSales` 仅含适用收费的销售额，`chargePct` 为顾客强制收费率，`sharePct` 是**本人**占全部该项服务费的有效比例。缺分配规则时只算顾客付款。已知本人获发的服务费工资时用 `servicePaid` 代替销售额与分成。外部菜单证据优先按[雇主调查](employer-evidence.md)归档。也可用 `menuSource` 引用本次 `sources` 的第几条，从 1 起算。来自其他店或其他季的菜单只用于追问。
- `commission`、`bonus` 仅填该周需计入正常工资率、与服务费等不重叠的提成和奖金。例中个人自愿小费为 $140，服务费工资为 $45。若适用 1.5 倍且已支付原基础加班工资，另付的 $90 计薪报酬令该周正常工资率增加 $2，五个加班小时另增 $5 溢价。不要把 $90 或 $5 再叠加到已含这些项目的工资中。
- `hours` 为总有薪时数，`overtimeHours` 是已独立核定的加班时数。不得把两个工作周合并，或将按日、按周的同一小时重复计算。班表未知时留空。

2026-12-29 核对联邦参考口径。按实际日期与工作地点复查 [DOL 小费与服务费](https://www.dol.gov/agencies/whd/fact-sheets/15-tipped-employees-flsa)、[29 CFR 531.55](https://www.ecfr.gov/current/title-29/subtitle-B/chapter-V/subchapter-B/part-531/subpart-D/section-531.55)、[提成](https://www.law.cornell.edu/cfr/text/29/778.117)、[DOL 奖金](https://www.dol.gov/agencies/whd/fact-sheets/56c-bonuses)与[跨周分配](https://www.law.cornell.edu/cfr/text/29/778.209)。SWT 的同等待遇核实另见 [22 CFR 62.32(i)](https://www.ecfr.gov/current/title-22/chapter-I/subchapter-G/part-62/subpart-B/section-62.32)。
