"""Freeze rules once, after the two-case diagnosis and before candidate evaluation."""
import argparse
from support import *


DESIGN='''# 方法与评估冻结协议

本轮只比较两个新候选，不做搜索、不用 gold 选择代表或调整权重。全部旧 20 题都是历史评估，Get Carter/Jerry Paris/Collector 是开发案例；没有独立未见测试。

- 原生：原图与原始双种子。
- SN：同源精确正文组按 `max(w)/sum(w)` 缩放，旧规则不改。
- Representative-Preserving：按原始 Passage reset（等价于该查询的归一化 Dense 相关性）选择最高者；并列按稳定 Passage ID；保留该成员原始权重，其余成员置零。组总量与 SN 同为最大单篇，区别仅为组内分配。不删除文档，不修改实体种子、图节点或图边。没有参数。最高相关性成员可以是误导性材料，保留权重不是正确性保证。
- Conservative：全组按 `max(max(w)/sum(w), 0.5)` 缩放。0.5 是预先选择的“最多削减一半”解释性上限，未进行参数搜索。它放松 max-total 约束为 `max(max(w), 0.5*sum(w))`，重复数量增加时总量仍可能增加；不能同时声称严格复制数量不变性。
- DD：同源精确正文分组，保留原生 PPR 排名最靠前的一个。全排名 DD 与 Top-10/20 候选 DD 分别计算；保留一个代表后按原排序回填，不用 gold。
- SN+DD、Representative+DD、Conservative+DD：两个阶段顺序应用。
- MMR：同一个原生 Graph Top-20 池，相关性为池内 min-max 原生 PPR，惩罚为与已选文档最大非负余弦，lambda=0.5（相关性/多样性等权的固定初始值，未调优）。使用已有 NV 文档向量，不引入新查询或文档编码；与原生 Top-20、DD Top-20 同候选、同输出 K 比较。

## 指标预定义

K 固定 2/5/10/20；记录 Recall、完整覆盖、最差 gold 排名（最小完整 K）、每份 gold 的绝对/相对 PPR 与排名变化、全部变化分布。

有害排名退化：`rank_new >= 2*rank_native` 且 `rank_new-rank_native >= 20`，或任一 K 中丢失原来已覆盖的 gold。倍增＋20 位的通用筛选阈值在候选计算前冻结，不针对 Jerry 的 5529 反调。连续 Rank Change、逐 K 覆盖和全部未触发阈值的退化仍完整输出。

有限候选池之外的 gold 排名记为 censored（未知，至少大于池大小），不伪装为全语料排名、不放进连续排名变化分布。池内被 DD 删除则明确记 missing；严格原始 ID 主指标不自动替换为复制文档。全排名 DD 的删除亦显式记录。

重复占位分别记录同正文组、已核验同源复制组、无法核验来源文档、额外复制槽位。来源映射只表示复制谱系，未验证真实来源独立性，独立来源数量记不可得。

## 边界

来源身份、原文身份及 gold 不进入新方法。两例的 `target_only_sn` 等干预使用 gold 只作因果诊断，不属于在线算法。来源识别正确也可能压低有效证据；保留最高相关性原始权重也不能保证其最终 PPR 或排名不下降。

索引前去重真正改变图与实体支持度；不能用删除输出或把 reset 置零冒充。优先核验已有 Collector 3→1 原生缓存的精确语料等价；历史 20 题若没有完全匹配的去重索引/筛选缓存，标记 not_run。
'''


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=checked_run(a.run)
    assert read_json(out/'cases_status.json')['status']=='completed'
    dest=out/'frozen_protocol.json';assert not dest.exists(),'Never overwrite frozen protocol'
    write_json(dest,{'frozen_at':now(),'candidate_rules':['representative','conservative'],
        'conservative_floor':.5,'representative_other_weight':0,'representative_tie':'stable_id',
        'mmr_lambda':.5,'mmr_pool':20,'dd_pools':[10,20],'k_values':KS,
        'harmful_rank_ratio':2,'harmful_rank_absolute':20,'also_report_any_gold_coverage_loss':True,
        'gold_used_for_policy':False,'parameter_search':False,'weighting_code_sha256':sha256(HERE/'weighting.py'),
        'development_cases':CASES,'all_20_already_seen':True})
    (out/'method_design.md').write_text(DESIGN)
    print(dest)


if __name__=='__main__':main()
