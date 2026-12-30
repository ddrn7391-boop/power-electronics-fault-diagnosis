# Buck 故障诊断与排障练习

独立运行的 Python 工具和 Agent Skill。只在内置合成模型注入故障。无需联网调用大模型。支持 37 个工具，详见 [AI 接入](AI_GUIDE.md)、[接口清单](schemas/tools.json) 和 [测试记录](PROGRESS.md)。

## Windows 快速运行

安装 Python 3.12 后，在仓库目录打开 PowerShell。安装需要联网下载依赖。

```powershell
.\install.ps1
$pefd = ".\.venv\Scripts\pefd.exe"
& $pefd create_training_case
'{"faults":{"esr_high":0.7}}' | & $pefd inject_fault -
```

将返回的 record_id 填入以下命令。学习题与诊断记录互相独立。

```powershell
'{"record_id":"替换为记录编号"}' | & $pefd diagnose_fault -
'{"record_id":"替换为记录编号"}' | & $pefd explain_diagnosis -
'{"record_id":"替换为记录编号"}' | & $pefd generate_diagnosis_report -
'{"count":100,"seed":571949}' | & $pefd run_blind_benchmark -
```

Linux/macOS 用 Python 3.11+ 虚拟环境执行 `python -m pip install -e ".[dev]"` 和 `python -m pytest -q`。CLI 也支持内联 JSON。数据默认写入用户目录下的 .pefd，可通过 PEFD_HOME 改变。records 按参数、数据及元数据摘要去重，jobs 持久化批任务，lessons 保存练习。删除数据前先备份并停止相关任务。每个样本约数百 KB。

## 实物与仿真

示波器使用已有 DS1202Z-E 项目生成 ZIP，MATLAB 可使用 export_pefd.m，Multisim 导出 CSV。按 [接入说明](AI_GUIDE.md) 导入后，用 compare_records 比较同一设计下的指标。实测与模型偏差供排查，未验证实物准确率。核实测点、同步、量程及测量带宽，遵守 [安全说明](docs/safety.md)。本工具不操作电源或负载，不在实物上注入故障。

## 能力边界

- 原始 inject_fault 和 diagnose_fault 流程只支持非同步 Buck。默认 24 V、目标 5 V、电阻负载 5/3 Ω、100 kHz。内置固定占空比模型近似补偿压降，不含闭环保护。
- list_fault_types 分开列出 10 种可扫描参数、21 种现象代理与 6 种测量扰动。强度是归一化旋钮，实际映射见 [模型](src/power_fault_diagnosis/buck.py)。例如 0.7 的 esr_high 表示 ESR 乘 5.2。开短路、光耦、死区及振铃等代理仅模拟症状，不能预测故障电流或器件应力。组合可能抵消。
- 每周期 128 步，192 周期后取末 16 周期，未对所有参数验证稳态或步长收敛。适用于默认工况教学。不得凭该模型推断实物安全。
- 诊断采用单参数模板扫描和插值，分数是归一化残差平方和，越小越接近。support 表示比正常模型改善的指标，against 是绝对值超过一个启发式尺度的残差。拟合 C、ESR 假设同步且负载电流近似恒定。未知结果仍可能附验证建议。只有输出电压时不能确认正常。
- [100 例可复现合成盲测](docs/benchmark.json) 使用同一模型族生成和扫描，不能代表跨软件或实物表现。20 正常、60 单故障、20 双故障。Top-1 76%，Top-3 100%，24% 无法确定。Top-3 包括未决候选，任一真标签入围就计命中。双故障全部标签进入前三为 17/20。正常误报 0/20，故障判正常或未决 24/80。强弱以 0.55 分组。只评估可扫描类别。

## 第二轮 · Buck 容差与可靠性筛查

安装方法与接口沿用上文。[使用说明](docs/reliability.md) · [可移植 Skill](skills/power-electronics-reliability/SKILL.md) · [一万例参考结果](docs/validation.json)

```powershell
'{"count":10000,"seed":42}' | & $pefd run_monte_carlo -
& $pefd run_worst_case_analysis
& $pefd run_sensitivity_analysis
& $pefd optimize_robustness
```

## 多拓扑离线测试

`test_converter` 支持 boost、forward、flyback、inverting。Windows 示例：

```powershell
'{"topology":"flyback","count":10000}' | & $pefd test_converter -
```

[四组结果](docs/converters.json) 的 stage 可作为自定义参数模板。target 为电压绝对值，amps 为额定负载电流，ratio 为次级与初级匝数比，正激 reset_to_primary 为复位绕组与初级匝数比。正激使用输出电感，反激使用原边励磁电感。电流指标对应上述电感。适用于正电流连续导通，正激要求复位留有余量。轻载进入 DCM 时停止或单独计数。

标称和估计最差样本以理想开关分段状态矩阵指数求周期稳态，负载为额定等效电阻。中间每组一万例是三角电流近似筛查，独立均匀抽取电感、电容 ±20% 和频率 ±5%，固定输入与负载。仅比较输出纹波峰峰值与 50 mV 示例门限。默认 100 kHz，220 µF。未建模 ESR、漏感、损耗和闭环，不能替代实测。原 diagnose_fault 和 run_monte_carlo 仅适用于 Buck，其他拓扑使用下方接口。

### Simulink 数值复核

在仓库根目录使用 MATLAB R2025b 和 Simulink 运行以下命令。

~~~matlab
addpath('matlab')
report = verify_stages();
~~~

verify_stages.m 读取 docs/converters.json 中四拓扑的标称参数和最差候选回放参数。临时创建 State-Space 模型，每个开关区间独立用 ode4 积分 512 步，以原点和两个基向量的响应构造仿射周期映射，求解周期初始值。模型用完自动关闭，不写入用户模型。report.absoluteErrors 依次是输出均值、输出纹波、电流峰值、谷值和峰峰值的绝对误差，单位 V、V、A、A、A。任一误差达到 1e-6 或周期闭合误差达到 1e-8 即报错。pytest 同步检查这八组参考值与当前 Python 求解器是否一致。

该复核覆盖相同理想 CCM 方程的不同数值算法，未包含器件级 Simscape 电路、非理想控制环路或硬件。

## 非理想与故障排查

四种拓扑均支持新工具，见 [案例记录](docs/nonideal.json)。安装依赖后用 python examples/validate_stages.py 复现，约需几十秒。

```powershell
'{"topology":"flyback","parts":{"leakage_h":0.000001,"esr":0.02,"kp":0.015,"ki":65},"load_factor":1.15,"cycles":4800}' | & $pefd simulate_nonideal -
'{"topology":"boost","observed":{"mean_v":24,"ripple_v":0.06,"ripple_a":0.61,"peak_a":2.35}}' | & $pefd diagnose_converter -
'{"topology":"forward"}' | & $pefd benchmark_converter -
```

- simulate_nonideal 从额定状态附近启动，闭环使用初始压降补偿和每周期更新的 PI、PD 或 PID，误差为 1 减反馈倍率乘以输出幅值标幺值。负载电导中途乘 load_factor。正激限制复位占空比，超出 CCM 拒绝计算。末 20 周期取平均，末 40 周期均值跨度低于目标 0.2% 才标记 steady_window。settling_2pct_s 仅检查本次观察窗中的周期均值，零表示从未超出带宽。无软启动、环路稳定性证明或保护模型。model 字段按实际配置返回 ccm-pi-1、ccm-pd-1、ccm-pid-1 或 ccm-open-1。
- ESR 串联输出电容，导通电阻、绕组等效 DCR 和二极管压降参与 RK2 积分。开关交叠及 Coss 损耗按线性边沿和常电容估算。隔离拓扑默认原边漏感 1 µH，未回收功率取 0.5 × Llk × Ioff² × fs × (1 − recovery_fraction)。正激忽略励磁电流。漏感和开关损耗只用于功率预算，未反馈到电压或温度，未模拟尖峰、振铃和钳位电路。效率用均值负载功率除以其与估算损耗之和。
- diagnose_converter 只用明确提供的稳态指标。正激电流为输出电感，反激为连续的原边折算励磁电流，不能填 MOS 管脉冲电流。标称和故障模板均检查末 40 周期电压均值跨度低于目标的 0.2%。标称无效返回 unknown，excluded_templates 列出排除原因。每类单故障扫描三档，仅在相邻有效档之间插值，按归一化残差平方和排序。偏差小仅代表已观测指标相符。缺独立功耗数据无法靠输出波形分辨漏感及边沿变慢。
- diagnose_stage_capture 用第一轮 inbox 文件约定，传 topology、stage、filename、source、channels。支持 vout 与 il，Rigol 要确认 raw_dc_confirmed 和电流换算 amp_per_v。仅有电压时不确诊。先核实测点、同步和稳态。此路径未接真实示波器。
- benchmark_converter 随机选择严重度，以每段 16 步生成，每段 12 步诊断。每机制仅一例，默认种子 308。wave 给定电压均值、纹波、电流纹波和峰值、占空比，with_losses 额外给定开关和钳位损耗。两组均属同模型无噪声测试，不能代表实物准确率。

## PI / PD / PID 稳定性与 MATLAB 2025

仅需下载 [verify_control.m](matlab/verify_control.m)，在本机 MATLAB 编辑器点击运行。完整仓库也可双击 matlab/run2025.cmd（默认安装路径优先 R2025b，其次 R2025a，最后 PATH）。结果保存在命令窗口显示的临时目录，需长期保存请复制。无需 Python，无网络上传。基础 MATLAB 计算闭环特征值，Control System Toolbox 可额外运行 allmargin 和导出阶跃后工作点的裕量图。summary.json 中非有限值可能被转为 null，原值见 results.mat。

云端 [结果](docs/control.json) 为 Python 计算。MATLAB 脚本嵌入 24 组 Python 导出的离散矩阵，复核闭环极点并独立计算裕量，不是 Simulink 电路仿真。本机 R2025b 已完成 24 组极点与裕量复核，见 PROJECT_CONTEXT.md。

```powershell
'{"topology":"flyback","load_factor":1.15}' | & $pefd compare_controllers -
```

四种拓扑均以相同增益对比，Kp=0.015，Ki=65/s，Kd=2 µs，微分滤波时间常数 50 µs。PD 禁用积分，PI 禁用微分。微分采用后向欧拉，误差按输出幅值归一化。每周期更新下一周期占空比，保留初始压降补偿和积分限幅。4800 周期中点将负载电导增加 15%。末 40 周期平均偏差按输出幅值计算。1% 恢复时间为零表示周期均值始终在带内。

对电感电流、电容电压、占空比、积分和滤波状态的单周期映射求不动点，中心差分线性化。断开保持占空比形成 F、B，C=[0 0 -1 0 0]，负反馈闭合为 F−BC。极点最大模小于 1（容差 1e-6）表示局部稳定。仅适用于未饱和 CCM。裕量数组为频率 Hz 与度或 dB；空数组表示扫频未发现交点，不代表无限裕量。未覆盖全部负载、温漂、启动和硬件保护。Boost 的 Ki=500/s 为失稳回归用例。

在仓库根目录依次执行 python examples/validate_control.py 和 python examples/export_control.py 可再生成结果和单文件脚本。工具调用见 [AI_GUIDE](AI_GUIDE.md)。

## 导通模式及反激关断瞬态

在 Python 中调用以下示例，CLI、MCP、HTTP 使用相同工具名。

~~~python
from power_fault_diagnosis.dynamics import simulate_modes, simulate_flyback_rcd
step = simulate_modes("flyback", load_factor=0.1)
print(step["final"], step["steady_window"])
for enabled in (False, True):
    r = simulate_flyback_rcd(enabled=enabled)
    print(enabled, r["peak_vds_v"])
~~~

simulate_modes 支持 boost、forward、flyback、inverting。以额定附近状态开始，周期中点切换负载电导倍率。分段矩阵指数包含 ESR、DCR、开关导通电阻和二极管压降。关断电流过零后用根求解定位时刻，剩余时间按负载和 ESR 放电。仅允许一次关断过零，Boost 再导通超出范围。BCM 是数值边界分类，电流容差为 1e-8 乘以 1 A 与峰值的较大者，空闲时间容差为周期的 1e-8。未实现变频临界控制。counts 覆盖全程，transitions 最多记录前 64 段起点。before 和 final 为单周期值，steady_window 仅检查末 40 周期均值跨度。原 CCM 稳定性与诊断接口仍保持原限制。

simulate_flyback_rcd 独立模拟反射电压平台之后的六个 LC 自然周期。输入均为 SI，reflected_v 是原边折算电压，turnoff_a 是原边关断电流，initial_clamp_v 是相对输入母线的初始电容电压。漏感串联绕组电阻驱动寄生电容，钳位支路采用单向二极管、串联电阻和并联 RC。trace 返回 241 点，峰值用求解器事件定位。natural_hz 是未阻尼固有频率，bleed_energy_j 只覆盖观察窗。模型假定恒定反射电压和线性电容，不含完整退磁、体二极管、雪崩和多周期预充。不得把结果直接用于耐压选型或与旧漏感预算叠加。

在仓库根目录运行 MATLAB 命令 addpath('matlab'); verify_rcd。该脚本以 ode15s 对默认参数复核，Python 使用 Radau。两者采用同一等效电路方程。
