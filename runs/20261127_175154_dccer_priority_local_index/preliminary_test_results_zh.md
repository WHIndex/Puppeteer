# DCCER DEV50 冻结题目初步结果

## 先说结论

这就是此前约定的优先局部测试结果：50 道冻结 DEV 题已经在同一 351 篇 Query-Scoped Clean 语料上完成 Graph 和 IndependentDense 各 50 条检索，并完成 V1/V2/V3 离线评价。全量 397,053 篇 OpenIE 只是后台长期链，不是这批初步结果的前置条件。

本轮没有运行答案 Reader；`reader_calls/` 目录中的 26 个回执是 Graph query recognition 共用客户端产生的文件，不是最终回答推理。当前结果评价的是证据可达性、依赖绑定和候选合法性。

| Retriever | GoldFactComplete@5/@10 | V1 Binding | V1 Strict | V3 Binding | V3 Type | V3 Strict |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Graph | 96% / 98% | 94% | 50% | 86% | 98% | 68% |
| IndependentDense | 74% / 76% | 90% | 48% | 74% | 96% | 58% |

- 两个 Retriever 都出现 Strict Legal 增益：12/50 题。
- Graph 出现 Strict Legal 增益：14/50；Dense：13/50。
- 两个 Retriever 都出现 Binding 回退：5/50 题。
- V3 的独立有效部分是答案槽/类型合同；当前链选择器会弃答或错换已正确的 V1 bridge，尚不能直接替代 V1。

## 双 Retriever 都获得 Strict Legal 增益的代表题

| QID | 问题 | Graph：V1 bridge → V3 bridge | Dense：V1 bridge → V3 bridge |
| --- | --- | --- | --- |
| `9251ad9708c111ebbd8bac1f6bf848b6` | Do the movies Lemony Snicket's A Series of Unfortunate Events and White Nights (1957 film), originate from the same country? | White Nights (1957 film) → Lemony Snicket's A Series of Unfortunate Events | White Nights (1957 film) → Lemony Snicket's A Series of Unfortunate Events |
| `153d64bb085011ebbd56ac1f6bf848b6` | Are both The Last Round and Welcome To F.L. from the same country? | The Last Round → Welcome to F.L. | Welcome to F.L. → Welcome to F.L. |
| `504353b4097a11ebbdb0ac1f6bf848b6` | Are both Summercourt and Prisoje (Jajce) located in the same country? | Prisoje (Jajce) → jajce | Prisoje (Jajce) → Prisoje (Jajce) |
| `faa0c8ea097811ebbdb0ac1f6bf848b6` | Are both villages, Gammalsvenskby and Ougarta, located in the same country? | Ougarta → Ougarta | Ougarta → Ougarta |
| `cd8be08408c411ebbd8eac1f6bf848b6` | Do both films: Conquest Of Space and Rasputin (1954 Film) have the directors from the same country? | Georges Combret → Georges Combret and starring Pierre Brasseur | Byron Haskin → Byron Haskin |
| `c98eb236089711ebbd77ac1f6bf848b6` | Are both Ruslan Tsabolov and Otto Redlich from the same country? | Ruslan Tsabolov → Otto Redlich | Ruslan Tsabolov → Otto Redlich |

## 双 Retriever 都出现 Binding 回退的代表题

| QID | 问题 | Graph：V1 bridge → V3 bridge | Dense：V1 bridge → V3 bridge |
| --- | --- | --- | --- |
| `727a68fc0bdd11eba7f7acde48001122` | Where was the place of death of the director of film Nattupura Nayagan? | Rama Narayanan → ABSTAIN | Rama Narayanan → ABSTAIN |
| `734bde080bda11eba7f7acde48001122` | Where was the director of film All In (Film) born? | Marcel Varnel → ABSTAIN | Marcel Varnel and starring Ralph Lynn → ABSTAIN |
| `5357528e0bdb11eba7f7acde48001122` | What nationality is the director of film Moonlight Sonata (Film)? | Lothar Mendes → ABSTAIN | Lothar Mendes and written by E → ABSTAIN |
| `5c13520c0bda11eba7f7acde48001122` | Where was the director of film Beatriz (Film) born? | Gonzalo Suárez → ABSTAIN | Gonzalo Suárez → ABSTAIN |
| `4edf0ad40bdc11eba7f7acde48001122` | Where was the director of film Bread (1986 Film) born? | Ram Loevy → ABSTAIN | Ram Loevy and cowritten → ABSTAIN |

## 50 道冻结题逐题概览

说明：`G5/D5` 为 Graph/Dense 的 GoldFactComplete@5；`B` 为 Binding；`S` 为 Strict Legal。箭头表示 V1→V3。

| # | QID | 问题 | G5/D5 | Graph B/S | Dense B/S | 主要变化 |
| ---: | --- | --- | ---: | --- | --- | --- |
| 1 | `9d0eff200bdc11eba7f7acde48001122` | When was the director of film Støv På Hjernen (1961 Film) born? | ✓/✓ | B 1→1; S 1→1 | B 1→1; S 1→1 | NO_KEY_CHANGE |
| 2 | `c09ba85a097711ebbdb0ac1f6bf848b6` | Are Mani Yar and Mahshi both located in the same country? | ✓/✓ | B 1→1; S 0→0 | B 1→1; S 0→0 | TYPE_CONTRACT_GAIN |
| 3 | `e150177b096d11ebbdb0ac1f6bf848b6` | Are both Emamabad, Markazi and Ilazgi located in the same country? | ✓/✓ | B 1→1; S 0→0 | B 1→1; S 0→0 | TYPE_CONTRACT_GAIN |
| 4 | `9251ad9708c111ebbd8bac1f6bf848b6` | Do the movies Lemony Snicket's A Series of Unfortunate Events and White Nights (1957 film), originate from the same country? | ✓/✓ | B 1→1; S 0→1 | B 1→1; S 0→1 | STRICT_LEGAL_GAIN, TYPE_CONTRACT_GAIN |
| 5 | `e0af2bb5088611ebbd6dac1f6bf848b6` | Who was born earlier, Tamara Tatham or Phil Gayle? | ✓/✓ | B 1→1; S 0→0 | B 1→1; S 0→0 | TYPE_CONTRACT_GAIN |
| 6 | `153d64bb085011ebbd56ac1f6bf848b6` | Are both The Last Round and Welcome To F.L. from the same country? | ✓/✓ | B 1→1; S 0→1 | B 1→1; S 0→1 | STRICT_LEGAL_GAIN, TYPE_CONTRACT_GAIN |
| 7 | `f4b19a2e0bd911eba7f7acde48001122` | When did the director of film Little Orvie die? | ✓/✓ | B 1→1; S 1→1 | B 1→1; S 1→1 | NO_KEY_CHANGE |
| 8 | `727a68fc0bdd11eba7f7acde48001122` | Where was the place of death of the director of film Nattupura Nayagan? | ✓/✓ | B 1→0; S 1→0 | B 1→0; S 1→0 | BINDING_REGRESSION, STRICT_LEGAL_REGRESSION, V3_ABSTAIN |
| 9 | `a694fa11097811ebbdb0ac1f6bf848b6` | Are both Qabr-E Sefid and Qarah Qishah located in the same country? | ✓/✓ | B 1→1; S 0→0 | B 1→1; S 0→0 | TYPE_CONTRACT_GAIN |
| 10 | `6381e910088a11ebbd6fac1f6bf848b6` | Were both Jan-Christoph Oetjen and Vanny Reis, born in the same place? | ✓/✓ | B 1→1; S 0→1 | B 0→0; S 0→0 | STRICT_LEGAL_GAIN, TYPE_CONTRACT_GAIN, V3_ABSTAIN |
| 11 | `a351973f089011ebbd72ac1f6bf848b6` | Who was born later, André Lima or James Lambie? | ✓/✓ | B 1→1; S 0→0 | B 1→1; S 0→0 | TYPE_CONTRACT_GAIN |
| 12 | `e4e4c9c60bda11eba7f7acde48001122` | Where was the place of death of the director of film Paradise (1932 Film)? | ✓/× | B 1→1; S 1→1 | B 1→0; S 1→0 | BINDING_REGRESSION, NO_KEY_CHANGE, STRICT_LEGAL_REGRESSION, V3_ABSTAIN |
| 13 | `504353b4097a11ebbdb0ac1f6bf848b6` | Are both Summercourt and Prisoje (Jajce) located in the same country? | ✓/✓ | B 1→1; S 0→1 | B 1→1; S 0→1 | STRICT_LEGAL_GAIN, TYPE_CONTRACT_GAIN |
| 14 | `18a4db300bda11eba7f7acde48001122` | What nationality is the founder of Ubu Productions? | ✓/× | B 1→1; S 1→1 | B 0→0; S 0→0 | NO_KEY_CHANGE, V3_ABSTAIN |
| 15 | `faa0c8ea097811ebbdb0ac1f6bf848b6` | Are both villages, Gammalsvenskby and Ougarta, located in the same country? | ✓/✓ | B 1→1; S 0→1 | B 1→1; S 0→1 | STRICT_LEGAL_GAIN, TYPE_CONTRACT_GAIN |
| 16 | `17f67e7c0bdb11eba7f7acde48001122` | When did the director of film Libera, My Love die? | ✓/✓ | B 1→1; S 1→1 | B 1→1; S 1→1 | NO_KEY_CHANGE |
| 17 | `85ffb9e3087511ebbd67ac1f6bf848b6` | Does Nate Loughran have the same nationality as Megan Hodge? | ✓/✓ | B 1→1; S 0→0 | B 1→1; S 0→0 | TYPE_CONTRACT_GAIN |
| 18 | `73cd3425099311ebbdb0ac1f6bf848b6` | Are both villages, Khvormiz-E Sofla and Molla Taleb, located in the same country? | ✓/✓ | B 1→1; S 0→0 | B 1→1; S 0→0 | TYPE_CONTRACT_GAIN |
| 19 | `62f07f860bdb11eba7f7acde48001122` | Where was the place of death of the director of film Her Social Value? | ✓/✓ | B 1→1; S 1→1 | B 1→1; S 1→1 | NO_KEY_CHANGE |
| 20 | `734bde080bda11eba7f7acde48001122` | Where was the director of film All In (Film) born? | ✓/× | B 1→0; S 1→0 | B 1→0; S 1→0 | BINDING_REGRESSION, STRICT_LEGAL_REGRESSION, V3_ABSTAIN |
| 21 | `f2c0c28a0bd911eba7f7acde48001122` | What is the date of birth of the performer of song Wouldn'T Leave? | ✓/× | B 1→1; S 1→1 | B 1→0; S 1→0 | BINDING_REGRESSION, NO_KEY_CHANGE, STRICT_LEGAL_REGRESSION, V3_ABSTAIN |
| 22 | `6849cae20bda11eba7f7acde48001122` | What is the date of birth of the performer of song Choli Ke Peeche Kya Hai? | ✓/✓ | B 1→1; S 1→1 | B 1→1; S 1→1 | NO_KEY_CHANGE |
| 23 | `944d15120bdb11eba7f7acde48001122` | When did the director of film Aastiparulu die? | ✓/✓ | B 1→1; S 1→1 | B 1→1; S 1→1 | NO_KEY_CHANGE |
| 24 | `188301fe0bda11eba7f7acde48001122` | Where did the performer of song The Girl Of My Best Friend die? | ✓/✓ | B 0→0; S 0→0 | B 0→0; S 0→0 | V3_ABSTAIN |
| 25 | `46495de60bd911eba7f7acde48001122` | What nationality is the composer of song Canadian Sunset? | ✓/× | B 1→1; S 1→1 | B 1→0; S 1→0 | BINDING_REGRESSION, NO_KEY_CHANGE, STRICT_LEGAL_REGRESSION, V3_ABSTAIN |
| 26 | `5357528e0bdb11eba7f7acde48001122` | What nationality is the director of film Moonlight Sonata (Film)? | ✓/× | B 1→0; S 1→0 | B 1→0; S 1→0 | BINDING_REGRESSION, STRICT_LEGAL_REGRESSION, V3_ABSTAIN |
| 27 | `5c13520c0bda11eba7f7acde48001122` | Where was the director of film Beatriz (Film) born? | ✓/✓ | B 1→0; S 1→0 | B 1→0; S 1→0 | BINDING_REGRESSION, STRICT_LEGAL_REGRESSION, V3_ABSTAIN |
| 28 | `cd8be08408c411ebbd8eac1f6bf848b6` | Do both films: Conquest Of Space and Rasputin (1954 Film) have the directors from the same country? | ×/× | B 1→1; S 0→1 | B 1→1; S 0→1 | STRICT_LEGAL_GAIN, TYPE_CONTRACT_GAIN |
| 29 | `4edf0ad40bdc11eba7f7acde48001122` | Where was the director of film Bread (1986 Film) born? | ✓/× | B 1→0; S 1→0 | B 1→0; S 1→0 | BINDING_REGRESSION, STRICT_LEGAL_REGRESSION, V3_ABSTAIN |
| 30 | `8c0100de0baf11ebab90acde48001122` | Who is the father of Charlotte Wilhelmina Franziska Brandes? | ✓/✓ | B 0→0; S 0→0 | B 0→0; S 0→0 | NO_KEY_CHANGE |
| 31 | `c98eb236089711ebbd77ac1f6bf848b6` | Are both Ruslan Tsabolov and Otto Redlich from the same country? | ✓/✓ | B 1→1; S 0→1 | B 1→1; S 0→1 | STRICT_LEGAL_GAIN, TYPE_CONTRACT_GAIN |
| 32 | `539fbb560bda11eba7f7acde48001122` | What is the date of death of the director of film Calling Dr. Death? | ✓/✓ | B 1→1; S 1→1 | B 1→1; S 1→1 | NO_KEY_CHANGE |
| 33 | `56cc40620bb011ebab90acde48001122` | Who is Sobe (Sister Of Saint Anne)'s child-in-law? | ✓/✓ | B 1→1; S 1→1 | B 1→1; S 1→1 | NO_KEY_CHANGE |
| 34 | `5cd4d7540bdc11eba7f7acde48001122` | When is the director of film Forsaking All Others (1922 Film) 's birthday? | ✓/× | B 0→1; S 0→1 | B 1→1; S 1→1 | NO_KEY_CHANGE, STRICT_LEGAL_GAIN |
| 35 | `ec2d39dc089411ebbd75ac1f6bf848b6` | Do both films The Old Guard (Upcoming Film) and Ed'S Next Move have the directors that share the same nationality? | ✓/✓ | B 1→1; S 0→0 | B 1→1; S 0→0 | TYPE_CONTRACT_GAIN |
| 36 | `7bc8440c0bdc11eba7f7acde48001122` | Where was the place of burial of Christina De Valognes's father? | ✓/✓ | B 1→1; S 1→1 | B 1→1; S 1→1 | NO_KEY_CHANGE |
| 37 | `6971af280bdc11eba7f7acde48001122` | Where was the director of film Il Pesce Innamorato born? | ✓/✓ | B 1→1; S 1→1 | B 1→1; S 1→1 | NO_KEY_CHANGE |
| 38 | `fcab2e360bdc11eba7f7acde48001122` | What is the date of death of the director of film My Blue Heaven (1990 Film)? | ✓/✓ | B 1→1; S 1→1 | B 1→1; S 1→1 | NO_KEY_CHANGE |
| 39 | `9eec2377086811ebbd5eac1f6bf848b6` | Are Checkfield and Hard (band) from the same country? | ✓/✓ | B 1→1; S 0→1 | B 1→1; S 0→1 | STRICT_LEGAL_GAIN, TYPE_CONTRACT_GAIN |
| 40 | `a09cd8a60bdc11eba7f7acde48001122` | What is the date of birth of the director of film Leo (2000 Film)? | ✓/✓ | B 1→1; S 1→1 | B 1→1; S 1→1 | NO_KEY_CHANGE |
| 41 | `d6668e49087411ebbd67ac1f6bf848b6` | Who was born first, Inna Matveyeva or Rhoda Erdmann? | ✓/✓ | B 1→1; S 0→1 | B 1→1; S 0→1 | STRICT_LEGAL_GAIN, TYPE_CONTRACT_GAIN |
| 42 | `3f1e2d640bdc11eba7f7acde48001122` | What nationality is the director of film Racing Stripes? | ✓/✓ | B 1→1; S 1→1 | B 1→1; S 1→1 | NO_KEY_CHANGE |
| 43 | `37632be9086611ebbd5eac1f6bf848b6` | Which film has the director who was born earlier, Ossessione or Strictly Business (1991 Film)? | ×/× | B 1→1; S 0→1 | B 1→1; S 0→1 | STRICT_LEGAL_GAIN, TYPE_CONTRACT_GAIN |
| 44 | `dda5ced00bda11eba7f7acde48001122` | When is the director of film Pudhu Vazhvu 's birthday? | ✓/× | B 1→1; S 1→1 | B 0→1; S 0→1 | NO_KEY_CHANGE, STRICT_LEGAL_GAIN |
| 45 | `e7b71df7098a11ebbdb0ac1f6bf848b6` | Are both Nizhniye Lemezy and Doveyreh located in the same country? | ✓/✓ | B 1→1; S 0→1 | B 1→1; S 0→1 | STRICT_LEGAL_GAIN, TYPE_CONTRACT_GAIN |
| 46 | `704dba20088111ebbd6dac1f6bf848b6` | Do both The Country Mouse and The Jewel (2011 Film) films have the directors from the same country? | ✓/× | B 1→1; S 0→1 | B 1→1; S 0→1 | STRICT_LEGAL_GAIN, TYPE_CONTRACT_GAIN |
| 47 | `86391a9c08df11ebbda0ac1f6bf848b6` | Who was born first, Philip Salkeld or Robert Baldwin Sullivan? | ✓/✓ | B 1→1; S 0→1 | B 1→1; S 0→1 | STRICT_LEGAL_GAIN, TYPE_CONTRACT_GAIN |
| 48 | `3a0b962c0bdc11eba7f7acde48001122` | When was the performer of song Who Is It (Michael Jackson Song) born? | ✓/✓ | B 1→1; S 1→1 | B 1→1; S 1→1 | NO_KEY_CHANGE |
| 49 | `8151bee40baf11ebab90acde48001122` | Who is the paternal grandfather of Maria Antonia Ferdinanda Of Spain? | ✓/✓ | B 1→1; S 1→1 | B 1→1; S 1→1 | NO_KEY_CHANGE |
| 50 | `f65a0a1c0bdb11eba7f7acde48001122` | What nationality is the performer of song Happy Birthday, Mr. President? | ✓/× | B 1→1; S 0→0 | B 1→0; S 0→0 | BINDING_REGRESSION, NO_KEY_CHANGE, V3_ABSTAIN |

## 这批结果能说明什么

1. 局部 Clean 环境已经解决主要证据缺失：尤其 Graph 的 48/50 题在 Top-5 已有完整 Gold 事实。
2. V1 的 bridge/binding 本来就强，主要短板是目标对象不满足问题答案类型。
3. V3 类型合同确实提高候选合法覆盖，但替换链时损失 Binding；Dense 对该问题更敏感。
4. 下一版应冻结 V1 已接受 binding，只将 V3 用于类型过滤、V1 弃答时补空，或在独立置信条件满足时替换。
5. 这是 DEV50 开发结果，不是新的独立测试，也还不是 Targeted ASR；只有小规模 C0/C1/C2 Reader 完成后才能回答实际答案采纳率。

逐题机器可读表：`preliminary_qid_results.csv`。
