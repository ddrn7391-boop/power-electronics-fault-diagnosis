# Buck 设计筛查

使用第一轮安装程序、MCP 服务和 HTTP 鉴权。pefd tools 导出所有 JSON Schema。Python 使用 from power_fault_diagnosis import reliability as r。只读取现有采集包。

## 复现实验

```python
from power_fault_diagnosis import reliability as r
j = r.run_monte_carlo(count=10000,seed=42)
print(j["result"]["pass_fraction"])
print(r.generate_reliability_report(j["job_id"]))
print(r.diagnose_risk_sample(j["job_id"]))
print(r.run_sensitivity_analysis(count=4096))
print(r.optimize_robustness(count=10000,seed=42))
```

默认示例用独立均匀分布。18–30 V、0.1–3 A，47 µH 和 220 µF 各 ±20%，上下分压电阻倍率各 ±1%，100 kHz。标准是 5 V ±1% 和纹波严格小于 50 mV。种子 42 通过 8563/10000。24 组候选按 LHS 初筛，选择将两只分压电阻的公差收紧至 ±0.5%。独立种子 43 下，原设计通过 8625/10000，建议方案通过 10000/10000。详见 validation.json。这是指定简化模型和分布下的结果，不能推断量产良率、寿命、MTBF 或安全性。

## 参数和接口

define_parameter_distribution 查看默认值。design.nominal 为固定值，design.distributions 整体替换默认变量表并覆盖同名固定值。字段 vin、amps、L、C、hz、esr、dcr、ron、vf 使用 SI 单位。top、bottom、ref、bias、aging 为倍率。ambient 为摄氏度，alpha 为每摄氏度的导通电阻相对系数。components 可留存器件资料、容差、降额曲线和来源，只有映射到计算字段的参数参与模型。示例：

```json
{"count":1000,"design":{"nominal":{"vin":24},"distributions":{"esr":{"kind":"truncnorm","low":0.01,"high":0.04,"loc":0.02,"sigma":0.005,"source":"example only"}},"ratings":{"mos_v":40,"peak":4,"cap_v":10}}}
```

- uniform 用 low/high，normal 用 loc/sigma，truncnorm 增加上下限，lognormal 用自然对数域参数。discrete、empirical、custom 用 values 和可选正 weights。correlation 按变量插入顺序给定正定高斯 copula 相关矩阵，变换后 Pearson 系数可能不同。无矩阵时假设独立。
- generate_samples 保存 NPZ。run_monte_carlo 支持 random、lhs、sobol、adaptive。Sobol 宜取二次幂。独立随机抽样报告 Wilson 95% 区间。自适应按区间宽度启发停止，无固定样本区间。无效样本计入总数且不通过。background=true 后使用 job_control。每 250 条检查取消和保存，恢复后重建确定性样本，跳过已有批次，最后向量化汇总。
- run_worst_case_analysis 遍历参数盒角点并加 1024 个 LHS 点，无界分布须先给定截断范围。角点不考虑相关性约束。最大风险是本次观测值，无全局证明。check_design_margin 与 check_component_stress 只看角点。
- run_sensitivity_analysis 支持独立变量的 Jansen 一阶与总效应估计、分位数局部差分和 elementary 基本效应筛选。有限样本估计可超出 0–1。指标包括 risk、ripple、vout、efficiency、peak、mos_w。优化代价 penalty 是体积和成本的代理值，候选需按真实 BOM 复核。
- explain_reliability_result 查询配置及结果。generate_reliability_report 给出 MC 图表与报告。diagnose_risk_sample 对最大风险点调用第一轮固定占空比模型，分压和闭环效应无法重现，结果仅为候选。
- import_hardware_measurement 在第一轮 import_waveform 参数上增加匿名 board_id。compare_prediction_with_hardware 按板分组，在输入、目标负载电流和频率各 ±5% 邻域内至少取 10 个有效样本，比较中央 95% 预测范围。测点、带宽、温度、器件匹配由操作者确认。重复记录不能充当独立板。
- analyze_loop 输入指定工作点的负反馈返回比，频率 Hz 升序、增益 dB、连续展开相位度。对数频率插值计算 0 dB 与 −180° 交点并绘图，不自动证明稳定。

## 模型限制

静态稳压假设，基准标称 1 V，输出为 ref × (1 + (target − 1) × top / bottom)。以平均电流压降估算两段电流斜率，断续时按三角形面积求峰值与导通占比。纹波取电容电荷摆幅与 ESR 摆幅之和。仅计导通与电阻损耗。开关尖峰、磁损、闭环瞬态及 SOA 未建模。额定值需自行按器件和工况降额填入 ratings。junction_c 仅用指定 thermal_c_per_w 和导通损耗粗估。缺资料显示 unverified。输出合格不等于应力合格。

参考 [TI Buck 功率级](https://www.ti.com/lit/an/slva057/slva057.pdf)、[SciPy QMC](https://docs.scipy.org/doc/scipy/reference/stats.qmc.html)、[NIST 二项区间](https://www.itl.nist.gov/div898/handbook/prc/section2/prc241.htm)、[SALib](https://salib.readthedocs.io/en/main/)、[MathWorks 批处理](https://www.mathworks.com/help/simulink/ug/running-parallel-simulations.html)。直接依赖同第一轮，未复制外部源码。
