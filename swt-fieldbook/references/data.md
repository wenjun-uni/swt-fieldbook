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

## 按住宿地查三年的餐费

本版从 [Urban Institute 县级数据](https://datacatalog.urban.org/dataset/snap-meal-gap-2025)提取 2023、2024、2025 年的 costpermeal，按五位 FIPS 精确匹配 3,144 个县及同级地区。模型以满足食品保障条件的低收入家庭支出为基础，根据不同县的食品价格进行调整，详见[测算方法](https://www.urban.org/data-tools/does-snap-cover-cost-meal-your-county)。它无法推断个人餐费、餐厅菜单价格或福利资格。跨年调查口径和边界可能改变，不能作为个人通胀率。

举例，2025 年 Juneau 每餐 $4.32，若自付 21 餐为 $90.72，若包 7 餐则为 $60.48。MD 的 Worcester County 每餐 $3.75。只在自愿选择后用于试算，不能再加一遍 USDA 整周食品费。工作地和居住地不同，按实际住所选县。点击带回周费时，同一工作地点和雇主将采用所选县作报告参考。参考金额不会自动计入费用。

- [美国人口普查局 2020 地名与县关系表](https://www.census.gov/library/reference/code-lists/ansi.2020.html)用于提示地点，和当前边界或邮编可能不同。多县或重名不代选。少量额外地点由 prices.json 的 countyHints 补充。住所优先，园区、接站点和邮寄地址不能替代住所。
- [阿拉斯加州 2024–2026 年租金调查](https://live.laborstats.alaska.gov/housing/rentall.html)补充九个可精确匹配地区的整户合同月租、调整月租、调查户数和空置率。调查地区口径不清时不并入。不可当作暑期宿舍报价。
- 补充 27 组交通票制及 54 条地方记录。50 条有具体价格（含适用条件下的免费），4 条仅作核实提醒。按季、门店、线路和票种核实。一个餐厅或一次活动不能推出整座城市的平均消费。

### 数据署名与重建

Urban Institute. 2026. [SNAP Meal Gap (2025)](https://datacatalog.urban.org/dataset/snap-meal-gap-2025). Adapted from Urban Institute data using CPS and Feeding America / NielsenIQ. Licensed under [ODC-BY 1.0](https://opendatacommons.org/licenses/by/1-0/). Sources for [2024](https://datacatalog.urban.org/dataset/snap-meal-gap-2024) and earlier years are included in the [multi-year comparison](https://www.urban.org/data-tools/does-snap-cover-cost-meal-your-county).

从[公开地图数据](https://apps.urban.org/features/does-snap-cover-cost-meal-your-county-2022/snap-2-data-102726.csv)、[阿拉斯加原表](https://live.laborstats.alaska.gov/housing/csv/Alaska_rentals.csv)和[地名原表](https://www2.census.gov/geo/docs/reference/codes2020/national_place_by_county2020.txt)下载到工作目录，依次命名为 urban.csv、akrent.csv、towns.txt。使用以下命令生成待审副本。核对来源摘要、年份、地理边界、空值和抽样点后再替换，重新构建离线页面。脚本不会自动覆盖文件。

~~~sh
python3 scripts/local_costs.py urban.csv akrent.csv --out local-review.json
python3 scripts/places.py towns.txt --out places-review.json
~~~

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
