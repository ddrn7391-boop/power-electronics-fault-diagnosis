# 接入与验收

先安装 README 所列环境。在客户端本地运行服务，云端无法直接看到 Windows 文件。MCP stdio 的 command 指向安装后 pefd.exe 的绝对路径，args 为 ["mcp"]。不要使用 HTTP 端口代替 MCP。配置示例中的路径需换为本地路径。

- [Codex](https://developers.openai.com/codex/mcp/) 的 config.toml 使用下面的 TOML。
- [Claude Code](https://code.claude.com/docs/en/mcp) 使用 claude mcp add --transport stdio buck -- pefd mcp，需在 PATH 中找到 pefd。
- [Gemini CLI](https://geminicli.com/docs/tools/mcp-server/) 的 settings.json 和 [Cursor](https://cursor.com/docs/context/mcp) 的 mcp.json 可按下面 mcpServers 示例配置。
- [OpenCode](https://opencode.ai/docs/mcp-servers/) 使用本地 command 数组。其他客户端按各自 stdio 配置添加。只做过 Python MCP 客户端互测，各客户端安装版本需独立验收。

```toml
[mcp_servers.buck]
command = "C:/project/.venv/Scripts/pefd.exe"
args = ["mcp"]
```
```json
{"mcpServers":{"buck":{"command":"C:/project/.venv/Scripts/pefd.exe","args":["mcp"]}}}
```
```json
{"mcp":{"buck":{"type":"local","command":["C:/project/.venv/Scripts/pefd.exe","mcp"]}}}
```

Python 示例

```python
from power_fault_diagnosis import api
r = api.inject_fault({"L_low": .65})
print(api.diagnose_fault(r["record_id"]))
```

Shell 使用 pefd tools，参数经 JSON 传入。HTTP 先在当前进程设置随机环境变量 PEFD_TOKEN，再启动 pefd http。仅监听 127.0.0.1:8765，客户端使用 Authorization Bearer 令牌，GET /tools 或 POST /tools/diagnose_fault 等路径，正文为 JSON 参数对象。禁止转发公网。服务端批任务可用 background=true，job_control 的 action 为 status、cancel、resume，按样本恢复。CLI 默认同步，后台线程会等待进程结束。相同种子重跑仅用于复现，不重复计分。

## 导入

先运行任一生成命令创建 .pefd/inbox。将一个不超过 32 MB 的采集 ZIP 放入 inbox，在仓库外创建 config.json。下例仅适用于已经确认相同电路参数、同步采集、CH1 为 DC 输出且 CH2 为开关节点的 RAW 数据。不可套用到未知接线。

```json
{"filename":"capture.zip","source":"rigol","channels":{"CH1":"vout","CH2":"sw"},"mode":"RAW","dc_confirmed":true,"normal":{"vin":24,"target":5,"load":1.6666666666666667,"hz":100000,"L":0.000047,"C":0.00022,"esr":0.02,"dcr":0.035,"ron":0.025,"vf":0.4}}
```

执行 .\accept.ps1 -Config config.json。它验证已有采集包的导入和诊断。检查报告中的时间窗、均值和频率能否与仪器对应。若需要直接采集，仅在操作员确认接线、设备独占和上位机端口后从本地 Python 调用：

```python
from power_fault_diagnosis.adapters.rigol import capture
from power_fault_diagnosis.storage import root
data = capture(scope_project_folder, confirmed=True, transport="http")
with (root()/"inbox"/"capture.zip").open("xb") as f:
    f.write(data)
```

HTTP 仅向本机指定端口请求 /api/package，默认 POST，旧服务可显式传 method="GET"。当前上位机打包最近一帧，409 表示尚无帧，网页包通常为 NORM，不能声明为 RAW，可按本地源码指定 method 与 payload。只接受 ZIP 响应。未确认服务细节时先用网页导出。关闭上位机并确认没有其他 USB 程序后才选 transport="cli"，python 指定原项目解释器。CLI 查询状态，调用现有双通道 RAW 12000 点命令，即使采集失败也尝试复查状态。状态变化或失败需人工核实恢复情况，不自动切换另一传输。锁只协调本适配器。手册第 2 章 WAVeform 规定 RAW 在 STOP 下读，NORM 为屏幕数据。遇 NORM、未知模式、削顶、采样不足或不等步长等情况停止精确诊断。

ZIP 优先读取 waveform_CH1.csv、waveform_CH2.csv 的 time_s、voltage_v、raw_code，保存 analysis.json、metadata.json。备用 waveform_data.json 适配 channels.CH1.time_s 和 voltage_v 数组，实际结构不符请用 CSV。电流必须提供 amp_per_v 比例且输入已去偏置。不同批次波形禁止组合。参数缺失不代表已核实。

仿真 source 使用 matlab 或 multisim，filename 改成 CSV 文件名，channels 改为列名到 vout、il、sw 的映射，至少需要 vout。首行含 time_s，所有量为 SI，逗号分隔，同步等间隔。变步长结果先在仿真软件导出等间隔副本。compare_records 比较 record_id 减 reference_id，调用前核实测点、带宽和窗口。此版本仅支持文件桥接。

普通聊天 AI 可读取 generate_diagnosis_report 返回的 ZIP 中的 report.md、analysis.json。包内有 samples.csv，上传前审查数据。默认只报结论、质量和建议，不向模型发送采样数组。
