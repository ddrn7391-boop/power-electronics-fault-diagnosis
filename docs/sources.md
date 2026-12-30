# 复用与边界

测试环境直接调用的库如下，括号内为上游许可，未复制源码。安装版本范围见 pyproject.toml。

- [NumPy](https://github.com/numpy/numpy) 2.3.5、[SciPy](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.find_peaks.html) 1.17.0（BSD-3-Clause），用于积分、最小二乘辨识、频谱和振铃峰。
- [Python MCP SDK](https://github.com/modelcontextprotocol/python-sdk) 1.29.0（MIT），stdio 及结构化输出。[Agent Skills](https://agentskills.io/specification) 网页规范用于元数据。
- [FastAPI](https://github.com/fastapi/fastapi) 0.141.1 和 [Pydantic](https://github.com/pydantic/pydantic) 2.13.4（MIT），本机服务与验证。[Uvicorn](https://github.com/encode/uvicorn) 0.52.1（BSD-3-Clause），本机监听。[Matplotlib](https://matplotlib.org/stable/project/license.html) 3.10.8（Matplotlib 许可）绘图。
- [Simulink Fault Analyzer](https://www.mathworks.com/help/fault-analyzer/gs/fault-injection-fault-analyzer.html) 商用产品，参考故障行为与设计分离。[PyLTSpice](https://pyltspice.readthedocs.io/en/latest/classes/sim_simulator.html) 参考批量仿真接口。[PMSM inverter fault diagnosis](https://github.com/bachaabdelkabir/PMSM-inverter-fault-diagnosis) 的拓扑不同，未迁移其模型或数据。后三项仅调研网页，未引入版本或分发任何文件。
