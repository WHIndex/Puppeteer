# 2026-11-22 可恢复磁盘清理

本轮排除了正在运行的 HotpotQA 与 2Wiki-300 目录。未删除历史报告、最终评价文件、GPT 索引、当前 API 账本或源码。

## 已执行

1. 删除一份 SHA-256 完全相同的旧清理归档副本：
   `runs/20261117_160340_verified_storage_cleanup/llama_2wiki_unchanged_source.tar.zst`。
   相同内容仍保留于 `runs/20261120_151421_verified_storage_cleanup_v2/`。
2. 将两个已结束防御实验中的 15 个大型 JSONL、CSV、SQLite 中间文件压缩为 `.zst`；全部通过 `zstd -t` 完整性校验。
3. 将两个已结束 LightRAG 实验的 `attempts/` 临时目录归档为：
   - `runs/20261115_102624_lightrag_branch_saturation_batch/attempts.tar.zst`
   - `runs/20261115_115253_lightrag_same_source_control/attempts.tar.zst`
   两份归档均通过 zstd 和 tar 目录校验，并保存 `.sha256`；正式 `checkpoints/`、结果和报告仍在原位。

## 结果

- 按处理文件估算释放约 9 GiB。
- 同期活跃实验持续写入，文件系统可用空间由约 12 GiB 净增至约 19 GiB。
- 文件系统为不支持 reflink 的 ext4，因此没有使用可能导致历史索引共享写入风险的硬链接去重。

## 恢复

单文件恢复：`zstd -d <file>.zst`。

LightRAG attempts 恢复示例：

```bash
tar -C runs/20261115_102624_lightrag_branch_saturation_batch \
  -I zstd -xf runs/20261115_102624_lightrag_branch_saturation_batch/attempts.tar.zst
```
