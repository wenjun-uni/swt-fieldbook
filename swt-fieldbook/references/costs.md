# 居住县的房租背景，怎样用在自己的预算里

**先填本人实际的每周床位费。** 没有宿舍报价就标为待核实。县级租金可帮你了解另租整套住房时有哪些问题要问，不能推断员工床位是否便宜、当季是否有房或一周能攒多少钱。

## 查居住县

按住宿地点选州和县，跨州通勤时工作地另查。酒店地址、总部和接站点都不能代替住宿地点。遇到同名城镇，先确认州或查询[美国人口普查局地理编码工具](https://geocoding.geo.census.gov/geocoder/)，不用向聊天助手发送完整住址。

| 假如住在 | 全户型 | 一卧室 | 两卧室 |
|---|---:|---:|---:|
| [Ocean City 所在的 MD Worcester County](https://data.census.gov/table/ACSDT5Y2024.B25031?g=050XX00US24047) | $1,159 ±85 | $835 ±137 | $991 ±94 |
| [AK Juneau City and Borough](https://data.census.gov/table/ACSDT5Y2024.B25031?g=050XX00US02110) | $1,444 ±58 | $1,304 ±59 | $1,636 ±100 |

数值均为 **2020–2024 年 ACS 五年统计，美元／月／整户**。± 后是中位数估计的 90% 置信误差，不能当作租房可选价格区间。全户型包含更多户型，不能取一卧和两卧的平均数来代替。[马里兰州档案馆可核实 Ocean City 的县属](https://msa.maryland.gov/msa/mdmanual/37mun/ocean/html/o.html)。

## 从参考数字到可确认的费用

1. 给住房方发一句话。*Is this rent per person, per bed, or for the whole unit? Are utilities included, and how much will I owe before my first paycheck?*
2. 如果有当季整套房书面报价，先核实最短租期、准入住人数、水电网、临时空床、押金和提前离开条款。不要用卧室数量推断合租人数。短租按合同完整计费周期核算，空置但仍要付租的月份也算。
3. 仅为了统一单位，整套月费 × 12 ÷ 52 ÷ 已确认等额分摊人数，得到个人每周折算额。不能把年度折算值当作房东每周都接受的付款方式。例子中的整套房每月 $1,300、两人均摊时，每人折合 $150／周，签约当日若预付一个月加一个月押金，每人实际先付 $1,300。示例与表中地点无关。
4. 比较两份住宿时，分别列本人周租、往返车费、必要生活费、首薪前需缴金额和最坏情况下搬离成本。若房租已从工资扣，不再重复扣。缺当季报价，继续查证，不从县级中位数倒算床位价。

## 来源与误差

2026-12-29 整理美国人口普查局 [ACS 详细表 B25031](https://data.census.gov/table/ACSDT5Y2024.B25031)、[五年汇总文件](https://www.census.gov/programs-surveys/acs/data/summary-file.2024.html)和[同年地名表](https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.2024.html)。按[字段字典](https://api.census.gov/data/2024/acs/acs5/groups/B25031.html)取 001、003、004 的估计值和误差。县名由五位 FIPS 代码关联，保留前导零。

- [总租金定义](https://www2.census.gov/programs-surveys/acs/tech_docs/subject_definitions/2024_ACSSubjectDefinitions.pdf#page=19)包括合同租金及租户另付的水电、燃气、燃料等月均费用，排除无需支付租金的住户。五年合并数据经过通胀调整，无法单独反映某年暑期、热门景区或员工宿舍价格。
- [抽样误差说明](https://www2.census.gov/programs-surveys/acs/tech_docs/statistical_testing/2021_Instructions_for_Stat_Testing_ACS.pdf#page=1)。地区间小差异不宜直接排名。估计值或误差带负数特殊代码时，整对标为空白，不补零、不取邻县。50 州及华盛顿特区共 3,144 个县及同级地区。可展示全户型、一卧、两卧的地区分别为 3,137、2,920、3,084 个。

## 离线查证与维护

在 Skill 目录用 Python 3.9 以上运行。前两条只读随包数据，第三条会联网下载美国人口普查局的汇总表和地名表，仅写入新文件。

~~~sh
python3 scripts/costs.py lookup 24047
python3 scripts/costs.py lookup 02110
python3 scripts/costs.py build --year 2024 --out costs-review.json
~~~

用户的城市、县名和个人资料不参与下载。已有[原始数据表](https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-b25031.dat)和[县名压缩包](https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_counties_national.zip)时，重建命令后可追加 `--rent 本地数据路径 --gazetteer 本地压缩包路径` 离线生成。更换年份前核对当年版本、表头、地理边界、错误码及抽样定义。核对覆盖数与样本后再替换 `references/costs.json`，同步更新本说明并重建离线网页。网页不会自动刷新。
