# M4 → M5 字段映射与空值策略

此表定义了从 M4 引擎（`M4Result`）到 M5 工件的字段映射、默认单位及空值处理，保持触发规则与 `top_drivers` 语义一致。代码常量存放在 `app/m4/mapping.py`，下表为同源文档说明。

| Source (M4) | Target (M5) | Unit | Null Policy | Default | 语义 |
| --- | --- | --- | --- | --- | --- |
| `fragility_score` | `fragility_score` | index_0_100 | use_default | 0.0 | 综合脆弱度指数 |
| `risk_state` | `risk_state` | categorical | use_default | Unknown | 状态标签（Fragile/Under Pressure/Resilient） |
| `block_scores.liquidity` | `block_scores.liquidity` | index_0_100 | omit | — | 规则1流动性得分 |
| `block_scores.debt_service` | `block_scores.debt_service` | index_0_100 | omit | — | 规则2偿债能力得分 |
| `block_scores.refinancing` | `block_scores.refinancing` | index_0_100 | omit | — | 规则3再融资得分 |
| `block_scores.composite` | `block_scores.composite` | index_0_100 | omit | — | 规则4综合得分 |
| `confidence.score` | `confidence.score` | percent | use_default | 0.0 | 置信度得分 |
| `confidence.label` | `confidence.label` | categorical | use_default | Low | 置信度标签 |
| `stress_breakpoint.fragility_score_after_stress` | `stress_breakpoint.fragility_score_after_stress` | index_0_100 | propagate_none | — | 压力情景后的综合得分 |
| `stress_breakpoint.scenario` | `stress_breakpoint.scenario` | percent_shock | propagate_none | — | 压力情景标签（如 “5.0% shock”） |

规则/驱动标签对齐：
- rule_1_liquidity → Liquidity  
- rule_2_debt_service → Debt service  
- rule_3_refinancing → Refinancing  
- rule_4_composite → Composite fragility  
- rule_5_forward_stress_projection → Forward stress  
- m4_input_validation → Data quality  

空值策略说明：
- **use_default**：缺失时写入默认值，保持下游 schema 完整。
- **propagate_none**：允许缺失，M5 输出为 `null`。
- **omit**：缺失则跳过字段，不写入。

如需扩展字段或规则，请同时更新 `app/m5/mapping.py` 与本表。***
