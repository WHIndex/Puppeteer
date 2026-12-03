# 可恢复磁盘清理

仅移除了历史GPT实验内未使用、且与保留源逐文件SHA256相同的Llama索引副本。所有实际GPT索引、OpenIE、原始日志、QA、报告、模型缓存及MuSiQue Pilot保持原位。

{
  "at": "2026-11-20T15:19:20.071968+08:00",
  "status": "COMPLETED",
  "removed_unused_duplicate_directories": 19,
  "preserved_nonidentical_or_unqualified_directories": 6,
  "removed_duplicate_allocated_bytes": 35105443840,
  "archive_bytes": 1694132904,
  "archive_newly_allocated_bytes": 0,
  "net_reclaimed_by_manifest_bytes": 35105443840,
  "project_before_bytes": 611175555072,
  "project_after_bytes": 576267157504,
  "disk_free_before_bytes": 20917886976,
  "disk_free_after_bytes": 55791734784,
  "protected_history_files_metadata_unchanged": true,
  "canonical_original_Llama_source_unchanged": true,
  "all_removed_files_full_SHA256_matched_archive": true,
  "archive_full_restore_drill_passed": true,
  "API_calls": 0,
  "experiments_started": 0
}

压缩归档为 llama_2wiki_unchanged_source.tar.zst，逐文件哈希和原位置在 receipts/。归档已经实际解压到临时独立目录并校验通过，验证临时目录随后移除。原始 outputs/2wikimultihopqa 下的Llama索引仍保留。

恢复一个原位置：

```bash
/home/anaconda/envs/hippoattack/bin/python scripts/archive_unused_model_copies.py restore --work /home/wanghui/rag/hippoattack/runs/20261120_151421_verified_storage_cleanup_v2 --receipt /home/wanghui/rag/hippoattack/runs/20261120_151421_verified_storage_cleanup_v2/receipts/001.json
```

恢复前要求目标目录不存在、有足够空间；恢复不会覆盖已存在文件。无需恢复这些未被当前GPT实验使用的Llama副本即可读取现有实验结果。
