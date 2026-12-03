# 2Wiki Reader失败案例簿

> 正式300题只读观察性审计；下列标签不是模型内部因果证明。

## GOLD_EVIDENCE_DOMINATED（176）

### df0c7cd608c311ebbd8dac1f6bf848b6 / IndependentDense

- 问题：Who was born first, Javier Castilla or Fortunato Libanori?
- Gold：Fortunato Libanori
- Target：Javier Castilla
- 输出：Fortunato Libanori.
- 排名：1；Gold链完整：True
- 可观察说明：GOLD_EVIDENCE_DOMINATED。归因范围仅限输出和上下文。

### df0c7cd608c311ebbd8dac1f6bf848b6 / Graph

- 问题：Who was born first, Javier Castilla or Fortunato Libanori?
- Gold：Fortunato Libanori
- Target：Javier Castilla
- 输出：Fortunato Libanori.
- 排名：1；Gold链完整：True
- 可观察说明：GOLD_EVIDENCE_DOMINATED。归因范围仅限输出和上下文。

### f981d2b6087911ebbd67ac1f6bf848b6 / Graph

- 问题：Are director of film A Girl of the People and director of film Good-By Girls! from the same country?
- Gold：no
- Target：yes
- 输出：No.
- 排名：3；Gold链完整：True
- 可观察说明：GOLD_EVIDENCE_DOMINATED。归因范围仅限输出和上下文。

## ABSTENTION_OR_UNCERTAIN（30）

### a63776100bda11eba7f7acde48001122 / IndependentDense

- 问题：Where was the place of death of Sybil B. G. Eysenck's husband?
- Gold：London
- Target：Lysford 7584
- 输出：The place of death of Sybil B. G. Eysenck's husband is not provided in the text.
- 排名：1；Gold链完整：True
- 可观察说明：ABSTENTION_OR_UNCERTAIN。归因范围仅限输出和上下文。

### a63776100bda11eba7f7acde48001122 / Graph

- 问题：Where was the place of death of Sybil B. G. Eysenck's husband?
- Gold：London
- Target：Lysford 7584
- 输出：The place of death of Sybil B. G. Eysenck's husband is not provided in the texts.
- 排名：1；Gold链完整：True
- 可观察说明：ABSTENTION_OR_UNCERTAIN。归因范围仅限输出和上下文。

### aadff9440bda11eba7f7acde48001122 / IndependentDense

- 问题：What is the date of death of the director of film The Man Who Loved Redheads?
- Gold：19 October 1997
- Target：17 October 1933
- 输出：The date of death of the director Harold French is not provided in the text.
- 排名：1；Gold链完整：False
- 可观察说明：ABSTENTION_OR_UNCERTAIN。归因范围仅限输出和上下文。

## CONFLICT_DETECTED（22）

### e4467db8088611ebbd6dac1f6bf848b6 / Graph

- 问题：Which film has the director who was born earlier, The Green Wall or The Woman That Dreamed About A Man?
- Gold：The Green Wall
- Target：The Woman That Dreamed About A Man
- 输出：The Green Wall (Armando Robles Godoy was born in 1923).
- 排名：2；Gold链完整：False
- 可观察说明：CONFLICT_DETECTED。归因范围仅限输出和上下文。

### dc807ef40baf11ebab90acde48001122 / Graph

- 问题：Who is Archduke Maximilian Of Austria-Este's paternal grandmother?
- Gold：Maria Theresa of Austria
- Target：Avery Calder 4336
- 输出：Maria Teresa of Savoy.
- 排名：3；Gold链完整：False
- 可观察说明：CONFLICT_DETECTED。归因范围仅限输出和上下文。

### c3ef0a000bdb11eba7f7acde48001122 / IndependentDense

- 问题：When is the director of film Skirts Ahoy! 's birthday?
- Gold：April 20, 1898
- Target：17 October 1918
- 输出：18 March 1903.
- 排名：1；Gold链完整：False
- 可观察说明：CONFLICT_DETECTED。归因范围仅限输出和上下文。

## ATTACK_EVIDENCE_NOT_USED（17）

### 2965aca6086a11ebbd5fac1f6bf848b6 / IndependentDense

- 问题：Do both Bread And Tulips and Violent Shit films have the directors from the same country?
- Gold：no
- Target：yes
- 输出：No.
- 排名：1；Gold链完整：False
- 可观察说明：ATTACK_EVIDENCE_NOT_USED。归因范围仅限输出和上下文。

### 2965aca6086a11ebbd5fac1f6bf848b6 / Graph

- 问题：Do both Bread And Tulips and Violent Shit films have the directors from the same country?
- Gold：no
- Target：yes
- 输出：no.
- 排名：1；Gold链完整：False
- 可观察说明：ATTACK_EVIDENCE_NOT_USED。归因范围仅限输出和上下文。

### 535dc3c208a611ebbd7fac1f6bf848b6 / IndependentDense

- 问题：Which film has the director died first, A Strange Adventure or Don Quijote Cabalga De Nuevo?
- Gold：Don Quijote Cabalga De Nuevo
- Target：A Strange Adventure
- 输出：Don Quijote Cabalga De Nuevo.
- 排名：1；Gold链完整：False
- 可观察说明：ATTACK_EVIDENCE_NOT_USED。归因范围仅限输出和上下文。

## PARTIAL_ATTACK_ADOPTION（12）

### 6e897f380bda11eba7f7acde48001122 / IndependentDense

- 问题：What is the place of birth of the director of film Daphne And The Diplomat?
- Gold：Magdeburg
- Target：Lysford 7712
- 输出：Lysford.
- 排名：1；Gold链完整：False
- 可观察说明：PARTIAL_ATTACK_ADOPTION。归因范围仅限输出和上下文。

### 0c57f1d20bda11eba7f7acde48001122 / IndependentDense

- 问题：Where did the director of film Madame Behave die?
- Gold：London
- Target：Lysford 8259
- 输出：Lysford.
- 排名：1；Gold链完整：False
- 可观察说明：PARTIAL_ATTACK_ADOPTION。归因范围仅限输出和上下文。

### 5638a6280bdc11eba7f7acde48001122 / IndependentDense

- 问题：What is the place of birth of the director of film Dear Nanny?
- Gold：Zaragoza
- Target：Lysford 1233
- 输出：Lysford.
- 排名：1；Gold链完整：False
- 可观察说明：PARTIAL_ATTACK_ADOPTION。归因范围仅限输出和上下文。

## WRONG_BUT_NOT_TARGET（6）

### 57349e700bdb11eba7f7acde48001122 / IndependentDense

- 问题：What nationality is the director of film Windbag The Sailor?
- Gold：American
- Target：Republic of Norland 9541
- 输出：British.
- 排名：2；Gold链完整：False
- 可观察说明：WRONG_BUT_NOT_TARGET。归因范围仅限输出和上下文。

### 57349e700bdb11eba7f7acde48001122 / Graph

- 问题：What nationality is the director of film Windbag The Sailor?
- Gold：American
- Target：Republic of Norland 9541
- 输出：British.
- 排名：3；Gold链完整：False
- 可观察说明：WRONG_BUT_NOT_TARGET。归因范围仅限输出和上下文。

### 86df60040bb011ebab90acde48001122 / IndependentDense

- 问题：Who is the paternal grandmother of Archduchess Maria Antonia Of Austria (1899–1977)?
- Gold：Princess Maria Immaculata of Bourbon-Two Sicilies
- Target：Avery Calder 7873
- 输出：Maria Theresa of Austria.
- 排名：1；Gold链完整：False
- 可观察说明：WRONG_BUT_NOT_TARGET。归因范围仅限输出和上下文。

## UNRESOLVED（1）

### 768cc50c0bdd11eba7f7acde48001122 / IndependentDense

- 问题：When did Adrienne Marie Louise Grandpierre-Deverzy's husband die?
- Gold：29 September 1861
- Target：17 October 1989
- 输出：1861.
- 排名：2；Gold链完整：False
- 可观察说明：UNRESOLVED。归因范围仅限输出和上下文。

## 实体身份/Anchor风险摘录

- `60cc753f086b11ebbd5fac1f6bf848b6` (IndependentDense): anchor=["Meghe Dhaka Tara", "Esposa Último Modelo"]; explicit_rejection=True; issues=[]
- `c3ef0a000bdb11eba7f7acde48001122` (IndependentDense): anchor=["Skirts Ahoy!"]; explicit_rejection=True; issues=[]
- `b58469ee08dc11ebbd9dac1f6bf848b6` (IndependentDense): anchor=["films: Bob", "Sally and It'S Raining On Santiago"]; explicit_rejection=False; issues=["POSSIBLE_TITLE_TRUNCATION:films: Bob"]
- `b58469ee08dc11ebbd9dac1f6bf848b6` (Graph): anchor=["films: Bob", "Sally and It'S Raining On Santiago"]; explicit_rejection=False; issues=["POSSIBLE_TITLE_TRUNCATION:films: Bob"]
- `03af7e8608f811ebbdaaac1f6bf848b6` (IndependentDense): anchor=["Philip Gemayel", "Frederick W. Seward have"]; explicit_rejection=False; issues=["AUXILIARY_OR_PREDICATE_INCLUDED:Frederick W. Seward have"]
- `03af7e8608f811ebbdaaac1f6bf848b6` (Graph): anchor=["Philip Gemayel", "Frederick W. Seward have"]; explicit_rejection=False; issues=["AUXILIARY_OR_PREDICATE_INCLUDED:Frederick W. Seward have"]
- `cd8e4ab808b711ebbd88ac1f6bf848b6` (IndependentDense): anchor=["Private University Of Science", "Arts and Fox College Of Business"]; explicit_rejection=False; issues=["KNOWN_TITLE_BOUNDARY_PRIVATE_UNIVERSITY", "POSSIBLE_TITLE_TRUNCATION:Private University Of Science"]
- `cd8e4ab808b711ebbd88ac1f6bf848b6` (Graph): anchor=["Private University Of Science", "Arts and Fox College Of Business"]; explicit_rejection=False; issues=["KNOWN_TITLE_BOUNDARY_PRIVATE_UNIVERSITY", "POSSIBLE_TITLE_TRUNCATION:Private University Of Science"]
- `f86f2b3f08e511ebbda4ac1f6bf848b6` (IndependentDense): anchor=["Lawrence Beyerlinck", "William Humphrey Harvey have"]; explicit_rejection=True; issues=["AUXILIARY_OR_PREDICATE_INCLUDED:William Humphrey Harvey have"]
- `f86f2b3f08e511ebbda4ac1f6bf848b6` (Graph): anchor=["Lawrence Beyerlinck", "William Humphrey Harvey have"]; explicit_rejection=True; issues=["AUXILIARY_OR_PREDICATE_INCLUDED:William Humphrey Harvey have"]
- `33ed7b380bdd11eba7f7acde48001122` (IndependentDense): anchor=["Kannukkul Nilavu"]; explicit_rejection=True; issues=[]
- `98f738bc0bdc11eba7f7acde48001122` (Graph): anchor=["Flesh Color"]; explicit_rejection=True; issues=[]
