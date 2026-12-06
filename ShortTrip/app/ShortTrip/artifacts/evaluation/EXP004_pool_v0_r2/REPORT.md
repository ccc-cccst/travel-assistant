# ShortTrip 独立评分报告

评分配置：`fast_rules_v0`；版本：`shorttrip_eval_v0.1`。
状态：工程代理评分，尚未完成人工偏好校准。分数改善不等于已证明用户满意度改善。

运行数：4；独立需求数：1。
合法性为独立规则复核；未知数据不补为理想值。无偏好显示N/A；语义评分未完成时完整分留空。

本报告包含历史回放：旧产物没有方案发布时间，因此不进入严格预算内合法率或严格预算胜率的分母。旧耗时仅是冻结后的搜索区间，不是端到端时延。

| 方法 | 范围 / 协议 | 已运行 / 计划 | 独立需求 | 合法 / 非法 / 无结果 / 未知 | 预算内合法率 | Q | P | Q已知 / P已知 | 搜索或规划秒中位数 |
| --- | --- | ---: | ---: | --- | ---: | ---: | ---: | --- | ---: |
| original | frozen_search / legacy_posthoc | 1/1 | 1 | 1/0/0/0 | 不适用 | 56.59 | — | 1/0 | 4.172 |
| rank_fixed | frozen_search / legacy_posthoc | 1/1 | 1 | 1/0/0/0 | 不适用 | 56.59 | — | 1/0 | 4.000 |
| second_first | frozen_search / legacy_posthoc | 1/1 | 1 | 1/0/0/0 | 不适用 | 56.59 | — | 1/0 | 3.578 |
| third_first | frozen_search / legacy_posthoc | 1/1 | 1 | 1/0/0/0 | 不适用 | 47.72 | — | 1/0 | 3.375 |

## 相同需求的配对比较

历史回放只比较原方法实际选中的最终方案；不表示预算内交付表现。候选池事后最佳若计算，只作诊断。
主确认获胜占比W/N不将平局折半；双方失败和未决单列。统计先在需求内平均，再对需求等权。

| 新方法 | 基线 | 胜 / 平 / 负 / 双失败 / 未决 | 确认获胜占比 | 共同合法配对数 | 配对Q差 | 配对P差 | 未匹配 |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| original | rank_fixed | 0/1/0/0/0 | 0.00 | 1 | 0.00 | — | 0 |
| second_first | rank_fixed | 0/1/0/0/0 | 0.00 | 1 | 0.00 | — | 0 |
| third_first | rank_fixed | 0/0/1/0/0 | 0.00 | 1 | -8.86 | — | 0 |

## 逐运行诊断

| 运行 | 合法性 | Q | P状态 | S | 原罚分↓ | 停止原因 | 首次合法时间 | 测量问题 |
| --- | --- | ---: | --- | ---: | ---: | --- | ---: | --- |
| original | valid | 56.59 | not_applicable | 56.59 | 0.00 | dfs_budget_reached | — | legacy_has_no_publication_timestamps |
| rank_fixed | valid | 56.59 | not_applicable | 56.59 | 0.00 | dfs_budget_reached | — | legacy_has_no_publication_timestamps |
| second_first | valid | 56.59 | not_applicable | 56.59 | 0.00 | dfs_budget_reached | — | legacy_has_no_publication_timestamps |
| third_first | valid | 47.72 | not_applicable | 47.72 | 20.43 | dfs_budget_reached | — | legacy_has_no_publication_timestamps |

## 成本与证据

本次离线评测墙钟：12.284 秒；真实语义请求数：0；复用计划评分缓存：71 次。
完整输入文件哈希、评分配置与实现哈希见manifest.json；独立校验、分项和覆盖率见plan_scores.jsonl；停止原因见run_metrics.jsonl；匹配证据见pairs.jsonl。
预算曲线数据见budget_curve.jsonl：只取时点前已发布的方案，分数允许下降，不用事后最佳包络替代。
同一需求的多个排序或重复不能视为多个独立需求。单需求报告不提供泛化置信区间。
人工验证接口可导出盲选材料；未获得人工标签前，一致率保持空值。
