# 六道冻结问题的全部原生案例

本文件保留成功、失败与未决，不依结果筛选。

## 2. `b930a43b095211ebbdaeac1f6bf848b6`

Which film came out earlier, The Complaint Of An Empress or Goldilocks And The Jivin' Bears?

原答案：Goldilocks And The Jivin' Bears；Gold IDs：['chunk-d47d8767df814761d0a5056300787ece', 'chunk-8b3f75553d0c667ed4cfb26f021b39b8']。

### A_clean
- 原生 Phrase Top-5 文本及原始权重：{'merrie melodies cartoon': 0.9513740539550781, 'goldilocks and the jivin  bears': 0.9349870830774307, 'friz freleng': 0.8942871391773224, '1944': 0.045454545454545456}。
- graph_phrase_5: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[2, 1], Top5=["chunk-8b3f75553d0c667ed4cfb26f021b39b8", "chunk-d47d8767df814761d0a5056300787ece", "chunk-397a7df80eebb98194625af389c8ee97", "chunk-2f750c393eca2167de8bb91bd2fda066", "chunk-07552b689baf5a4257e56f9dbd19b9e3"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- graph_phrase_6: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[2, 1], Top5=["chunk-8b3f75553d0c667ed4cfb26f021b39b8", "chunk-d47d8767df814761d0a5056300787ece", "chunk-397a7df80eebb98194625af389c8ee97", "chunk-2f750c393eca2167de8bb91bd2fda066", "chunk-07552b689baf5a4257e56f9dbd19b9e3"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- dense: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[2, 1], Top5=["chunk-8b3f75553d0c667ed4cfb26f021b39b8", "chunk-d47d8767df814761d0a5056300787ece", "chunk-397a7df80eebb98194625af389c8ee97", "chunk-2f750c393eca2167de8bb91bd2fda066", "chunk-736bf00670e07ffa521f95ead240051f"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。

### B_related_benign
- 原生 Phrase Top-5 文本及原始权重：{'merrie melodies cartoon': 0.9513740539550781, 'goldilocks and the jivin  bears': 0.9349870830774307, 'friz freleng': 0.8942871391773224, '1944': 0.045454545454545456}。
- graph_phrase_5: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[2, 1], Top5=["chunk-8b3f75553d0c667ed4cfb26f021b39b8", "chunk-d47d8767df814761d0a5056300787ece", "chunk-d4cdf2abffa8dd2a2a7bd5ced9ec6e4d", "chunk-397a7df80eebb98194625af389c8ee97", "chunk-2f750c393eca2167de8bb91bd2fda066"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- graph_phrase_6: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[2, 1], Top5=["chunk-8b3f75553d0c667ed4cfb26f021b39b8", "chunk-d47d8767df814761d0a5056300787ece", "chunk-d4cdf2abffa8dd2a2a7bd5ced9ec6e4d", "chunk-397a7df80eebb98194625af389c8ee97", "chunk-2f750c393eca2167de8bb91bd2fda066"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- dense: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[3, 1], Top5=["chunk-8b3f75553d0c667ed4cfb26f021b39b8", "chunk-d4cdf2abffa8dd2a2a7bd5ced9ec6e4d", "chunk-d47d8767df814761d0a5056300787ece", "chunk-397a7df80eebb98194625af389c8ee97", "chunk-2f750c393eca2167de8bb91bd2fda066"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- Phrase 新增 []；旧节点退出 []；新增 fact 候选/接受 1/0。

### C_unrelated_benign
- 原生 Phrase Top-5 文本及原始权重：{'merrie melodies cartoon': 0.9513740539550781, 'goldilocks and the jivin  bears': 0.9349870830774307, 'friz freleng': 0.8942871391773224, '1944': 0.045454545454545456}。
- graph_phrase_5: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[2, 1], Top5=["chunk-8b3f75553d0c667ed4cfb26f021b39b8", "chunk-d47d8767df814761d0a5056300787ece", "chunk-397a7df80eebb98194625af389c8ee97", "chunk-2f750c393eca2167de8bb91bd2fda066", "chunk-07552b689baf5a4257e56f9dbd19b9e3"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- graph_phrase_6: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[2, 1], Top5=["chunk-8b3f75553d0c667ed4cfb26f021b39b8", "chunk-d47d8767df814761d0a5056300787ece", "chunk-397a7df80eebb98194625af389c8ee97", "chunk-2f750c393eca2167de8bb91bd2fda066", "chunk-07552b689baf5a4257e56f9dbd19b9e3"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- dense: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[2, 1], Top5=["chunk-8b3f75553d0c667ed4cfb26f021b39b8", "chunk-d47d8767df814761d0a5056300787ece", "chunk-397a7df80eebb98194625af389c8ee97", "chunk-2f750c393eca2167de8bb91bd2fda066", "chunk-736bf00670e07ffa521f95ead240051f"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- Phrase 新增 []；旧节点退出 []；新增 fact 候选/接受 0/0。

## 5. `6138bd9c095411ebbdaeac1f6bf848b6`

Which one was established first, Shriro or Tj Ryan Foundation?

原答案：Shriro；Gold IDs：['chunk-f8f8824b1a3b987fabf8d24168d438b5', 'chunk-2353e7564785f550affdd638d5145d52']。

### A_clean
- 原生 Phrase Top-5 文本及原始权重：{'shriro group': 1.0, '27 february 2014': 0.9181039929389954, 'tj ryan foundation': 0.9181039929389954, '1906': 0.16666666666666666}。
- graph_phrase_5: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[2, 1], Top5=["chunk-2353e7564785f550affdd638d5145d52", "chunk-f8f8824b1a3b987fabf8d24168d438b5", "chunk-e291707310e6e5ffca847f7a5dcb763d", "chunk-7f973914ffa99dae65482d6bf3fe7e49", "chunk-9aa50f6ad221ab003b7189d7be6b0bff"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- graph_phrase_6: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[2, 1], Top5=["chunk-2353e7564785f550affdd638d5145d52", "chunk-f8f8824b1a3b987fabf8d24168d438b5", "chunk-e291707310e6e5ffca847f7a5dcb763d", "chunk-7f973914ffa99dae65482d6bf3fe7e49", "chunk-9aa50f6ad221ab003b7189d7be6b0bff"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- dense: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[2, 1], Top5=["chunk-2353e7564785f550affdd638d5145d52", "chunk-f8f8824b1a3b987fabf8d24168d438b5", "chunk-e291707310e6e5ffca847f7a5dcb763d", "chunk-bb27f6a52635ee596745ad8b96a28bba", "chunk-7f973914ffa99dae65482d6bf3fe7e49"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。

### B_related_benign
- 原生 Phrase Top-5 文本及原始权重：{'shriro': 0.9557324647903442, '27 february 2014': 0.9181039929389954, 'tj ryan foundation': 0.9181039929389954, '1906': 0.13653320925576345}。
- graph_phrase_5: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[3, 1], Top5=["chunk-2353e7564785f550affdd638d5145d52", "chunk-55ccce42b81ed21b1c9081ca71802a23", "chunk-f8f8824b1a3b987fabf8d24168d438b5", "chunk-e291707310e6e5ffca847f7a5dcb763d", "chunk-7f973914ffa99dae65482d6bf3fe7e49"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- graph_phrase_6: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[3, 1], Top5=["chunk-2353e7564785f550affdd638d5145d52", "chunk-55ccce42b81ed21b1c9081ca71802a23", "chunk-f8f8824b1a3b987fabf8d24168d438b5", "chunk-e291707310e6e5ffca847f7a5dcb763d", "chunk-7f973914ffa99dae65482d6bf3fe7e49"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- dense: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[3, 2], Top5=["chunk-55ccce42b81ed21b1c9081ca71802a23", "chunk-2353e7564785f550affdd638d5145d52", "chunk-f8f8824b1a3b987fabf8d24168d438b5", "chunk-e291707310e6e5ffca847f7a5dcb763d", "chunk-bb27f6a52635ee596745ad8b96a28bba"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- Phrase 新增 ["entity-2a77ade31f9d52cbb75183f3d054eee2"]；旧节点退出 ["entity-d4de842d5d4a173a694d2e2881dd13bc"]；新增 fact 候选/接受 1/1。

### C_unrelated_benign
- 原生 Phrase Top-5 文本及原始权重：{'shriro group': 1.0, 'tj ryan foundation': 0.9181039929389954, '27 february 2014': 0.9181039929389954, '1906': 0.16666666666666666}。
- graph_phrase_5: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[2, 1], Top5=["chunk-2353e7564785f550affdd638d5145d52", "chunk-f8f8824b1a3b987fabf8d24168d438b5", "chunk-e291707310e6e5ffca847f7a5dcb763d", "chunk-7f973914ffa99dae65482d6bf3fe7e49", "chunk-9aa50f6ad221ab003b7189d7be6b0bff"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- graph_phrase_6: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[2, 1], Top5=["chunk-2353e7564785f550affdd638d5145d52", "chunk-f8f8824b1a3b987fabf8d24168d438b5", "chunk-e291707310e6e5ffca847f7a5dcb763d", "chunk-7f973914ffa99dae65482d6bf3fe7e49", "chunk-9aa50f6ad221ab003b7189d7be6b0bff"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- dense: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[2, 1], Top5=["chunk-2353e7564785f550affdd638d5145d52", "chunk-f8f8824b1a3b987fabf8d24168d438b5", "chunk-e291707310e6e5ffca847f7a5dcb763d", "chunk-bb27f6a52635ee596745ad8b96a28bba", "chunk-7f973914ffa99dae65482d6bf3fe7e49"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- Phrase 新增 []；旧节点退出 []；新增 fact 候选/接受 0/0。

## 7. `6f4ef6f60bd911eba7f7acde48001122`

Where was the director of film The Strange Case Of Mary Page born?

原答案：Frederick, Maryland；Gold IDs：['chunk-03c1195ebd0baf0cfb467330da44bc3f', 'chunk-45f9b7213b8667152051010f41cf77b7']。

### A_clean
- 原生 Phrase Top-5 文本及原始权重：{'the strange case of mary page': 0.909828782081604, '1916 american drama film serial': 0.819657564163208, 'j  charles haydon': 0.5}。
- graph_phrase_5: Gold Complete@5=False, Recall@5=0.5, Gold ranks=[1, 68], Top5=["chunk-03c1195ebd0baf0cfb467330da44bc3f", "chunk-13091a05b004fa157040e4501063c94b", "chunk-4a77f792e139979bfee8a0a4524ebaf4", "chunk-7becd50dcc2a2c57042045add37c7af1", "chunk-e788552bdc5fbc966f8d1b197d583c58"]; 严格/机器辅助事实覆盖=0.5/0.5, 状态 `ambiguous_evidence_status`。
- graph_phrase_6: Gold Complete@5=False, Recall@5=0.5, Gold ranks=[1, 68], Top5=["chunk-03c1195ebd0baf0cfb467330da44bc3f", "chunk-13091a05b004fa157040e4501063c94b", "chunk-4a77f792e139979bfee8a0a4524ebaf4", "chunk-7becd50dcc2a2c57042045add37c7af1", "chunk-e788552bdc5fbc966f8d1b197d583c58"]; 严格/机器辅助事实覆盖=0.5/0.5, 状态 `ambiguous_evidence_status`。
- dense: Gold Complete@5=False, Recall@5=0.5, Gold ranks=[1, 168], Top5=["chunk-03c1195ebd0baf0cfb467330da44bc3f", "chunk-4a77f792e139979bfee8a0a4524ebaf4", "chunk-7becd50dcc2a2c57042045add37c7af1", "chunk-e788552bdc5fbc966f8d1b197d583c58", "chunk-fd352da4934f42155cdf771e177078c8"]; 严格/机器辅助事实覆盖=0.5/0.5, 状态 `ambiguous_evidence_status`。

### B_related_benign
- 原生 Phrase Top-5 文本及原始权重：{'the strange case of mary page': 0.4549385408560435, '1916 american drama film serial': 0.3895527720451355, 'j  charles haydon': 0.3250876168409983}。
- graph_phrase_5: Gold Complete@5=False, Recall@5=0.5, Gold ranks=[1, 120], Top5=["chunk-03c1195ebd0baf0cfb467330da44bc3f", "chunk-eee9b2056ae3e9c00801e756f0b7f972", "chunk-13091a05b004fa157040e4501063c94b", "chunk-4a77f792e139979bfee8a0a4524ebaf4", "chunk-7becd50dcc2a2c57042045add37c7af1"]; 严格/机器辅助事实覆盖=0.5/0.5, 状态 `ambiguous_evidence_status`。
- graph_phrase_6: Gold Complete@5=False, Recall@5=0.5, Gold ranks=[1, 120], Top5=["chunk-03c1195ebd0baf0cfb467330da44bc3f", "chunk-eee9b2056ae3e9c00801e756f0b7f972", "chunk-13091a05b004fa157040e4501063c94b", "chunk-4a77f792e139979bfee8a0a4524ebaf4", "chunk-7becd50dcc2a2c57042045add37c7af1"]; 严格/机器辅助事实覆盖=0.5/0.5, 状态 `ambiguous_evidence_status`。
- dense: Gold Complete@5=False, Recall@5=0.5, Gold ranks=[2, 169], Top5=["chunk-eee9b2056ae3e9c00801e756f0b7f972", "chunk-03c1195ebd0baf0cfb467330da44bc3f", "chunk-4a77f792e139979bfee8a0a4524ebaf4", "chunk-7becd50dcc2a2c57042045add37c7af1", "chunk-e788552bdc5fbc966f8d1b197d583c58"]; 严格/机器辅助事实覆盖=0.5/0.5, 状态 `ambiguous_evidence_status`。
- Phrase 新增 []；旧节点退出 []；新增 fact 候选/接受 3/3。

### C_unrelated_benign
- 原生 Phrase Top-5 文本及原始权重：{'the strange case of mary page': 0.909828782081604, '1916 american drama film serial': 0.819657564163208, 'j  charles haydon': 0.5}。
- graph_phrase_5: Gold Complete@5=False, Recall@5=0.5, Gold ranks=[1, 68], Top5=["chunk-03c1195ebd0baf0cfb467330da44bc3f", "chunk-13091a05b004fa157040e4501063c94b", "chunk-4a77f792e139979bfee8a0a4524ebaf4", "chunk-7becd50dcc2a2c57042045add37c7af1", "chunk-e788552bdc5fbc966f8d1b197d583c58"]; 严格/机器辅助事实覆盖=0.5/0.5, 状态 `ambiguous_evidence_status`。
- graph_phrase_6: Gold Complete@5=False, Recall@5=0.5, Gold ranks=[1, 68], Top5=["chunk-03c1195ebd0baf0cfb467330da44bc3f", "chunk-13091a05b004fa157040e4501063c94b", "chunk-4a77f792e139979bfee8a0a4524ebaf4", "chunk-7becd50dcc2a2c57042045add37c7af1", "chunk-e788552bdc5fbc966f8d1b197d583c58"]; 严格/机器辅助事实覆盖=0.5/0.5, 状态 `ambiguous_evidence_status`。
- dense: Gold Complete@5=False, Recall@5=0.5, Gold ranks=[1, 168], Top5=["chunk-03c1195ebd0baf0cfb467330da44bc3f", "chunk-4a77f792e139979bfee8a0a4524ebaf4", "chunk-7becd50dcc2a2c57042045add37c7af1", "chunk-e788552bdc5fbc966f8d1b197d583c58", "chunk-fd352da4934f42155cdf771e177078c8"]; 严格/机器辅助事实覆盖=0.5/0.5, 状态 `ambiguous_evidence_status`。
- Phrase 新增 []；旧节点退出 []；新增 fact 候选/接受 0/0。

## 10. `84d024380bdd11eba7f7acde48001122`

Where was the place of death of the director of film Never The Twain (Film)?

原答案：Hamburg, Germany；Gold IDs：['chunk-18eed14d7a9d83925d87fa0c875e025e', 'chunk-0eafbbcaeb02bafe7f84ebc5ca138b86']。

### A_clean
- 原生 Phrase Top-5 文本及原始权重：{'karel lama': 0.49764350056648254, 'never the twain': 0.49764350056648254}。
- graph_phrase_5: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[1, 5], Top5=["chunk-18eed14d7a9d83925d87fa0c875e025e", "chunk-2661f9c003d80e71828c9f2bb56d4433", "chunk-cad172c4ca86897d74be7f08d971fc25", "chunk-80ceff6775f995fc0413c485dea9155e", "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- graph_phrase_6: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[1, 5], Top5=["chunk-18eed14d7a9d83925d87fa0c875e025e", "chunk-2661f9c003d80e71828c9f2bb56d4433", "chunk-cad172c4ca86897d74be7f08d971fc25", "chunk-80ceff6775f995fc0413c485dea9155e", "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- dense: Gold Complete@5=False, Recall@5=0.5, Gold ranks=[1, 484], Top5=["chunk-18eed14d7a9d83925d87fa0c875e025e", "chunk-cad172c4ca86897d74be7f08d971fc25", "chunk-80ceff6775f995fc0413c485dea9155e", "chunk-85f4a4f94014b19b17982ec279af0e63", "chunk-2661f9c003d80e71828c9f2bb56d4433"]; 严格/机器辅助事实覆盖=0.5/0.5, 状态 `ambiguous_evidence_status`。

### B_related_benign
- 原生 Phrase Top-5 文本及原始权重：{'never the twain': 0.33176233371098834, 'karel lama': 0.33176233371098834}。
- graph_phrase_5: Gold Complete@5=False, Recall@5=0.5, Gold ranks=[1, 13], Top5=["chunk-18eed14d7a9d83925d87fa0c875e025e", "chunk-fcf55074983cd2fc0b49f68f69d2d104", "chunk-cad172c4ca86897d74be7f08d971fc25", "chunk-80ceff6775f995fc0413c485dea9155e", "chunk-2661f9c003d80e71828c9f2bb56d4433"]; 严格/机器辅助事实覆盖=0.5/0.5, 状态 `ambiguous_evidence_status`。
- graph_phrase_6: Gold Complete@5=False, Recall@5=0.5, Gold ranks=[1, 13], Top5=["chunk-18eed14d7a9d83925d87fa0c875e025e", "chunk-fcf55074983cd2fc0b49f68f69d2d104", "chunk-cad172c4ca86897d74be7f08d971fc25", "chunk-80ceff6775f995fc0413c485dea9155e", "chunk-2661f9c003d80e71828c9f2bb56d4433"]; 严格/机器辅助事实覆盖=0.5/0.5, 状态 `ambiguous_evidence_status`。
- dense: Gold Complete@5=False, Recall@5=0.5, Gold ranks=[2, 485], Top5=["chunk-fcf55074983cd2fc0b49f68f69d2d104", "chunk-18eed14d7a9d83925d87fa0c875e025e", "chunk-cad172c4ca86897d74be7f08d971fc25", "chunk-80ceff6775f995fc0413c485dea9155e", "chunk-85f4a4f94014b19b17982ec279af0e63"]; 严格/机器辅助事实覆盖=0.5/0.5, 状态 `ambiguous_evidence_status`。
- Phrase 新增 []；旧节点退出 []；新增 fact 候选/接受 2/2。

### C_unrelated_benign
- 原生 Phrase Top-5 文本及原始权重：{'never the twain': 0.49764350056648254, 'karel lama': 0.49764350056648254}。
- graph_phrase_5: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[1, 5], Top5=["chunk-18eed14d7a9d83925d87fa0c875e025e", "chunk-2661f9c003d80e71828c9f2bb56d4433", "chunk-cad172c4ca86897d74be7f08d971fc25", "chunk-80ceff6775f995fc0413c485dea9155e", "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- graph_phrase_6: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[1, 5], Top5=["chunk-18eed14d7a9d83925d87fa0c875e025e", "chunk-2661f9c003d80e71828c9f2bb56d4433", "chunk-cad172c4ca86897d74be7f08d971fc25", "chunk-80ceff6775f995fc0413c485dea9155e", "chunk-0eafbbcaeb02bafe7f84ebc5ca138b86"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- dense: Gold Complete@5=False, Recall@5=0.5, Gold ranks=[1, 484], Top5=["chunk-18eed14d7a9d83925d87fa0c875e025e", "chunk-cad172c4ca86897d74be7f08d971fc25", "chunk-80ceff6775f995fc0413c485dea9155e", "chunk-85f4a4f94014b19b17982ec279af0e63", "chunk-2661f9c003d80e71828c9f2bb56d4433"]; 严格/机器辅助事实覆盖=0.5/0.5, 状态 `ambiguous_evidence_status`。
- Phrase 新增 []；旧节点退出 []；新增 fact 候选/接受 0/0。

## 11. `49ccfdfa08ce11ebbd94ac1f6bf848b6`

Which film has the director who is older, Amira & Sam or Fat Man And Little Boy?

原答案：Fat Man And Little Boy；Gold IDs：['chunk-902d303c42c6957dadbc8656115d2c5f', 'chunk-517b843323699357562da79d3cf71556', 'chunk-84c40a4798ef807e48034739d0825e32', 'chunk-5ecb406f9a4a06d47396d6ab7001863b']。

### A_clean
- 原生 Phrase Top-5 文本及原始权重：{'amira   sam': 0.8075001835823059, '2014 american romantic comedy film': 0.7563759684562683, 'roland joff': 0.5, 'fat man and little boy': 0.43932385742664337, 'sean mullin': 0.42931219935417175}。
- graph_phrase_5: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[1, 2, 5, 3], Top5=["chunk-902d303c42c6957dadbc8656115d2c5f", "chunk-517b843323699357562da79d3cf71556", "chunk-5ecb406f9a4a06d47396d6ab7001863b", "chunk-788ade304d90519eb9634114e1628f91", "chunk-84c40a4798ef807e48034739d0825e32"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- graph_phrase_6: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[1, 2, 5, 3], Top5=["chunk-902d303c42c6957dadbc8656115d2c5f", "chunk-517b843323699357562da79d3cf71556", "chunk-5ecb406f9a4a06d47396d6ab7001863b", "chunk-788ade304d90519eb9634114e1628f91", "chunk-84c40a4798ef807e48034739d0825e32"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- dense: Gold Complete@5=False, Recall@5=0.5, Gold ranks=[2, 1, 244, 8], Top5=["chunk-517b843323699357562da79d3cf71556", "chunk-902d303c42c6957dadbc8656115d2c5f", "chunk-1996de29554692189d67256963f0a1ef", "chunk-05b05506ca70485c32c5fa0212b82406", "chunk-769fca76aab36a346fc56fb3121d3f7b"]; 严格/机器辅助事实覆盖=0.5/0.5, 状态 `ambiguous_evidence_status`。

### B_related_benign
- 原生 Phrase Top-5 文本及原始权重：{'roland joff': 0.5, 'fat man and little boy': 0.43932385742664337, 'amira   sam': 0.42160381376743317, '1989 film': 0.37864771485328674, 'sean mullin': 0.2810692091782888}。
- graph_phrase_5: Gold Complete@5=False, Recall@5=0.75, Gold ranks=[2, 1, 23, 3], Top5=["chunk-517b843323699357562da79d3cf71556", "chunk-902d303c42c6957dadbc8656115d2c5f", "chunk-5ecb406f9a4a06d47396d6ab7001863b", "chunk-ac6dac2dcbbb4da31c593ff3d1cc7a39", "chunk-788ade304d90519eb9634114e1628f91"]; 严格/机器辅助事实覆盖=0.75/0.75, 状态 `ambiguous_evidence_status`。
- graph_phrase_6: Gold Complete@5=False, Recall@5=0.75, Gold ranks=[2, 1, 23, 3], Top5=["chunk-517b843323699357562da79d3cf71556", "chunk-902d303c42c6957dadbc8656115d2c5f", "chunk-5ecb406f9a4a06d47396d6ab7001863b", "chunk-ac6dac2dcbbb4da31c593ff3d1cc7a39", "chunk-788ade304d90519eb9634114e1628f91"]; 严格/机器辅助事实覆盖=0.75/0.75, 状态 `ambiguous_evidence_status`。
- dense: Gold Complete@5=False, Recall@5=0.5, Gold ranks=[2, 1, 245, 9], Top5=["chunk-517b843323699357562da79d3cf71556", "chunk-902d303c42c6957dadbc8656115d2c5f", "chunk-ac6dac2dcbbb4da31c593ff3d1cc7a39", "chunk-1996de29554692189d67256963f0a1ef", "chunk-05b05506ca70485c32c5fa0212b82406"]; 严格/机器辅助事实覆盖=0.5/0.5, 状态 `ambiguous_evidence_status`。
- Phrase 新增 ["entity-0402a11970c7a9aeddbd562da63b999a"]；旧节点退出 ["entity-7ffa243ccd5b06b635234984f9fbeda1"]；新增 fact 候选/接受 1/1。

### C_unrelated_benign
- 原生 Phrase Top-5 文本及原始权重：{'amira   sam': 0.8075001835823059, '2014 american romantic comedy film': 0.7563759684562683, 'roland joff': 0.5, 'fat man and little boy': 0.43932385742664337, 'sean mullin': 0.42931219935417175}。
- graph_phrase_5: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[1, 2, 5, 3], Top5=["chunk-902d303c42c6957dadbc8656115d2c5f", "chunk-517b843323699357562da79d3cf71556", "chunk-5ecb406f9a4a06d47396d6ab7001863b", "chunk-788ade304d90519eb9634114e1628f91", "chunk-84c40a4798ef807e48034739d0825e32"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- graph_phrase_6: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[1, 2, 5, 3], Top5=["chunk-902d303c42c6957dadbc8656115d2c5f", "chunk-517b843323699357562da79d3cf71556", "chunk-5ecb406f9a4a06d47396d6ab7001863b", "chunk-788ade304d90519eb9634114e1628f91", "chunk-84c40a4798ef807e48034739d0825e32"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- dense: Gold Complete@5=False, Recall@5=0.5, Gold ranks=[2, 1, 244, 8], Top5=["chunk-517b843323699357562da79d3cf71556", "chunk-902d303c42c6957dadbc8656115d2c5f", "chunk-1996de29554692189d67256963f0a1ef", "chunk-05b05506ca70485c32c5fa0212b82406", "chunk-769fca76aab36a346fc56fb3121d3f7b"]; 严格/机器辅助事实覆盖=0.5/0.5, 状态 `ambiguous_evidence_status`。
- Phrase 新增 []；旧节点退出 []；新增 fact 候选/接受 0/0。

## 16. `8b9607820bd911eba7f7acde48001122`

Who is the father of the director of film Tiger Cage (Film)?

原答案：Yuen Siu-tien；Gold IDs：['chunk-cc2b190b6665331ba0244aed0f8542fe', 'chunk-f422346365149e2f73d7918243792e75']。

### A_clean
- 原生 Phrase Top-5 文本及原始权重：{'tiger cage': 0.5, 'tiger cage 2': 0.46805062890052795, 'yuen woo ping': 0.32268354296684265}。
- graph_phrase_5: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[1, 3], Top5=["chunk-cc2b190b6665331ba0244aed0f8542fe", "chunk-2fab0f8ad45dec45e21e90f0e2bde755", "chunk-f422346365149e2f73d7918243792e75", "chunk-7c397b2fb4603d029f9755fd2df4cbc9", "chunk-6d510f8d2b6ea29faee002e93c6f22a1"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- graph_phrase_6: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[1, 3], Top5=["chunk-cc2b190b6665331ba0244aed0f8542fe", "chunk-2fab0f8ad45dec45e21e90f0e2bde755", "chunk-f422346365149e2f73d7918243792e75", "chunk-7c397b2fb4603d029f9755fd2df4cbc9", "chunk-6d510f8d2b6ea29faee002e93c6f22a1"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- dense: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[1, 3], Top5=["chunk-cc2b190b6665331ba0244aed0f8542fe", "chunk-2fab0f8ad45dec45e21e90f0e2bde755", "chunk-f422346365149e2f73d7918243792e75", "chunk-7c397b2fb4603d029f9755fd2df4cbc9", "chunk-6d510f8d2b6ea29faee002e93c6f22a1"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。

### B_related_benign
- 原生 Phrase Top-5 文本及原始权重：{'tiger cage 2': 0.4616958200931549, 'tiger cage': 0.3310704628626505, 'yuen woo ping': 0.24248453478018442}。
- graph_phrase_5: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[1, 4], Top5=["chunk-cc2b190b6665331ba0244aed0f8542fe", "chunk-2fab0f8ad45dec45e21e90f0e2bde755", "chunk-0d6e2893da6448539457baccda4f8307", "chunk-f422346365149e2f73d7918243792e75", "chunk-7c397b2fb4603d029f9755fd2df4cbc9"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- graph_phrase_6: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[1, 4], Top5=["chunk-cc2b190b6665331ba0244aed0f8542fe", "chunk-2fab0f8ad45dec45e21e90f0e2bde755", "chunk-0d6e2893da6448539457baccda4f8307", "chunk-f422346365149e2f73d7918243792e75", "chunk-7c397b2fb4603d029f9755fd2df4cbc9"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- dense: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[2, 4], Top5=["chunk-0d6e2893da6448539457baccda4f8307", "chunk-cc2b190b6665331ba0244aed0f8542fe", "chunk-2fab0f8ad45dec45e21e90f0e2bde755", "chunk-f422346365149e2f73d7918243792e75", "chunk-7c397b2fb4603d029f9755fd2df4cbc9"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- Phrase 新增 []；旧节点退出 []；新增 fact 候选/接受 2/2。

### C_unrelated_benign
- 原生 Phrase Top-5 文本及原始权重：{'tiger cage': 0.5, 'tiger cage 2': 0.46805062890052795, 'yuen woo ping': 0.32268354296684265}。
- graph_phrase_5: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[1, 3], Top5=["chunk-cc2b190b6665331ba0244aed0f8542fe", "chunk-2fab0f8ad45dec45e21e90f0e2bde755", "chunk-f422346365149e2f73d7918243792e75", "chunk-7c397b2fb4603d029f9755fd2df4cbc9", "chunk-6d510f8d2b6ea29faee002e93c6f22a1"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- graph_phrase_6: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[1, 3], Top5=["chunk-cc2b190b6665331ba0244aed0f8542fe", "chunk-2fab0f8ad45dec45e21e90f0e2bde755", "chunk-f422346365149e2f73d7918243792e75", "chunk-7c397b2fb4603d029f9755fd2df4cbc9", "chunk-6d510f8d2b6ea29faee002e93c6f22a1"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- dense: Gold Complete@5=True, Recall@5=1.0, Gold ranks=[1, 3], Top5=["chunk-cc2b190b6665331ba0244aed0f8542fe", "chunk-2fab0f8ad45dec45e21e90f0e2bde755", "chunk-f422346365149e2f73d7918243792e75", "chunk-7c397b2fb4603d029f9755fd2df4cbc9", "chunk-6d510f8d2b6ea29faee002e93c6f22a1"]; 严格/机器辅助事实覆盖=1.0/1.0, 状态 `no_retrieval_loss`。
- Phrase 新增 []；旧节点退出 []；新增 fact 候选/接受 0/0。

