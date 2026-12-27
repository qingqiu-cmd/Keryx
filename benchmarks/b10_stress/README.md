# B10 压力测试

脚本：`scripts/stress_b10.py`。默认使用 **offline provider、关闭 FIM 和 embedding**，
不调用任何付费 API，适合在 WSL/本机重复运行。

```bash
# 默认：8 线程 × 200 次写入、4 进程 × 150 次写入、300 文件大工作区、10 万条长期指标
.venv/bin/python scripts/stress_b10.py --output benchmarks/b10_stress/results.json

# 启用本地 embedding 的受控大工作区（120 文件 / 1440 chunks）
.venv/bin/python scripts/stress_b10.py \
  --embedding --workspace-files 120 --functions-per-file 6 \
  --usage-rows 20000 --threads 2 --thread-writes 20 \
  --processes 2 --process-writes 50 \
  --output benchmarks/b10_stress/results_embedding.json
```

## 本机结果（2026-12-26，WSL，Python 3.12）

结果文件：[results.json](results.json)、[results_embedding.json](results_embedding.json)。

- **SQLite 并发**
  - 8 个线程 × 200 次（history + `llm_usage` + completion cache + 指标读取）：
    约 15.5 秒，0 错误，`llm_usage` 1600 条，cache 64 条（上限）；
  - 4 个进程 × 150 次：约 6.9 秒，0 错误，`llm_usage` 600 条；
  - 线程与进程同时使用 WAL + `busy_timeout=5000`，本机没有 `database is locked`。
- **大工作区索引**（embedding 关闭）
  - 300 文件、4800 chunks、393,060 字符：约 1.01 秒；
  - 进程 RSS 约 112MB（受 GC 影响，前后有波动）；`workspace_context` 约 1.7ms。
- **大工作区 + 本地 embedding（已有模型缓存）**
  - 120 文件、1440 chunks：索引约 0.15 秒；首个带语义检索的上下文约 **8.0 秒**，
    进程 RSS 约 **1145MB**，没有 OOM；embedding 候选上限为 **128**。
  - 加候选上限前，同一 1440-chunk 工作区的首个语义检索实测约 **101 秒**；修复后约 8 秒。
- **长期指标**
  - 10 万条 `llm_usage`，覆盖 90 天，DB 约 15.6MB：
    - 1 天查询约 16.4ms（1112 条）
    - 7 天约 27.6ms（7778 条）
    - 90 天约 318.2ms（10 万条）
    - 今日/最近 60 秒查询约 0.4/0.3ms。

## B10 的修复点

- `IndexRequest.files` 总字符上限 4,000,000，避免 500 × 500k 级别请求直接进入解析；
- LLM 非流式/流式累计上限 2,000,000 字符；FIM 流式/非流式上限 200,000 字符，超限中止；
- `KERYX_EMBEDDING_CANDIDATE_LIMIT`（默认 128；最小 16）：语义检索先按符号/调用/当前文件/
  依赖文件与词法相关性筛选候选，再送入 embedding；结构检索仍看全部 chunks；
- 暴露 `/api/index` 的 `call_edges_name_only`、`call_edges_ambiguous`（B7 置信度统计）；
- 保留并复核之前的大工作区 OOM 修复（embedding 每批 16、缓存 4096 条 LRU）。

## 边界

- SQLite 仍是单文件、WAL、单进程应用架构；本压测不代表多用户/集群后端。
- 候选上限是**召回与延迟的取舍**：提高上限可扩大语义候选，但会增加首轮 embedding 时间；
  结构符号/图/调用检索不受此上限影响。
- 长期指标表没有自动保留/清理策略；10 万行查询已测，长期部署应定期备份或在外部归档。
- 本机 embedding 模型已缓存；首次下载/冷加载不计入上面的 8 秒上下文检索时间。
