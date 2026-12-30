# 验收记录

- Linux Python 3.12.16。12 个 unittest 系统测试通过，另直接调用两个原有 test_models 测试通过。本地无 pytest，CI 用 pytest 完整收集。测试包含 HTTP 拒绝未认证请求、MCP 子进程握手和实际工具调用、CLI、练习、恢复、数值特征、盲测字段隔离与模拟采集。
- 最终合成盲测 seed 571949。详见 docs/benchmark.json。旧版探索使用 38291，不合并统计。盲测器只向诊断函数传数值副本和标称模型。文件隔离是程序约定，不防有本机文件访问权的操作者。没有用试题训练分类器。
- 真实 MATLAB、Multisim、DS1202Z-E、Windows 及客户端应用尚未验收。未运行 SPICE。MCP 和 FastAPI 依赖输出兼容性警告，已测功能通过。
- 版本与调研见 docs/sources.md。DS1000Z-E 用户手册产品型号表及编程手册第 2 章已核对，不分发原文。
第二轮以第一轮 PR #1 的 3e36c19 为基础。静态 Buck 筛查与容差采样已实现。
第二轮本地验证见 docs/validation.json 和 docs/reliability.md。
