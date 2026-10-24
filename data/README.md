# data/ — 评测与索引所需的静态数据

本目录**不是测试目录**，不包含可执行测试。可执行 pytest 全部在 `../tests/`。

| 子目录 | 内容 | 谁在用 |
|---|---|---|
| `fixtures/ai_reader/` | Reader 评测用 PDF（`1.pdf`…`9.pdf` 等 18 个）与 `frozen_ai_reader_v8_manifest.json` | `tools/paper_evaluation/prepare_reader_review.py`、`tools/paper_evaluation/run_ai_reader_deepseek_v4_benchmark.py`、`tests/requests/*`、`scripts/testing/check_workbench_submit.mjs` |
| `fixtures/uploads/` | 历史上传样例 | 仅保留，代码不读取 |
| `reference_caches/species_alias_cache.json` | 物种别名缓存（NCBI + 中文名 CSV 合并结果） | `scripts/maintenance/build_ai_indexes.py`、`build_species_alias_cache.py`、`fill_chinese_names.py` **直接读写** |
| `reference_caches/ncbi_cache.json` | NCBI 名称查询缓存 | `scripts/maintenance/build_species_alias_cache.py` |
| `artifacts/error_reports/` | 旧运行留下的错误报告 | 无，仅存档 |

注意事项：

- 本目录的缓存文件是**生产索引构建脚本的输入**，不要当测试数据随手删除或改写。
- 这些文件体积较大（约 40 MB），属于静态数据而非源码；不要在此存放运行结果。
- 原先名为 `test/`。2026-10-24 改名，因为 `test/` 与 `tests/` 同时存在，用名字无法区分"数据"与"可执行测试"。
