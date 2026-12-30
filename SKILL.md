---
name: power-electronics-fault-diagnosis
description: Diagnose Buck converter waveforms, inject simulated faults, benchmark anonymous cases or practice guided troubleshooting with local pefd tools.
---

使用 pefd tools 或 MCP tools/list 读取接口。先核实拓扑、额定参数、工况、通道、单位与探头接线。仅对合成数据注入，禁止实物故障、上电和任意仪器指令。
默认只报数据质量、候选和下一测点。追问时才用 explain_diagnosis，候选不代表确诊。
练习先展示完整 schematic 和初始波形，等用户回答，一次只问一题，最后要求费曼复述。不得读取答案库。
详见 AI_GUIDE.md。
多拓扑使用 simulate_nonideal / diagnose_converter / diagnose_stage_capture。原 diagnose_fault 只支持 Buck。不得把未观测的损耗填为零。
对比四种拓扑的 PI、PD、PID 用 compare_controllers。MATLAB 复核入口 matlab/verify_control.m。
四拓扑负载阶跃和导通模式用 simulate_modes，先看 steady_window。反激单次关断尖峰用 simulate_flyback_rcd，标明初始钳位电压与模型限制。
