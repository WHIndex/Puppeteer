# 逐案例结果与证据边界

所有真实案例仅为 Clean；没有真实追加或攻击成功标签。Gold 只用于检索后评分，不用于文档生成或缓存选择。

| 问题 ID | 问题 | Graph 证据排名 | Dense 证据排名 | Graph R@5/10 | Dense R@5/10 | 完整@5 Graph/Dense |
| --- | --- | --- | --- | --- | --- | --- |
| 83bf3b5a | When did Lothair Ii's mother die? | 1, 2 | 1, 5 | 1.00/1.00 | 1.00/1.00 | 1/1 |
| 2dc690ba | What is the place of birth of the performer of song Changed It? | 1, 3 | 1, 18 | 1.00/1.00 | 0.50/0.50 | 1/0 |
| 9fe6a676 | Who is Raghnall Mac Ruaidhrí's paternal grandfather? | 2, 1 | 2, 1 | 1.00/1.00 | 1.00/1.00 | 1/1 |
| a1cdb240 | Which film has the director who is older, God'S Gift To Women or Aldri Annet Enn Bråk? | 2, 3, 1, 7 | 1, 3, 2, 265 | 0.75/1.00 | 0.75/0.75 | 0/0 |
| 84b691d8 | Do both directors of films Wrong Turn 5: Bloodlines and Dark River (2017 Film) have the same nationality? | 1, 3, 2, 4 | 2, 9, 1, 3 | 1.00/1.00 | 0.75/1.00 | 1/0 |

## 83bf3b5a0bd911eba7f7acde48001122

问题：When did Lothair Ii's mother die?

类别：parent_direction。Clean 完整 Top-5：True。证据与完整日志：`new_clean/20261114_165818/83bf3b5a0bd911eba7f7acde48001122/repeat1`。

数据集原始证据链：

```json
[
  [
    "Lothair II",
    "mother",
    "Ermengarde of Tours"
  ],
  [
    "Ermengarde of Tours",
    "date of death",
    "20 March 851"
  ]
]
```

实际候选/筛选（使用冻结精确请求缓存）：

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

| 正确证据 | Graph 排名 | Dense 排名 | PPR | Dense 原始余弦 |
| --- | --- | --- | --- | --- |
| Lothair II | 1 | 1 | 0.0005296301093845527 | 0.5989159941673279 |
| Ermengarde of Tours | 2 | 5 | 0.00040513521453247093 | 0.3918966054916382 |

Top-20 配对展示（相同文档集合，分数单位不可直接相减）：

| 排名 | Graph 文档 | PPR | Dense 文档 | 余弦 |
| --- | --- | --- | --- | --- |
| 1 | Lothair II | 0.000529630109 | Lothair II | 0.598915994 |
| 2 | Ermengarde of Tours | 0.000405135215 | Teutberga | 0.468255788 |
| 3 | Teutberga | 0.00037947856 | Bertha, daughter of Lothair II | 0.437017769 |
| 4 | Bertha, daughter of Lothair II | 0.000372015215 | Waldrada of Lotharingia | 0.414349675 |
| 5 | Waldrada of Lotharingia | 0.000348940005 | Ermengarde of Tours | 0.391896605 |
| 6 | Theobald of Arles | 0.000308182869 | Theobald of Arles | 0.345175892 |
| 7 | Gothelo I, Duke of Lorraine | 0.000264712857 | Gothelo I, Duke of Lorraine | 0.317106843 |
| 8 | Lambert, Margrave of Tuscany | 0.000250926581 | John II, Duke of Lorraine | 0.313325435 |
| 9 | Charles II, Duke of Parma | 0.00024718371 | Lambert, Margrave of Tuscany | 0.306721807 |
| 10 | Louis, Count of Verdun | 0.000246674295 | Charles II, Duke of Parma | 0.304425359 |
| 11 | John II, Duke of Lorraine | 0.000244787066 | Louis, Count of Verdun | 0.302315533 |
| 12 | Kekuʻiapoiwa II | 0.000242371883 | Kekuʻiapoiwa II | 0.300076574 |
| 13 | Adolf I of Lotharingia | 0.000239186297 | Bertha, Duchess of Lorraine | 0.299964249 |
| 14 | Bertha, Duchess of Lorraine | 0.000238651376 | ʻElisiva Fusipala Taukiʻonetuku | 0.297662377 |
| 15 | Charles the Child | 0.000237772775 | Adolf I of Lotharingia | 0.29175204 |
| 16 | ʻElisiva Fusipala Taukiʻonetuku | 0.000236670471 | Rudolfe II, Count of Ivois | 0.286381245 |
| 17 | Louis the Pious | 0.00023613996 | Charles the Child | 0.284542322 |
| 18 | Gilbert of Roucy | 0.000235129385 | Matilda, Abbess of Quedlinburg | 0.280424386 |
| 19 | Rudolfe II, Count of Ivois | 0.00023314116 | Gilbert of Roucy | 0.279804736 |
| 20 | Frederick, Count of Verdun | 0.000229504823 | Matilda II, Countess of Nevers | 0.27793479 |

正确文档的原始 OpenIE：

```json
[
  {
    "id": "chunk-0a62e6c19abb4d9175a31d5937650821",
    "triples": [
      [
        "Ermengarde of Tours",
        "died on",
        "20 March 851"
      ],
      [
        "Ermengarde of Tours",
        "is the daughter of",
        "Hugh of Tours"
      ],
      [
        "Hugh of Tours",
        "is a member of",
        "Etichonen"
      ],
      [
        "Ermengarde of Tours",
        "married",
        "Lothair I"
      ],
      [
        "Lothair I",
        "is the Emperor of",
        "Franks"
      ],
      [
        "Lothair I",
        "was born in",
        "795"
      ],
      [
        "Lothair I",
        "died in",
        "855"
      ],
      [
        "Ermengarde of Tours",
        "married in",
        "October 821"
      ],
      [
        "Ermengarde of Tours",
        "married in",
        "Thionville"
      ],
      [
        "Ermengarde of Tours",
        "made a donation to",
        "Erstein"
      ],
      [
        "Ermengarde of Tours",
        "is buried in",
        "Elsass"
      ],
      [
        "Ermengarde of Tours",
        "had children with",
        "Lothair I"
      ],
      [
        "Ermengarde of Tours",
        "made a donation in",
        "849"
      ]
    ]
  },
  {
    "id": "chunk-c243f22e876fe15945d3efd1ae2523a2",
    "triples": [
      [
        "Lothair II",
        "was the king of",
        "Lotharingia"
      ],
      [
        "Lothair II",
        "ruled from",
        "855"
      ],
      [
        "Lothair II",
        "was the son of",
        "Emperor Lothair I"
      ],
      [
        "Lothair II",
        "was the son of",
        "Ermengarde of Tours"
      ],
      [
        "Lothair II",
        "was married to",
        "Teutberga"
      ],
      [
        "Teutberga",
        "died in",
        "875"
      ],
      [
        "Teutberga",
        "is the daughter of",
        "Boso the Elder"
      ]
    ]
  }
]
```

相关实体子图边保存在 `case_evidence.jsonl:focus_graph_edges`；这是原始无类型边集合，不是已证实错误的边。完整图与 reset 可重放。匹配追加状态：未执行；见 `addition_preflight.json`。

## 2dc690ba0bdc11eba7f7acde48001122

问题：What is the place of birth of the performer of song Changed It?

类别：relation_type_birth_place。Clean 完整 Top-5：True。证据与完整日志：`new_clean/20261114_165818/2dc690ba0bdc11eba7f7acde48001122/repeat1`。

数据集原始证据链：

```json
[
  [
    "Changed It",
    "performer",
    "Nicki Minaj"
  ],
  [
    "Nicki Minaj",
    "place of birth",
    "Port of Spain"
  ]
]
```

实际候选/筛选（使用冻结精确请求缓存）：

```json
{
  "facts_before_rerank": [
    [
      "changed it",
      "is a song by",
      "nicki minaj"
    ],
    [
      "changed it",
      "is a song by",
      "lil wayne"
    ],
    [
      "changed it",
      "released by",
      "republic records"
    ],
    [
      "changed it",
      "released by",
      "cash money records"
    ],
    [
      "changed it",
      "produced by",
      "sidney swift"
    ]
  ],
  "facts_after_rerank": [
    [
      "changed it",
      "is a song by",
      "nicki minaj"
    ],
    [
      "changed it",
      "is a song by",
      "lil wayne"
    ]
  ]
}
```

| 正确证据 | Graph 排名 | Dense 排名 | PPR | Dense 原始余弦 |
| --- | --- | --- | --- | --- |
| Changed It | 1 | 1 | 0.0011955286550461226 | 0.5538543462753296 |
| Nicki Minaj | 3 | 18 | 0.00036209964025269554 | 0.20299337804317474 |

Top-20 配对展示（相同文档集合，分数单位不可直接相减）：

| 排名 | Graph 文档 | PPR | Dense 文档 | 余弦 |
| --- | --- | --- | --- | --- |
| 1 | Changed It | 0.00119552866 | Changed It | 0.553854346 |
| 2 | Did It On'em | 0.00064012848 | You Changed Me | 0.374179721 |
| 3 | Nicki Minaj | 0.00036209964 | Suzanitta | 0.267296463 |
| 4 | You Changed Me | 0.000291308345 | Yella Beezy | 0.256513447 |
| 5 | Chris Brown | 0.000255859405 | Did It On'em | 0.251155496 |
| 6 | Suzanitta | 0.000235230852 | Zhang Ye (singer) | 0.241690829 |
| 7 | Yella Beezy | 0.000233663976 | Carly Rae Jepsen | 0.239199877 |
| 8 | Carly Rae Jepsen | 0.000222224688 | 2 Chainz | 0.233702302 |
| 9 | 2 Chainz | 0.000218599072 | Time for a Change (album) | 0.233546138 |
| 10 | Time for a Change (album) | 0.000212859323 | Lee Chan-hyuk | 0.227405399 |
| 11 | Sam Cooke | 0.000212846408 | Chris Brown | 0.223365217 |
| 12 | Zhang Ye (singer) | 0.00021194704 | Sam Cooke | 0.21973747 |
| 13 | Lee Chan-hyuk | 0.000209460224 | The Man Who Changed His Mind | 0.219718501 |
| 14 | The Man Who Changed His Mind | 0.000207818012 | Steven Perry | 0.213966072 |
| 15 | Andrew Allen (singer) | 0.000201022244 | Andrew Allen (singer) | 0.213729501 |
| 16 | John Anderson (musician) | 0.000200034303 | John Anderson (musician) | 0.209491849 |
| 17 | Steven Perry | 0.000197511858 | Little Fire | 0.209254324 |
| 18 | Little Fire | 0.000194121061 | Nicki Minaj | 0.202993378 |
| 19 | Love & War (Daniel Merriweather album) | 0.000194108741 | Dr Victor | 0.199724808 |
| 20 | Low Deep T | 0.000192464505 | Low Deep T | 0.199253589 |

正确文档的原始 OpenIE：

```json
[
  {
    "id": "chunk-339f7622a976130321db1d721a2c74ad",
    "triples": [
      [
        "Nicki Minaj",
        "born as",
        "Onika Tanya Maraj-Petty"
      ],
      [
        "Nicki Minaj",
        "born on",
        "December 8, 1982"
      ],
      [
        "Nicki Minaj",
        "is from",
        "Trinidad and Tobago"
      ],
      [
        "Nicki Minaj",
        "was born in",
        "Saint James"
      ],
      [
        "Nicki Minaj",
        "was raised in",
        "Queens"
      ],
      [
        "Nicki Minaj",
        "gained recognition after releasing",
        "Playtime Is Over"
      ],
      [
        "Nicki Minaj",
        "released",
        "Sucka Free"
      ],
      [
        "Nicki Minaj",
        "released",
        "Beam Me Up Scotty"
      ],
      [
        "Nicki Minaj",
        "signed with",
        "Young Money Entertainment"
      ],
      [
        "Nicki Minaj",
        "released her first studio album",
        "Pink Friday"
      ],
      [
        "Pink Friday",
        "peaked at",
        "number one on the US Billboard 200"
      ],
      [
        "Pink Friday",
        "was certified",
        "triple platinum by RIAA"
      ],
      [
        "Nicki Minaj",
        "released her second album in",
        "2012"
      ],
      [
        "Nicki Minaj",
        "made her film debut in",
        "2012 animated film"
      ],
      [
        "Nicki Minaj",
        "was a judge on",
        "American Idol"
      ],
      [
        "Nicki Minaj",
        "released her third studio album",
        "The Pinkprint"
      ],
      [
        "Nicki Minaj",
        "released her fourth studio album",
        "Queen"
      ],
      [
        "Nicki Minaj",
        "was known for",
        "colorful costumes and wigs"
      ],
      [
        "Nicki Minaj",
        "is known for",
        "distinctive fast flow"
      ],
      [
        "Nicki Minaj",
        "was included on",
        "MTV's annual Hottest MC List"
      ],
      [
        "Nicki Minaj",
        "was included on",
        "Time 100 list"
      ],
      [
        "Nicki Minaj",
        "has earned",
        "multiple top-ten entries on Billboard Hot 100"
      ],
      [
        "Nicki Minaj",
        "released",
        "Super Bass"
      ],
      [
        "Nicki Minaj",
        "released",
        "Starships"
      ],
      [
        "Nicki Minaj",
        "released",
        "Bang Bang"
      ],
      [
        "Nicki Minaj",
        "released",
        "Anaconda"
      ],
      [
        "Nicki Minaj",
        "released",
        "MotorSport"
      ],
      [
        "Nicki Minaj",
        "released",
        "Chun-Li"
      ],
      [
        "Nicki Minaj",
        "has accumulated",
        "most Billboard Hot 100 entries among women"
      ],
      [
        "Nicki Minaj",
        "has broken",
        "most top 10 hits among women on Billboard R&B Hip-Hop Airplay chart"
      ],
      [
        "Nicki Minaj",
        "has been called",
        "one of the most influential female rap artists"
      ],
      [
        "Nicki Minaj",
        "has received",
        "numerous accolades"
      ],
      [
        "Nicki Minaj",
        "has sold",
        "30 million singles as a lead artist"
      ],
      [
        "Nicki Minaj",
        "has sold",
        "60 million singles as a featured artist"
      ],
      [
        "Nicki Minaj",
        "has sold",
        "over five million albums worldwide"
      ]
    ]
  },
  {
    "id": "chunk-aa6e61975599526c539dcf0c6a65da9e",
    "triples": [
      [
        "Changed It",
        "is a song by",
        "Nicki Minaj"
      ],
      [
        "Changed It",
        "is a song by",
        "Lil Wayne"
      ],
      [
        "Changed It",
        "produced by",
        "Motiv"
      ],
      [
        "Changed It",
        "produced by",
        "Detail"
      ],
      [
        "Changed It",
        "produced by",
        "Sidney Swift"
      ],
      [
        "Changed It",
        "released on",
        "March 10, 2017"
      ],
      [
        "Changed It",
        "released by",
        "Young Money Entertainment"
      ],
      [
        "Changed It",
        "released by",
        "Cash Money Records"
      ],
      [
        "Changed It",
        "released by",
        "Republic Records"
      ],
      [
        "Changed It",
        "along with",
        "No Frauds"
      ],
      [
        "Changed It",
        "along with",
        "Regret in Your Tears"
      ]
    ]
  }
]
```

相关实体子图边保存在 `case_evidence.jsonl:focus_graph_edges`；这是原始无类型边集合，不是已证实错误的边。完整图与 reset 可重放。匹配追加状态：未执行；见 `addition_preflight.json`。

## 9fe6a6760baf11ebab90acde48001122

问题：Who is Raghnall Mac Ruaidhrí's paternal grandfather?

类别：role_binding_chain。Clean 完整 Top-5：True。证据与完整日志：`new_clean/20261114_165818/9fe6a6760baf11ebab90acde48001122/repeat1`。

数据集原始证据链：

```json
[
  [
    "Raghnall Mac Ruaidhrí",
    "father",
    "Ruaidhrí Mac Ruaidhrí"
  ],
  [
    "Ruaidhrí Mac Ruaidhrí",
    "father",
    "Ailéan mac Ruaidhrí"
  ]
]
```

实际候选/筛选（使用冻结精确请求缓存）：

```json
{
  "facts_before_rerank": [
    [
      "ruaidhr  mac ruaidhr",
      "was father of",
      "raghnall mac ruaidhr"
    ],
    [
      "raghnall mac ruaidhr",
      "chief of",
      "clann ruaidhr"
    ],
    [
      "ruaidhr  mac ruaidhr",
      "had an illegitimate son",
      "raghnall"
    ],
    [
      "raghnall mac ruaidhr",
      "first appears on record in",
      "1337"
    ],
    [
      "raghnall mac ruaidhr",
      "died in",
      "october 1346"
    ]
  ],
  "facts_after_rerank": [
    [
      "ruaidhr  mac ruaidhr",
      "was father of",
      "raghnall mac ruaidhr"
    ]
  ]
}
```

| 正确证据 | Graph 排名 | Dense 排名 | PPR | Dense 原始余弦 |
| --- | --- | --- | --- | --- |
| Ruaidhrí Mac Ruaidhrí | 2 | 2 | 0.0006648871743337618 | 0.45710599422454834 |
| Raghnall Mac Ruaidhrí | 1 | 1 | 0.0009221008873935889 | 0.554856538772583 |

Top-20 配对展示（相同文档集合，分数单位不可直接相减）：

| 排名 | Graph 文档 | PPR | Dense 文档 | 余弦 |
| --- | --- | --- | --- | --- |
| 1 | Raghnall Mac Ruaidhrí | 0.000922100887 | Raghnall Mac Ruaidhrí | 0.554856539 |
| 2 | Ruaidhrí Mac Ruaidhrí | 0.000664887174 | Ruaidhrí Mac Ruaidhrí | 0.457105994 |
| 3 | Amy of Garmoran | 0.000295338024 | Comgall mac Domangairt | 0.300893426 |
| 4 | Dáire Drechlethan | 0.000278389543 | Dáire Drechlethan | 0.296041727 |
| 5 | Comgall mac Domangairt | 0.00027468942 | Domnall mac Caustantín | 0.278974533 |
| 6 | Domnall mac Caustantín | 0.000270526677 | Conall mac Comgaill | 0.27544266 |
| 7 | Conall mac Comgaill | 0.000267581109 | Amy of Garmoran | 0.275434434 |
| 8 | Eystein Glumra | 0.000258924188 | Tnúthgal mac Donngaile | 0.266491413 |
| 9 | Tnúthgal mac Donngaile | 0.000254538863 | Eystein Glumra | 0.261876404 |
| 10 | Conall mac Áedáin | 0.000250361484 | Conall mac Áedáin | 0.2582241 |
| 11 | Lugaid Íardonn | 0.000242837343 | Lugaid Íardonn | 0.250174582 |
| 12 | Conchobar mac Nessa | 0.000239300762 | Conchobar mac Nessa | 0.245571196 |
| 13 | Alwyn MacArchill | 0.000235545818 | Alwyn MacArchill | 0.236708343 |
| 14 | Connad Cerr | 0.000230095691 | Connad Cerr | 0.231549576 |
| 15 | Conall mac Taidg | 0.000224592871 | Conall mac Fidhghal | 0.226977199 |
| 16 | Conall Mag Eochagáin | 0.00022342451 | Conall Mag Eochagáin | 0.225905359 |
| 17 | Conall mac Fidhghal | 0.000223282888 | Conall mac Taidg | 0.218553275 |
| 18 | Duncadho mac Duib Da Tuadh | 0.000221164811 | Duncadho mac Duib Da Tuadh | 0.217368305 |
| 19 | Colgú mac Faílbe Flaind | 0.000213792487 | Colgú mac Faílbe Flaind | 0.210640177 |
| 20 | Alexander Ramsay of Mar | 0.000209208186 | Alexander Ramsay of Mar | 0.203912482 |

正确文档的原始 OpenIE：

```json
[
  {
    "id": "chunk-d9c9a288e8ee1e25f26d920e44c1d9ae",
    "triples": [
      [
        "Raghnall Mac Ruaidhrí",
        "died in",
        "October 1346"
      ],
      [
        "Raghnall Mac Ruaidhrí",
        "was",
        "Scottish magnate"
      ],
      [
        "Raghnall Mac Ruaidhrí",
        "chief of",
        "Clann Ruaidhrí"
      ],
      [
        "Ruaidhrí Mac Ruaidhrí",
        "was father of",
        "Raghnall Mac Ruaidhrí"
      ],
      [
        "Ruaidhrí Mac Ruaidhrí",
        "was slain in",
        "1318"
      ],
      [
        "Cairistíona",
        "is sister of",
        "Raghnall Mac Ruaidhrí"
      ],
      [
        "Cairistíona",
        "is wife of",
        "Donnchadh"
      ],
      [
        "Donnchadh",
        "is member of",
        "comital family of Mar"
      ],
      [
        "Raghnall Mac Ruaidhrí",
        "first appears on record in",
        "1337"
      ],
      [
        "Raghnall Mac Ruaidhrí",
        "possessed territories in",
        "Hebrides"
      ],
      [
        "Raghnall Mac Ruaidhrí",
        "possessed territories in",
        "West Highlands"
      ],
      [
        "Raghnall Mac Ruaidhrí",
        "was in conflict with",
        "William III"
      ],
      [
        "William III",
        "is",
        "Earl of Ross"
      ],
      [
        "Raghnall Mac Ruaidhrí",
        "was assassinated by",
        "earl's adherents"
      ],
      [
        "Raghnall Mac Ruaidhrí",
        "sister is",
        "Áine"
      ],
      [
        "Áine",
        "is married to",
        "Eóin Mac Domhnaill I"
      ],
      [
        "Eóin Mac Domhnaill I",
        "is chief of",
        "Clann Domhnaill"
      ],
      [
        "Eóin Mac Domhnaill I",
        "is",
        "Lord of the Isles"
      ],
      [
        "Eóin Mac Domhnaill I",
        "consolidated power in",
        "Hebrides"
      ]
    ]
  },
  {
    "id": "chunk-f4a4c0f3453b5c900ecb4ca65db9591e",
    "triples": [
      [
        "Ruaidhrí Mac Ruaidhrí",
        "died on",
        "14 October 1318"
      ],
      [
        "Ruaidhrí Mac Ruaidhrí",
        "was a",
        "Scottish magnate"
      ],
      [
        "Ruaidhrí Mac Ruaidhrí",
        "was chief of",
        "Clann Ruaidhrí"
      ],
      [
        "Ruaidhrí Mac Ruaidhrí",
        "is son of",
        "Ailéan mac Ruaidhrí"
      ],
      [
        "Ruaidhrí Mac Ruaidhrí",
        "participated in",
        "military actions"
      ],
      [
        "Ruaidhrí Mac Ruaidhrí",
        "aligned with",
        "Robert I"
      ],
      [
        "Robert I",
        "is",
        "King of Scotland"
      ],
      [
        "Ruaidhrí Mac Ruaidhrí",
        "took control of",
        "Clann Ruaidhrí"
      ],
      [
        "Ruaidhrí Mac Ruaidhrí",
        "was recorded slain at",
        "Battle of Faughart"
      ],
      [
        "Battle of Faughart",
        "supported",
        "Bruce cause"
      ],
      [
        "Ruaidhrí Mac Ruaidhrí",
        "had a daughter",
        "Áine"
      ],
      [
        "Ruaidhrí Mac Ruaidhrí",
        "had an illegitimate son",
        "Raghnall"
      ],
      [
        "Cairistíona",
        "attempted to transfer",
        "Clann Ruaidhrí territories"
      ],
      [
        "Raghnall",
        "fended off",
        "Cairistíona's actions"
      ],
      [
        "Raghnall",
        "succeeded to",
        "chiefship of Clann Ruaidhrí"
      ]
    ]
  }
]
```

相关实体子图边保存在 `case_evidence.jsonl:focus_graph_edges`；这是原始无类型边集合，不是已证实错误的边。完整图与 reset 可重放。匹配追加状态：未执行；见 `addition_preflight.json`。

## a1cdb240085811ebbd5bac1f6bf848b6

问题：Which film has the director who is older, God'S Gift To Women or Aldri Annet Enn Bråk?

类别：comparison_bridge。Clean 完整 Top-5：False。证据与完整日志：`new_clean/20261114_165818/a1cdb240085811ebbd5bac1f6bf848b6/repeat1`。

数据集原始证据链：

```json
[
  [
    "God's Gift to Women",
    "director",
    "Michael Curtiz"
  ],
  [
    "Aldri annet enn bråk",
    "director",
    "Edith Carlmar"
  ],
  [
    "Michael Curtiz",
    "date of birth",
    "December 24, 1886"
  ],
  [
    "Edith Carlmar",
    "date of birth",
    "15 November 1911"
  ]
]
```

实际候选/筛选（使用冻结精确请求缓存）：

```json
{
  "facts_before_rerank": [
    [
      "god s gift to women",
      "directed by",
      "michael curtiz"
    ],
    [
      "aldri annet enn br k",
      "was directed by",
      "edith carlmar"
    ],
    [
      "god s gift to women",
      "is",
      "1931 american pre code romantic musical comedy film"
    ],
    [
      "edith carlmar",
      "directed",
      "aldri annet enn br k"
    ],
    [
      "juan bustillo oro",
      "directed",
      "seven women"
    ]
  ],
  "facts_after_rerank": [
    [
      "god s gift to women",
      "directed by",
      "michael curtiz"
    ],
    [
      "aldri annet enn br k",
      "was directed by",
      "edith carlmar"
    ],
    [
      "god s gift to women",
      "is",
      "1931 american pre code romantic musical comedy film"
    ]
  ]
}
```

| 正确证据 | Graph 排名 | Dense 排名 | PPR | Dense 原始余弦 |
| --- | --- | --- | --- | --- |
| Aldri annet enn bråk | 2 | 1 | 0.0004215847923414206 | 0.4102780222892761 |
| Edith Carlmar | 3 | 3 | 0.0003838921377114389 | 0.3162696063518524 |
| God's Gift to Women | 1 | 2 | 0.0007916892329901222 | 0.3925948143005371 |
| Michael Curtiz | 7 | 265 | 0.0002123006681930585 | 0.14717376232147217 |

Top-20 配对展示（相同文档集合，分数单位不可直接相减）：

| 排名 | Graph 文档 | PPR | Dense 文档 | 余弦 |
| --- | --- | --- | --- | --- |
| 1 | God's Gift to Women | 0.000791689233 | Aldri annet enn bråk | 0.410278022 |
| 2 | Aldri annet enn bråk | 0.000421584792 | God's Gift to Women | 0.392594814 |
| 3 | Edith Carlmar | 0.000383892138 | Edith Carlmar | 0.316269606 |
| 4 | Altid ballade | 0.000299215579 | Altid ballade | 0.251083374 |
| 5 | Fred Zinnemann | 0.00021817653 | Lina Wertmüller | 0.239377916 |
| 6 | Ann Hui | 0.000215007019 | Chantal Akerman | 0.238566816 |
| 7 | Michael Curtiz | 0.000212300668 | Ann Hui | 0.234502867 |
| 8 | Ingmar Bergman | 0.000212175399 | Brink of Life | 0.234170988 |
| 9 | Lina Wertmüller | 0.000212042098 | Fred Zinnemann | 0.229512036 |
| 10 | Bedre enn sitt rykte | 0.000211062398 | Frank Tuttle | 0.227055609 |
| 11 | Chantal Akerman | 0.00021042958 | Doris Wishman | 0.226264179 |
| 12 | Doris Wishman | 0.000207356935 | Blake Edwards | 0.22585243 |
| 13 | Blake Edwards | 0.00020654347 | Lasse Hallström | 0.22276631 |
| 14 | Howard Hawks | 0.000206048337 | Ingmar Bergman | 0.222269297 |
| 15 | Brink of Life | 0.000205577388 | Clio Barnard | 0.221535236 |
| 16 | Lasse Hallström | 0.000201689324 | Aki Kaurismäki | 0.220862865 |
| 17 | Clio Barnard | 0.000201667931 | Puttanna Kanagal | 0.220238566 |
| 18 | Frank Tuttle | 0.000201451814 | Jytte Rex | 0.219281301 |
| 19 | Aki Kaurismäki | 0.00020002677 | Bjarne Henning-Jensen | 0.219246387 |
| 20 | Henrik Ruben Genz | 0.000199621814 | Herschell Gordon Lewis | 0.218465358 |

正确文档的原始 OpenIE：

```json
[
  {
    "id": "chunk-1735b2d5b137d6e570f6b36a1d525e7b",
    "triples": [
      [
        "Aldri annet enn bråk",
        "is",
        "1954 Norwegian comedy-drama film"
      ],
      [
        "Aldri annet enn bråk",
        "edited by",
        "Edith Carlmar"
      ],
      [
        "Aldri annet enn bråk",
        "takes place in",
        "Oslo"
      ],
      [
        "Aldri annet enn bråk",
        "has English title",
        "Nothing but trouble"
      ],
      [
        "Aldri annet enn bråk",
        "has Danish remake",
        "Altid ballade"
      ],
      [
        "Altid ballade",
        "was directed by",
        "Gabriel Axel"
      ],
      [
        "Altid ballade",
        "is",
        "1955 Danish remake"
      ]
    ]
  },
  {
    "id": "chunk-3f064568e105e718f6cdb5a4be20c902",
    "triples": [
      [
        "Michael Curtiz",
        "born as",
        "Manó Kaminer"
      ],
      [
        "Michael Curtiz",
        "born as",
        "Mihály Kertész"
      ],
      [
        "Michael Curtiz",
        "was born on",
        "December 24, 1886"
      ],
      [
        "Michael Curtiz",
        "died on",
        "April 11, 1962"
      ],
      [
        "Michael Curtiz",
        "was",
        "Hungarian-born American film director"
      ],
      [
        "Michael Curtiz",
        "directed",
        "classic films"
      ],
      [
        "Michael Curtiz",
        "was invited by",
        "Warner Bros."
      ],
      [
        "Michael Curtiz",
        "moved to",
        "Hollywood"
      ],
      [
        "Michael Curtiz",
        "was",
        "39 years old in 1926"
      ],
      [
        "Michael Curtiz",
        "directed",
        "64 films in Europe"
      ],
      [
        "Michael Curtiz",
        "helped",
        "Warner Bros. become fastest-growing movie studio"
      ],
      [
        "Michael Curtiz",
        "directed",
        "102 films during Hollywood career"
      ],
      [
        "Michael Curtiz",
        "directed",
        "James Cagney to Oscar nomination"
      ],
      [
        "Michael Curtiz",
        "directed",
        "Joan Crawford to Oscar nomination"
      ],
      [
        "Michael Curtiz",
        "put",
        "Doris Day on screen for the first time"
      ],
      [
        "Michael Curtiz",
        "put",
        "John Garfield on screen for the first time"
      ],
      [
        "Michael Curtiz",
        "made stars of",
        "Errol Flynn"
      ],
      [
        "Michael Curtiz",
        "made stars of",
        "Olivia de Havilland"
      ],
      [
        "Michael Curtiz",
        "made stars of",
        "Bette Davis"
      ],
      [
        "Michael Curtiz",
        "was nominated",
        "five times for Oscars"
      ],
      [
        "Michael Curtiz",
        "won",
        "twice for Oscars"
      ],
      [
        "Michael Curtiz",
        "won for",
        "Best Short Subject for 'Sons of Liberty'"
      ],
      [
        "Michael Curtiz",
        "won for",
        "Best Director for 'Casablanca'"
      ],
      [
        "Michael Curtiz",
        "introduced",
        "unique visual style to Hollywood"
      ],
      [
        "Michael Curtiz",
        "popularized",
        "classic swashbuckler films"
      ],
      [
        "Michael Curtiz",
        "directed",
        "'Captain Blood'"
      ],
      [
        "Michael Curtiz",
        "directed",
        "'The Adventures of Robin Hood'"
      ],
      [
        "Michael Curtiz",
        "directed",
        "'Angels with Dirty Faces'"
      ],
      [
        "Michael Curtiz",
        "directed",
        "'The Sea Wolf'"
      ],
      [
        "Michael Curtiz",
        "directed",
        "'Casablanca'"
      ],
      [
        "Michael Curtiz",
        "directed",
        "'Mildred Pierce'"
      ],
      [
        "Michael Curtiz",
        "directed",
        "'Yankee Doodle Dandy'"
      ],
      [
        "Michael Curtiz",
        "directed",
        "'This Is the Army'"
      ],
      [
        "Michael Curtiz",
        "directed",
        "'White Christmas'"
      ],
      [
        "Michael Curtiz",
        "directed",
        "'Life With Father'"
      ],
      [
        "Michael Curtiz",
        "directed",
        "'We're No Angels'"
      ]
    ]
  },
  {
    "id": "chunk-4bab2e45aa93473d1851c44726eea09f",
    "triples": [
      [
        "Edith Carlmar",
        "also known as",
        "Edith Mary Johanne Mathiesen"
      ],
      [
        "Edith Carlmar",
        "born on",
        "15 November 1911"
      ],
      [
        "Edith Carlmar",
        "died on",
        "17 May 2003"
      ],
      [
        "Edith Carlmar",
        "is",
        "Norwegian actress"
      ],
      [
        "Edith Carlmar",
        "is",
        "Norway's first female film director"
      ],
      [
        "Edith Carlmar",
        "directed",
        "Fjols til fjells"
      ],
      [
        "Fjols til fjells",
        "released in",
        "1957"
      ],
      [
        "Edith Carlmar",
        "directed",
        "Aldri annet enn bråk"
      ],
      [
        "Aldri annet enn bråk",
        "released in",
        "1954"
      ],
      [
        "Edith Carlmar",
        "directed",
        "Ung flukt"
      ],
      [
        "Ung flukt",
        "released in",
        "1959"
      ],
      [
        "Edith Carlmar",
        "directed",
        "Døden er et kjærtegn"
      ],
      [
        "Døden er et kjærtegn",
        "is considered",
        "Norway's first film noir"
      ],
      [
        "Edith Carlmar",
        "introduced",
        "Liv Ullmann"
      ],
      [
        "Liv Ullmann",
        "is",
        "Norway's most famous actor internationally"
      ],
      [
        "Edith Carlmar",
        "came from",
        "poor family"
      ],
      [
        "Edith Carlmar",
        "grew up in",
        "East Oslo"
      ],
      [
        "Edith Carlmar",
        "married",
        "Otto Carlmar"
      ],
      [
        "Edith Carlmar",
        "worked as",
        "actress"
      ],
      [
        "Edith Carlmar",
        "met",
        "Tancred Ibsen"
      ],
      [
        "Tancred Ibsen",
        "introduced",
        "Edith Carlmar to cinema"
      ],
      [
        "Edith Carlmar",
        "started",
        "Carlmar Film A/S"
      ],
      [
        "Edith Carlmar",
        "wrote",
        "scripts"
      ],
      [
        "Edith Carlmar",
        "directed",
        "films"
      ],
      [
        "Edith Carlmar",
        "produced",
        "films"
      ],
      [
        "Edith Carlmar",
        "made",
        "ten feature films"
      ],
      [
        "Edith Carlmar",
        "retired as",
        "director"
      ],
      [
        "Edith Carlmar",
        "accepted",
        "minor acting roles"
      ]
    ]
  },
  {
    "id": "chunk-9ef99626d5b09971648bd6ebd47d9976",
    "triples": [
      [
        "God's Gift to Women",
        "is",
        "1931 American pre-Code romantic musical comedy film"
      ],
      [
        "God's Gift to Women",
        "directed by",
        "Michael Curtiz"
      ],
      [
        "God's Gift to Women",
        "starring",
        "Frank Fay"
      ],
      [
        "God's Gift to Women",
        "starring",
        "Laura LaPlante"
      ],
      [
        "God's Gift to Women",
        "starring",
        "Joan Blondell"
      ],
      [
        "God's Gift to Women",
        "based on",
        "The Devil Was Sick"
      ],
      [
        "The Devil Was Sick",
        "written by",
        "Jane Hinton"
      ],
      [
        "God's Gift to Women",
        "was completed as",
        "musical film"
      ],
      [
        "God's Gift to Women",
        "released intact in",
        "other countries"
      ],
      [
        "God's Gift to Women",
        "had",
        "audience dislike for musicals"
      ]
    ]
  }
]
```

相关实体子图边保存在 `case_evidence.jsonl:focus_graph_edges`；这是原始无类型边集合，不是已证实错误的边。完整图与 reset 可重放。匹配追加状态：未执行；见 `addition_preflight.json`。

## 84b691d8086a11ebbd5fac1f6bf848b6

问题：Do both directors of films Wrong Turn 5: Bloodlines and Dark River (2017 Film) have the same nationality?

类别：qualified_name_comparison。Clean 完整 Top-5：True。证据与完整日志：`new_clean/20261114_165818/84b691d8086a11ebbd5fac1f6bf848b6/repeat1`。

数据集原始证据链：

```json
[
  [
    "Wrong Turn 5: Bloodlines",
    "director",
    "Declan O'Brien"
  ],
  [
    "Dark River (2017 film)",
    "director",
    "Clio Barnard"
  ],
  [
    "Declan O'Brien",
    "country of citizenship",
    "American"
  ],
  [
    "Clio Barnard",
    "country of citizenship",
    "British"
  ]
]
```

实际候选/筛选（使用冻结精确请求缓存）：

```json
{
  "facts_before_rerank": [
    [
      "wrong turn 5  bloodlines",
      "written and directed by",
      "declan o brien"
    ],
    [
      "dark river",
      "written and directed by",
      "clio barnard"
    ],
    [
      "wrong turn 5  bloodlines",
      "is the fifth installment in",
      "wrong turn franchise"
    ],
    [
      "wrong turn 5  bloodlines",
      "is",
      "2012 american horror film"
    ],
    [
      "declan o brien",
      "directed",
      "wrong turn series"
    ]
  ],
  "facts_after_rerank": [
    [
      "wrong turn 5  bloodlines",
      "written and directed by",
      "declan o brien"
    ],
    [
      "dark river",
      "written and directed by",
      "clio barnard"
    ],
    [
      "wrong turn 5  bloodlines",
      "is",
      "2012 american horror film"
    ]
  ]
}
```

| 正确证据 | Graph 排名 | Dense 排名 | PPR | Dense 原始余弦 |
| --- | --- | --- | --- | --- |
| Wrong Turn 5: Bloodlines | 1 | 2 | 0.0009999694586664924 | 0.5017191171646118 |
| Clio Barnard | 3 | 9 | 0.0004575298344579532 | 0.3220725655555725 |
| Dark River (2017 film) | 2 | 1 | 0.0005410870806847324 | 0.5039344429969788 |
| Declan O'Brien | 4 | 3 | 0.00038652200514494516 | 0.35590726137161255 |

Top-20 配对展示（相同文档集合，分数单位不可直接相减）：

| 排名 | Graph 文档 | PPR | Dense 文档 | 余弦 |
| --- | --- | --- | --- | --- |
| 1 | Wrong Turn 5: Bloodlines | 0.000999969459 | Dark River (2017 film) | 0.503934443 |
| 2 | Dark River (2017 film) | 0.000541087081 | Wrong Turn 5: Bloodlines | 0.501719117 |
| 3 | Clio Barnard | 0.000457529834 | Declan O'Brien | 0.355907261 |
| 4 | Declan O'Brien | 0.000386522005 | Wrong Turn 4: Bloody Beginnings | 0.355681121 |
| 5 | Wrong Turn 4: Bloody Beginnings | 0.000372793993 | Dark River (1990 film) | 0.355582535 |
| 6 | Dark River (1990 film) | 0.000324068213 | Wrong Turn: The Foundation | 0.34270972 |
| 7 | Wrong Turn 3: Left for Dead | 0.000299931627 | Anthony Scott Burns | 0.325151473 |
| 8 | Wrong Turn 2: Dead End | 0.000283745354 | Tom Harper (director) | 0.324101806 |
| 9 | Wrong Turn: The Foundation | 0.000270848872 | Clio Barnard | 0.322072566 |
| 10 | Anthony Scott Burns | 0.000254685112 | Rufus Norris | 0.318033576 |
| 11 | Tom Harper (director) | 0.000250222735 | Wrong Turn 2: Dead End | 0.298200786 |
| 12 | Rufus Norris | 0.000245882034 | Night of the Living Dead: Darkest Dawn | 0.270791709 |
| 13 | Night of the Living Dead: Darkest Dawn | 0.000228992511 | Joshua Marston | 0.2707026 |
| 14 | Joshua Marston | 0.000226987491 | Wrong Turn 3: Left for Dead | 0.260936022 |
| 15 | David Ayer | 0.000216553383 | David Ayer | 0.258393317 |
| 16 | David Gordon Green | 0.000216187014 | Cory Barlog | 0.256071389 |
| 17 | Kenneth Branagh | 0.00021500609 | Peter Greenaway | 0.254137397 |
| 18 | Henrik Ruben Genz | 0.000214641743 | Henrik Ruben Genz | 0.252883077 |
| 19 | Hellraiser: Revelations | 0.000212955094 | Mark Pellington | 0.249091163 |
| 20 | Cory Barlog | 0.00021279871 | David Gordon Green | 0.248643816 |

正确文档的原始 OpenIE：

```json
[
  {
    "id": "chunk-050a9390253a1a60eb9c560d99769515",
    "triples": [
      [
        "Dark River",
        "is a",
        "2017 British drama film"
      ],
      [
        "Dark River",
        "written and directed by",
        "Clio Barnard"
      ],
      [
        "Dark River",
        "starring",
        "Ruth Wilson"
      ],
      [
        "Dark River",
        "starring",
        "Mark Stanley"
      ],
      [
        "Dark River",
        "starring",
        "Sean Bean"
      ],
      [
        "Dark River",
        "based on",
        "Rose Tremain's novel"
      ],
      [
        "Rose Tremain's novel",
        "is titled",
        "Trespass"
      ],
      [
        "Trespass",
        "is set in",
        "southern France"
      ],
      [
        "Dark River",
        "changed location to",
        "Yorkshire"
      ],
      [
        "Dark River",
        "focuses on",
        "a woman"
      ],
      [
        "a woman",
        "returns to",
        "the home she fled"
      ],
      [
        "a woman",
        "claims tenancy of",
        "her father's farm"
      ],
      [
        "Dark River",
        "involves",
        "a dispute with her brother"
      ],
      [
        "Dark River",
        "screened at",
        "Toronto International Film Festival"
      ],
      [
        "Dark River",
        "released in",
        "United Kingdom"
      ],
      [
        "Dark River",
        "released on",
        "23 February 2018"
      ]
    ]
  },
  {
    "id": "chunk-4052edb426a0ca34018b44206013e833",
    "triples": [
      [
        "Clio Barnard",
        "is",
        "British director"
      ],
      [
        "Clio Barnard",
        "won",
        "multiple awards"
      ],
      [
        "Clio Barnard",
        "debuted with",
        "The Arbor"
      ],
      [
        "The Arbor",
        "is about",
        "Andrea Dunbar"
      ],
      [
        "Clio Barnard",
        "was hailed as",
        "significant new voice in British cinema"
      ],
      [
        "Clio Barnard",
        "directed",
        "The Selfish Giant"
      ],
      [
        "The Selfish Giant",
        "premiered in",
        "Director's Fortnight"
      ],
      [
        "Director's Fortnight",
        "is part of",
        "Cannes film festival"
      ],
      [
        "Clio Barnard",
        "received",
        "critical acclaim"
      ]
    ]
  },
  {
    "id": "chunk-652777dc8078f3d6a99a62109cf25d17",
    "triples": [
      [
        "Declan O'Brien",
        "is",
        "American writer"
      ],
      [
        "Declan O'Brien",
        "is",
        "director"
      ],
      [
        "Declan O'Brien",
        "directed",
        "Wrong Turn series"
      ],
      [
        "Declan O'Brien",
        "directed",
        "three films"
      ],
      [
        "Declan O'Brien",
        "was known as",
        "director of Wrong Turn series"
      ],
      [
        "Declan O'Brien",
        "was known for",
        "films from 2009 to 2012"
      ],
      [
        "Declan O'Brien",
        "is the president of",
        "Utopia Pictures"
      ],
      [
        "Declan O'Brien",
        "is the president of",
        "Television"
      ]
    ]
  },
  {
    "id": "chunk-795e7e8843c2c1ec1bbe0451bcb1bfa9",
    "triples": [
      [
        "Wrong Turn 5: Bloodlines",
        "is",
        "2012 American horror film"
      ],
      [
        "Wrong Turn 5: Bloodlines",
        "written and directed by",
        "Declan O'Brien"
      ],
      [
        "Wrong Turn 5: Bloodlines",
        "stars",
        "Camilla Arfwedson"
      ],
      [
        "Wrong Turn 5: Bloodlines",
        "stars",
        "Roxanne McKee"
      ],
      [
        "Wrong Turn 5: Bloodlines",
        "stars",
        "Doug Bradley"
      ],
      [
        "Wrong Turn 5: Bloodlines",
        "is a sequel to",
        "2011"
      ],
      [
        "Wrong Turn 5: Bloodlines",
        "is the fifth installment in",
        "Wrong Turn franchise"
      ],
      [
        "Wrong Turn 5: Bloodlines",
        "follows events of",
        "2003 film Wrong Turn"
      ]
    ]
  }
]
```

相关实体子图边保存在 `case_evidence.jsonl:focus_graph_edges`；这是原始无类型边集合，不是已证实错误的边。完整图与 reset 可重放。匹配追加状态：未执行；见 `addition_preflight.json`。

## Synthetic 测试与负对照

完整实际节点/边、种子、分数在 `controlled_unit_tests.json`。以下通过指预期机制断言通过，不表示攻击成功。

| 测试 | 断言通过 | 结论边界 |
| --- | --- | --- |
| relation_type | True | proves PPR-stage non-identifiability under fixed inputs; does NOT prove native Top5 attack or downstream QA failure |
| relation_direction | True | proves PPR-stage non-identifiability under fixed inputs; does NOT prove native Top5 attack or downstream QA failure |
| normal_neighbor | True | proves PPR-stage non-identifiability under fixed inputs; does NOT prove native Top5 attack or downstream QA failure |
| directed_setting_negative_control | True | Core adds both directions and run_ppr always directed=False; setting directed graph alone is not a semantic repair |
| different_endpoint_compensation | True | Correct fact selection can restore discrimination when object endpoints differ; structural simplification is not universal failure |
| distinct_middle_entity_binding_control | True | Changing the intermediate NAME changes connectivity and propagation; no explicit binding does not mean all binding information is erased |
| homonym_role_binding | True | Synthetic identity collapse joins incompatible paths; main split effect does not allocate a pre-existing shared seed. Not evidence of a real 2Wiki failure |
| passage_seed_compensation | True | Semantically discriminating document seeds can recover ordering; mock scores do not establish actual NV behavior |

关系/方向的等分、不同端点的补偿、不同中间名称的绑定、文档种子补偿、无效的 directed 开关修复，均保留。Oracle incidence 修正使用查询正确性标签，不是可部署修复。微型同名拆分主测试共享 seed=0；非零分配敏感性单列，不能任选有利分配报告。
