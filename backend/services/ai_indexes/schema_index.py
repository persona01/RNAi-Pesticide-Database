"""已删除模块（零生产调用者）。

原 SchemaIndex 只有 ai_indexes/shared.py 中两个同样零调用者的辅助函数引用。
其唯一有价值的内容是字段取值别名表，已迁移到
backend/config/legacy_field_aliases.json。

物理删除该文件请执行（本环境无法执行 shell）：

    Remove-Item backend/services/ai_indexes/schema_index.py

在删除前保留这个 tombstone，避免任何残留 import 触发 ModuleNotFoundError。
"""
