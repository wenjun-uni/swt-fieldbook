# 先查证据，再把自己的条件放进预算

在离线页点“查雇主与开销”。选择工作州和工作城市，必要时另选宿舍所在州、县。按城市可以找相邻雇主作为查证线索，按具体英文名和岗位再筛。要查一个从未收录的地点，可直接输入城市，地区没有资料时绝不把别的城市数字移过来。

## 不同资料能回答什么

| 证据 | 合理用途 | 不能证明 |
|---|---|---|
| [岗位目录](employers.md) | 同一门店以往写了什么，有没有最短计租期或混合职责 | 你的排班、住房和将来收入 |
| [授权案例](cohorts.md) | 有足够独立、脱敏、核实的同季同岗记录才可描述观察范围 | 雇主评分或未来概率 |
| [县级整租](costs.md) | 同一地区全户型、一卧和两卧整户月租背景 | 暑期学生个人床位价格 |
| 当地公交官网 | 精确到路线的票价，用个人班表查周末、首末站和接驳 | 此人能赶上车或具有学生折扣 |
| 本人收据、到账、班表 | 解释自己的差额，回到[个人复盘](../assets/profile.html) | 其他同事的工作条件 |

## 一周吃饭怎么估

[USDA 2026 年 11 月节俭食物计划](https://www.fns.usda.gov/sites/default/files/resource-files/CostofFoodNov2026Thrifty.pdf)用全餐及零食在家制作的美国本土 48 州及特区平均成本。原表按四人家庭中每人每周列值，20–50 岁组为 $58.80 / $73.90（女 / 男）。独自采购烹饪按表中建议加 20%，为 $70.56 / $88.68。用户可选合伙做饭人数，不能按舍友人数自动套算。表中两种方案不是消费上下限。餐补只减去实际替代的餐费，无厨房、无法冷藏或经常外食应另询当地菜单。

[阿拉斯加与夏威夷附表](https://www.fns.usda.gov/sites/default/files/resource-files/CostofFoodNov2026AKHI.pdf)列的是参考四口之家，Anchorage 的家庭总额不能当成 Juneau 的个人报价。[阿拉斯加州劳工部门的 2026 年 7 月报告](https://live.laborstats.alaska.gov/sites/default/files/trends/jul26art1.pdf#page=7)中，2025 年 Juneau 食品杂货指数为 128.4，257 个城市或都会区调查均值为 100，适用较高收入家庭消费篮子。这个指数与 USDA 方法不同，不能相乘。当地超市价格、本人饮食和有无厨房仍要询价。

## 一周通勤怎么估

同一天用普通单次票乘次数和全天票比较，周费按可用的较低价乘实际通勤天数。月票按购买月另算，不与单次重复相加。每周五天、每天两次仅作演练。

- [Ocean City Beach Bus](https://oceancitymd.gov/oc/departments/public-works/ocean-city-beach-bus/)主线全天票 $4，每周 $20。过桥还要查 [West OC 接驳](https://oceancitymd.gov/oc/departments/public-works/ocean-city-park-and-ride/)。
- [Juneau Capital Transit](https://juneaucapitaltransit.org/fares/)19 岁及以上成人单程 $2，示范每周 $20，月票 $40。按票价相当于 20 次单程，买前核对有效日期和套票。若影响选择，先查当季末班车。
- 另有 [DE](https://www.dartfirststate.com/RiderInfo/BeachBus/index.shtml)、[ME](https://exploreacadia.com/questions.html)、[MA](https://capecodrta.org/fares-passes/rates/)、[WY](https://jacksonwy.gov/396/Fares)、[CA 和 NV 交界](https://tahoetransportation.org/fares/) 的选定线路。限时免票不延伸到下一个工作季。未覆盖的线路不推算。

## 如何复核和更新

数据是可离线使用的版本快照。检索时不联网发送用户输入。个人预算以本人确认的条款为准。逐笔区分本人凭据、资料参考和自己设定的假设，保留美元单位、来源及有效期。应用新数字前需查工作当季网页。资料日期 2026-12-29。

- 岗位按[目录的核对方法](employers.md)检查原件是否变化。不能将原始文件、个人联系方式、真实工资单放进仓库。
- 租金按[年度重建说明](costs.md)下载并比对新表。州县代码保留前导零。
- 食品先查[USDA 月报](https://www.fna.usda.gov/research/cnpp/usda-food-plans/cost-food-monthly-reports)，核对两个 PDF 版期和人数系数。交通在每次预算前访问运营方，核对新季、票种、有效期。维护时修改 references/prices.json，保留适用期与链接，重新生成页面并跑测试。不会在后台自动抓取或发布。
