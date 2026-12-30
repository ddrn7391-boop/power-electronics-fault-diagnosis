# 电力电子自动化研发平台交接上下文

## 本机联调更新（优先于历史记录）

- 复用独立 Rigol CLI 完成 DS1202Z-E 身份查询和单通道自带测试点 NORM 文件桥接。实际状态查询含变化的 timestamp，恢复检查仅忽略这个顶层字段，仍比较设备与设置。未做双通道 RAW、真实变换器采集或硬件故障注入。禁止将自测信号当成 Buck 波形。采集文件和个人信息保留在本机。
- 使用已有 PES 固定 PWM Buck 算例，24 V、目标 5 V、额定 3 A、100 kHz、47 µH、100 µF，D=5/24。实际调用 Simulink R2025b、NI Multisim 和 PES Python。MATLAB 外层进程清理报错，未被 PES 自动计入成功。核实完成标记、4 ms 波形及三份 CSV 后独立计算。末 20 周期每周期 100 点统一插值，三者约 4.89716 V、17.47 mVpp，电压误差 2.06% 超过 1%，启动峰值约 7.15 V、8 A。仅验证此近似电路，尚未解决启动过冲、稳压偏差和启动器退出问题。
- 仓库根目录执行 python examples/check_bench.py SNAPSHOT，参数指向包含 parameters/model.json 和 waveforms 的 PES Buck 版本目录。可选 --ch1-square-zip FILE 只用于单独的近 50% 方波。边沿检测使用三点中值去毛刺，原始峰峰值保留全部采样点。短窗口只用于估计，不能据此确诊。CLI 实测与仿真无需共享同一数据源。


## 导通模式与关断瞬态更新（优先于下文）

在 a696260 上新增 dynamics.py、matlab/verify_rcd.m 和 tests/test_dynamics.py。接口共 37 个，原 35 个清单项逐项一致。Windows 全量 38 项通过，另含 12 个子测试，仍有 Starlette 弃用警告。

- simulate_modes 对四种拓扑采用分段指数积分、关断过零定位和空闲放电。默认 1200 周期、电导降至 10% 的案例均从 CCM 进入 DCM。正激第 200 周期的临界测试点为电导倍率 0.16763180110480932，倍率上下各偏移 1e-5 验证两侧模式。这是特定瞬态边界，不能当成稳态设计阈值。
- simulate_flyback_rcd 单次关断算例采用 24 V 输入、12.4 V 反射电压、2 A 关断电流、1 µH 漏感、120 pF 寄生电容、30 V 初始钳位电压。禁用和启用 RCD 的 Python 峰值分别为 218.817228 V 和 63.039398 V。本机 MATLAB R2025b ode15s 分别为 218.817226 V 和 63.039398 V。该结果仅说明方程数值一致，未经独立器件模型或实测验证。
- 旧 CCM 求解、诊断和损耗工具保留。新模型暂未耦合多周期钳位电荷、开关损耗或热反馈。下一步应先检查多周期能量平衡与器件级模型，再考虑用于诊断。


## 后续开发记录（优先于下方历史审查）

- 79dfce1 修复上位机默认请求方法，保留显式 GET。409 空帧明确报错，CLI 失败也复查状态。两条导入路径都识别大小写不同的 NORM。仅用模拟接口测试。
- 21f45d0 修复 PD、PID 和开环的模型标识。标称未收敛返回 unknown，失效模板记录在 excluded_templates，禁止跨缺档插值。电压窗口只检查末 40 周期的平均值跨度，不能排除缓慢漂移或电流未稳定。
- d986672 修复 Windows 状态文件并发访问导致的 PermissionError，原子替换失败保留旧文件。取消/恢复专项连续 15 轮通过。进程内短锁配合 Windows 有限重试，不保证网络文件系统一致性。
- 本机 R2025b 实际运行 matlab/verify_stages.m，Simulink ode4 与 Python 矩阵指数法对比通过 8/8，最大电压误差约 6.64e-8 V，最大电流误差约 1.05e-12 A。含 Boost、正激、反激、反相各一个标称和一个容差回放点。启动有 DSP、ARM 路径和 SoC 目标注册警告。只验证理想 CCM 数值一致性。复现见 README。下一步优先验证非理想电路、模式切换和独立数据，Multisim、实物仍待验收。
- 本轮 Windows 全量测试 33 项通过，另含 8 个对照子测试。src 语句覆盖率 91%（1592 条，未执行 144 条）。35 个运行时接口清单与仓库 Schema 一致。仍有 1 条 Starlette 测试客户端弃用警告。
- 旧文档中的历史结果未覆盖更新后的诊断门限。新旧盲测必须分开记录。

## 版本与协作

本次审查基线为 feature/converter-tests 的 e1f874a5662f92c8074b647584a88a662d14a4fc。接手及提交报告前两次核对远端均无更新。以下数字只对应此版本。仓库名 power-electronics-fault-diagnosis，Python 包 power_fault_diagnosis，命令 pefd。定位为厂商中立、本地确定性计算的离线设计筛查、诊断与教学平台。优先复用现有工具和外部项目。

三个 PR 在检查时均 open、未合并。Git 历史逐层包含前一层。表内链接为各头提交的 pull_request 检查记录。

|PR|来源 → 目标|头提交与 Actions|增量|
|---|---|---|---|
|[#1](https://github.com/ddrn7391-boop/power-electronics-fault-diagnosis/pull/1)|feature/fault-diagnosis-skill → main|[3e36c19 成功](https://github.com/ddrn7391-boop/power-electronics-fault-diagnosis/actions/runs/52650679941)|Buck 诊断、练习、接口和模拟采集|
|[#2](https://github.com/ddrn7391-boop/power-electronics-fault-diagnosis/pull/2)|feature/reliability-analysis-skill → #1 分支|[692bab4 成功](https://github.com/ddrn7391-boop/power-electronics-fault-diagnosis/actions/runs/52652279153)|可靠性、应力、扫频和统计对比|
|[#3](https://github.com/ddrn7391-boop/power-electronics-fault-diagnosis/pull/3)|feature/converter-tests → #2 分支|[e1f874a 成功](https://github.com/ddrn7391-boop/power-electronics-fault-diagnosis/actions/runs/52656295281)|861599e 四拓扑理想模型，badd59f 非理想与诊断，e1f874a 控制与 MATLAB|

main 当时为 f26d40f。继续工作先 fetch、核对分支与 PR 基线，保留其他会话的改动。不要按旧 HANDOFF.md 切回早期分支。#3 初始描述、PROGRESS.md、TODO.md 及 README 的部分 Buck 限定已落后于源码。按阶段提交依据、测试与边界并上传开发分支，未经明确授权不合并 main。

## 已核验的基线

- Windows，独立环境 Python 3.14.9、NumPy 2.6.0、SciPy 1.18.1、MCP 1.30.0、pytest 9.2.0。6 个测试文件，28 项通过，57.61 秒，1 条 Starlette TestClient 使用 httpx 的弃用警告。CI 的 Buck offline 工作流使用 Windows 和 Ubuntu、Python 3.12、pytest，未执行商业仿真或硬件测试。
- coverage 7.18.1 统计 src 语句 1544 条，未执行 163 条，覆盖 89%。server 71%、reliability 78%、exchange 83%、nonideal 87%、stability 88%、risk 94%、buck 和 converters 各 96%。未合并子进程覆盖率，未统计条件分支。空适配器的 100% 无功能含义。Ruff 0.17.8 执行 ruff check src tests 报 145 项，含 C408 78 项、I001 27 项、B008 15 项、F401 12 项。风格告警和数值缺陷分开跟踪。
- 本机 pefd tools 解析后与 schemas/tools.json 的 35 个工具完全相同。35 对输入输出及 manifest.schema.json 均通过 Draft 2020-12 元模式检查。此检查只说明结构合法。现有测试覆盖 MCP stdio 子进程、CLI、HTTP 鉴权与调用、模拟示波器、任务恢复等，未逐工具跨客户端验证。
- 实际运行 MATLAB 25.2.0.2998904 (R2025b) 的 matlab/verify_control.m。4 拓扑 × 3 控制器 × 负载阶跃前后共 24 组，全部满足谱半径小于 0.999999，范围 0.9766150923 至 0.9987006645。24 组与内嵌 Python 半径差均小于 1e-7。Control System Toolbox 的 allmargin 完成 24 组，导出 12 张阶跃后裕量图。按名称与 docs/control.json 对齐、交点按频率排序，交点数均相同。相位裕量最大绝对差约 0.000757°，对应交越频率最大差约 0.01581 Hz。增益裕量最大差约 0.00334 dB，交越频率最大差约 0.41239 Hz。启动时有 DSP 类及 ARM 路径警告，未阻止此次计算。
- MATLAB 输入来自 Python 导出的 F、B、T。它独立计算极点与裕量，无法发现共同的建模错误。未运行 Simulink、Simscape、Multisim、SPICE 或真实示波器。docs 下 benchmark、validation、converters、nonideal 的大批量记录是历史合成结果，本轮未全量重跑。不能据此宣称实物准确率、良率或硬件安全。

## 从入口到实现

源码路径相对 src/power_fault_diagnosis。先读 AGENTS.md、SKILL.md、AI_GUIDE.md、README.md、docs/safety.md，再看历史交接文件和本报告。

|入口与文件|已实现|边界|
|---|---|---|
|registry.py、api.py、server.py|Pydantic 注册校验，Python、CLI、FastMCP stdio、本机 Bearer HTTP 共享工具。storage.py、jobs.py 管记录和批任务|HTTP 仅回环，禁止公网转发。清单依赖私有 _tool_manager。若干输出仅 dict[str,Any]，字段语义需另测|
|buck.py、analysis/features.py、diagnosis/rules.py|非同步 Buck 固定占空比，分步积分、电流下限零。每周期 128 步，共 192 周期，保留末 16 周期。参数扰动、症状代理、测量干扰可叠加|非物理代理不能推算短路电流。单参数模板残差排名无法联合反演。固定窗口不保证收敛|
|blind.py、lesson.py|匿名合成题、评分、分步排查与费曼复述流程|同模型族。历史 100 例 Top-3 按任一真标签命中，含未决候选，不等于所有故障确诊|
|risk.py、reliability.py|Buck 静态 CCM/DCM、容差抽样、相关性、应力、灵敏度、优化和实测统计对比。WCA 为边界角点加 1024 个 LHS 样本|无全局最差证明。温度为简化估计。analyze_loop 处理输入扫频数据。原 run_monte_carlo 不覆盖其余四拓扑|
|converters.py|Boost、正激、反激、反相 Buck-Boost 的理想 CCM 分段矩阵指数周期解。test_converter 抽取 L、C、频率并复算估计最差候选|中间样本为三角波近似，输入与负载固定。离开 CCM 单列或拒绝，最差候选可能复算失败|
|nonideal.py|四拓扑 RK2 分段仿真、PI/PD/PID 或开环、负载电导阶跃、损耗预算、捕获包诊断、单机制插值和合成基准|额定附近初始化，无冷启动与保护。正激忽略励磁电流。模板三档插值，只靠电压不能定位漏感或开关边沿|
|stability.py|五状态周期映射、不动点、两步长中心差分、离散极点和扫频裕量。测试含 Boost Ki=500 失稳反例|只覆盖未饱和 CCM 局部工作点。4096 点扫频可能漏掉交点，空数组不能解释为无限裕量|
|adapters/exchange.py、adapters/rigol、export_pefd.m|同步 SI CSV、示波器包、同标称记录指标差值和外部采集桥|matlab、multisim 适配器包为空。docs/interchange-protocol.md 与 manifest 属早期设计，当前导入走 inbox 及通道映射，不能假定通用目录可直接导入|

## 公式与易错约定

- Buck 的固定占空比按伏秒平衡近似为 (Vo+Vf+I·DCR)/(Vin+Vf−I·Ron)。risk.evaluate 用 ΔI > 2I 识别断续，峰值近似 √(2I·ΔI)。该静态分支和 buck.py 的零电流截断都没有完整的 BCM 事件定位。
- Stage.target 是正幅值，n=Ns/Np。理想 Boost D=1−Vin/Vo，正激 D=Vo/(nVin) 且 D(1+Nr/Np)<1，反激和反相 D=|Vo|/(|Vo|+nVin)，非隔离时 n=1。正激取输出电感电流，反激取原边折算励磁电流。反相 mean_v 带负号，控制误差按幅值。load_factor 乘电导。
- nonideal.cycle 中输出端 y=R/(R+ESR)·(Vc+ESR·a·i)，a 表示向输出传递的电流比例。导通损耗进入电路方程。漏感预算为 0.5·Llk·Ioff²·fs·(1−回收率)，边沿交叠和 Coss 另计。后两项不反馈电路。效率用均值电压平方除以负载估算输出功率，纹波大时与平均瞬时功率有差异。clamp_w 无法给出尖峰电压。
- 控制误差为 1−反馈倍率·周期平均幅值/目标幅值。占空比下一周期生效。线性化状态依次为电流、电容电压、占空比、积分和滤波量。取雅可比第 3 列为 B，把该列置零得 F，C=[0 0 −1 0 0]，闭环 F−BC 恢复原雅可比。默认负载电导增加 15%。局部稳定、稳态窗口与阶跃恢复应分别报告。

## 已知缺陷与开发优先级

1. **P0 接口与证据可信度**。外部上位机 scope_app.py 的 do_POST 处理 /api/package，平台 capture 默认 GET。静态核对还发现该路由打包 last_frame，无帧返回 409，成功下载也不能证明 RAW。先用模拟服务覆盖方法、空帧、时基、模式、削顶和通道单位，再用经授权的脱敏包核验。CLI 采集异常会跳过后置 status，需覆盖异常恢复。此次未连接设备。
2. **P0 输出可追溯性**。实跑 simulate_nonideal 的 Boost 100 周期，PI、PD、PID 和 closed=False 均返回 model=ccm-pi-1。当前以 parts.closed 和 parts.controller 判别。修复时保持旧字段兼容并加回归测试。nonideal.library 直接对末 20 周期取均值，未像 simulate_nonideal 那样报告稳态窗口，慢收敛模板可能污染排名。应拒绝未收敛模板并解释缺失原因。
3. **P1 独立电路验收**。先对同工况 Buck 和一种隔离拓扑复用已有 MATLAB/Multisim 自动仿真能力，固定参数、求解器、步长、测点、正负号与稳态窗口。逐级比较均值、纹波、峰值、阶跃和能量平衡，做步长减半及窗口加倍检查。将 24 组矩阵复核加入可选本地回归，补失稳与边界样例。不得用矩阵回放替代电路仿真。
4. **P1 物理可信度**。建立 CCM/BCM/DCM 零电流事件与边界连续性测试。再建漏感、寄生电容、阻尼和 RCD 动态支路，验证峰值、振铃频率、钳位耗能，避免与现有损耗预算重复计算。当前无 TL431/AZ431、光耦动态或 Type II/III 实际网络，后续用独立扫频与阶跃验证。
5. **P2 统计与诊断**。共用现有采样、任务和记录体系扩展多拓扑非理想容差分析，单列失效、越界和未收敛样本。联合故障搜索应报告全标签命中率、误报率、拒判率和不可辨识组合。开发集与最终盲测种子分开。独立仿真和多板实测独立统计。
6. **持续维护**。提高输出 Schema 约束，补四种接口一致性、负例与版本兼容测试。优先整理高风险计算和异常处理，再分批清理 lint。旧 README 的 PI 限定与 MATLAB 未验收说明须结合本报告阅读。

## 复现与边界

在仓库根目录使用独立虚拟环境，PEFD_HOME 指向隔离测试目录。Windows 可执行以下命令。

~~~powershell
python -m pip install -e ".[dev]" coverage
python -m coverage run --source=src -m pytest -q
python -m coverage report
pefd tools
matlab -wait -batch "run('matlab/verify_control.m')"
~~~

按名称比较 MATLAB 临时目录的 summary.json 与 docs/control.json，非有限值查 results.mat。examples/validate_control.py 和 examples/export_control.py 会重写参考数据及 MATLAB 脚本，examples/validate_stages.py 会重写非理想示例，复现时在副本运行。禁止提交个人路径、令牌、序列号、采集包和原始波形。故障注入仅限合成仿真。仪器联调另行确认接线、量程、独占和授权，不控制电源或负载。本阶段只交付上下文，等待下一项开发指令。
