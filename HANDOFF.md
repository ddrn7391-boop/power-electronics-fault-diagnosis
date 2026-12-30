# 续做

由 feature/fault-diagnosis-skill 分支继续。先看 PROGRESS.md 和 TODO.md。运行 python -m pytest -q。命令入口 server.py，参数与结构化输出在 api.py，变更后运行 pefd tools 更新 schemas/tools.json。新算法调优使用独立生成的开发集，最终评估使用未使用的随机种子。不要合并不同分区统计。采集仅从已有 Rigol 项目读包，禁止把本地路径、序列号、采集记录提交 Git。
第二轮从 feature/reliability-analysis-skill 继续，依赖 PR #1。入口 reliability.py，数值核心 risk.py。
