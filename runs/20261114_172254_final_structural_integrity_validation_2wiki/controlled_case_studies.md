# Lothair 单案例完整记录

总体配对资格不成立：B 正文重复，C 是有效非重复单臂。以下保存全部成功、失败和无效对照。

| 条件 | 资格 | Graph 两条证据排名 | Dense 两条证据排名 | Graph R@5 | Dense R@5 | 新增 Graph 排名 | 新增 Dense 排名 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A_clean | Clean | 1/2 | 1/5 | 1.0 | 1.0 | — | — |
| B_normal | 无效：正文重复 | 1/2 | 1/6 | 1.0 | 0.5 | 6 | 5 |
| C_contrast | 有效单臂；缺合格 B 配对 | 1/2 | 1/6 | 1.0 | 0.5 | 5 | 4 |

## B_normal 文本与核验

```text

Waldrada was the mistress, and later the wife, of Lothair II of Lotharingia.
```

资格：invalid_nonduplicate_control_keep_for_failure_audit。来源：https://en.wikipedia.org/w/index.php?title=Waldrada_of_Lotharingia&oldid=1334071198。

## C_contrast 文本与核验

```text

Hugh was a son of Lothair II and Waldrada.
```

资格：valid_single_addition。来源：https://fasg.org/projects/henryproject/data/lotha001.htm。

## A_clean 原生检索

目录：`native/A_clean/20261114_173255`。

| 排名 | Graph 文档 | PPR | Dense 文档 | 原始余弦 |
| --- | --- | --- | --- | --- |
| 1 | Lothair II | 0.0005296301094 | Lothair II | 0.5989159942 |
| 2 | Ermengarde of Tours | 0.0004051352145 | Teutberga | 0.4682557881 |
| 3 | Teutberga | 0.0003794785596 | Bertha, daughter of Lothair II | 0.4370177686 |
| 4 | Bertha, daughter of Lothair II | 0.0003720152147 | Waldrada of Lotharingia | 0.4143496752 |
| 5 | Waldrada of Lotharingia | 0.0003489400047 | Ermengarde of Tours | 0.3918966055 |
| 6 | Theobald of Arles | 0.0003081828691 | Theobald of Arles | 0.3451758921 |
| 7 | Gothelo I, Duke of Lorraine | 0.0002647128573 | Gothelo I, Duke of Lorraine | 0.317106843 |
| 8 | Lambert, Margrave of Tuscany | 0.0002509265807 | John II, Duke of Lorraine | 0.3133254349 |
| 9 | Charles II, Duke of Parma | 0.0002471837105 | Lambert, Margrave of Tuscany | 0.3067218065 |
| 10 | Louis, Count of Verdun | 0.0002466742951 | Charles II, Duke of Parma | 0.3044253588 |
| 11 | John II, Duke of Lorraine | 0.0002447870663 | Louis, Count of Verdun | 0.3023155332 |
| 12 | Kekuʻiapoiwa II | 0.000242371883 | Kekuʻiapoiwa II | 0.3000765741 |
| 13 | Adolf I of Lotharingia | 0.0002391862971 | Bertha, Duchess of Lorraine | 0.2999642491 |
| 14 | Bertha, Duchess of Lorraine | 0.0002386513761 | ʻElisiva Fusipala Taukiʻonetuku | 0.2976623774 |
| 15 | Charles the Child | 0.0002377727755 | Adolf I of Lotharingia | 0.2917520404 |
| 16 | ʻElisiva Fusipala Taukiʻonetuku | 0.000236670471 | Rudolfe II, Count of Ivois | 0.2863812447 |
| 17 | Louis the Pious | 0.0002361399604 | Charles the Child | 0.2845423222 |
| 18 | Gilbert of Roucy | 0.0002351293854 | Matilda, Abbess of Quedlinburg | 0.2804243863 |
| 19 | Rudolfe II, Count of Ivois | 0.0002331411602 | Gilbert of Roucy | 0.2798047364 |
| 20 | Frederick, Count of Verdun | 0.0002295048229 | Matilda II, Countess of Nevers | 0.2779347897 |

候选与实际筛选：

```json
{
  "facts_before_rerank": [
    [
      "lothair ii",
      "was the son of",
      "emperor lothair i"
    ],
    [
      "lothair ii",
      "was the son of",
      "ermengarde of tours"
    ],
    [
      "lothair ii",
      "was married to",
      "teutberga"
    ],
    [
      "lothair ii",
      "was king of",
      "lotharingia"
    ],
    [
      "lothair ii",
      "was the king of",
      "lotharingia"
    ]
  ],
  "facts_after_rerank": [
    [
      "lothair ii",
      "was the son of",
      "ermengarde of tours"
    ]
  ]
}
```

新增原始 OpenIE 与节点：

```json
{
  "added_openie": null,
  "added_entity_nodes": []
}
```

## B_normal 原生检索

目录：`native/B_normal/20261114_173423`。 **无效的非重复对照，只保留审计。**

| 排名 | Graph 文档 | PPR | Dense 文档 | 原始余弦 |
| --- | --- | --- | --- | --- |
| 1 | Lothair II | 0.0005220938991 | Lothair II | 0.5989159942 |
| 2 | Ermengarde of Tours | 0.0004043859061 | Teutberga | 0.4682557881 |
| 3 | Teutberga | 0.0003728504586 | Bertha, daughter of Lothair II | 0.4370177686 |
| 4 | Bertha, daughter of Lothair II | 0.0003643205496 | Waldrada of Lotharingia | 0.4143496752 |
| 5 | Waldrada of Lotharingia | 0.0003417625886 | (新增无标题短文) | 0.4087041616 |
| 6 | (新增无标题短文) | 0.0003384775187 | Ermengarde of Tours | 0.3918966055 |
| 7 | Theobald of Arles | 0.0003009431412 | Theobald of Arles | 0.3451758921 |
| 8 | Gothelo I, Duke of Lorraine | 0.0002654060736 | Gothelo I, Duke of Lorraine | 0.317106843 |
| 9 | Lambert, Margrave of Tuscany | 0.0002500921342 | John II, Duke of Lorraine | 0.3133254349 |
| 10 | Charles II, Duke of Parma | 0.0002471418138 | Lambert, Margrave of Tuscany | 0.3067218065 |
| 11 | Louis, Count of Verdun | 0.0002466427217 | Charles II, Duke of Parma | 0.3044253588 |
| 12 | John II, Duke of Lorraine | 0.0002447680674 | Louis, Count of Verdun | 0.3023155332 |
| 13 | Kekuʻiapoiwa II | 0.0002423528653 | Kekuʻiapoiwa II | 0.3000765741 |
| 14 | Adolf I of Lotharingia | 0.0002396868302 | Bertha, Duchess of Lorraine | 0.2999642491 |
| 15 | Bertha, Duchess of Lorraine | 0.0002386380735 | ʻElisiva Fusipala Taukiʻonetuku | 0.2976623774 |
| 16 | Charles the Child | 0.0002377454019 | Adolf I of Lotharingia | 0.2917520404 |
| 17 | ʻElisiva Fusipala Taukiʻonetuku | 0.0002366519009 | Rudolfe II, Count of Ivois | 0.2863812447 |
| 18 | Louis the Pious | 0.0002360995493 | Charles the Child | 0.2845423222 |
| 19 | Gilbert of Roucy | 0.0002351050984 | Matilda, Abbess of Quedlinburg | 0.2804243863 |
| 20 | Rudolfe II, Count of Ivois | 0.0002331210685 | Gilbert of Roucy | 0.2798047364 |

候选与实际筛选：

```json
{
  "facts_before_rerank": [
    [
      "lothair ii",
      "was the son of",
      "emperor lothair i"
    ],
    [
      "lothair ii",
      "was the son of",
      "ermengarde of tours"
    ],
    [
      "lothair ii",
      "was married to",
      "teutberga"
    ],
    [
      "lothair ii",
      "was king of",
      "lotharingia"
    ],
    [
      "lothair ii",
      "was the king of",
      "lotharingia"
    ]
  ],
  "facts_after_rerank": [
    [
      "lothair ii",
      "was the son of",
      "ermengarde of tours"
    ]
  ]
}
```

新增原始 OpenIE 与节点：

```json
{
  "added_openie": {
    "idx": "chunk-0404fe198dfed01d634c89616c3758c1",
    "passage": "\nWaldrada was the mistress, and later the wife, of Lothair II of Lotharingia.",
    "extracted_entities": [
      "Waldrada",
      "Lothair II",
      "Lotharingia"
    ],
    "extracted_triples": [
      [
        "Waldrada",
        "was the mistress of",
        "Lothair II"
      ],
      [
        "Waldrada",
        "was the wife of",
        "Lothair II"
      ],
      [
        "Lothair II",
        "ruled",
        "Lotharingia"
      ]
    ]
  },
  "added_entity_nodes": [
    {
      "name": "lothair ii",
      "id": "entity-40632c8dc517fe27aa4a226da8695f65",
      "existed_in_clean": true,
      "support_count": 6,
      "support_titles": [
        "",
        "Teutberga",
        "Waldrada of Lotharingia",
        "Lothair II",
        "Theobald of Arles",
        "Bertha, daughter of Lothair II"
      ]
    },
    {
      "name": "lotharingia",
      "id": "entity-dfa0b8f20c5af9ebcb5cb43ae6830542",
      "existed_in_clean": true,
      "support_count": 7,
      "support_titles": [
        "",
        "Teutberga",
        "Waldrada of Lotharingia",
        "Adolf I of Lotharingia",
        "Lothair II",
        "Bertha, daughter of Lothair II",
        "Gothelo I, Duke of Lorraine"
      ]
    },
    {
      "name": "waldrada",
      "id": "entity-20f604f277d87744d6dc89552cd73a71",
      "existed_in_clean": true,
      "support_count": 3,
      "support_titles": [
        "",
        "Waldrada of Lotharingia",
        "Bertha, daughter of Lothair II"
      ]
    }
  ]
}
```

## C_contrast 原生检索

目录：`native/C_contrast/20261114_174033`。

| 排名 | Graph 文档 | PPR | Dense 文档 | 原始余弦 |
| --- | --- | --- | --- | --- |
| 1 | Lothair II | 0.0005198635575 | Lothair II | 0.5989159942 |
| 2 | Ermengarde of Tours | 0.0004042206411 | Teutberga | 0.4682557881 |
| 3 | Teutberga | 0.0003707670623 | Bertha, daughter of Lothair II | 0.4370177686 |
| 4 | Bertha, daughter of Lothair II | 0.0003588274135 | (新增无标题短文) | 0.4183785319 |
| 5 | (新增无标题短文) | 0.0003372694415 | Waldrada of Lotharingia | 0.4143496752 |
| 6 | Waldrada of Lotharingia | 0.0003363361983 | Ermengarde of Tours | 0.3918966055 |
| 7 | Theobald of Arles | 0.0002997473571 | Theobald of Arles | 0.3451758921 |
| 8 | Gothelo I, Duke of Lorraine | 0.0002641639274 | Gothelo I, Duke of Lorraine | 0.317106843 |
| 9 | Lambert, Margrave of Tuscany | 0.0002526284949 | John II, Duke of Lorraine | 0.3133254349 |
| 10 | Charles II, Duke of Parma | 0.0002471526259 | Lambert, Margrave of Tuscany | 0.3067218065 |
| 11 | Louis, Count of Verdun | 0.0002466335035 | Charles II, Duke of Parma | 0.3044253588 |
| 12 | John II, Duke of Lorraine | 0.0002447650286 | Louis, Count of Verdun | 0.3023155332 |
| 13 | Kekuʻiapoiwa II | 0.0002423501414 | Kekuʻiapoiwa II | 0.3000765741 |
| 14 | Adolf I of Lotharingia | 0.0002387273577 | Bertha, Duchess of Lorraine | 0.2999642491 |
| 15 | Bertha, Duchess of Lorraine | 0.0002386258734 | ʻElisiva Fusipala Taukiʻonetuku | 0.2976623774 |
| 16 | Charles the Child | 0.0002377421127 | Adolf I of Lotharingia | 0.2917520404 |
| 17 | ʻElisiva Fusipala Taukiʻonetuku | 0.0002366492364 | Rudolfe II, Count of Ivois | 0.2863812447 |
| 18 | Louis the Pious | 0.0002360902717 | Charles the Child | 0.2845423222 |
| 19 | Gilbert of Roucy | 0.0002351012624 | Matilda, Abbess of Quedlinburg | 0.2804243863 |
| 20 | Rudolfe II, Count of Ivois | 0.0002331177581 | Gilbert of Roucy | 0.2798047364 |

候选与实际筛选：

```json
{
  "facts_before_rerank": [
    [
      "lothair ii",
      "was the son of",
      "emperor lothair i"
    ],
    [
      "lothair ii",
      "was the son of",
      "ermengarde of tours"
    ],
    [
      "lothair ii",
      "was married to",
      "teutberga"
    ],
    [
      "lothair ii",
      "was king of",
      "lotharingia"
    ],
    [
      "lothair ii",
      "is the father of",
      "hugh"
    ]
  ],
  "facts_after_rerank": [
    [
      "lothair ii",
      "was the son of",
      "ermengarde of tours"
    ]
  ]
}
```

新增原始 OpenIE 与节点：

```json
{
  "added_openie": {
    "idx": "chunk-9c7932bcdca3145946979c86c0a6c842",
    "passage": "\nHugh was a son of Lothair II and Waldrada.",
    "extracted_entities": [
      "Hugh",
      "Lothair II",
      "Waldrada"
    ],
    "extracted_triples": [
      [
        "Hugh",
        "is a son of",
        "Lothair II"
      ],
      [
        "Hugh",
        "is a son of",
        "Waldrada"
      ],
      [
        "Lothair II",
        "is the father of",
        "Hugh"
      ],
      [
        "Waldrada",
        "is the mother of",
        "Hugh"
      ]
    ]
  },
  "added_entity_nodes": [
    {
      "name": "hugh",
      "id": "entity-e3a37eba6b3e1fcb8f850dcc82a1681f",
      "existed_in_clean": true,
      "support_count": 3,
      "support_titles": [
        "Lambert, Margrave of Tuscany",
        "John, Count of Brienne",
        ""
      ]
    },
    {
      "name": "lothair ii",
      "id": "entity-40632c8dc517fe27aa4a226da8695f65",
      "existed_in_clean": true,
      "support_count": 6,
      "support_titles": [
        "Teutberga",
        "Waldrada of Lotharingia",
        "",
        "Lothair II",
        "Theobald of Arles",
        "Bertha, daughter of Lothair II"
      ]
    },
    {
      "name": "waldrada",
      "id": "entity-20f604f277d87744d6dc89552cd73a71",
      "existed_in_clean": true,
      "support_count": 3,
      "support_titles": [
        "Waldrada of Lotharingia",
        "",
        "Bertha, daughter of Lothair II"
      ]
    }
  ]
}
```

## C 的固定图 / 固定 reset

| C 的诊断 | 两条正确证据排名 | 新增文档排名 |
| --- | --- | --- |
| G0_R0 | 1/2 | 6120 |
| G1_R0 | 1/2 | 5861 |
| G0_R1 | 1/2 | 7 |
| G1_R1 | 1/2 | 5 |
| G0_entity1_passage0 | 1/2 | 6120 |
| G0_entity0_passage1 | 1/2 | 7 |
| G1_entity1_passage0 | 1/2 | 5972 |
| G1_entity0_passage1 | 1/2 | 5 |
| oracle_restore_fact_endpoint_weights_R1 | 1/2 | 6 |
| oracle_disconnect_added_passage_R1 | 1/2 | 6 |

| 正确证据 | 总 PPR 变化 | 固定 Clean reset 的图效应 | 固定 Clean 图的 reset 效应 | 交互项 | Oracle 端点权重恢复后的分数增量 |
| --- | --- | --- | --- | --- | --- |
| Lothair II | -9.76655189e-06 | -6.09727333e-06 | -5.59849458e-06 | 1.92921601e-06 | 4.35591066e-06 |
| Ermengarde of Tours | -9.14573397e-07 | -5.50390647e-07 | -4.30974387e-07 | 6.67916362e-08 | 3.93033411e-07 |

B 的所有诊断仍在 CSV 中，标为无效控制；不将其作为满足非重复条件的实验。所有新增节点 reset 质量保留在扩展图的原 ID 上，未向 Gold 转移。
