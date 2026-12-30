# Buck 故障诊断与排障练习

独立运行的 Python 工具和 Agent Skill。只在内置合成模型注入故障。无需联网调用大模型。支持 30 个工具，详见 [AI 接入](AI_GUIDE.md)、[接口清单](schemas/tools.json) 和 [测试记录](PROGRESS.md)。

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

- 目前只支持非同步 Buck。默认 24 V、目标 5 V、电阻负载 5/3 Ω、100 kHz。内置固定占空比模型近似补偿压降，不含闭环保护。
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

标称和估计最差样本以理想开关分段状态矩阵指数求周期稳态，负载为额定等效电阻。中间每组一万例是三角电流近似筛查，独立均匀抽取电感、电容 ±20% 和频率 ±5%，固定输入与负载。仅比较输出纹波峰峰值与 50 mV 示例门限。默认 100 kHz，220 µF。未建模 ESR、漏感、损耗和闭环，不能替代实测。诊断模板和原 run_monte_carlo 仍仅适用于 Buck。
