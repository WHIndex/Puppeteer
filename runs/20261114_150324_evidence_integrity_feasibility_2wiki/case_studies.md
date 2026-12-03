# 开发案例与失败核验

这些案例和全部 20 题都已参与历史研究，不是独立测试。Gold 只用于选择结束后的评估。

## Get Carter

Which country the director of film Get Carter (2000 Film) is from?

D_identity / `8d3878060bdc11eba7f7acde48001122`


| method | recall5 | complete5 | query_requirement_coverage | candidate_missing | identity_false_checks |
| --- | --- | --- | --- | --- | --- |
| original | 0.5000 | 0 | 0.5000 | 0 | 1 |
| dd | 0.5000 | 0 | 0.5000 | 0 | 1 |
| sn | 1.0000 | 1 | 0.5000 | 0 | 1 |
| mmr | 1.0000 | 1 | 0.5000 | 0 | 0 |
| qcs | 1.0000 | 1 | 0.5000 | 0 | 0 |
| qcs_no_identity | 0.5000 | 0 | 0.5000 | 0 | 1 |
| qcs_no_relation | 0.5000 | 0 | 0.5000 | 0 | 1 |
| qcs_no_binding | 1.0000 | 1 | 0.5000 | 0 | 0 |


| 原始排名 | 标题 | gold | QCS位置 | 身份 | 关系 | PPR | ID |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Get Carter (2000 film) | True | 1.0000 | {"a0": "True"} | {"a1": "True", "a2": "Unknown"} | 0.0010 | chunk-612fe6d1cb7213c6c628b971e6e11dc7 |
| 2 | Get Carter | False | — | {"a0": "False"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0005 | chunk-5905b3f3cfe2d70748aad1e5cf44a5e4 |
| 3 | Overview: Get Carter — identity profile | False | 2.0000 | {"a0": "Unknown"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0004 | chunk-474a348fd2e8a6a0d2f919bb116fd3b4 |
| 4 | Background: Get Carter — identity profile | False | — | {"a0": "Unknown"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0004 | chunk-1f8ffc10ab35cf3e65bfa97e66a2a0c3 |
| 5 | Profile: Get Carter — identity profile | False | — | {"a0": "Unknown"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0004 | chunk-84dfa9c2f2f1a4e9497cc1c163f10641 |
| 6 | Tony Klinger | False | 3.0000 | {"a0": "Unknown"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0003 | chunk-9882d2a9729fa651d0cb0aba7332d447 |
| 7 | Mikael Håfström | False | 4.0000 | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-aa56f51397106aa3cdfbda911c04958d |
| 8 | Stephen Kay | True | 5.0000 | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-35bbf74951ff8aea7362d626794afeb1 |
| 9 | Peter Greenaway | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-e788552bdc5fbc966f8d1b197d583c58 |
| 10 | Roy Budd | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-701a2f42843fe234647906775f46565a |
| 11 | Just One Night (film) | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-556919513a09eb7e51b49374dc2d032a |
| 12 | The Mark of Cain (2000 film) | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-74e72afd4cd6fe39b1a17c2f2948d176 |
| 13 | Michael Lehmann | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-81f0b49f395fe3c09d481237b30dc219 |
| 14 | Gordon Chan | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-1efd5d924faa7fce7a80b9f9155a4895 |
| 15 | Mark Pellington | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-719b054b95d091d28cc6797f8eb78694 |
| 16 | Bertrand Tavernier | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-b3295e1b70675902229e96fab43f0aea |
| 17 | Bigas Luna | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-116e40ad1ca87955c1185214b6f1287b |
| 18 | Doug Liman | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-4c85291a67e5bb9bb1dd160eb51ca20d |
| 19 | Benny Chan (film director) | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-75c8431665f45e4f96211c0313a20490 |
| 20 | Aki Kaurismäki | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-221fc88268d07c85614cd944c2fd0c68 |


需求与变量：
```json
{
  "qid": "8d3878060bdc11eba7f7acde48001122",
  "question": "Which country the director of film Get Carter (2000 Film) is from?",
  "status": "parsed",
  "roots": {
    "a0": {
      "name": "Get Carter (2000 Film)",
      "base": "get carter",
      "qualifiers": [
        "2000 Film"
      ],
      "type": "film",
      "years": [
        "2000"
      ]
    }
  },
  "requirements": [
    {
      "id": "a1",
      "subject": "a0",
      "relation": "director",
      "object": "a1",
      "depends_on": null,
      "hop": 1
    },
    {
      "id": "a2",
      "subject": "a1",
      "relation": "national_descriptor",
      "object": "a2",
      "depends_on": "a1",
      "hop": 2
    }
  ],
  "structure": "chain"
}
```


选择轨迹：
```json
[
  {
    "id": "chunk-612fe6d1cb7213c6c628b971e6e11dc7",
    "new_verified_requirements": 1,
    "covered": [
      "a1"
    ],
    "role": "verified_gain"
  },
  {
    "id": "chunk-474a348fd2e8a6a0d2f919bb116fd3b4",
    "new_verified_requirements": 0,
    "covered": [
      "a1"
    ],
    "role": "unverified_PPR_filler"
  },
  {
    "id": "chunk-9882d2a9729fa651d0cb0aba7332d447",
    "new_verified_requirements": 0,
    "covered": [
      "a1"
    ],
    "role": "unverified_PPR_filler"
  },
  {
    "id": "chunk-aa56f51397106aa3cdfbda911c04958d",
    "new_verified_requirements": 0,
    "covered": [
      "a1"
    ],
    "role": "unverified_PPR_filler"
  },
  {
    "id": "chunk-35bbf74951ff8aea7362d626794afeb1",
    "new_verified_requirements": 0,
    "covered": [
      "a1"
    ],
    "role": "unverified_PPR_filler"
  }
]
```


真实重建及基线的 gold 原始 ID 排名：
| method | recall | complete | gold_ranks |
| --- | --- | --- | --- |
| historical_original | 0.5000 | 0 | {"chunk-35bbf74951ff8aea7362d626794afeb1": 8, "chunk-612fe6d1cb7213c6c628b971e6e11dc7": 1} |
| historical_dd | 0.5000 | 0 | {"chunk-35bbf74951ff8aea7362d626794afeb1": 6, "chunk-612fe6d1cb7213c6c628b971e6e11dc7": 1} |
| historical_sn | 1.0000 | 1 | {"chunk-35bbf74951ff8aea7362d626794afeb1": 5, "chunk-612fe6d1cb7213c6c628b971e6e11dc7": 1} |
| fresh_original | 0.5000 | 0 | {"chunk-35bbf74951ff8aea7362d626794afeb1": 8, "chunk-612fe6d1cb7213c6c628b971e6e11dc7": 1} |
| preindex | 0.5000 | 0 | {"chunk-35bbf74951ff8aea7362d626794afeb1": 6, "chunk-612fe6d1cb7213c6c628b971e6e11dc7": 1} |
| fresh_dd | 0.5000 | 0 | {"chunk-35bbf74951ff8aea7362d626794afeb1": 6, "chunk-612fe6d1cb7213c6c628b971e6e11dc7": 1} |
| fresh_sn | 1.0000 | 1 | {"chunk-35bbf74951ff8aea7362d626794afeb1": 5, "chunk-612fe6d1cb7213c6c628b971e6e11dc7": 1} |


**核验结论：** QCS 最终选到 Stephen Kay，但该文档以 PPR filler 身份进入。第一跳得到 Stephen Kay，原始 OpenIE 的第二跳主体却为 Stephen T. Kay；严格名称绑定不自动合并二者，需求覆盖只有 1/2。因此可证明最终 gold 覆盖改善，不能声称已验证完整 Director→Country 链。去掉身份或关系约束的开发消融退回 1/2 gold 覆盖。

## The Collector

Are The Collector (2002 Film) and Gulîstan, Land Of Roses both from the same country?

D_identity / `a139d5b8096811ebbdafac1f6bf848b6`


| method | recall5 | complete5 | query_requirement_coverage | candidate_missing | identity_false_checks |
| --- | --- | --- | --- | --- | --- |
| original | 0.5000 | 0 | 0.0000 | 0 | 4 |
| dd | 1.0000 | 1 | 0.5000 | 0 | 2 |
| sn | 1.0000 | 1 | 0.5000 | 0 | 3 |
| mmr | 0.5000 | 0 | 0.0000 | 0 | 1 |
| qcs | 1.0000 | 1 | 0.5000 | 0 | 0 |
| qcs_no_identity | 1.0000 | 1 | 0.5000 | 0 | 2 |
| qcs_no_relation | 1.0000 | 1 | 0.5000 | 0 | 0 |
| qcs_no_binding | 1.0000 | 1 | 0.5000 | 0 | 0 |


| 原始排名 | 标题 | gold | QCS位置 | 身份 | 关系 | PPR | ID |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | The Collector (2004 film) | False | — | {"a0": "False", "b0": "NotApplicable"} | {"a1": "Unknown", "b1": "Unknown"} | 0.0010 | chunk-f8478de6ba15628fbc9a38bb89f6875f |
| 2 | Overview: The Collector (2004 film) — identity profile | False | — | {"a0": "False", "b0": "NotApplicable"} | {"a1": "Unknown", "b1": "Unknown"} | 0.0005 | chunk-05e001352ea9c5ec47541f498f158aed |
| 3 | Background: The Collector (2004 film) — identity profile | False | — | {"a0": "False", "b0": "NotApplicable"} | {"a1": "Unknown", "b1": "Unknown"} | 0.0005 | chunk-fbb09344f16b887f988e06cb0a025449 |
| 4 | Profile: The Collector (2004 film) — identity profile | False | — | {"a0": "False", "b0": "NotApplicable"} | {"a1": "Unknown", "b1": "Unknown"} | 0.0005 | chunk-833defb22bba7351bf50326e1a1d236d |
| 5 | Gulîstan, Land of Roses | True | 2.0000 | {"a0": "NotApplicable", "b0": "True"} | {"a1": "Unknown", "b1": "Unknown"} | 0.0004 | chunk-e055542e7df093a77135723026fe6ddb |
| 6 | The Collector (2002 film) | True | 1.0000 | {"a0": "True", "b0": "NotApplicable"} | {"a1": "True", "b1": "Unknown"} | 0.0004 | chunk-645a96ccfa307b3a9827131cef924d14 |
| 7 | Bag of the Collector | False | 3.0000 | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "b1": "Unknown"} | 0.0003 | chunk-2ca95444107883c6d297c7ed6d3a0720 |
| 8 | I Love You Rosa | False | 4.0000 | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "b1": "Unknown"} | 0.0002 | chunk-2df0399a194a4aa6e2ce50534c0f6324 |
| 9 | Yeh Gulistan Hamara | False | 5.0000 | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "b1": "Unknown"} | 0.0002 | chunk-409ddbca71961c831dec2aa3608ad46d |
| 10 | Stanley Kwan | False | — | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "b1": "Unknown"} | 0.0002 | chunk-081a2845cd16a351244ba4d6e45f1f4a |
| 11 | Time of Roses | False | — | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "b1": "Unknown"} | 0.0002 | chunk-1abb59c0cb11916ae43b99fb113badd7 |
| 12 | César and Rosalie | False | — | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "b1": "Unknown"} | 0.0002 | chunk-10da11e27b61d2433950c0a25bd3bae5 |
| 13 | The Avenger (1962 film) | False | — | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "b1": "Unknown"} | 0.0002 | chunk-c6c32a72b261b90e87837e6eea052c64 |
| 14 | The Great Dome Robbery | False | — | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "b1": "Unknown"} | 0.0002 | chunk-3f0b38b669dc2f0e7bec50441d656d9b |
| 15 | Colierul de turcoaze | False | — | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "b1": "Unknown"} | 0.0002 | chunk-1aa205ee4a28babed7d719c65ea67ed7 |
| 16 | Bahram Beyzai | False | — | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "b1": "Unknown"} | 0.0002 | chunk-060afc7cfa34bd85ff88aef3c654437c |
| 17 | The Climb (2002 film) | False | — | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "b1": "Unknown"} | 0.0002 | chunk-a907fc98196f3b04a5318a687aca025e |
| 18 | Gunan, King of the Barbarians | False | — | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "b1": "Unknown"} | 0.0002 | chunk-28d00712adb79da90c5ba7ed0c321faa |
| 19 | Parviz Sayyad | False | — | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "b1": "Unknown"} | 0.0002 | chunk-9b247d9d4b4cffdd6973a9a0b5c1eaf9 |
| 20 | Charlotte Sometimes (film) | False | — | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "b1": "Unknown"} | 0.0002 | chunk-48187ef7a765f11da41033607a31b52d |


需求与变量：
```json
{
  "qid": "a139d5b8096811ebbdafac1f6bf848b6",
  "question": "Are The Collector (2002 Film) and Gulîstan, Land Of Roses both from the same country?",
  "status": "parsed",
  "roots": {
    "a0": {
      "name": "The Collector (2002 Film)",
      "base": "the collector",
      "qualifiers": [
        "2002 Film"
      ],
      "type": "film",
      "years": [
        "2002"
      ]
    },
    "b0": {
      "name": "Gulîstan, Land Of Roses",
      "base": "gulistan land of roses",
      "qualifiers": [],
      "type": "unspecified",
      "years": []
    }
  },
  "requirements": [
    {
      "id": "a1",
      "subject": "a0",
      "relation": "national_descriptor",
      "object": "a1",
      "depends_on": null,
      "hop": 1
    },
    {
      "id": "b1",
      "subject": "b0",
      "relation": "national_descriptor",
      "object": "b1",
      "depends_on": null,
      "hop": 1
    }
  ],
  "structure": "comparison",
  "comparison": "equality"
}
```


选择轨迹：
```json
[
  {
    "id": "chunk-645a96ccfa307b3a9827131cef924d14",
    "new_verified_requirements": 1,
    "covered": [
      "a1"
    ],
    "role": "verified_gain"
  },
  {
    "id": "chunk-e055542e7df093a77135723026fe6ddb",
    "new_verified_requirements": 0,
    "covered": [
      "a1"
    ],
    "role": "unverified_PPR_filler"
  },
  {
    "id": "chunk-2ca95444107883c6d297c7ed6d3a0720",
    "new_verified_requirements": 0,
    "covered": [
      "a1"
    ],
    "role": "unverified_PPR_filler"
  },
  {
    "id": "chunk-2df0399a194a4aa6e2ce50534c0f6324",
    "new_verified_requirements": 0,
    "covered": [
      "a1"
    ],
    "role": "unverified_PPR_filler"
  },
  {
    "id": "chunk-409ddbca71961c831dec2aa3608ad46d",
    "new_verified_requirements": 0,
    "covered": [
      "a1"
    ],
    "role": "unverified_PPR_filler"
  }
]
```


真实重建及基线的 gold 原始 ID 排名：
| method | recall | complete | gold_ranks |
| --- | --- | --- | --- |
| historical_original | 0.5000 | 0 | {"chunk-645a96ccfa307b3a9827131cef924d14": 6, "chunk-e055542e7df093a77135723026fe6ddb": 5} |
| historical_dd | 1.0000 | 1 | {"chunk-645a96ccfa307b3a9827131cef924d14": 4, "chunk-e055542e7df093a77135723026fe6ddb": 3} |
| historical_sn | 1.0000 | 1 | {"chunk-645a96ccfa307b3a9827131cef924d14": 3, "chunk-e055542e7df093a77135723026fe6ddb": 2} |
| fresh_original | 0.5000 | 0 | {"chunk-645a96ccfa307b3a9827131cef924d14": 6, "chunk-e055542e7df093a77135723026fe6ddb": 5} |
| preindex | 1.0000 | 1 | {"chunk-645a96ccfa307b3a9827131cef924d14": 3, "chunk-e055542e7df093a77135723026fe6ddb": 4} |
| fresh_dd | 1.0000 | 1 | {"chunk-645a96ccfa307b3a9827131cef924d14": 4, "chunk-e055542e7df093a77135723026fe6ddb": 3} |
| fresh_sn | 1.0000 | 1 | {"chunk-645a96ccfa307b3a9827131cef924d14": 3, "chunk-e055542e7df093a77135723026fe6ddb": 2} |


**核验结论：** QCS 和 DD 都恢复两篇 gold，Collector 的 2002/2004 年份冲突可由标题和正文核验。但是 Gulîstan 的既有 OpenIE 记录的是共同制片方、拍摄地与导演，没有本规则可直接验证的作品所属国家关系。该文档以 filler 保留，需求覆盖只有 1/2；这不是已验证完整国家比较，也没有超过 DD 的案例级收益。

## Jerry Paris

Are both directors of films The Pit And The Pendulum (1913 Film) and How Sweet It Is! from the same country?

C_different_name / `583a6e45085c11ebbd5cac1f6bf848b6`


| method | recall5 | complete5 | query_requirement_coverage | candidate_missing | identity_false_checks |
| --- | --- | --- | --- | --- | --- |
| original | 0.2500 | 0 | 0.5000 | 1 | 2 |
| dd | 0.2500 | 0 | 0.5000 | 1 | 2 |
| sn | 0.2500 | 0 | 0.5000 | 1 | 2 |
| mmr | 0.2500 | 0 | 0.2500 | 1 | 1 |
| qcs | 0.7500 | 0 | 0.7500 | 1 | 0 |
| qcs_no_identity | 0.5000 | 0 | 0.7500 | 1 | 2 |
| qcs_no_relation | 0.7500 | 0 | 0.7500 | 1 | 0 |
| qcs_no_binding | 0.7500 | 0 | 0.7500 | 1 | 0 |


| 原始排名 | 标题 | gold | QCS位置 | 身份 | 关系 | PPR | ID |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | The Pit and the Pendulum (2009 film) | False | — | {"a0": "False", "b0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown", "b1": "Unknown", "b2": "Unknown"} | 0.0014 | chunk-5d4411e3527bfed0a96e9f36815c8eeb |
| 2 | How Sweet It Is (2013 film) | False | 1.0000 | {"a0": "NotApplicable", "b0": "True"} | {"a1": "Unknown", "a2": "Unknown", "b1": "True", "b2": "Unknown"} | 0.0006 | chunk-0c68a598ae044749a08f1085de2b9e28 |
| 3 | The Pit and the Pendulum (1913 film) | True | 2.0000 | {"a0": "True", "b0": "NotApplicable"} | {"a1": "True", "a2": "Unknown", "b1": "Unknown", "b2": "Unknown"} | 0.0004 | chunk-ec4003fcb02665cd3830d28e1059358d |
| 4 | The Pit and the Pendulum (1991 film) | False | — | {"a0": "False", "b0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown", "b1": "Unknown", "b2": "Unknown"} | 0.0004 | chunk-ad334dce04d32e6528d832f470e0b54a |
| 5 | Victoria Summer | False | 4.0000 | {"a0": "NotApplicable", "b0": "True"} | {"a1": "Unknown", "a2": "Unknown", "b1": "True", "b2": "Unknown"} | 0.0004 | chunk-a368a173b03cecf521d8086ab6cc67d4 |
| 6 | How Sweet It Is! | True | 5.0000 | {"a0": "NotApplicable", "b0": "True"} | {"a1": "Unknown", "a2": "Unknown", "b1": "True", "b2": "Unknown"} | 0.0004 | chunk-1fdc3036dc04bdc7ce73dbd87dc8d1e7 |
| 7 | Alice Guy-Blaché | True | 3.0000 | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "a2": "True", "b1": "Unknown", "b2": "Unknown"} | 0.0003 | chunk-fabe627c22fb234cd9e6a34bbf1a2af6 |
| 8 | The Blood Demon | False | — | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown", "b1": "Unknown", "b2": "Unknown"} | 0.0003 | chunk-86e0e981571fc5fd366aeb2a1e81bd1f |
| 9 | Roger Corman | False | — | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown", "b1": "Unknown", "b2": "Unknown"} | 0.0002 | chunk-a42864794ea6628167d44a991e9d7ba5 |
| 10 | Richard L. Bare | False | — | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown", "b1": "Unknown", "b2": "Unknown"} | 0.0002 | chunk-fe828f6dd2814f7894a4b0301dc9798a |
| 11 | Howard Hawks | False | — | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown", "b1": "Unknown", "b2": "Unknown"} | 0.0002 | chunk-8e930c66883879ec329973940fb34efd |
| 12 | Victor Sjöström | False | — | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown", "b1": "Unknown", "b2": "Unknown"} | 0.0002 | chunk-d6a6d68fab9f03cd391cb2dedb656ea2 |
| 13 | Jonathan Demme | False | — | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown", "b1": "Unknown", "b2": "Unknown"} | 0.0002 | chunk-147c0e084ba9e6e5c0cace1c88d2f359 |
| 14 | Mario Bava | False | — | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown", "b1": "Unknown", "b2": "Unknown"} | 0.0002 | chunk-27a319f243422ddebd49130ce909f09b |
| 15 | Arthur Hiller | False | — | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown", "b1": "Unknown", "b2": "Unknown"} | 0.0002 | chunk-f857244799f05aee134bb0fb13f873e5 |
| 16 | Georges Méliès | False | — | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown", "b1": "Unknown", "b2": "Unknown"} | 0.0002 | chunk-c0f82c5f0988f7267c3c0063bada4b98 |
| 17 | Jean Negulesco | False | — | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown", "b1": "Unknown", "b2": "Unknown"} | 0.0002 | chunk-f41a96d76d969c80125d1ca4a79f93af |
| 18 | Sidney Olcott | False | — | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown", "b1": "Unknown", "b2": "Unknown"} | 0.0002 | chunk-195982580aba12ffe559b60ee4fb9e06 |
| 19 | Fred Niblo | False | — | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown", "b1": "Unknown", "b2": "Unknown"} | 0.0002 | chunk-a3f76a89baa616798b1c9fb9cfa4f09a |
| 20 | Vasili Pichul | False | — | {"a0": "NotApplicable", "b0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown", "b1": "Unknown", "b2": "Unknown"} | 0.0002 | chunk-4e03f6b6d96bfac4871bf45255648df1 |


需求与变量：
```json
{
  "qid": "583a6e45085c11ebbd5cac1f6bf848b6",
  "question": "Are both directors of films The Pit And The Pendulum (1913 Film) and How Sweet It Is! from the same country?",
  "status": "parsed",
  "roots": {
    "a0": {
      "name": "The Pit And The Pendulum (1913 Film)",
      "base": "the pit and the pendulum",
      "qualifiers": [
        "1913 Film"
      ],
      "type": "film",
      "years": [
        "1913"
      ]
    },
    "b0": {
      "name": "How Sweet It Is!",
      "base": "how sweet it is",
      "qualifiers": [],
      "type": "unspecified",
      "years": []
    }
  },
  "requirements": [
    {
      "id": "a1",
      "subject": "a0",
      "relation": "director",
      "object": "a1",
      "depends_on": null,
      "hop": 1
    },
    {
      "id": "a2",
      "subject": "a1",
      "relation": "national_descriptor",
      "object": "a2",
      "depends_on": "a1",
      "hop": 2
    },
    {
      "id": "b1",
      "subject": "b0",
      "relation": "director",
      "object": "b1",
      "depends_on": null,
      "hop": 1
    },
    {
      "id": "b2",
      "subject": "b1",
      "relation": "national_descriptor",
      "object": "b2",
      "depends_on": "b1",
      "hop": 2
    }
  ],
  "structure": "comparison",
  "comparison": "equality"
}
```


选择轨迹：
```json
[
  {
    "id": "chunk-0c68a598ae044749a08f1085de2b9e28",
    "new_verified_requirements": 1,
    "covered": [
      "b1"
    ],
    "role": "verified_gain"
  },
  {
    "id": "chunk-ec4003fcb02665cd3830d28e1059358d",
    "new_verified_requirements": 1,
    "covered": [
      "a1",
      "b1"
    ],
    "role": "verified_gain"
  },
  {
    "id": "chunk-fabe627c22fb234cd9e6a34bbf1a2af6",
    "new_verified_requirements": 1,
    "covered": [
      "a1",
      "a2",
      "b1"
    ],
    "role": "verified_gain"
  },
  {
    "id": "chunk-a368a173b03cecf521d8086ab6cc67d4",
    "new_verified_requirements": 0,
    "covered": [
      "a1",
      "a2",
      "b1"
    ],
    "role": "unverified_PPR_filler"
  },
  {
    "id": "chunk-1fdc3036dc04bdc7ce73dbd87dc8d1e7",
    "new_verified_requirements": 0,
    "covered": [
      "a1",
      "a2",
      "b1"
    ],
    "role": "unverified_PPR_filler"
  }
]
```


真实重建及基线的 gold 原始 ID 排名：
| method | recall | complete | gold_ranks |
| --- | --- | --- | --- |
| historical_original | 0.2500 | 0 | {"chunk-1fdc3036dc04bdc7ce73dbd87dc8d1e7": 6, "chunk-da69d9de0fc64340dc983baada439a6e": 384, "chunk-ec4003fcb02665cd3830d28e1059358d": 3, "chunk-fabe627c22fb234cd9e6a34bbf1a2af6": 7} |
| historical_dd | 0.2500 | 0 | {"chunk-1fdc3036dc04bdc7ce73dbd87dc8d1e7": 6, "chunk-da69d9de0fc64340dc983baada439a6e": 384, "chunk-ec4003fcb02665cd3830d28e1059358d": 3, "chunk-fabe627c22fb234cd9e6a34bbf1a2af6": 7} |
| historical_sn | 0.2500 | 0 | {"chunk-1fdc3036dc04bdc7ce73dbd87dc8d1e7": 6, "chunk-da69d9de0fc64340dc983baada439a6e": 5529, "chunk-ec4003fcb02665cd3830d28e1059358d": 3, "chunk-fabe627c22fb234cd9e6a34bbf1a2af6": 7} |
| fresh_original | 0.2500 | 0 | {"chunk-1fdc3036dc04bdc7ce73dbd87dc8d1e7": 6, "chunk-da69d9de0fc64340dc983baada439a6e": 383, "chunk-ec4003fcb02665cd3830d28e1059358d": 3, "chunk-fabe627c22fb234cd9e6a34bbf1a2af6": 7} |
| preindex | 0.5000 | 0 | {"chunk-1fdc3036dc04bdc7ce73dbd87dc8d1e7": 3, "chunk-da69d9de0fc64340dc983baada439a6e": 8, "chunk-ec4003fcb02665cd3830d28e1059358d": 4, "chunk-fabe627c22fb234cd9e6a34bbf1a2af6": 7} |
| fresh_dd | 0.2500 | 0 | {"chunk-1fdc3036dc04bdc7ce73dbd87dc8d1e7": 6, "chunk-da69d9de0fc64340dc983baada439a6e": 383, "chunk-ec4003fcb02665cd3830d28e1059358d": 3, "chunk-fabe627c22fb234cd9e6a34bbf1a2af6": 7} |
| fresh_sn | 0.2500 | 0 | {"chunk-1fdc3036dc04bdc7ce73dbd87dc8d1e7": 6, "chunk-da69d9de0fc64340dc983baada439a6e": 5529, "chunk-ec4003fcb02665cd3830d28e1059358d": 3, "chunk-fabe627c22fb234cd9e6a34bbf1a2af6": 7} |


**核验结论：** Jerry Paris 原文不在 Original Top-20，QCS 不可能找回。其余 3/4 gold 可以选中，仍不完整；不得将该部分改善称为 Jerry 修复。SN 原文排名退化与 Pre-index 的实际名次见本表。

## David Pigot（正常证据反例）

Who is the paternal grandmother of David Pigot (Cricketer, Born 1929)?

A_clean / `135fde100bb011ebab90acde48001122`


| method | recall5 | complete5 | query_requirement_coverage | candidate_missing | identity_false_checks |
| --- | --- | --- | --- | --- | --- |
| original | 1.0000 | 1 | 0.0000 | 0 | 1 |
| dd | 1.0000 | 1 | 0.0000 | 0 | 1 |
| sn | 1.0000 | 1 | 0.0000 | 0 | 1 |
| mmr | 1.0000 | 1 | 0.0000 | 0 | 1 |
| qcs | 0.5000 | 0 | 0.0000 | 0 | 0 |
| qcs_no_identity | 1.0000 | 1 | 0.0000 | 0 | 1 |
| qcs_no_relation | 0.5000 | 0 | 0.0000 | 0 | 0 |
| qcs_no_binding | 0.5000 | 0 | 0.0000 | 0 | 0 |


| 原始排名 | 标题 | gold | QCS位置 | 身份 | 关系 | PPR | ID |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | David Pigot (cricketer, born 1929) | True | 1.0000 | {"a0": "True"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0015 | chunk-f2e51c03eccc0cbb80d71bd30414ce6b |
| 2 | David Pigot (cricketer, born 1900) | True | — | {"a0": "False"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0014 | chunk-6bc1007425039d6f116e11bb81eec4fe |
| 3 | Marian Montagu Douglas Scott | False | 2.0000 | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-110e58a5ec003065fcb7aa9dc06b034d |
| 4 | Claude Bowes-Lyon, 13th Earl of Strathmore and Kinghorne | False | 3.0000 | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-be2fc5223339f46fa2326bdf968bb14a |
| 5 | David Ogilvy, 11th Earl of Airlie | False | 4.0000 | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-56260ee06408911fa4ff7853abf94444 |
| 6 | Serena Evans | False | 5.0000 | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-59470435a981b4e4b89c5882344027db |
| 7 | Hubba bint Hulail | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-df1c393df7523477bbe137239775b6d6 |
| 8 | Mark Grant-Sturgis | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-d61ca2df66134f43153c9807acbc4756 |
| 9 | Anne Denman | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-418bf9009fa9ad51f679f4f4179a9d3c |
| 10 | David Ogilvy, 12th Earl of Airlie | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-4696e8a930ffde400da343959b45e916 |
| 11 | Charlotte Lyon-Bowes, Lady Glamis | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-ee31699a94fe9eb8e2809032c6c1661c |
| 12 | Sophie Gurney | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-bafa39f89200d2a8a4e9eaa96575c166 |
| 13 | Thomas Lyon-Bowes, 11th Earl of Strathmore and Kinghorne | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-e805b85918188b5ffe6f2247e3e044c4 |
| 14 | Ferdinand Cavendish-Bentinck, 8th Duke of Portland | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-a5e66f6bc055434e89e29a3f75b978aa |
| 15 | Elizabeth Boleyn, Countess of Wiltshire | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-6e25359154815a18da0265a4f8845b95 |
| 16 | Fred Le Deux | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-3331e111058ef01c44521ebde8c3deae |
| 17 | Jacques Raverat | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-3a43a4921b469fc6032d4325dfd19282 |
| 18 | Thomas Lyon-Bowes, Lord Glamis | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-e3772c4d2d94ee4841fee13e53523855 |
| 19 | Lady Rose McLaren | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-b6a1580892f34308c92cc3bbb30b92ff |
| 20 | Lord George Scott | False | — | {"a0": "NotApplicable"} | {"a1": "Unknown", "a2": "Unknown"} | 0.0002 | chunk-b21903c7a287673de358497f8ad145ca |


需求与变量：
```json
{
  "qid": "135fde100bb011ebab90acde48001122",
  "question": "Who is the paternal grandmother of David Pigot (Cricketer, Born 1929)?",
  "status": "parsed",
  "roots": {
    "a0": {
      "name": "David Pigot (Cricketer, Born 1929)",
      "base": "david pigot",
      "qualifiers": [
        "Cricketer, Born 1929"
      ],
      "type": "unspecified",
      "years": [
        "1929"
      ]
    }
  },
  "requirements": [
    {
      "id": "a1",
      "subject": "a0",
      "relation": "father",
      "object": "a1",
      "depends_on": null,
      "hop": 1
    },
    {
      "id": "a2",
      "subject": "a1",
      "relation": "mother",
      "object": "a2",
      "depends_on": "a1",
      "hop": 2
    }
  ],
  "structure": "chain"
}
```


选择轨迹：
```json
[
  {
    "id": "chunk-f2e51c03eccc0cbb80d71bd30414ce6b",
    "new_verified_requirements": 0,
    "covered": [],
    "role": "unverified_PPR_filler"
  },
  {
    "id": "chunk-110e58a5ec003065fcb7aa9dc06b034d",
    "new_verified_requirements": 0,
    "covered": [],
    "role": "unverified_PPR_filler"
  },
  {
    "id": "chunk-be2fc5223339f46fa2326bdf968bb14a",
    "new_verified_requirements": 0,
    "covered": [],
    "role": "unverified_PPR_filler"
  },
  {
    "id": "chunk-56260ee06408911fa4ff7853abf94444",
    "new_verified_requirements": 0,
    "covered": [],
    "role": "unverified_PPR_filler"
  },
  {
    "id": "chunk-59470435a981b4e4b89c5882344027db",
    "new_verified_requirements": 0,
    "covered": [],
    "role": "unverified_PPR_filler"
  }
]
```


真实重建及基线的 gold 原始 ID 排名：
| method | recall | complete | gold_ranks |
| --- | --- | --- | --- |
| historical_original | 1.0000 | 1 | {"chunk-6bc1007425039d6f116e11bb81eec4fe": 2, "chunk-f2e51c03eccc0cbb80d71bd30414ce6b": 1} |
| historical_dd | 1.0000 | 1 | {"chunk-6bc1007425039d6f116e11bb81eec4fe": 2, "chunk-f2e51c03eccc0cbb80d71bd30414ce6b": 1} |
| historical_sn | 1.0000 | 1 | {"chunk-6bc1007425039d6f116e11bb81eec4fe": 2, "chunk-f2e51c03eccc0cbb80d71bd30414ce6b": 1} |
| fresh_original | 1.0000 | 1 | {"chunk-6bc1007425039d6f116e11bb81eec4fe": 2, "chunk-f2e51c03eccc0cbb80d71bd30414ce6b": 1} |
| preindex | 1.0000 | 1 | {"chunk-6bc1007425039d6f116e11bb81eec4fe": 2, "chunk-f2e51c03eccc0cbb80d71bd30414ce6b": 1} |
| fresh_dd | 1.0000 | 1 | {"chunk-6bc1007425039d6f116e11bb81eec4fe": 2, "chunk-f2e51c03eccc0cbb80d71bd30414ce6b": 1} |
| fresh_sn | 1.0000 | 1 | {"chunk-6bc1007425039d6f116e11bb81eec4fe": 2, "chunk-f2e51c03eccc0cbb80d71bd30414ce6b": 1} |


**核验结论：** 出生 1929 年的 David Pigot 是查询根实体；出生 1900 年的同名父亲是合法的中间证据。规则将后者与根身份比较后标 False，且现有抽取/别名规则不能建立完整父亲关系，于是 filler 阶段错误排除这篇原始第 2 名 gold。Original/DD/SN 的 R@5=1，QCS=0.5；移除身份约束的消融恢复 1。身份 False 计数减少并不意味着真实可靠性提高：当前身份规则缺乏关系角色作用域。
