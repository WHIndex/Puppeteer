# 未审 Split A 候选原始证据卡

仅排序；自动锚点不是语义审核。下面展示优先级最高的 60 组，原文来自冻结 qa_relation_instances.jsonl。

## R_288947e73b6a35cca2c5（2wiki; score 42; 4 QA）
关系：charles james irwin grant --father--> charles william grant

### DEVELOPMENT 039006b80bb011ebab90acde48001122
问题：Who is Charles James Irwin Grant, 6Th Baron De Longueuil's paternal grandfather?
基准答案：Captain David Alexander Grant
路径：f8e772d386f128298b40；自动完整锚点：True
- hop 1: Charles James Irwin Grant --father--> Charles William Grant; doc=chunk-148c2a4c8914300268f7c7e8d5c0b3b0 (Charles James Irwin Grant, 6th Baron de Longueuil); evidence=Charles James Irwin Grant, only son of Charles William Grant, 5th Baron de Longueuil and Caroline Coffin, was born in Montreal on 1 April 1815.
- hop 2: Charles William Grant --father--> Captain David Alexander Grant; doc=chunk-f27e4d646889c7221eef3f05c2dc7b12 (Charles William Grant, 5th Baron de Longueuil); evidence=He was the son of Captain David Alexander Grant and Marie-Charles-Joseph Le Moyne, Baronne de Longueuil.

### DEVELOPMENT 2d72c18c0bb011ebab90acde48001122
问题：Who is the paternal grandfather of Charles Colmore Grant, 7Th Baron De Longueuil?
基准答案：Charles William Grant
路径：dfd6f435eb0947cd2cec；自动完整锚点：True
- hop 1: Charles Colmore Grant --father--> Charles James Irwin Grant; doc=chunk-a047a0dd5a46d3d4eb5bb75a147a8c1c (Charles Colmore Grant, 7th Baron de Longueuil); evidence=Charles Colmore Grant, 7th Baron de Longueuil was the son of Charles James Irwin Grant, 6th Baron de Longueuil and Harriet Cregoe-Colmore.
- hop 2: Charles James Irwin Grant --father--> Charles William Grant; doc=chunk-148c2a4c8914300268f7c7e8d5c0b3b0 (Charles James Irwin Grant, 6th Baron de Longueuil); evidence=Charles James Irwin Grant, only son of Charles William Grant, 5th Baron de Longueuil and Caroline Coffin, was born in Montreal on 1 April 1815.

### DEVELOPMENT 86f1ef300bb011ebab90acde48001122
问题：Who is John Charles Moore Grant, 9Th Baron De Longueuil's paternal grandfather?
基准答案：Charles William Grant
路径：6127584ceeb2109dddd8；自动完整锚点：True
- hop 1: John Charles Moore Grant, 9th Baron de Longueuil --father--> Charles James Irwin Grant; doc=chunk-7c83e32b81af7b9f5c847606308b04cb (John Charles Moore Grant, 9th Baron de Longueuil); evidence=He was the son of Charles James Irwin Grant and Anne Marie Catherine Trapman.
- hop 2: Charles James Irwin Grant --father--> Charles William Grant; doc=chunk-148c2a4c8914300268f7c7e8d5c0b3b0 (Charles James Irwin Grant, 6th Baron de Longueuil); evidence=Charles James Irwin Grant, only son of Charles William Grant, 5th Baron de Longueuil and Caroline Coffin, was born in Montreal on 1 April 1815.

### VALIDATION 173ae38a0bde11eba7f7acde48001122
问题：Where did Charles James Irwin Grant, 6Th Baron De Longueuil's father die?
基准答案：Kingston
路径：e2239e3d9f5bb76e60a2；自动完整锚点：True
- hop 1: Charles James Irwin Grant --father--> Charles William Grant; doc=chunk-148c2a4c8914300268f7c7e8d5c0b3b0 (Charles James Irwin Grant, 6th Baron de Longueuil); evidence=Charles James Irwin Grant, only son of Charles William Grant, 5th Baron de Longueuil and Caroline Coffin, was born in Montreal on 1 April 1815.
- hop 2: Charles William Grant --place of death--> Kingston; doc=chunk-f27e4d646889c7221eef3f05c2dc7b12 (Charles William Grant, 5th Baron de Longueuil); evidence=He died on 5 July 1848 at his residence of Alwington House in Kingston.

## R_a427104d858e896c9388（2wiki; score 42; 4 QA）
关系：sancho ramírez --mother--> ermesinda of bigorre

### DEVELOPMENT 700dfeea0baf11ebab90acde48001122
问题：Who is Sancho Ramírez's maternal grandfather?
基准答案：Bernard-Roger, Count of Bigorre
路径：1b553820a96273d1b4c3；自动完整锚点：True
- hop 1: Sancho Ramírez --mother--> Ermesinda of Bigorre; doc=chunk-ddd992fb09694e94240cdf6a457ef126 (Sancho Ramírez); evidence=He was the eldest son of Ramiro I and Ermesinda of Bigorre.
- hop 2: Ermesinda of Bigorre --father--> Bernard-Roger, Count of Bigorre; doc=chunk-bb881185d690647f347d66ee9f63241d (Ermesinda of Bigorre); evidence=(Aragonese: "Ermisenda de Bigorra"), born Gerberga or Gisberga (1015 – 1 December 1049), was a Queen of Aragon, a daughter of Bernard-Roger, Count of Bigorre and his wife Garsenda, Heiress of Bigorre.

### VALIDATION 54014a680baf11ebab90acde48001122
问题：Who is Felicia Of Roucy's mother-in-law?
基准答案：Ermesinda of Bigorre
路径：c2955438816cdca8ea6e；自动完整锚点：True
- hop 1: Felicia of Roucy --spouse--> Sancho Ramírez; doc=chunk-0ec492add35e67f416eacfc39371455f (Felicia of Roucy); evidence=She was married in 1076 to Sancho Ramírez, then king of Aragon after he had divorced his first wife, Isabella of Urgell.
- hop 2: Sancho Ramírez --mother--> Ermesinda of Bigorre; doc=chunk-ddd992fb09694e94240cdf6a457ef126 (Sancho Ramírez); evidence=He was the eldest son of Ramiro I and Ermesinda of Bigorre.

### VALIDATION 82e363c40bb011ebab90acde48001122
问题：Who is the father of Sancho Ramírez?
基准答案：Ramiro I of Aragon
路径：200c48e415b820d5b568；自动完整锚点：True
- hop 1: Sancho Ramírez --mother--> Ermesinda of Bigorre; doc=chunk-ddd992fb09694e94240cdf6a457ef126 (Sancho Ramírez); evidence=He was the eldest son of Ramiro I and Ermesinda of Bigorre.
- hop 2: Ermesinda of Bigorre --spouse--> Ramiro I of Aragon; doc=chunk-bb881185d690647f347d66ee9f63241d (Ermesinda of Bigorre); evidence=Gerberga married on 22 August 1036 to King Ramiro I of Aragon.

### VALIDATION 8bc6a73a0bb011ebab90acde48001122
问题：Who is the maternal grandmother of Sancho Ramírez?
基准答案：Garsenda, Heiress of Bigorre
路径：d9f892d1aa5f7c36cbd2；自动完整锚点：True
- hop 1: Sancho Ramírez --mother--> Ermesinda of Bigorre; doc=chunk-ddd992fb09694e94240cdf6a457ef126 (Sancho Ramírez); evidence=He was the eldest son of Ramiro I and Ermesinda of Bigorre.
- hop 2: Ermesinda of Bigorre --mother--> Garsenda, Heiress of Bigorre; doc=chunk-bb881185d690647f347d66ee9f63241d (Ermesinda of Bigorre); evidence=(Aragonese: "Ermisenda de Bigorra"), born Gerberga or Gisberga (1015 – 1 December 1049), was a Queen of Aragon, a daughter of Bernard-Roger, Count of Bigorre and his wife Garsenda, Heiress of Bigorre.

## R_bf86e6914953d03b2f2c（2wiki; score 42; 4 QA）
关系：zita of bourbon-parma --father--> robert i

### DEVELOPMENT 15eac9e60bde11eba7f7acde48001122
问题：Which country Zita Of Bourbon-Parma's father is from?
基准答案：Italian
路径：019db11abb1ae029d553；自动完整锚点：True
- hop 1: Zita of Bourbon-Parma --father--> Robert I; doc=chunk-bf403ef69542a49980825f3be6f0d199 (Zita of Bourbon-Parma); evidence=Born as the seventeenth child of the dispossessed Robert I, Duke of Parma, and his second wife, Infanta Maria Antonia of Portugal, Zita married the then Archduke Charles of Austria in 1911.
- hop 2: Robert I --country of citizenship--> Italian; doc=chunk-667199897ffc67cd864f8bb25a351f88 (Robert I, Duke of Parma); evidence=Robert I (Italian: "

### DEVELOPMENT 6ea65b060baf11ebab90acde48001122
问题：Who is Robert, Archduke Of Austria-Este's maternal grandfather?
基准答案：Robert I
路径：e5efad78a1afae39f241；自动完整锚点：True
- hop 1: Robert, Archduke of Austria-Este --mother--> Zita of Bourbon-Parma; doc=chunk-18a2cd961aacc1a646c12341dad9fdde (Robert, Archduke of Austria-Este); evidence=last Emperor of Austria-Hungary, and Princess Zita of Bourbon-Parma.
- hop 2: Zita of Bourbon-Parma --father--> Robert I; doc=chunk-bf403ef69542a49980825f3be6f0d199 (Zita of Bourbon-Parma); evidence=Born as the seventeenth child of the dispossessed Robert I, Duke of Parma, and his second wife, Infanta Maria Antonia of Portugal, Zita married the then Archduke Charles of Austria in 1911.

### DEVELOPMENT ace8554a0baf11ebab90acde48001122
问题：Who is the maternal grandfather of Otto Von Habsburg?
基准答案：Robert I
路径：e31f4a7615a9863ae29f；自动完整锚点：True
- hop 1: Otto von Habsburg --mother--> Zita of Bourbon-Parma; doc=chunk-703e071bb1343a2b2731dfc94fb391bd (Otto von Habsburg); evidence=The eldest son of Charles I and IV, the last Emperor of Austria and King of Hungary, and his wife, Zita of Bourbon-Parma, Otto was born as third in line to the thrones, as Archduke Otto of Austria, Royal Prince of Hungary, Bohemia, and Croatia.
- hop 2: Zita of Bourbon-Parma --father--> Robert I; doc=chunk-bf403ef69542a49980825f3be6f0d199 (Zita of Bourbon-Parma); evidence=Born as the seventeenth child of the dispossessed Robert I, Duke of Parma, and his second wife, Infanta Maria Antonia of Portugal, Zita married the then Archduke Charles of Austria in 1911.

### VALIDATION 893160a40bd911eba7f7acde48001122
问题：What is the date of death of Zita Of Bourbon-Parma's father?
基准答案：16 November 1907
路径：eba1da1aa8728b7b73b5；自动完整锚点：True
- hop 1: Zita of Bourbon-Parma --father--> Robert I; doc=chunk-bf403ef69542a49980825f3be6f0d199 (Zita of Bourbon-Parma); evidence=Born as the seventeenth child of the dispossessed Robert I, Duke of Parma, and his second wife, Infanta Maria Antonia of Portugal, Zita married the then Archduke Charles of Austria in 1911.
- hop 2: Robert I --date of death--> 16 November 1907; doc=chunk-667199897ffc67cd864f8bb25a351f88 (Robert I, Duke of Parma); evidence=16 November 1907) was the last sovereign Duke of Parma and Piacenza from 1854 until 1859, when the duchy was annexed to Sardinia-Piedmont during the "Risorgimento".

## R_2b9d0e906b73ea725c71（2wiki; score 39; 4 QA）
关系：duke louis of württemberg --father--> frederick ii eugene, duke of württemberg

### DEVELOPMENT 1c1080380baf11ebab90acde48001122
问题：Who is the paternal grandfather of Duchess Elisabeth Alexandrine Of Württemberg?
基准答案：Frederick II Eugene, Duke of Württemberg
路径：2481677a16bfc45736b7；自动完整锚点：True
- hop 1: Duchess Elisabeth Alexandrine Constance of Württemberg --father--> Duke Louis of Württemberg; doc=chunk-543fc6c209912436744d0d024aed89c7 (Duchess Elisabeth Alexandrine of Württemberg); evidence=Duchess Elisabeth Alexandrine Constance of Württemberg (27 February 1802 in Würzau, Courland Governorate – 5 December 1864, in Karlsruhe) was a daughter of Duke Louis of Württemberg and Princess Henriette of Nassau-Weilburg.
- hop 2: Duke Louis of Württemberg --father--> Frederick II Eugene, Duke of Württemberg; doc=chunk-0c0b5f0e6c5bf5b497b3198b3429f2a8 (Duke Louis of Württemberg); evidence=was the second son of Frederick II Eugene, Duke of Württemberg (1732–1797) and Margravine Sophia Dorothea of Brandenburg-Schwedt (1736–1798).

### DEVELOPMENT 2efd86dc0baf11ebab90acde48001122
问题：Who is Pauline Therese Of Württemberg's paternal grandfather?
基准答案：Frederick II Eugene, Duke of Württemberg
路径：38a59b4ea2c1c5a44418；自动完整锚点：True
- hop 1: Pauline of Württemberg --father--> Duke Louis of Württemberg; doc=chunk-15da6a8245179a5aa9af9812dafcd150 (Pauline Therese of Württemberg); evidence=Pauline of Württemberg (4 September 1800 – 10 March 1873) was a daughter of Duke Louis of Württemberg and Princess Henriette of Nassau-Weilburg.
- hop 2: Duke Louis of Württemberg --father--> Frederick II Eugene, Duke of Württemberg; doc=chunk-0c0b5f0e6c5bf5b497b3198b3429f2a8 (Duke Louis of Württemberg); evidence=was the second son of Frederick II Eugene, Duke of Württemberg (1732–1797) and Margravine Sophia Dorothea of Brandenburg-Schwedt (1736–1798).

### DEVELOPMENT 907721840baf11ebab90acde48001122
问题：Who is Duke Alexander Of Württemberg (1804–1885)'s paternal grandfather?
基准答案：Frederick II Eugene, Duke of Württemberg
路径：6187b7c941be05d325cf；自动完整锚点：False
- hop 1: Duke Alexander Paul Ludwig Konstantin of Württemberg --father--> Duke Louis of Württemberg; doc=chunk-11b5b184e832f82849413499f7d8811c (Duke Alexander of Württemberg (1804–1885)); evidence=His father was Duke Louis of Württemberg, brother of King Frederick I of Württemberg and Empress Maria Feodorovna of Russia.
- hop 2: Duke Louis of Württemberg --father--> Frederick II Eugene, Duke of Württemberg; doc=chunk-0c0b5f0e6c5bf5b497b3198b3429f2a8 (Duke Louis of Württemberg); evidence=was the second son of Frederick II Eugene, Duke of Württemberg (1732–1797) and Margravine Sophia Dorothea of Brandenburg-Schwedt (1736–1798).

### VALIDATION 2cfcf5500bde11eba7f7acde48001122
问题：What is the place of birth of Duke Louis Of Württemberg's father?
基准答案：Stuttgart
路径：21ada4a915b3ea913692；自动完整锚点：True
- hop 1: Duke Louis of Württemberg --father--> Frederick II Eugene, Duke of Württemberg; doc=chunk-0c0b5f0e6c5bf5b497b3198b3429f2a8 (Duke Louis of Württemberg); evidence=was the second son of Frederick II Eugene, Duke of Württemberg (1732–1797) and Margravine Sophia Dorothea of Brandenburg-Schwedt (1736–1798).
- hop 2: Frederick II Eugene, Duke of Württemberg --place of birth--> Stuttgart; doc=chunk-fd9d7349ea56ddae5f515c5da356fe98 (Frederick II Eugene, Duke of Württemberg); evidence=He was born in Stuttgart.

## R_23a5c0dd4a5dd997e61e（2wiki; score 34; 3 QA）
关系：julia drusilla --mother--> agrippina the elder

### DEVELOPMENT 42ea658c0bde11eba7f7acde48001122
问题：Why did Julia Drusilla's mother die?
基准答案：starvation
路径：7c22a7230876d71fe590；自动完整锚点：True
- hop 1: Julia Drusilla --mother--> Agrippina the Elder; doc=chunk-cc3db8dc0f71db345b5abc2035053596 (Julia Drusilla); evidence=Julia Drusilla (Classical Latin:) (16 September AD 16 – 10 June AD 38) was a member of the Roman imperial family, the second daughter and fifth child of Germanicus and Agrippina the Elder to survive infancy.
- hop 2: Agrippina the Elder --cause of death--> starvation; doc=chunk-1cd3424e404e3cc815d8134b21c0823d (Agrippina the Elder); evidence=Nero was exiled to Pontia and she was exiled to the island of Pandateria, where she would remain until her death by starvation in AD 33.

### DEVELOPMENT fc38045c0bae11ebab90acde48001122
问题：Who is the mother-in-law of Marcus Aemilius Lepidus (Executed 39)?
基准答案：Agrippina the Elder
路径：44e5611828989a133a0b；自动完整锚点：True
- hop 1: Marcus Aemilius Lepidus --spouse--> Julia Drusilla; doc=chunk-876b55f6a28ba0ab4a807cabfcfdc7a1 (Marcus Aemilius Lepidus (executed 39)); evidence=He and his sister Aemilia Lepida were both married to siblings of the Emperor Caligula (Aemilia married Caligula's elder brother Drusus Caesar; Lepidus married to Caligula's younger sister Julia Drusilla).
- hop 2: Julia Drusilla --mother--> Agrippina the Elder; doc=chunk-cc3db8dc0f71db345b5abc2035053596 (Julia Drusilla); evidence=Julia Drusilla (Classical Latin:) (16 September AD 16 – 10 June AD 38) was a member of the Roman imperial family, the second daughter and fifth child of Germanicus and Agrippina the Elder to survive infancy.

### VALIDATION 1b336cb60bdc11eba7f7acde48001122
问题：Where was the place of burial of Julia Drusilla's mother?
基准答案：Mausoleum of Augustus
路径：c8f9fb4111b2b4be50a8；自动完整锚点：True
- hop 1: Julia Drusilla --mother--> Agrippina the Elder; doc=chunk-cc3db8dc0f71db345b5abc2035053596 (Julia Drusilla); evidence=Julia Drusilla (Classical Latin:) (16 September AD 16 – 10 June AD 38) was a member of the Roman imperial family, the second daughter and fifth child of Germanicus and Agrippina the Elder to survive infancy.
- hop 2: Agrippina the Elder --place of burial--> Mausoleum of Augustus; doc=chunk-1cd3424e404e3cc815d8134b21c0823d (Agrippina the Elder); evidence=Germanicus was cremated in Antioch and she transported his ashes to Rome where they were interred at the Mausoleum of Augustus.

## R_26e3c7fbe33e302563f9（2wiki; score 34; 3 QA）
关系：william vii of jülich, 1st duke of berg --father--> gerhard vi of jülich, count of berg and ravensberg

### DEVELOPMENT 400c5c940bde11eba7f7acde48001122
问题：Where was the place of death of William Vii Of Jülich, 1St Duke Of Berg's father?
基准答案：Düsseldorf
路径：8001964297b26ff3e746；自动完整锚点：True
- hop 1: William VII of Jülich, 1st Duke of Berg --father--> Gerhard VI of Jülich, Count of Berg and Ravensberg; doc=chunk-0b707498afbacfae11cf61564a51029f (William VII of Jülich, 1st Duke of Berg); evidence=William VII of Jülich, 1st Duke of Berg (– 25 June 1408) was born in Jülich, as the son of Gerhard VI of Jülich, Count of Berg and Ravensberg, and Margaret, daughter and heiress of Otto IV, Count of Ravensberg, and Margaret of Berg.
- hop 2: Gerhard VI of Jülich, Count of Berg and Ravensberg --place of death--> Düsseldorf; doc=chunk-66a4a7d2b390593f0f9117d2dbfec203 (Gerhard VI of Jülich, Count of Berg and Ravensberg); evidence=Gerhard died 18 May 1360 in a tournament in Düsseldorf and is buried with his wife in the Altenberg Abbey.

### DEVELOPMENT 56c857fe0bb011ebab90acde48001122
问题：Who is William Viii Of Jülich, Count Of Ravensberg's paternal grandfather?
基准答案：Gerhard VI of Jülich, Count of Berg and Ravensberg
路径：527d3c038fb54ea1b785；自动完整锚点：True
- hop 1: William VIII of Jülich, Count of Ravensberg --father--> William VII of Jülich, 1st Duke of Berg; doc=chunk-694d5d43cf8ba752364b724143f8fef2 (William VIII of Jülich, Count of Ravensberg); evidence=William VIII of Jülich, Count of Ravensberg (– 22 November 1428) was the youngest son of William VII of Jülich, 1st Duke of Berg and Anna of the Palatinate.
- hop 2: William VII of Jülich, 1st Duke of Berg --father--> Gerhard VI of Jülich, Count of Berg and Ravensberg; doc=chunk-0b707498afbacfae11cf61564a51029f (William VII of Jülich, 1st Duke of Berg); evidence=William VII of Jülich, 1st Duke of Berg (– 25 June 1408) was born in Jülich, as the son of Gerhard VI of Jülich, Count of Berg and Ravensberg, and Margaret, daughter and heiress of Otto IV, Count of Ravensberg, and Margaret of Berg.

### VALIDATION 3017c9dc0bb011ebab90acde48001122
问题：Who is the mother of William Vii Of Jülich, 1St Duke Of Berg?
基准答案：Margaret of Ravensberg
路径：66ca37a5a9f2d7d09994；自动完整锚点：True
- hop 1: William VII of Jülich, 1st Duke of Berg --father--> Gerhard VI of Jülich, Count of Berg and Ravensberg; doc=chunk-0b707498afbacfae11cf61564a51029f (William VII of Jülich, 1st Duke of Berg); evidence=William VII of Jülich, 1st Duke of Berg (– 25 June 1408) was born in Jülich, as the son of Gerhard VI of Jülich, Count of Berg and Ravensberg, and Margaret, daughter and heiress of Otto IV, Count of Ravensberg, and Margaret of Berg.
- hop 2: Gerhard VI of Jülich, Count of Berg and Ravensberg --spouse--> Margaret of Ravensberg; doc=chunk-66a4a7d2b390593f0f9117d2dbfec203 (Gerhard VI of Jülich, Count of Berg and Ravensberg); evidence=Gerhard was subsequently married about 1344 to Margaret of Ravensberg, heiress of Berg and Ravensberg (died 13/19 February 1389), daughter of Otto IV, Count of Ravensberg and Margaret of Berg.

## R_538d37c54ff2c22a3877（2wiki; score 34; 3 QA）
关系：charles bruce, 5th earl of elgin --father--> william bruce, 8th earl of kincardine

### DEVELOPMENT 6b6f51940bb011ebab90acde48001122
问题：Who is the paternal grandfather of Charles Bruce, 5Th Earl Of Elgin?
基准答案：Thomas Bruce, 7th Earl of Kincardine
路径：4f90ae76263e85a4524e；自动完整锚点：True
- hop 1: Charles Bruce, 5th Earl of Elgin --father--> William Bruce, 8th Earl of Kincardine; doc=chunk-959c32b287b8283d728b9560d6fab166 (Charles Bruce, 5th Earl of Elgin); evidence=Charles Bruce, 5th Earl of Elgin and 9th Earl of Kincardine (6 July 1732 – 14 May 1771) was the son of William Bruce, 8th Earl of Kincardine.
- hop 2: William Bruce, 8th Earl of Kincardine --father--> Thomas Bruce, 7th Earl of Kincardine; doc=chunk-2ba231765975d94b4ca5b21810de4cfd (William Bruce, 8th Earl of Kincardine); evidence=William Bruce, 8th Earl of Kincardine (died 8 September 1740), the son of Thomas Bruce, 7th Earl of Kincardine and Rachel Paunceforth, became the 8th Lord of Torry and the 8th Earl of Kincardine in 1740.

### VALIDATION a1f5fcc80baf11ebab90acde48001122
问题：Who is the paternal grandfather of Charles Andrew Bruce?
基准答案：William Bruce, 8th Earl of Kincardine
路径：d7e45af22cac1ecd7ef6；自动完整锚点：True
- hop 1: Charles Andrew Bruce --father--> Charles Bruce, 5th Earl of Elgin; doc=chunk-54297576bd33ddee8becf646255e925b (Charles Andrew Bruce); evidence=Bruce was one of the sons of Charles Bruce, 5th Earl of Elgin and Martha Bruce, Countess of Elgin and Kincardine (1739–1810) and a brother of the collector Thomas Bruce, 7th Earl of Elgin, known for bringing the Elgin Marbles from Athens.
- hop 2: Charles Bruce, 5th Earl of Elgin --father--> William Bruce, 8th Earl of Kincardine; doc=chunk-959c32b287b8283d728b9560d6fab166 (Charles Bruce, 5th Earl of Elgin); evidence=Charles Bruce, 5th Earl of Elgin and 9th Earl of Kincardine (6 July 1732 – 14 May 1771) was the son of William Bruce, 8th Earl of Kincardine.

### VALIDATION ed236e980bae11ebab90acde48001122
问题：Who is the paternal grandfather of James Bruce (1769–1798)?
基准答案：William Bruce, 8th Earl of Kincardine
路径：41988587fabb7f10ffa4；自动完整锚点：True
- hop 1: James Bruce --father--> Charles Bruce, 5th Earl of Elgin; doc=chunk-2c268d07932a7027ea3cd05468288015 (James Bruce (1769–1798)); evidence=The youngest of the five sons of Charles Bruce, 5th Earl of Elgin, and of Martha Bruce, Countess of Elgin and Kincardine (1739–1810), Bruce was a brother of the collector Thomas Bruce, 7th Earl of Elgin, known for bringing the Elgin Marbles from Athens.
- hop 2: Charles Bruce, 5th Earl of Elgin --father--> William Bruce, 8th Earl of Kincardine; doc=chunk-959c32b287b8283d728b9560d6fab166 (Charles Bruce, 5th Earl of Elgin); evidence=Charles Bruce, 5th Earl of Elgin and 9th Earl of Kincardine (6 July 1732 – 14 May 1771) was the son of William Bruce, 8th Earl of Kincardine.

## R_3d71d44db0595112c38e（2wiki; score 31; 3 QA）
关系：william i, count of burgundy --mother--> alice of normandy

### DEVELOPMENT 4b6e740a0bde11eba7f7acde48001122
问题：What is the date of death of William I, Count Of Burgundy's mother?
基准答案：1038
路径：17bb24bf2352174cab66；自动完整锚点：True
- hop 1: William I, Count of Burgundy --mother--> Alice of Normandy; doc=chunk-e7aab31ff5dac0486959e8ac1b918651 (William I, Count of Burgundy); evidence=He was a son of Renaud I and Alice of Normandy, daughter of Richard II, Duke of Normandy.
- hop 2: Alice of Normandy --date of death--> 1038; doc=chunk-beaabea5842e2b71af690467753fca94 (Alice of Normandy); evidence=(c. 1002 – 1038) was a countess consort of Burgundy, the daughter of Richard II, Duke of Normandy (972–1026) and Judith of Brittany.

### DEVELOPMENT 6175a0900baf11ebab90acde48001122
问题：Who is William I, Count Of Burgundy's father?
基准答案：Reginald I, Count of Burgundy
路径：0454220d17908875ca84；自动完整锚点：True
- hop 1: William I, Count of Burgundy --mother--> Alice of Normandy; doc=chunk-e7aab31ff5dac0486959e8ac1b918651 (William I, Count of Burgundy); evidence=He was a son of Renaud I and Alice of Normandy, daughter of Richard II, Duke of Normandy.
- hop 2: Alice of Normandy --spouse--> Reginald I, Count of Burgundy; doc=chunk-beaabea5842e2b71af690467753fca94 (Alice of Normandy); evidence=She married Reginald I, Count of Burgundy and had the following children:

### VALIDATION 5112118e0baf11ebab90acde48001122
问题：Who is Sibylla Of Burgundy, Duchess Of Burgundy's paternal grandmother?
基准答案：Alice of Normandy
路径：5efd6c6ece70cf86ea51；自动完整锚点：False
- hop 1: Sybilla of Burgundy --father--> William I, Count of Burgundy; doc=chunk-d32646e69a10053d39e366913c0b116a (Sibylla of Burgundy, Duchess of Burgundy); evidence=She was a daughter of William I, Count of Burgundy and Stephanie.
- hop 2: William I, Count of Burgundy --mother--> Alice of Normandy; doc=chunk-e7aab31ff5dac0486959e8ac1b918651 (William I, Count of Burgundy); evidence=He was a son of Renaud I and Alice of Normandy, daughter of Richard II, Duke of Normandy.

## R_3e4a2a5d28077f8c4d43（2wiki; score 31; 3 QA）
关系：countess adelaide of lippe-biesterfeld --mother--> karoline of wartensleben

### DEVELOPMENT 77ebb3b80bdd11eba7f7acde48001122
问题：What is the place of birth of Countess Adelaide Of Lippe-Biesterfeld's mother?
基准答案：Mannheim
路径：2de57dcaaf32e0e54bd6；自动完整锚点：True
- hop 1: Countess Adelaide of Lippe-Biesterfeld --mother--> Karoline of Wartensleben; doc=chunk-24494442bea770b756cc2958a09036ff (Countess Adelaide of Lippe-Biesterfeld); evidence=Countess Adelaide of Lippe-Biesterfeld (22 June 1870 – 3 September 1948) was the eldest child of Ernest II, Count of Lippe-Biesterfeld and Countess Karoline of Wartensleben.
- hop 2: Karoline of Wartensleben --place of birth--> Mannheim; doc=chunk-cd9f43516e1b9229674f704358d72c02 (Karoline of Wartensleben); evidence=Countess Karoline Friederike Cäcilie Klothilde von Wartensleben (6 April 1844 in Mannheim – 10 July 1905 in Detmold) was a German noblewoman.

### VALIDATION 61811fc80bb011ebab90acde48001122
问题：Who is the maternal grandmother of Princess Feodora Of Saxe-Meiningen (1890–1972)?
基准答案：Karoline of Wartensleben
路径：398557c3e1a20ab41fe6；自动完整锚点：True
- hop 1: Princess Feodora of Saxe-Meiningen --mother--> Countess Adelaide of Lippe-Biesterfeld; doc=chunk-286be0f0aed5632d3b026a99fd5c056e (Princess Feodora of Saxe-Meiningen (1890–1972)); evidence=(Feodora Karola Charlotte Marie Adelheid Auguste Mathilde; 29 May 1890 – 12 March 1972) was the eldest child of Prince Friedrich Johann of Saxe-Meiningen, a younger son of Georg II, Duke of Saxe-Meiningen, and Countess Adelaide of Lippe-Biesterfeld, a daughter of Ernst, Count of Lippe-Biesterfeld.
- hop 2: Countess Adelaide of Lippe-Biesterfeld --mother--> Karoline of Wartensleben; doc=chunk-24494442bea770b756cc2958a09036ff (Countess Adelaide of Lippe-Biesterfeld); evidence=Countess Adelaide of Lippe-Biesterfeld (22 June 1870 – 3 September 1948) was the eldest child of Ernest II, Count of Lippe-Biesterfeld and Countess Karoline of Wartensleben.

### VALIDATION 65645b8c0bb011ebab90acde48001122
问题：Who is Princess Adelaide Of Saxe-Meiningen's maternal grandmother?
基准答案：Karoline of Wartensleben
路径：fbb659111b67c1b72576；自动完整锚点：False
- hop 1: Princess Adelaide "Adi" of Saxe-Meiningen --mother--> Countess Adelaide of Lippe-Biesterfeld; doc=chunk-458b22fbc6a267dd69aacf73ec9ea5e9 (Princess Adelaide of Saxe-Meiningen); evidence="Adi" of Saxe-Meiningen (Adelaide Erna Caroline Marie Elisabeth; later Princess Adalbert of Prussia; 16 August 1891 – 25 April 1971) was a daughter of Prince Frederick John of Saxe-Meiningen and his wife Countess Adelaide of Lippe-Biesterfeld.
- hop 2: Countess Adelaide of Lippe-Biesterfeld --mother--> Karoline of Wartensleben; doc=chunk-24494442bea770b756cc2958a09036ff (Countess Adelaide of Lippe-Biesterfeld); evidence=Countess Adelaide of Lippe-Biesterfeld (22 June 1870 – 3 September 1948) was the eldest child of Ernest II, Count of Lippe-Biesterfeld and Countess Karoline of Wartensleben.

## R_6e6224fe056317fadfc0（2wiki; score 31; 3 QA）
关系：petre bagration-gruzinsky --father--> alexander bagration-gruzinsky

### DEVELOPMENT 29bfaeec0bb011ebab90acde48001122
问题：Who is the paternal grandfather of Petre Gruzinsky?
基准答案：Alexander Bagration-Gruzinsky
路径：7edfa99d9e91c423a607；自动完整锚点：False
- hop 1: Prince Petre Petres dze Bagrationi Gruzinsky --father--> Petre Bagration-Gruzinsky; doc=chunk-98613ebc7afbff9834ce34192ff35677 (Petre Gruzinsky); evidence=He was a son of Prince Petre Bagration-Gruzinsky and a scion of King George XII of Georgia.
- hop 2: Petre Bagration-Gruzinsky --father--> Alexander Bagration-Gruzinsky; doc=chunk-5e4acfae8964a46f812a84399fd90185 (Petre Bagration-Gruzinsky); evidence=Petre was the son of Prince Alexander Bagration-Gruzinsky.

### DEVELOPMENT bffb99f20bdd11eba7f7acde48001122
问题：When did Petre Bagration-Gruzinsky's father die?
基准答案：1865
路径：6698887f9236c750b190；自动完整锚点：True
- hop 1: Petre Bagration-Gruzinsky --father--> Alexander Bagration-Gruzinsky; doc=chunk-5e4acfae8964a46f812a84399fd90185 (Petre Bagration-Gruzinsky); evidence=Petre was the son of Prince Alexander Bagration-Gruzinsky.
- hop 2: Alexander Bagration-Gruzinsky --date of death--> 1865; doc=chunk-cf4ba9b75dbcd0a0e582a7c798128782 (Alexander Bagration-Gruzinsky); evidence=Aleksandre Bagratis dze Bagrationi Gruzinsky  (1820-1865) was a Georgian prince ("batonishvili"), a descendant of the Kakhetian branch (Gruzinsky) of the Bagrationi dynasty, the former royal house of Georgia.

### VALIDATION 5b647fd60bb011ebab90acde48001122
问题：Who is the paternal grandfather of Petre Bagration-Gruzinsky?
基准答案：Bagrat of Georgia
路径：8cca52bec7dfc0ebaddb；自动完整锚点：True
- hop 1: Petre Bagration-Gruzinsky --father--> Alexander Bagration-Gruzinsky; doc=chunk-5e4acfae8964a46f812a84399fd90185 (Petre Bagration-Gruzinsky); evidence=Petre was the son of Prince Alexander Bagration-Gruzinsky.
- hop 2: Alexander Bagration-Gruzinsky --father--> Bagrat of Georgia; doc=chunk-cf4ba9b75dbcd0a0e582a7c798128782 (Alexander Bagration-Gruzinsky); evidence=Alexander was a son of Prince Bagrat of Georgia, the 4th son of king George XII of Georgia.

## R_157276886dfb8f47b515（musique; score 29; 5 QA）
关系：allen --located in the administrative territorial entity--> pima county

### DEVELOPMENT 3hop1__516535_834494_34053
问题：What was the wettest year in the city that shares the same county as the ghost town Allen?
基准答案：1905
路径：bf3cb6c1cbcdc9601b35；自动完整锚点：False
- hop 1: Allen --located in the administrative territorial entity--> Pima County; doc=chunk-4acbe855bbaa6928511d4d6708c7556c (Allen, Arizona); evidence=Allen, also known as Allen City is a ghost town in Pima County in southern Arizona.
- hop 2: Pima County --contains administrative territorial entity--> Tucson; doc=chunk-e38a6d3341beb2b96edd90c4cde313ad (Pima County Natural Resources, Parks and Recreation); evidence=Pima County Natural Resources, Parks and Recreation is the agency within Pima County, Arizona that manages the natural resources, parks, and recreation offerings within Pima County including Tucson, AZ.
- hop 3: None --None--> 1905; doc=chunk-b11459be77765a13ce30596bf8f6c79d (Tucson, Arizona); evidence=age annual precipitation is 11.15 in (283 mm). There is an average of 49 days with measurable precipitation. The wettest year was 1905 with 24.17 in (614 mm) and the driest year was 1924 with 5.07 in (129 mm). The most precipitation in one month was 7.56 in (192 mm) in July 1984. The most precipitation 

### DEVELOPMENT 3hop1__516535_834494_34088
问题：Where are NASCAR races held in the city in the same county as Allen?
基准答案：Tucson Raceway Park
路径：bf3cb6c1cbcdc9601b35；自动完整锚点：False
- hop 1: Allen --located in the administrative territorial entity--> Pima County; doc=chunk-4acbe855bbaa6928511d4d6708c7556c (Allen, Arizona); evidence=Allen, also known as Allen City is a ghost town in Pima County in southern Arizona.
- hop 2: Pima County --contains administrative territorial entity--> Tucson; doc=chunk-e38a6d3341beb2b96edd90c4cde313ad (Pima County Natural Resources, Parks and Recreation); evidence=Pima County Natural Resources, Parks and Recreation is the agency within Pima County, Arizona that manages the natural resources, parks, and recreation offerings within Pima County including Tucson, AZ.
- hop 3: None --None--> Tucson Raceway Park; doc=chunk-1cc3e5806b72277b05ea2d935a666be4 (Tucson, Arizona); evidence=Tracks include Tucson Raceway Park and Rillito Downs. Tucson Raceway Park hosts NASCAR-sanctioned auto racing events and is one of only two asphalt short tracks in Arizona. Rillito Downs is an in-town des

### DEVELOPMENT 3hop1__516535_834494_34099
问题：How long are city council terms in the city located in the county that also contains Allen?
基准答案：four-year
路径：bf3cb6c1cbcdc9601b35；自动完整锚点：False
- hop 1: Allen --located in the administrative territorial entity--> Pima County; doc=chunk-4acbe855bbaa6928511d4d6708c7556c (Allen, Arizona); evidence=Allen, also known as Allen City is a ghost town in Pima County in southern Arizona.
- hop 2: Pima County --contains administrative territorial entity--> Tucson; doc=chunk-e38a6d3341beb2b96edd90c4cde313ad (Pima County Natural Resources, Parks and Recreation); evidence=Pima County Natural Resources, Parks and Recreation is the agency within Pima County, Arizona that manages the natural resources, parks, and recreation offerings within Pima County including Tucson, AZ.
- hop 3: None --None--> four-year; doc=chunk-c1f26e68183886a887cc8e2f03ff4a62 (Tucson, Arizona); evidence=Both the council members and the mayor serve four-year terms; none face term limits. Council members are nominated by their wards via a ward-level primary held in September. The top vote-earners from each party then compete 

### DEVELOPMENT 3hop1__516535_834494_34109
问题：What is the PBS station in the city that shares a county with Allen, Arizona?
基准答案：KUAT-TV 6
路径：bf3cb6c1cbcdc9601b35；自动完整锚点：False
- hop 1: Allen --located in the administrative territorial entity--> Pima County; doc=chunk-4acbe855bbaa6928511d4d6708c7556c (Allen, Arizona); evidence=Allen, also known as Allen City is a ghost town in Pima County in southern Arizona.
- hop 2: Pima County --contains administrative territorial entity--> Tucson; doc=chunk-e38a6d3341beb2b96edd90c4cde313ad (Pima County Natural Resources, Parks and Recreation); evidence=Pima County Natural Resources, Parks and Recreation is the agency within Pima County, Arizona that manages the natural resources, parks, and recreation offerings within Pima County including Tucson, AZ.
- hop 3: None --None--> KUAT-TV 6; doc=chunk-d58ae4fc4278187f36fb5b1a7173335b (Tucson, Arizona); evidence=serving Tucson are: KVOA 4 (NBC), KGUN 9 (ABC), KMSB-TV 11 (Fox), KOLD-TV 13 (CBS), KTTU 18 (My Network TV) and KWBA 58 (The CW). KUAT-TV 6 is a PBS affiliate run by the University of Arizona (as is sister station KUAS 27).

### VALIDATION 3hop1__516535_834494_33939
问题：In 1900, what was the population of the city in the same county as Allen?
基准答案：7,531
路径：82cdb04245dd5edb2d67；自动完整锚点：False
- hop 1: Allen --located in the administrative territorial entity--> Pima County; doc=chunk-4acbe855bbaa6928511d4d6708c7556c (Allen, Arizona); evidence=Allen, also known as Allen City is a ghost town in Pima County in southern Arizona.
- hop 2: Pima County --contains administrative territorial entity--> Tucson; doc=chunk-e38a6d3341beb2b96edd90c4cde313ad (Pima County Natural Resources, Parks and Recreation); evidence=Pima County Natural Resources, Parks and Recreation is the agency within Pima County, Arizona that manages the natural resources, parks, and recreation offerings within Pima County including Tucson, AZ.
- hop 3: Tucson --had a population of--> 7,531; doc=chunk-f1cf8a47c64d0e00f4545e2e51e8bbe4 (Tucson, Arizona); evidence=By 1900, 7,531 people lived in the city. The population increased gradually to 13,913 in 1910. At about this time, the U.S. Veterans Administration had begun construction on the present Veterans Hospital. Many veterans who had been gassed in World War I and were in need of respiratory therapy began coming to Tucson after the war, due to the clean dry air. Over the following years the city cont

## R_3c569c2abbbb86e981dd（musique; score 29; 5 QA）
关系：eric marcus municipal airport --location--> pima county

### DEVELOPMENT 3hop1__354480_834494_34053
问题：What was the wettest year for the city within the county that houses Eric Marcus Municipal Airport?
基准答案：1905
路径：cf43720768373ad6972b；自动完整锚点：False
- hop 1: Eric Marcus Municipal Airport --location--> Pima County; doc=chunk-7745ac80e56f77fa1518d0f1caeacea2 (Eric Marcus Municipal Airport); evidence=Eric Marcus Municipal Airport is a county-owned, public-use airport in Pima County, Arizona, United States.
- hop 2: Pima County --contains administrative territorial entity--> Tucson; doc=chunk-e38a6d3341beb2b96edd90c4cde313ad (Pima County Natural Resources, Parks and Recreation); evidence=Pima County Natural Resources, Parks and Recreation is the agency within Pima County, Arizona that manages the natural resources, parks, and recreation offerings within Pima County including Tucson, AZ.
- hop 3: None --None--> 1905; doc=chunk-b11459be77765a13ce30596bf8f6c79d (Tucson, Arizona); evidence=age annual precipitation is 11.15 in (283 mm). There is an average of 49 days with measurable precipitation. The wettest year was 1905 with 24.17 in (614 mm) and the driest year was 1924 with 5.07 in (129 mm). The most precipitation in one month was 7.56 in (192 mm) in July 1984. The most precipitation 

### DEVELOPMENT 3hop1__354480_834494_34088
问题：Where do they hold NASCAR races in the city that is in the same county as the Eric Marcus Municipal Airport?
基准答案：Tucson Raceway Park
路径：cf43720768373ad6972b；自动完整锚点：False
- hop 1: Eric Marcus Municipal Airport --location--> Pima County; doc=chunk-7745ac80e56f77fa1518d0f1caeacea2 (Eric Marcus Municipal Airport); evidence=Eric Marcus Municipal Airport is a county-owned, public-use airport in Pima County, Arizona, United States.
- hop 2: Pima County --contains administrative territorial entity--> Tucson; doc=chunk-e38a6d3341beb2b96edd90c4cde313ad (Pima County Natural Resources, Parks and Recreation); evidence=Pima County Natural Resources, Parks and Recreation is the agency within Pima County, Arizona that manages the natural resources, parks, and recreation offerings within Pima County including Tucson, AZ.
- hop 3: None --None--> Tucson Raceway Park; doc=chunk-1cc3e5806b72277b05ea2d935a666be4 (Tucson, Arizona); evidence=Tracks include Tucson Raceway Park and Rillito Downs. Tucson Raceway Park hosts NASCAR-sanctioned auto racing events and is one of only two asphalt short tracks in Arizona. Rillito Downs is an in-town des

### DEVELOPMENT 3hop1__354480_834494_34099
问题：How long are the city council terms in the city that is in the same county as Eric Marcus Municipal Airport?
基准答案：four-year
路径：cf43720768373ad6972b；自动完整锚点：False
- hop 1: Eric Marcus Municipal Airport --location--> Pima County; doc=chunk-7745ac80e56f77fa1518d0f1caeacea2 (Eric Marcus Municipal Airport); evidence=Eric Marcus Municipal Airport is a county-owned, public-use airport in Pima County, Arizona, United States.
- hop 2: Pima County --contains administrative territorial entity--> Tucson; doc=chunk-e38a6d3341beb2b96edd90c4cde313ad (Pima County Natural Resources, Parks and Recreation); evidence=Pima County Natural Resources, Parks and Recreation is the agency within Pima County, Arizona that manages the natural resources, parks, and recreation offerings within Pima County including Tucson, AZ.
- hop 3: None --None--> four-year; doc=chunk-c1f26e68183886a887cc8e2f03ff4a62 (Tucson, Arizona); evidence=Both the council members and the mayor serve four-year terms; none face term limits. Council members are nominated by their wards via a ward-level primary held in September. The top vote-earners from each party then compete 

### DEVELOPMENT 3hop1__354480_834494_34109
问题：What is the administrative territorial entity that contains the location of Eric Marcus Municipal Airport PBS station?
基准答案：KUAT-TV 6
路径：cf43720768373ad6972b；自动完整锚点：False
- hop 1: Eric Marcus Municipal Airport --location--> Pima County; doc=chunk-7745ac80e56f77fa1518d0f1caeacea2 (Eric Marcus Municipal Airport); evidence=Eric Marcus Municipal Airport is a county-owned, public-use airport in Pima County, Arizona, United States.
- hop 2: Pima County --contains administrative territorial entity--> Tucson; doc=chunk-e38a6d3341beb2b96edd90c4cde313ad (Pima County Natural Resources, Parks and Recreation); evidence=Pima County Natural Resources, Parks and Recreation is the agency within Pima County, Arizona that manages the natural resources, parks, and recreation offerings within Pima County including Tucson, AZ.
- hop 3: None --None--> KUAT-TV 6; doc=chunk-d58ae4fc4278187f36fb5b1a7173335b (Tucson, Arizona); evidence=serving Tucson are: KVOA 4 (NBC), KGUN 9 (ABC), KMSB-TV 11 (Fox), KOLD-TV 13 (CBS), KTTU 18 (My Network TV) and KWBA 58 (The CW). KUAT-TV 6 is a PBS affiliate run by the University of Arizona (as is sister station KUAS 27).

### VALIDATION 3hop1__354480_834494_33939
问题：What was the population of the city that is found in the same county as Eric Marcus Municipal Airport in 1900?
基准答案：7,531
路径：737762cf4f5a49fa0e7c；自动完整锚点：False
- hop 1: Eric Marcus Municipal Airport --location--> Pima County; doc=chunk-7745ac80e56f77fa1518d0f1caeacea2 (Eric Marcus Municipal Airport); evidence=Eric Marcus Municipal Airport is a county-owned, public-use airport in Pima County, Arizona, United States.
- hop 2: Pima County --contains administrative territorial entity--> Tucson; doc=chunk-e38a6d3341beb2b96edd90c4cde313ad (Pima County Natural Resources, Parks and Recreation); evidence=Pima County Natural Resources, Parks and Recreation is the agency within Pima County, Arizona that manages the natural resources, parks, and recreation offerings within Pima County including Tucson, AZ.
- hop 3: Tucson --had a population of--> 7,531; doc=chunk-f1cf8a47c64d0e00f4545e2e51e8bbe4 (Tucson, Arizona); evidence=By 1900, 7,531 people lived in the city. The population increased gradually to 13,913 in 1910. At about this time, the U.S. Veterans Administration had begun construction on the present Veterans Hospital. Many veterans who had been gassed in World War I and were in need of respiratory therapy began coming to Tucson after the war, due to the clean dry air. Over the following years the city cont

## R_3c954e58c9eb98087787（musique; score 29; 5 QA）
关系：summit --located in the administrative territorial entity--> pima county

### DEVELOPMENT 3hop1__273571_834494_34053
问题：What was the wettest year for the city in the same county as Summit?
基准答案：1905
路径：3430c72279df79310a99；自动完整锚点：False
- hop 1: Summit --located in the administrative territorial entity--> Pima County; doc=chunk-d1d98cf6904bedece8ab64ad48bb8843 (Summit, Arizona); evidence=Summit is a census-designated place (CDP) in Pima County, Arizona, United States.
- hop 2: Pima County --contains administrative territorial entity--> Tucson; doc=chunk-e38a6d3341beb2b96edd90c4cde313ad (Pima County Natural Resources, Parks and Recreation); evidence=Pima County Natural Resources, Parks and Recreation is the agency within Pima County, Arizona that manages the natural resources, parks, and recreation offerings within Pima County including Tucson, AZ.
- hop 3: None --None--> 1905; doc=chunk-b11459be77765a13ce30596bf8f6c79d (Tucson, Arizona); evidence=age annual precipitation is 11.15 in (283 mm). There is an average of 49 days with measurable precipitation. The wettest year was 1905 with 24.17 in (614 mm) and the driest year was 1924 with 5.07 in (129 mm). The most precipitation in one month was 7.56 in (192 mm) in July 1984. The most precipitation 

### DEVELOPMENT 3hop1__273571_834494_34088
问题：Where does the administrative territorial entity that contains the administrative territorial entity that contains summit hold NASCAR races?
基准答案：Tucson Raceway Park
路径：3430c72279df79310a99；自动完整锚点：False
- hop 1: Summit --located in the administrative territorial entity--> Pima County; doc=chunk-d1d98cf6904bedece8ab64ad48bb8843 (Summit, Arizona); evidence=Summit is a census-designated place (CDP) in Pima County, Arizona, United States.
- hop 2: Pima County --contains administrative territorial entity--> Tucson; doc=chunk-e38a6d3341beb2b96edd90c4cde313ad (Pima County Natural Resources, Parks and Recreation); evidence=Pima County Natural Resources, Parks and Recreation is the agency within Pima County, Arizona that manages the natural resources, parks, and recreation offerings within Pima County including Tucson, AZ.
- hop 3: None --None--> Tucson Raceway Park; doc=chunk-1cc3e5806b72277b05ea2d935a666be4 (Tucson, Arizona); evidence=Tracks include Tucson Raceway Park and Rillito Downs. Tucson Raceway Park hosts NASCAR-sanctioned auto racing events and is one of only two asphalt short tracks in Arizona. Rillito Downs is an in-town des

### DEVELOPMENT 3hop1__273571_834494_34099
问题：How long are city council terms in the city in the same county as Summit?
基准答案：four-year
路径：3430c72279df79310a99；自动完整锚点：False
- hop 1: Summit --located in the administrative territorial entity--> Pima County; doc=chunk-d1d98cf6904bedece8ab64ad48bb8843 (Summit, Arizona); evidence=Summit is a census-designated place (CDP) in Pima County, Arizona, United States.
- hop 2: Pima County --contains administrative territorial entity--> Tucson; doc=chunk-e38a6d3341beb2b96edd90c4cde313ad (Pima County Natural Resources, Parks and Recreation); evidence=Pima County Natural Resources, Parks and Recreation is the agency within Pima County, Arizona that manages the natural resources, parks, and recreation offerings within Pima County including Tucson, AZ.
- hop 3: None --None--> four-year; doc=chunk-c1f26e68183886a887cc8e2f03ff4a62 (Tucson, Arizona); evidence=Both the council members and the mayor serve four-year terms; none face term limits. Council members are nominated by their wards via a ward-level primary held in September. The top vote-earners from each party then compete 

### DEVELOPMENT 3hop1__273571_834494_34109
问题：What's the PBS station located in the city contained within the county where Summit is also located?
基准答案：KUAT-TV 6
路径：3430c72279df79310a99；自动完整锚点：False
- hop 1: Summit --located in the administrative territorial entity--> Pima County; doc=chunk-d1d98cf6904bedece8ab64ad48bb8843 (Summit, Arizona); evidence=Summit is a census-designated place (CDP) in Pima County, Arizona, United States.
- hop 2: Pima County --contains administrative territorial entity--> Tucson; doc=chunk-e38a6d3341beb2b96edd90c4cde313ad (Pima County Natural Resources, Parks and Recreation); evidence=Pima County Natural Resources, Parks and Recreation is the agency within Pima County, Arizona that manages the natural resources, parks, and recreation offerings within Pima County including Tucson, AZ.
- hop 3: None --None--> KUAT-TV 6; doc=chunk-d58ae4fc4278187f36fb5b1a7173335b (Tucson, Arizona); evidence=serving Tucson are: KVOA 4 (NBC), KGUN 9 (ABC), KMSB-TV 11 (Fox), KOLD-TV 13 (CBS), KTTU 18 (My Network TV) and KWBA 58 (The CW). KUAT-TV 6 is a PBS affiliate run by the University of Arizona (as is sister station KUAS 27).

### VALIDATION 3hop1__273571_834494_33939
问题：What was the population in 1900 of the city that shares a county with Summit?
基准答案：7,531
路径：625cb9f510be8e80f718；自动完整锚点：False
- hop 1: Summit --located in the administrative territorial entity--> Pima County; doc=chunk-d1d98cf6904bedece8ab64ad48bb8843 (Summit, Arizona); evidence=Summit is a census-designated place (CDP) in Pima County, Arizona, United States.
- hop 2: Pima County --contains administrative territorial entity--> Tucson; doc=chunk-e38a6d3341beb2b96edd90c4cde313ad (Pima County Natural Resources, Parks and Recreation); evidence=Pima County Natural Resources, Parks and Recreation is the agency within Pima County, Arizona that manages the natural resources, parks, and recreation offerings within Pima County including Tucson, AZ.
- hop 3: Tucson --had a population of--> 7,531; doc=chunk-f1cf8a47c64d0e00f4545e2e51e8bbe4 (Tucson, Arizona); evidence=By 1900, 7,531 people lived in the city. The population increased gradually to 13,913 in 1910. At about this time, the U.S. Veterans Administration had begun construction on the present Veterans Hospital. Many veterans who had been gassed in World War I and were in need of respiratory therapy began coming to Tucson after the war, due to the clean dry air. Over the following years the city cont

## R_021122852b6f249bb145（2wiki; score 28; 3 QA）
关系：charles i, count of nevers --father--> philip ii, count of nevers

### DEVELOPMENT b79737d60baf11ebab90acde48001122
问题：Who is Charles I, Count Of Nevers's paternal grandfather?
基准答案：Philip the Bold
路径：54c3019c7a6f8d2d4171；自动完整锚点：True
- hop 1: Charles I, Count of Nevers --father--> Philip II, Count of Nevers; doc=chunk-a358c20be890fb7a43aae8ded8d55eb5 (Charles I, Count of Nevers); evidence=Charles I, Count of Nevers (1414 – 25 May 1464), Count of Nevers and Rethel, was the son of Philip II, Count of Nevers, and Bonne of Artois.
- hop 2: Philip II, Count of Nevers --father--> Philip the Bold; doc=chunk-29622bb97ea45f32c695b6f28f8a82f9 (Philip II, Count of Nevers); evidence=Phillip II, Count of Nevers (October 1389, Villaines-en-Duesmois – 25 October 1415, Agincourt) was the youngest son of Philip the Bold and Margaret III of Flanders.

### VALIDATION 13d510e40bde11eba7f7acde48001122
问题：When is Charles I, Count Of Nevers's father's birthday?
基准答案：1389
路径：8205fd164c42509eff51；自动完整锚点：True
- hop 1: Charles I, Count of Nevers --father--> Philip II, Count of Nevers; doc=chunk-a358c20be890fb7a43aae8ded8d55eb5 (Charles I, Count of Nevers); evidence=Charles I, Count of Nevers (1414 – 25 May 1464), Count of Nevers and Rethel, was the son of Philip II, Count of Nevers, and Bonne of Artois.
- hop 2: Philip II, Count of Nevers --date of birth--> 1389; doc=chunk-29622bb97ea45f32c695b6f28f8a82f9 (Philip II, Count of Nevers); evidence=Phillip II, Count of Nevers (October 1389, Villaines-en-Duesmois – 25 October 1415, Agincourt) was the youngest son of Philip the Bold and Margaret III of Flanders.

### VALIDATION 42c845060bde11eba7f7acde48001122
问题：Where was the place of death of Charles I, Count Of Nevers's father?
基准答案：Battle of Agincourt
路径：aeadf00280c4a0f8249b；自动完整锚点：True
- hop 1: Charles I, Count of Nevers --father--> Philip II, Count of Nevers; doc=chunk-a358c20be890fb7a43aae8ded8d55eb5 (Charles I, Count of Nevers); evidence=Charles I, Count of Nevers (1414 – 25 May 1464), Count of Nevers and Rethel, was the son of Philip II, Count of Nevers, and Bonne of Artois.
- hop 2: Philip II, Count of Nevers --place of death--> Battle of Agincourt; doc=chunk-29622bb97ea45f32c695b6f28f8a82f9 (Philip II, Count of Nevers); evidence=In spite of his elder brother John's ambivalent position and ultimate refusal to come to the aid of the royal army in the face of the English invasion of Henry V in 1415, Philip was with the French army at the Battle of Agincourt, and both he and his brother Anthony were killed in the battle.

## R_0e9538dd9c46cc47f4cc（2wiki; score 28; 3 QA）
关系：marie eleonore of cleves --father--> william, duke of jülich-cleves-berg

### DEVELOPMENT 568af00c0bd911eba7f7acde48001122
问题：Where was the place of burial of Marie Eleonore Of Cleves's father?
基准答案：Düsseldorf
路径：9e218930b121287033ab；自动完整锚点：True
- hop 1: Marie Eleonore of Cleves --father--> William, Duke of Jülich-Cleves-Berg; doc=chunk-1e4adf05346d73e4d4485e27d41f09f4 (Marie Eleonore of Cleves); evidence=She was the eldest child of William, Duke of Jülich-Cleves-Berg and Maria of Austria.
- hop 2: William, Duke of Jülich-Cleves-Berg --place of burial--> Düsseldorf; doc=chunk-b555f7c3151522a0610fcc67b65ffae3 (William, Duke of Jülich-Cleves-Berg); evidence=William was born in and died in Düsseldorf.

### DEVELOPMENT 79a93fda0bd911eba7f7acde48001122
问题：Where was the father of Marie Eleonore Of Cleves born?
基准答案：Düsseldorf
路径：3eaaa97ce593455a1c4e；自动完整锚点：True
- hop 1: Marie Eleonore of Cleves --father--> William, Duke of Jülich-Cleves-Berg; doc=chunk-1e4adf05346d73e4d4485e27d41f09f4 (Marie Eleonore of Cleves); evidence=She was the eldest child of William, Duke of Jülich-Cleves-Berg and Maria of Austria.
- hop 2: William, Duke of Jülich-Cleves-Berg --place of birth--> Düsseldorf; doc=chunk-b555f7c3151522a0610fcc67b65ffae3 (William, Duke of Jülich-Cleves-Berg); evidence=William was born in and died in Düsseldorf.

### VALIDATION bb6d37460bd911eba7f7acde48001122
问题：Where did Marie Eleonore Of Cleves's father die?
基准答案：Düsseldorf
路径：33079b5e13cda58a0c96；自动完整锚点：True
- hop 1: Marie Eleonore of Cleves --father--> William, Duke of Jülich-Cleves-Berg; doc=chunk-1e4adf05346d73e4d4485e27d41f09f4 (Marie Eleonore of Cleves); evidence=She was the eldest child of William, Duke of Jülich-Cleves-Berg and Maria of Austria.
- hop 2: William, Duke of Jülich-Cleves-Berg --place of death--> Düsseldorf; doc=chunk-b555f7c3151522a0610fcc67b65ffae3 (William, Duke of Jülich-Cleves-Berg); evidence=William was born in and died in Düsseldorf.

## R_1754a025bd77fa9c2ab6（2wiki; score 28; 3 QA）
关系：princess catherine of schleswig-holstein-sonderburg-beck --father--> peter august

### DEVELOPMENT 21e70b7e0bde11eba7f7acde48001122
问题：Which country Princess Catherine Of Schleswig-Holstein-Sonderburg-Beck's father is from?
基准答案：Prussia
路径：6057a9838778377f8ead；自动完整锚点：True
- hop 1: Princess Catherine of Schleswig-Holstein-Sonderburg-Beck --father--> Peter August; doc=chunk-f66066a71923e6ba91c10ea32baf895d (Princess Catherine of Schleswig-Holstein-Sonderburg-Beck); evidence=She was a daughter of Duke Peter August of Holstein-Beck, who was a Russian field marshal and Governor of Estonia, and his second wife, Countess Natalia Golovina.
- hop 2: Peter August --country of citizenship--> Prussia; doc=chunk-0e7eb8b35e703c362fb0f9651412180a (Peter August, Duke of Schleswig-Holstein-Sonderburg-Beck); evidence=Born in Königsberg, Brandenburg-Prussia, Peter August became Governor General of Reval (Tallinn), Governor of Estonia, and a Field Marshal in the Russian Imperial Army.

### DEVELOPMENT 57eba38e0bb011ebab90acde48001122
问题：Who is the paternal grandfather of Princess Catherine Of Schleswig-Holstein-Sonderburg-Beck?
基准答案：Frederick Louis
路径：9a8ba34b2941164d0eb4；自动完整锚点：True
- hop 1: Princess Catherine of Schleswig-Holstein-Sonderburg-Beck --father--> Peter August; doc=chunk-f66066a71923e6ba91c10ea32baf895d (Princess Catherine of Schleswig-Holstein-Sonderburg-Beck); evidence=She was a daughter of Duke Peter August of Holstein-Beck, who was a Russian field marshal and Governor of Estonia, and his second wife, Countess Natalia Golovina.
- hop 2: Peter August --father--> Frederick Louis; doc=chunk-0e7eb8b35e703c362fb0f9651412180a (Peter August, Duke of Schleswig-Holstein-Sonderburg-Beck); evidence=He was the fifth and youngest son of Frederick Louis, Duke of Schleswig-Holstein-Sonderburg-Beck and his wife Duchess Louise Charlotte of Schleswig-Holstein-Sonderburg-Augustenburg.

### VALIDATION b62550940bdd11eba7f7acde48001122
问题：Where did Princess Catherine Of Schleswig-Holstein-Sonderburg-Beck's father die?
基准答案：Reval
路径：196a46e79b561056990b；自动完整锚点：True
- hop 1: Princess Catherine of Schleswig-Holstein-Sonderburg-Beck --father--> Peter August; doc=chunk-f66066a71923e6ba91c10ea32baf895d (Princess Catherine of Schleswig-Holstein-Sonderburg-Beck); evidence=She was a daughter of Duke Peter August of Holstein-Beck, who was a Russian field marshal and Governor of Estonia, and his second wife, Countess Natalia Golovina.
- hop 2: Peter August --place of death--> Reval; doc=chunk-0e7eb8b35e703c362fb0f9651412180a (Peter August, Duke of Schleswig-Holstein-Sonderburg-Beck); evidence=Born in Königsberg, Brandenburg-Prussia, Peter August became Governor General of Reval (Tallinn), Governor of Estonia, and a Field Marshal in the Russian Imperial Army.

## R_236d37dd98bf30c35a02（2wiki; score 28; 3 QA）
关系：mei shaowu --father--> mei lanfang

### DEVELOPMENT 083492420bdd11eba7f7acde48001122
问题：What is the place of birth of Mei Shaowu's father?
基准答案：Peking
路径：2e246575b84190391da5；自动完整锚点：True
- hop 1: Mei Shaowu --father--> Mei Lanfang; doc=chunk-ef2cfed14a603cb5a6efb179abb80588 (Mei Shaowu); evidence=Mei Shaowu (22 December 1928 - 28 September 2005) was a Chinese translator, author and scholar who was honorary president of the Mei Lanfang Memorial Hall  and president of the Mei Lanfang Literature and Art Research Association .
- hop 2: Mei Lanfang --place of birth--> Peking; doc=chunk-863bcda81262fb03ec2fe321b2d065c7 (Mei Lanfang); evidence=Mei Lan (22 October 1894 – 8 August 1961), better known by his stage name Mei Lanfang, was a notable Peking opera artist in modern Chinese theater.

### DEVELOPMENT 6df147200bdc11eba7f7acde48001122
问题：Where was the place of burial of Mei Shaowu's father?
基准答案：Peking
路径：da315136ca4ec79c8878；自动完整锚点：True
- hop 1: Mei Shaowu --father--> Mei Lanfang; doc=chunk-ef2cfed14a603cb5a6efb179abb80588 (Mei Shaowu); evidence=Mei Shaowu (22 December 1928 - 28 September 2005) was a Chinese translator, author and scholar who was honorary president of the Mei Lanfang Memorial Hall  and president of the Mei Lanfang Literature and Art Research Association .
- hop 2: Mei Lanfang --place of burial--> Peking; doc=chunk-863bcda81262fb03ec2fe321b2d065c7 (Mei Lanfang); evidence=Mei Lan (22 October 1894 – 8 August 1961), better known by his stage name Mei Lanfang, was a notable Peking opera artist in modern Chinese theater.

### VALIDATION 6912ce9a0bdc11eba7f7acde48001122
问题：Where did Mei Shaowu's father die?
基准答案：Peking
路径：d74ae3bf17a05422e8e6；自动完整锚点：True
- hop 1: Mei Shaowu --father--> Mei Lanfang; doc=chunk-ef2cfed14a603cb5a6efb179abb80588 (Mei Shaowu); evidence=Mei Shaowu (22 December 1928 - 28 September 2005) was a Chinese translator, author and scholar who was honorary president of the Mei Lanfang Memorial Hall  and president of the Mei Lanfang Literature and Art Research Association .
- hop 2: Mei Lanfang --place of death--> Peking; doc=chunk-863bcda81262fb03ec2fe321b2d065c7 (Mei Lanfang); evidence=Mei Lan (22 October 1894 – 8 August 1961), better known by his stage name Mei Lanfang, was a notable Peking opera artist in modern Chinese theater.

## R_2abc4ad2a21e01cb7614（2wiki; score 28; 3 QA）
关系：katherine de stafford --spouse--> michael de la pole, 2nd earl of suffolk

### DEVELOPMENT ba4e87c60bdd11eba7f7acde48001122
问题：Where was the husband of Katherine De Stafford born?
基准答案：English
路径：8b3c26e9a1363319fda1；自动完整锚点：True
- hop 1: Katherine de Stafford --spouse--> Michael de la Pole, 2nd Earl of Suffolk; doc=chunk-6107f6b59f3b5f92d3a2728e123c0ef8 (Katherine de Stafford); evidence=By her marriage to Michael de la Pole, 2nd Earl of Suffolk, she became known as the Countess of Suffolk.
- hop 2: Michael de la Pole, 2nd Earl of Suffolk --place of birth--> English; doc=chunk-51cf1f6d17040e0a12c0bd91d8d3be6c (Michael de la Pole, 2nd Earl of Suffolk); evidence=Michael de la Pole, 2nd Earl of Suffolk (1367 – 17 September 1415) was an English nobleman who supported Henry IV

### DEVELOPMENT f481b6100bd911eba7f7acde48001122
问题：Which country Katherine De Stafford's husband is from?
基准答案：English
路径：5416ca2a283dc8e8095f；自动完整锚点：True
- hop 1: Katherine de Stafford --spouse--> Michael de la Pole, 2nd Earl of Suffolk; doc=chunk-6107f6b59f3b5f92d3a2728e123c0ef8 (Katherine de Stafford); evidence=By her marriage to Michael de la Pole, 2nd Earl of Suffolk, she became known as the Countess of Suffolk.
- hop 2: Michael de la Pole, 2nd Earl of Suffolk --country of citizenship--> English; doc=chunk-51cf1f6d17040e0a12c0bd91d8d3be6c (Michael de la Pole, 2nd Earl of Suffolk); evidence=Michael de la Pole, 2nd Earl of Suffolk (1367 – 17 September 1415) was an English nobleman who supported Henry IV

### VALIDATION b6f600860bdd11eba7f7acde48001122
问题：Where did Katherine De Stafford's husband die?
基准答案：Harfleur
路径：aa5118b599f551a48cbc；自动完整锚点：True
- hop 1: Katherine de Stafford --spouse--> Michael de la Pole, 2nd Earl of Suffolk; doc=chunk-6107f6b59f3b5f92d3a2728e123c0ef8 (Katherine de Stafford); evidence=By her marriage to Michael de la Pole, 2nd Earl of Suffolk, she became known as the Countess of Suffolk.
- hop 2: Michael de la Pole, 2nd Earl of Suffolk --place of death--> Harfleur; doc=chunk-51cf1f6d17040e0a12c0bd91d8d3be6c (Michael de la Pole, 2nd Earl of Suffolk); evidence=He died during the Siege of Harfleur in 1415.

## R_417a9af21448b4c79acf（2wiki; score 28; 3 QA）
关系：henry of blois --father--> stephen

### DEVELOPMENT cafca31a0bdc11eba7f7acde48001122
问题：Where was the place of death of Henry Of Blois's father?
基准答案：Ramla
路径：079b7c78891d63ce0e7a；自动完整锚点：True
- hop 1: Henry of Blois --father--> Stephen; doc=chunk-5cb03a009b1a66a1ee842a0f0f77308f (Henry of Blois); evidence=He was a younger son of Stephen Henry, Count of Blois by Adela of Normandy, daughter of William the Conqueror and Matilda of Flanders.
- hop 2: Stephen --place of death--> Ramla; doc=chunk-593aa5287edb455b33a02c20efe1293b (Stephen, Count of Blois); evidence=In 1102, Stephen was killed at the Second Battle of Ramla at the age of fifty-seven.

### VALIDATION 1736361e0bde11eba7f7acde48001122
问题：Which country Henry Of Blois's father is from?
基准答案：French
路径：ffa3ef907614dcb86a2f；自动完整锚点：True
- hop 1: Henry of Blois --father--> Stephen; doc=chunk-5cb03a009b1a66a1ee842a0f0f77308f (Henry of Blois); evidence=He was a younger son of Stephen Henry, Count of Blois by Adela of Normandy, daughter of William the Conqueror and Matilda of Flanders.
- hop 2: Stephen --country of citizenship--> French; doc=chunk-593aa5287edb455b33a02c20efe1293b (Stephen, Count of Blois); evidence=Stephen II Henry (in French, "Étienne Henri", in Medieval French, "Estienne Henri"; – 19 May 1102), Count of Blois and Count of Chartres, was the son of Theobald III, count of Blois, and Gersent of Le Mans.

### VALIDATION 9b659c320bdd11eba7f7acde48001122
问题：Where was the place of burial of Henry Of Blois's father?
基准答案：Ramla
路径：77c54f48d7f44d4c13a0；自动完整锚点：True
- hop 1: Henry of Blois --father--> Stephen; doc=chunk-5cb03a009b1a66a1ee842a0f0f77308f (Henry of Blois); evidence=He was a younger son of Stephen Henry, Count of Blois by Adela of Normandy, daughter of William the Conqueror and Matilda of Flanders.
- hop 2: Stephen --place of burial--> Ramla; doc=chunk-593aa5287edb455b33a02c20efe1293b (Stephen, Count of Blois); evidence=In 1102, Stephen was killed at the Second Battle of Ramla at the age of fifty-seven.

## R_430899c5eaa1cb593270（2wiki; score 28; 3 QA）
关系：marie of blois, duchess of anjou --spouse--> louis i

### DEVELOPMENT 80be09780bdd11eba7f7acde48001122
问题：Where was the husband of Marie Of Blois, Duchess Of Anjou born?
基准答案：Vincennes
路径：e78465c02d07dc56895c；自动完整锚点：True
- hop 1: Marie of Blois, Duchess of Anjou --spouse--> Louis I; doc=chunk-23b11a99ff5c116c1ad9c712cae1c9e3 (Marie of Blois, Duchess of Anjou); evidence=Through marriage to Louis I, Duke of Anjou, she became Duchess of Anjou, Countess of Maine, Duchess of Touraine, titular Queen of Naples and Jerusalem and Countess of Provence.
- hop 2: Louis I --place of birth--> Vincennes; doc=chunk-52350509ffefec3b0e9e088168e51f58 (Louis I of Anjou); evidence=Born at the Château de Vincennes, Louis was the first of the Angevin branch of the French royal house.

### DEVELOPMENT cf2f578a0bdb11eba7f7acde48001122
问题：What nationality is Marie Of Blois, Duchess Of Anjou's husband?
基准答案：France
路径：87778545e63177a3e678；自动完整锚点：True
- hop 1: Marie of Blois, Duchess of Anjou --spouse--> Louis I; doc=chunk-23b11a99ff5c116c1ad9c712cae1c9e3 (Marie of Blois, Duchess of Anjou); evidence=Through marriage to Louis I, Duke of Anjou, she became Duchess of Anjou, Countess of Maine, Duchess of Touraine, titular Queen of Naples and Jerusalem and Countess of Provence.
- hop 2: Louis I --country of citizenship--> France; doc=chunk-52350509ffefec3b0e9e088168e51f58 (Louis I of Anjou); evidence=Louis I (23 July 1339 – 20 September 1384) was the second son of John II of France and Bonne of Bohemia.

### VALIDATION b83a9e940baf11ebab90acde48001122
问题：Who is the mother-in-law of Marie Of Blois, Duchess Of Anjou?
基准答案：Bonne of Bohemia
路径：6f0d1e4f178d799da4fb；自动完整锚点：True
- hop 1: Marie of Blois, Duchess of Anjou --spouse--> Louis I; doc=chunk-23b11a99ff5c116c1ad9c712cae1c9e3 (Marie of Blois, Duchess of Anjou); evidence=Through marriage to Louis I, Duke of Anjou, she became Duchess of Anjou, Countess of Maine, Duchess of Touraine, titular Queen of Naples and Jerusalem and Countess of Provence.
- hop 2: Louis I --mother--> Bonne of Bohemia; doc=chunk-52350509ffefec3b0e9e088168e51f58 (Louis I of Anjou); evidence=Louis I (23 July 1339 – 20 September 1384) was the second son of John II of France and Bonne of Bohemia.

## R_45b49bff2e7af4141e7b（2wiki; score 28; 3 QA）
关系：philip of ibelin --mother--> maria komnene

### DEVELOPMENT a5bed06e0bdc11eba7f7acde48001122
问题：What nationality is Philip Of Ibelin (1180–1227)'s mother?
基准答案：Byzantine
路径：d7afe72f3dfe0fc51777；自动完整锚点：True
- hop 1: Philip of Ibelin --mother--> Maria Komnene; doc=chunk-b0fe057df80c6b4300e1b407d03d9380 (Philip of Ibelin (1180–1227)); evidence=As a younger son of Balian of Ibelin and the dowager queen Maria Komnene, he came from the high Crusader nobility of the Kingdom of Jerusalem.
- hop 2: Maria Komnene --country of citizenship--> Byzantine; doc=chunk-7a6457e854e6e8033d53582dee7e714a (Maria Komnene, Queen of Jerusalem); evidence=She was the daughter of John Doukas Komnenos, sometime Byzantine "dux" in Cyprus, and Maria Taronitissa.

### DEVELOPMENT d6b4117a0baf11ebab90acde48001122
问题：Who is the maternal grandfather of Philip Of Ibelin (1180–1227)?
基准答案：John Doukas Komnenos
路径：cc87afffe306eaaa2027；自动完整锚点：True
- hop 1: Philip of Ibelin --mother--> Maria Komnene; doc=chunk-b0fe057df80c6b4300e1b407d03d9380 (Philip of Ibelin (1180–1227)); evidence=As a younger son of Balian of Ibelin and the dowager queen Maria Komnene, he came from the high Crusader nobility of the Kingdom of Jerusalem.
- hop 2: Maria Komnene --father--> John Doukas Komnenos; doc=chunk-7a6457e854e6e8033d53582dee7e714a (Maria Komnene, Queen of Jerusalem); evidence=She was the daughter of John Doukas Komnenos, sometime Byzantine "dux" in Cyprus, and Maria Taronitissa.

### VALIDATION 89585fde0bb011ebab90acde48001122
问题：Who is Philip Of Ibelin (1180–1227)'s maternal grandmother?
基准答案：Maria Taronitissa
路径：8a93b41aa8bc6894b5e2；自动完整锚点：True
- hop 1: Philip of Ibelin --mother--> Maria Komnene; doc=chunk-b0fe057df80c6b4300e1b407d03d9380 (Philip of Ibelin (1180–1227)); evidence=As a younger son of Balian of Ibelin and the dowager queen Maria Komnene, he came from the high Crusader nobility of the Kingdom of Jerusalem.
- hop 2: Maria Komnene --mother--> Maria Taronitissa; doc=chunk-7a6457e854e6e8033d53582dee7e714a (Maria Komnene, Queen of Jerusalem); evidence=She was the daughter of John Doukas Komnenos, sometime Byzantine "dux" in Cyprus, and Maria Taronitissa.

## R_63d7ccd7f2ad10448d1e（2wiki; score 28; 3 QA）
关系：leicester devereux, 7th viscount hereford --father--> leicester devereux, 6th viscount hereford

### DEVELOPMENT 556b75e00baf11ebab90acde48001122
问题：Who is the paternal grandfather of Leicester Devereux, 7Th Viscount Hereford?
基准答案：Walter Devereux, 5th Viscount Hereford
路径：804464dcb87d49e9ff69；自动完整锚点：True
- hop 1: Leicester Devereux, 7th Viscount Hereford --father--> Leicester Devereux, 6th Viscount Hereford; doc=chunk-7355d3551836da1f59e4cdc15c71f90d (Leicester Devereux, 7th Viscount Hereford); evidence=He was the eldest son of Leicester Devereux, 6th Viscount Hereford (1617–1676) and succeeded to the title as an infant.
- hop 2: Leicester Devereux, 6th Viscount Hereford --father--> Walter Devereux, 5th Viscount Hereford; doc=chunk-bf54089a6724651c8cfa07e823ce2d1d (Leicester Devereux, 6th Viscount Hereford); evidence=He was the second son of Walter Devereux, 5th Viscount Hereford (1578–1658).

### VALIDATION 7e83cbd40bb011ebab90acde48001122
问题：Who is Leicester Devereux, 7Th Viscount Hereford's uncle?
基准答案：Walter Devereux
路径：198c8c95ae75d967d718；自动完整锚点：True
- hop 1: Leicester Devereux, 7th Viscount Hereford --father--> Leicester Devereux, 6th Viscount Hereford; doc=chunk-7355d3551836da1f59e4cdc15c71f90d (Leicester Devereux, 7th Viscount Hereford); evidence=He was the eldest son of Leicester Devereux, 6th Viscount Hereford (1617–1676) and succeeded to the title as an infant.
- hop 2: Leicester Devereux, 6th Viscount Hereford --sibling--> Walter Devereux; doc=chunk-bf54089a6724651c8cfa07e823ce2d1d (Leicester Devereux, 6th Viscount Hereford); evidence=He was the second son of Walter Devereux, 5th Viscount Hereford (1578–1658).

### VALIDATION f0696baa0bdd11eba7f7acde48001122
问题：What is the date of death of Leicester Devereux, 7Th Viscount Hereford's father?
基准答案：1 December 1676
路径：10e4d57939cd2eef3ee0；自动完整锚点：True
- hop 1: Leicester Devereux, 7th Viscount Hereford --father--> Leicester Devereux, 6th Viscount Hereford; doc=chunk-7355d3551836da1f59e4cdc15c71f90d (Leicester Devereux, 7th Viscount Hereford); evidence=He was the eldest son of Leicester Devereux, 6th Viscount Hereford (1617–1676) and succeeded to the title as an infant.
- hop 2: Leicester Devereux, 6th Viscount Hereford --date of death--> 1 December 1676; doc=chunk-bf54089a6724651c8cfa07e823ce2d1d (Leicester Devereux, 6th Viscount Hereford); evidence=Leicester Devereux, 6th Viscount Hereford (1617 – 1 December 1676) was a British Peer.

## R_693cffb25de7757ffd8f（2wiki; score 28; 3 QA）
关系：frederick, prince of hohenzollern --mother--> princess maria teresa of bourbon-two sicilies

### DEVELOPMENT 3d1e4ebc0bb011ebab90acde48001122
问题：Who is Frederick, Prince Of Hohenzollern's maternal grandmother?
基准答案：Duchess Mathilde Ludovika in Bavaria
路径：0330a31e92df7239071b；自动完整锚点：True
- hop 1: Frederick, Prince of Hohenzollern --mother--> Princess Maria Teresa of Bourbon-Two Sicilies; doc=chunk-5cb21921eff4a0e962da5c8022cd2e6a (Frederick, Prince of Hohenzollern); evidence=Frederick, Prince of Hohenzollern  (30 August 1891 in Heiligendamm, Mecklenburg-Schwerin – 6 February 1965 in Krauchenwies, Baden-Württemberg, Germany) was the eldest son of William, Prince of Hohenzollern and Princess Maria Teresa of Bourbon-Two Sicilies.
- hop 2: Princess Maria Teresa of Bourbon-Two Sicilies --mother--> Duchess Mathilde Ludovika in Bavaria; doc=chunk-54af1869f626859a761f2bd50aefca11 (Princess Maria Teresa of Bourbon-Two Sicilies (1867–1909)); evidence=(15 January 1867, Zürich, Switzerland – 1 March 1909, Cannes, France) was the only child of Prince Louis of Bourbon-Two Sicilies, Count of Trani (heir apparent of the defunct throne of the Two Sicilies) and his wife Duchess Mathilde Ludovika in Bavaria.

### DEVELOPMENT 4bdda3640bdb11eba7f7acde48001122
问题：Where was the place of death of Frederick, Prince Of Hohenzollern's mother?
基准答案：Cannes
路径：cbcd949cc6fff5b4d4ff；自动完整锚点：True
- hop 1: Frederick, Prince of Hohenzollern --mother--> Princess Maria Teresa of Bourbon-Two Sicilies; doc=chunk-5cb21921eff4a0e962da5c8022cd2e6a (Frederick, Prince of Hohenzollern); evidence=Frederick, Prince of Hohenzollern  (30 August 1891 in Heiligendamm, Mecklenburg-Schwerin – 6 February 1965 in Krauchenwies, Baden-Württemberg, Germany) was the eldest son of William, Prince of Hohenzollern and Princess Maria Teresa of Bourbon-Two Sicilies.
- hop 2: Princess Maria Teresa of Bourbon-Two Sicilies --place of death--> Cannes; doc=chunk-54af1869f626859a761f2bd50aefca11 (Princess Maria Teresa of Bourbon-Two Sicilies (1867–1909)); evidence=(15 January 1867, Zürich, Switzerland – 1 March 1909, Cannes, France) was the only child of Prince Louis of Bourbon-Two Sicilies, Count of Trani (heir apparent of the defunct throne of the Two Sicilies) and his wife Duchess Mathilde Ludovika in Bavaria.

### VALIDATION 35d462f40bdd11eba7f7acde48001122
问题：What is the place of birth of Frederick, Prince Of Hohenzollern's mother?
基准答案：Zürich
路径：c29c0e75bd8280d07571；自动完整锚点：True
- hop 1: Frederick, Prince of Hohenzollern --mother--> Princess Maria Teresa of Bourbon-Two Sicilies; doc=chunk-5cb21921eff4a0e962da5c8022cd2e6a (Frederick, Prince of Hohenzollern); evidence=Frederick, Prince of Hohenzollern  (30 August 1891 in Heiligendamm, Mecklenburg-Schwerin – 6 February 1965 in Krauchenwies, Baden-Württemberg, Germany) was the eldest son of William, Prince of Hohenzollern and Princess Maria Teresa of Bourbon-Two Sicilies.
- hop 2: Princess Maria Teresa of Bourbon-Two Sicilies --place of birth--> Zürich; doc=chunk-54af1869f626859a761f2bd50aefca11 (Princess Maria Teresa of Bourbon-Two Sicilies (1867–1909)); evidence=(15 January 1867, Zürich, Switzerland – 1 March 1909, Cannes, France) was the only child of Prince Louis of Bourbon-Two Sicilies, Count of Trani (heir apparent of the defunct throne of the Two Sicilies) and his wife Duchess Mathilde Ludovika in Bavaria.

## R_8cba2e8bb5b2826d1421（2wiki; score 28; 3 QA）
关系：philip of naples and sicily, "duke of calabria --father--> charles iii of spain

### DEVELOPMENT 6086a7fa0bb011ebab90acde48001122
问题：Who is the mother of Infante Philip, Duke Of Calabria?
基准答案：Maria Amalia of Saxony
路径：5437455fb4cb7232a831；自动完整锚点：True
- hop 1: Philip of Naples and Sicily, "Duke of Calabria --father--> Charles III of Spain; doc=chunk-dc8078f55b44ddd9aac651b946058d57 (Infante Philip, Duke of Calabria); evidence=Philip of Naples and Sicily, "Duke of Calabria", Infante of Spain (13 June 1747 – 19 September 1777) was the eldest son and heir of Charles III of Spain, but was excluded from the succession to the thrones of Spain and Naples due to his imbecility.
- hop 1: Charles I --spouse--> Maria Amalia of Saxony; doc=chunk-fe8aed0ea501eee510a6b87e76a3239f (Charles III of Spain); evidence=In 1738 he married Princess Maria Amalia of Saxony, daughter of Augustus III of Poland and an educated, cultured woman who gave birth to 13 children, eight of whom reached adulthood.

### DEVELOPMENT 736afe9e0baf11ebab90acde48001122
问题：Who is Infante Philip, Duke Of Calabria's paternal grandfather?
基准答案：Philip V
路径：14de96004c2c746b774b；自动完整锚点：True
- hop 1: Philip of Naples and Sicily, "Duke of Calabria --father--> Charles III of Spain; doc=chunk-dc8078f55b44ddd9aac651b946058d57 (Infante Philip, Duke of Calabria); evidence=Philip of Naples and Sicily, "Duke of Calabria", Infante of Spain (13 June 1747 – 19 September 1777) was the eldest son and heir of Charles III of Spain, but was excluded from the succession to the thrones of Spain and Naples due to his imbecility.
- hop 1: Charles I --father--> Philip V; doc=chunk-fe8aed0ea501eee510a6b87e76a3239f (Charles III of Spain); evidence=He was the fifth son of Philip V of Spain, and the eldest son of Philip's second wife, Elisabeth Farnese.

### VALIDATION 5d46fb540baf11ebab90acde48001122
问题：Who is Infante Philip, Duke Of Calabria's paternal grandmother?
基准答案：Elisabeth Farnese
路径：b370a822ee6e614df2ac；自动完整锚点：True
- hop 1: Philip of Naples and Sicily, "Duke of Calabria --father--> Charles III of Spain; doc=chunk-dc8078f55b44ddd9aac651b946058d57 (Infante Philip, Duke of Calabria); evidence=Philip of Naples and Sicily, "Duke of Calabria", Infante of Spain (13 June 1747 – 19 September 1777) was the eldest son and heir of Charles III of Spain, but was excluded from the succession to the thrones of Spain and Naples due to his imbecility.
- hop 1: Charles I --mother--> Elisabeth Farnese; doc=chunk-fe8aed0ea501eee510a6b87e76a3239f (Charles III of Spain); evidence=He was the fifth son of Philip V of Spain, and the eldest son of Philip's second wife, Elisabeth Farnese.

## R_8df818c728146658b040（2wiki; score 28; 3 QA）
关系：isabella of bourbon --father--> charles i

### DEVELOPMENT dd2474c80baf11ebab90acde48001122
问题：Who is Isabella Of Bourbon's paternal grandmother?
基准答案：Marie, Duchess of Auvergne
路径：2c21d69af2b00c1de8bb；自动完整锚点：True
- hop 1: Isabella of Bourbon --father--> Charles I; doc=chunk-e714c7ff974973a8d38874dd08256a61 (Isabella of Bourbon); evidence=She was a daughter of Charles I, Duke of Bourbon and Agnes of Burgundy, and the mother of Mary of Burgundy, heiress of Burgundy.
- hop 2: Charles I --mother--> Marie, Duchess of Auvergne; doc=chunk-fa4278c4187b00c902ec462d5b7f52dd (Charles I, Duke of Bourbon); evidence=Charles de Bourbon (1401 – 4 December 1456, Château de Moulins) was the oldest son of John I, Duke of Bourbon and Marie, Duchess of Auvergne.

### VALIDATION 09736a060bde11eba7f7acde48001122
问题：Where was the place of death of Isabella Of Bourbon's father?
基准答案：Moulins
路径：42c11bf7831a2e289252；自动完整锚点：True
- hop 1: Isabella of Bourbon --father--> Charles I; doc=chunk-e714c7ff974973a8d38874dd08256a61 (Isabella of Bourbon); evidence=She was a daughter of Charles I, Duke of Bourbon and Agnes of Burgundy, and the mother of Mary of Burgundy, heiress of Burgundy.
- hop 2: Charles I --place of death--> Moulins; doc=chunk-fa4278c4187b00c902ec462d5b7f52dd (Charles I, Duke of Bourbon); evidence=Charles de Bourbon (1401 – 4 December 1456, Château de Moulins) was the oldest son of John I, Duke of Bourbon and Marie, Duchess of Auvergne.

### VALIDATION 0d72c2660baf11ebab90acde48001122
问题：Who is Isabella Of Bourbon's paternal grandfather?
基准答案：John I, Duke of Bourbon
路径：bfe5de049a1fde71a93f；自动完整锚点：True
- hop 1: Isabella of Bourbon --father--> Charles I; doc=chunk-e714c7ff974973a8d38874dd08256a61 (Isabella of Bourbon); evidence=She was a daughter of Charles I, Duke of Bourbon and Agnes of Burgundy, and the mother of Mary of Burgundy, heiress of Burgundy.
- hop 2: Charles I --father--> John I, Duke of Bourbon; doc=chunk-fa4278c4187b00c902ec462d5b7f52dd (Charles I, Duke of Bourbon); evidence=Charles de Bourbon (1401 – 4 December 1456, Château de Moulins) was the oldest son of John I, Duke of Bourbon and Marie, Duchess of Auvergne.

## R_a212a383d4ce78af4155（2wiki; score 28; 3 QA）
关系：around a small mountain --director--> jacques rivette

### DEVELOPMENT 3df315380bd911eba7f7acde48001122
问题：What is the cause of death of director of film Around A Small Mountain?
基准答案：Alzheimer
路径：bd1bb335471c941b7c7d；自动完整锚点：True
- hop 1: Around a Small Mountain --director--> Jacques Rivette; doc=chunk-922fdd86242988b20b23d7bf1612b78e (Around a Small Mountain); evidence=Around a Small Mountain  is a 2009 French drama film directed by Jacques Rivette, which was his final film before his death on 29 January 2016, and starred Jane Birkin and Sergio Castellitto.
- hop 2: Jacques Rivette --cause of death--> Alzheimer; doc=chunk-2e0d12177f3544e917cce4a75bd8b770 (Jacques Rivette); evidence=He retired after completing "Around a Small Mountain" (2009), and it was revealed three years later that he had Alzheimer's disease.

### DEVELOPMENT cbdda6fa0bda11eba7f7acde48001122
问题：Where does the director of film Around A Small Mountain work at?
基准答案：Cahiers du cinéma
路径：aa2b80a0a6e1ff43890d；自动完整锚点：True
- hop 1: Around a Small Mountain --director--> Jacques Rivette; doc=chunk-922fdd86242988b20b23d7bf1612b78e (Around a Small Mountain); evidence=Around a Small Mountain  is a 2009 French drama film directed by Jacques Rivette, which was his final film before his death on 29 January 2016, and starred Jane Birkin and Sergio Castellitto.
- hop 2: Jacques Rivette --employer--> Cahiers du cinéma; doc=chunk-2e0d12177f3544e917cce4a75bd8b770 (Jacques Rivette); evidence=Jacques Rivette (1 March 1928 – 29 January 2016) was a French film director and film critic most commonly associated with the French New Wave and the film magazine "Cahiers du Cinéma".

### VALIDATION c22067860bdc11eba7f7acde48001122
问题：Who is the spouse of the director of film Around A Small Mountain?
基准答案：Marilù Parolini
路径：db1d57e11f850868664f；自动完整锚点：True
- hop 1: Around a Small Mountain --director--> Jacques Rivette; doc=chunk-922fdd86242988b20b23d7bf1612b78e (Around a Small Mountain); evidence=Around a Small Mountain  is a 2009 French drama film directed by Jacques Rivette, which was his final film before his death on 29 January 2016, and starred Jane Birkin and Sergio Castellitto.
- hop 2: Jacques Rivette --spouse--> Marilù Parolini; doc=chunk-2e0d12177f3544e917cce4a75bd8b770 (Jacques Rivette); evidence=Very private about his personal life, Rivette was briefly married to photographer and screenwriter Marilù Parolini during the early 1960s and later married Véronique Manniez.

## R_aa3b31c1ca819c04c5a1（2wiki; score 28; 3 QA）
关系：henry de beaumont, 5th earl of warwick --father--> waleran de beaumont, 4th earl of warwick

### DEVELOPMENT 9562e2ea0bb011ebab90acde48001122
问题：Who is Henry De Beaumont, 5Th Earl Of Warwick's uncle?
基准答案：William de Beaumont, 3rd Earl of Warwick
路径：a373846fd3bc6bdc585f；自动完整锚点：True
- hop 1: Henry de Beaumont, 5th Earl of Warwick --father--> Waleran de Beaumont, 4th Earl of Warwick; doc=chunk-0b9e2d8fb134d0091ee67753b070a03b (Henry de Beaumont, 5th Earl of Warwick); evidence=Henry de Beaumont, 5th Earl of Warwick (c. 1192 – 10 October 1229), Earl of Warwick, and by marriage Lord of Hocknorton (Hook Norton) and Hedenton (Headington) in Oxfordshire, was the son of Waleran de Beaumont, 4th Earl of Warwick and Margaret.
- hop 2: Waleran de Beaumont, 4th Earl of Warwick --sibling--> William de Beaumont, 3rd Earl of Warwick; doc=chunk-2fbdf38e79c756e099279470e7647007 (Waleran de Beaumont, 4th Earl of Warwick); evidence=After the death of his brother, William de Beaumont, 3rd Earl of Warwick, an impostor arose, claiming to be the deceased Earl; he gave Waleran a great deal of trouble in maintaining his claim.

### DEVELOPMENT fa1c43b80bae11ebab90acde48001122
问题：Who is Henry De Beaumont, 5Th Earl Of Warwick's paternal grandmother?
基准答案：Gundred de Warenne
路径：ad665eee42821728ed92；自动完整锚点：True
- hop 1: Henry de Beaumont, 5th Earl of Warwick --father--> Waleran de Beaumont, 4th Earl of Warwick; doc=chunk-0b9e2d8fb134d0091ee67753b070a03b (Henry de Beaumont, 5th Earl of Warwick); evidence=Henry de Beaumont, 5th Earl of Warwick (c. 1192 – 10 October 1229), Earl of Warwick, and by marriage Lord of Hocknorton (Hook Norton) and Hedenton (Headington) in Oxfordshire, was the son of Waleran de Beaumont, 4th Earl of Warwick and Margaret.
- hop 2: Waleran de Beaumont, 4th Earl of Warwick --mother--> Gundred de Warenne; doc=chunk-2fbdf38e79c756e099279470e7647007 (Waleran de Beaumont, 4th Earl of Warwick); evidence=Waleran de Beaumont, 4th Earl of Warwick (1153 – 12 December 1204) was the younger son of Roger de Beaumont, 2nd Earl of Warwick and Gundred de Warenne, daughter of William de Warenne, 2nd Earl of Surrey and Elizabeth de Vermandois.

### VALIDATION 968068d20bdd11eba7f7acde48001122
问题：What nationality is Henry De Beaumont, 5Th Earl Of Warwick's father?
基准答案：England
路径：b9f1a226a1a7a22da051；自动完整锚点：True
- hop 1: Henry de Beaumont, 5th Earl of Warwick --father--> Waleran de Beaumont, 4th Earl of Warwick; doc=chunk-0b9e2d8fb134d0091ee67753b070a03b (Henry de Beaumont, 5th Earl of Warwick); evidence=Henry de Beaumont, 5th Earl of Warwick (c. 1192 – 10 October 1229), Earl of Warwick, and by marriage Lord of Hocknorton (Hook Norton) and Hedenton (Headington) in Oxfordshire, was the son of Waleran de Beaumont, 4th Earl of Warwick and Margaret.
- hop 2: Waleran de Beaumont, 4th Earl of Warwick --country of citizenship--> England; doc=chunk-2fbdf38e79c756e099279470e7647007 (Waleran de Beaumont, 4th Earl of Warwick); evidence=His position in the Court is attested by his bearing the right hand Sword of State at the Coronation of John, King of England, 27 May 1199.

## R_af57a1cdfd28b57c2d5d（2wiki; score 28; 3 QA）
关系：up, down, fragile --director--> jacques rivette

### DEVELOPMENT 7c798d620bdb11eba7f7acde48001122
问题：Why did the director of film Up, Down, Fragile die?
基准答案：Alzheimer
路径：fa46a77da788ffd2c407；自动完整锚点：True
- hop 1: Up, Down, Fragile --director--> Jacques Rivette; doc=chunk-d8474b8438065216ae574887edd59f10 (Up, Down, Fragile); evidence=Up, Down, Fragile  is a 1995 French film directed by Jacques Rivette.
- hop 2: Jacques Rivette --cause of death--> Alzheimer; doc=chunk-2e0d12177f3544e917cce4a75bd8b770 (Jacques Rivette); evidence=He retired after completing "Around a Small Mountain" (2009), and it was revealed three years later that he had Alzheimer's disease.

### DEVELOPMENT e66704f20bdb11eba7f7acde48001122
问题：Where does the director of film Up, Down, Fragile work at?
基准答案：Cahiers du cinéma
路径：b30e8d24391fffb7d251；自动完整锚点：True
- hop 1: Up, Down, Fragile --director--> Jacques Rivette; doc=chunk-d8474b8438065216ae574887edd59f10 (Up, Down, Fragile); evidence=Up, Down, Fragile  is a 1995 French film directed by Jacques Rivette.
- hop 2: Jacques Rivette --employer--> Cahiers du cinéma; doc=chunk-2e0d12177f3544e917cce4a75bd8b770 (Jacques Rivette); evidence=Jacques Rivette (1 March 1928 – 29 January 2016) was a French film director and film critic most commonly associated with the French New Wave and the film magazine "Cahiers du Cinéma".

### VALIDATION 4b97c01e0bdc11eba7f7acde48001122
问题：Who is the spouse of the director of film Up, Down, Fragile?
基准答案：Marilù Parolini
路径：7e004d4e6d5d72e7ce0b；自动完整锚点：True
- hop 1: Up, Down, Fragile --director--> Jacques Rivette; doc=chunk-d8474b8438065216ae574887edd59f10 (Up, Down, Fragile); evidence=Up, Down, Fragile  is a 1995 French film directed by Jacques Rivette.
- hop 2: Jacques Rivette --spouse--> Marilù Parolini; doc=chunk-2e0d12177f3544e917cce4a75bd8b770 (Jacques Rivette); evidence=Very private about his personal life, Rivette was briefly married to photographer and screenwriter Marilù Parolini during the early 1960s and later married Véronique Manniez.

## R_c4a923940239cfdfc106（2wiki; score 28; 3 QA）
关系：maurice de saxe --father--> augustus ii the strong

### DEVELOPMENT 767864440bde11eba7f7acde48001122
问题：Where was the place of death of Maurice De Saxe's father?
基准答案：Warsaw
路径：dfdede514fbfe4f55f26；自动完整锚点：True
- hop 1: Maurice de Saxe --father--> Augustus II the Strong; doc=chunk-7e3a83f02a6e48a4c4e84bfcbafbe180 (Maurice de Saxe); evidence=Maurice, Count of Saxony (28 October 1696 – 20 November 1750) was a notable soldier and officer as well as the son of Augustus II the Strong, King of Poland and Elector of Saxony.
- hop 2: Augustus II the Strong --place of death--> Warsaw; doc=chunk-3fa4de53de4dc9440d6107f473abb3d2 (Augustus II the Strong); evidence=Augustus also amassed an impressive art collection and built lavish baroque palaces in Dresden and Warsaw.

### DEVELOPMENT 8ede14580bdd11eba7f7acde48001122
问题：Where was the father of Maurice De Saxe born?
基准答案：Dresden
路径：49998b66d3f305201a79；自动完整锚点：True
- hop 1: Maurice de Saxe --father--> Augustus II the Strong; doc=chunk-7e3a83f02a6e48a4c4e84bfcbafbe180 (Maurice de Saxe); evidence=Maurice, Count of Saxony (28 October 1696 – 20 November 1750) was a notable soldier and officer as well as the son of Augustus II the Strong, King of Poland and Elector of Saxony.
- hop 2: Augustus II the Strong --place of birth--> Dresden; doc=chunk-3fa4de53de4dc9440d6107f473abb3d2 (Augustus II the Strong); evidence=He established the Saxon capital of Dresden as a major cultural centre, attracting artists from across Europe to his court.

### VALIDATION 00ef78f80bdd11eba7f7acde48001122
问题：Where was the place of burial of Maurice De Saxe's father?
基准答案：Wawel Cathedral
路径：b7388a80418fa9ac3fd0；自动完整锚点：True
- hop 1: Maurice de Saxe --father--> Augustus II the Strong; doc=chunk-7e3a83f02a6e48a4c4e84bfcbafbe180 (Maurice de Saxe); evidence=Maurice, Count of Saxony (28 October 1696 – 20 November 1750) was a notable soldier and officer as well as the son of Augustus II the Strong, King of Poland and Elector of Saxony.
- hop 2: Augustus II the Strong --place of burial--> Wawel Cathedral; doc=chunk-3fa4de53de4dc9440d6107f473abb3d2 (Augustus II the Strong); evidence=He was buried in Poland's royal Wawel Cathedral in Kraków, but his heart rests in the Dresden Cathedral.

## R_c515670397093ae475c4（2wiki; score 28; 3 QA）
关系：mary todd "mamie" lincoln isham --father--> robert todd lincoln

### DEVELOPMENT 519026fa0baf11ebab90acde48001122
问题：Who is Mamie Lincoln Isham's mother?
基准答案：Mary Eunice Harlan
路径：fa454631ab362a31b73d；自动完整锚点：True
- hop 1: Mary Todd "Mamie" Lincoln Isham --father--> Robert Todd Lincoln; doc=chunk-3a9687e78a212e68af149f8bacbe09d2 (Mamie Lincoln Isham); evidence=Mary Todd "Mamie" Lincoln Isham (October 15, 1869 – November 21, 1938) was a granddaughter of Abraham Lincoln, the first daughter of Robert Todd Lincoln and the mother of Lincoln Isham.
- hop 2: Robert Todd Lincoln --spouse--> Mary Eunice Harlan; doc=chunk-b6cda293f39bca0fb0f1e3ba7dd60957 (Robert Todd Lincoln); evidence=After the war, Lincoln married Mary Eunice Harlan, and they had three children together, two of whom survived to adulthood.

### DEVELOPMENT 9634ee940baf11ebab90acde48001122
问题：Who is Mamie Lincoln Isham's paternal grandmother?
基准答案：Mary Todd Lincoln
路径：40709eded4f40c32140b；自动完整锚点：True
- hop 1: Mary Todd "Mamie" Lincoln Isham --father--> Robert Todd Lincoln; doc=chunk-3a9687e78a212e68af149f8bacbe09d2 (Mamie Lincoln Isham); evidence=Mary Todd "Mamie" Lincoln Isham (October 15, 1869 – November 21, 1938) was a granddaughter of Abraham Lincoln, the first daughter of Robert Todd Lincoln and the mother of Lincoln Isham.
- hop 2: Robert Todd Lincoln --mother--> Mary Todd Lincoln; doc=chunk-b6cda293f39bca0fb0f1e3ba7dd60957 (Robert Todd Lincoln); evidence=The first son of President Abraham Lincoln and Mary Todd Lincoln, Robert Lincoln was born in Springfield, Illinois, and graduated from Harvard College before serving on the staff of Ulysses S. Grant as a captain in the Union Army in the closing days of the American Civil War.

### VALIDATION fd9660300bdd11eba7f7acde48001122
问题：Where was the place of death of Mamie Lincoln Isham's father?
基准答案：Manchester
路径：adf1a5ad800597763743；自动完整锚点：True
- hop 1: Mary Todd "Mamie" Lincoln Isham --father--> Robert Todd Lincoln; doc=chunk-3a9687e78a212e68af149f8bacbe09d2 (Mamie Lincoln Isham); evidence=Mary Todd "Mamie" Lincoln Isham (October 15, 1869 – November 21, 1938) was a granddaughter of Abraham Lincoln, the first daughter of Robert Todd Lincoln and the mother of Lincoln Isham.
- hop 2: Robert Todd Lincoln --place of death--> Manchester; doc=chunk-b6cda293f39bca0fb0f1e3ba7dd60957 (Robert Todd Lincoln); evidence=In Lincoln's later years he resided at homes in Washington, D.C. and Manchester, Vermont; the Manchester home, Hildene, was added to the National Register of Historic Places in 1977.

## R_14f1a000227355ff0aca（2wiki; score 26; 2 QA）
关系：archduke carl ludwig of austria --mother--> zita of bourbon-parma

### DEVELOPMENT 87a7e2680bb011ebab90acde48001122
问题：Who is the mother-in-law of Archduchess Yolande Of Austria?
基准答案：Zita of Bourbon-Parma
路径：2167d00ea7fcbd84dd0c；自动完整锚点：True
- hop 1: Archduchess Yolande of Austria --spouse--> Archduke Carl Ludwig of Austria; doc=chunk-68819f6b38b16a4cc61ee7496888cc4f (Archduchess Yolande of Austria); evidence=Archduchess Yolande of Austria (née Princesse Yolande Marie Jeanne Charlotte de Ligne; born 6 May 1923) is the widow of Archduke Carl Ludwig of Austria.
- hop 2: Archduke Carl Ludwig of Austria --mother--> Zita of Bourbon-Parma; doc=chunk-e0b34a57f7b83bcba9c69c4472b7ad08 (Archduke Carl Ludwig of Austria (1918–2007)); evidence=Michael Gabriel Antonius Robert Stephan Pius Gregor Ignatius Markus d'Aviano; 10 March 1918 – 11 December 2007), also known as Carl Ludwig Habsburg-Lothringen, was the fifth child of Charles I of Austria and Princess Zita of Bourbon-Parma.

### VALIDATION ba81957c0baf11ebab90acde48001122
问题：Who is the maternal grandmother of Archduke Carl Ludwig Of Austria (1918–2007)?
基准答案：Infanta Maria Antonia of Portugal
路径：82f5b6816cdf1faa3f9f；自动完整锚点：True
- hop 1: Archduke Carl Ludwig of Austria --mother--> Zita of Bourbon-Parma; doc=chunk-e0b34a57f7b83bcba9c69c4472b7ad08 (Archduke Carl Ludwig of Austria (1918–2007)); evidence=Michael Gabriel Antonius Robert Stephan Pius Gregor Ignatius Markus d'Aviano; 10 March 1918 – 11 December 2007), also known as Carl Ludwig Habsburg-Lothringen, was the fifth child of Charles I of Austria and Princess Zita of Bourbon-Parma.
- hop 2: Zita of Bourbon-Parma --mother--> Infanta Maria Antonia of Portugal; doc=chunk-bf403ef69542a49980825f3be6f0d199 (Zita of Bourbon-Parma); evidence=Born as the seventeenth child of the dispossessed Robert I, Duke of Parma, and his second wife, Infanta Maria Antonia of Portugal, Zita married the then Archduke Charles of Austria in 1911.

## R_1e5adc1d42d8f33055a0（2wiki; score 26; 2 QA）
关系：galindo aznárez ii --father--> aznar galíndez ii

### DEVELOPMENT 37d72e8c0bde11eba7f7acde48001122
问题：When did Galindo Aznárez Ii's father die?
基准答案：893
路径：4af161b4e5a2feee8b07；自动完整锚点：True
- hop 1: Galindo Aznárez II --father--> Aznar Galíndez II; doc=chunk-107323b3e3bbbcc97464cf6536d80051 (Galindo Aznárez II); evidence=Galindo Aznárez II (died 922) was Count of Aragon (893922), the son of Aznar Galíndez II and his wife Onneca Garcés, daughter of King García Íñiguez of Pamplona.
- hop 2: Aznar Galíndez II --date of death--> 893; doc=chunk-9ad5c65c731ebc3e8eb31a94765cb4fa (Aznar Galíndez II); evidence=Aznar Galíndez II was a Count of Aragón (867–893), son and successor of Galindo Aznárez I.

### VALIDATION 481c76fa0baf11ebab90acde48001122
问题：Who is the paternal grandfather of Guntislo Galíndez?
基准答案：Aznar Galíndez II
路径：03096fe42f9996ddad8e；自动完整锚点：True
- hop 1: Guntislo Galíndez --father--> Galindo Aznárez II; doc=chunk-726ef0a9ab1d296e7edf1b0ed6d3e790 (Guntislo Galíndez); evidence=Guntislo Galíndez (c. 923), also spelled Guntisclo, Gutísculo, Gutisclo or Gutislo, was an illegitimate son of Galindo Aznárez II, the last independent count of Aragon.
- hop 2: Galindo Aznárez II --father--> Aznar Galíndez II; doc=chunk-107323b3e3bbbcc97464cf6536d80051 (Galindo Aznárez II); evidence=Galindo Aznárez II (died 922) was Count of Aragon (893922), the son of Aznar Galíndez II and his wife Onneca Garcés, daughter of King García Íñiguez of Pamplona.

## R_2235e165ce4d24d00714（2wiki; score 26; 2 QA）
关系：jassim bin muhammed bin jassim al thani --father--> mohammed bin jassim al thani

### DEVELOPMENT 71a1099a0bb011ebab90acde48001122
问题：Who is the paternal grandfather of Khalifa Bin Jassim Al Thani?
基准答案：Mohammed bin Jassim Al Thani
路径：5b16a84f8609de6f7d5e；自动完整锚点：True
- hop 1: Khalifa bin Jassim Al Thani --father--> Jassim bin Muhammed bin Jassim Al Thani; doc=chunk-e3dac510483985356ef691e09cd66d0b (Khalifa bin Jassim Al Thani); evidence=He is the ninth son of Sheikh Jassim bin Muhammed bin Jassim Al Thani, the Minister of Electricity and Water from 1970 to 1989.
- hop 2: Jassim bin Muhammed bin Jassim Al Thani --father--> Mohammed bin Jassim Al Thani; doc=chunk-7a8c9442b6a7ce04a1920fefa99e47bf (Jassim bin Muhammed bin Jassim Al Thani); evidence=He was born in 1914 in Umm Salal, eldest son of Shiekh Mohammed bin Jassim Al Thani and Her Highness Sheikha Aisha bint Ahmed Al Thani.

### VALIDATION 32c37ce40bdd11eba7f7acde48001122
问题：When is Jassim Bin Muhammed Bin Jassim Al Thani's father's birthday?
基准答案：17 January 1881
路径：3b7606acdcb56e472f95；自动完整锚点：True
- hop 1: Jassim bin Muhammed bin Jassim Al Thani --father--> Mohammed bin Jassim Al Thani; doc=chunk-7a8c9442b6a7ce04a1920fefa99e47bf (Jassim bin Muhammed bin Jassim Al Thani); evidence=He was born in 1914 in Umm Salal, eldest son of Shiekh Mohammed bin Jassim Al Thani and Her Highness Sheikha Aisha bint Ahmed Al Thani.
- hop 2: Mohammed bin Jassim Al Thani --date of birth--> 17 January 1881; doc=chunk-090b90ce3b0e71802b9db4acfc5feb68 (Mohammed bin Jassim Al Thani); evidence=Sheikh Mohammed bin Jassim bin Mohammed Al Thani (17 January 1881 – 8 April 1971)

## R_36ea8f156e4e79f86297（2wiki; score 26; 2 QA）
关系：henry howard, 4th earl of carlisle --father--> charles howard, 3rd earl of carlisle

### DEVELOPMENT c4f161f80bdd11eba7f7acde48001122
问题：Which country Henry Howard, 4Th Earl Of Carlisle's father is from?
基准答案：England
路径：cc53715c399abb08c2b3；自动完整锚点：True
- hop 1: Henry Howard, 4th Earl of Carlisle --father--> Charles Howard, 3rd Earl of Carlisle; doc=chunk-091f469c876a64450f070ed9c0d77e54 (Henry Howard, 4th Earl of Carlisle); evidence=Carlisle was the third but eldest surviving son of Charles Howard, 3rd Earl of Carlisle, and his wife Lady Anne, daughter of Arthur Capell, 1st Earl of Essex.
- hop 2: Charles Howard, 3rd Earl of Carlisle --country of citizenship--> England; doc=chunk-43569467c02e9e21fff5513243e990ae (Charles Howard, 3rd Earl of Carlisle); evidence=A few years later Carlisle backed Breholt's plan (presented directly to Queen Anne) to pardon the pirates of Madagascar and have them return to England with their collected wealth.

### VALIDATION 15b7c2000baf11ebab90acde48001122
问题：Who is Charles Howard, Viscount Morpeth's paternal grandfather?
基准答案：Charles Howard, 3rd Earl of Carlisle
路径：e80704e9f60ee9e4a821；自动完整锚点：True
- hop 1: Charles Howard, Viscount Morpeth --father--> Henry Howard, 4th Earl of Carlisle; doc=chunk-84a4fcd9a35a4352b79a101fab5d4ac2 (Charles Howard, Viscount Morpeth); evidence=Howard was the eldest son of Henry Howard, 4th Earl of Carlisle, and his first wife Lady Frances, daughter of Charles Spencer, 3rd Earl of Sunderland.
- hop 2: Henry Howard, 4th Earl of Carlisle --father--> Charles Howard, 3rd Earl of Carlisle; doc=chunk-091f469c876a64450f070ed9c0d77e54 (Henry Howard, 4th Earl of Carlisle); evidence=Carlisle was the third but eldest surviving son of Charles Howard, 3rd Earl of Carlisle, and his wife Lady Anne, daughter of Arthur Capell, 1st Earl of Essex.

## R_55ab48f11d6b931ace52（2wiki; score 26; 2 QA）
关系：anna maria of brandenburg-ansbach --mother--> hedwig of münsterberg-oels

### DEVELOPMENT c0859f040baf11ebab90acde48001122
问题：Who is Anna Maria Of Brandenburg-Ansbach's maternal grandmother?
基准答案：Anna of Sagan
路径：0bbb7d17fed9caebabba；自动完整锚点：True
- hop 1: Anna Maria of Brandenburg-Ansbach --mother--> Hedwig of Münsterberg-Oels; doc=chunk-082a52130924f8966a843f771113d2e1 (Anna Maria of Brandenburg-Ansbach); evidence=Anna Maria was born at Jägerndorf, the eldest daughter of George, Margrave of Brandenburg-Ansbach and his second wife Hedwig of Münsterberg-Oels, daughter of Charles I of Münsterberg-Oels.
- hop 2: Hedwig of Münsterberg-Oels --mother--> Anna of Sagan; doc=chunk-8cb3ea29a13e8bd4afae3b4c5670d952 (Hedwig of Münsterberg-Oels); evidence=Her mother was Anna of Sagan, a daughter of John II, the last Duke of Żagań (Sagan).

### VALIDATION c1cd208a0baf11ebab90acde48001122
问题：Who is the maternal grandmother of Anna Of Württemberg?
基准答案：Hedwig of Münsterberg-Oels
路径：aeffbf4c56d9d6851d1f；自动完整锚点：True
- hop 1: Anna of Württemberg --mother--> Anna Maria of Brandenburg-Ansbach; doc=chunk-d423d6797036e186afd0daf0f1d16a61 (Anna of Württemberg); evidence=She was the daughter of Christoph, Duke of Württemberg, by his wife Anna Maria of Brandenburg-Ansbach, daughter of George, Margrave of Brandenburg-Ansbach.
- hop 2: Anna Maria of Brandenburg-Ansbach --mother--> Hedwig of Münsterberg-Oels; doc=chunk-082a52130924f8966a843f771113d2e1 (Anna Maria of Brandenburg-Ansbach); evidence=Anna Maria was born at Jägerndorf, the eldest daughter of George, Margrave of Brandenburg-Ansbach and his second wife Hedwig of Münsterberg-Oels, daughter of Charles I of Münsterberg-Oels.

## R_5db4d2389732b2e4cae7（2wiki; score 26; 2 QA）
关系：juan de la cerda, 4th duke of medinaceli --father--> juan de la cerda, 2nd duke of medinaceli

### DEVELOPMENT 1a25fd560bb011ebab90acde48001122
问题：Who is Sancho De La Cerda, 1St Marquis Of La Laguna's paternal grandfather?
基准答案：Juan de la Cerda, 2nd Duke of Medinaceli
路径：cc68b9f9c2d59b2360db；自动完整锚点：True
- hop 1: Sancho de la Cerda, 1st Marquis of la Laguna --father--> Juan de la Cerda, 4th Duke of Medinaceli; doc=chunk-ab74bfa27475d2bca990024b26d3d1d9 (Sancho de la Cerda, 1st Marquis of la Laguna); evidence=Sancho was the third son of Don Juan de la Cerda, 4th Duke of Medinaceli and of his wife
- hop 2: Juan de la Cerda, 4th Duke of Medinaceli --father--> Juan de la Cerda, 2nd Duke of Medinaceli; doc=chunk-825f151ed80c6b4faa4b13ed5274ffff (Juan de la Cerda, 4th Duke of Medinaceli); evidence=He was the son of Don Juan de la Cerda, 2nd Duke of Medinaceli, by second wife María de Silva.

### VALIDATION 404937860bde11eba7f7acde48001122
问题：What is the date of birth of Juan De La Cerda, 4Th Duke Of Medinaceli's father?
基准答案：1485
路径：77d6869b97525711cf34；自动完整锚点：True
- hop 1: Juan de la Cerda, 4th Duke of Medinaceli --father--> Juan de la Cerda, 2nd Duke of Medinaceli; doc=chunk-825f151ed80c6b4faa4b13ed5274ffff (Juan de la Cerda, 4th Duke of Medinaceli); evidence=He was the son of Don Juan de la Cerda, 2nd Duke of Medinaceli, by second wife María de Silva.
- hop 2: Juan de la Cerda, 2nd Duke of Medinaceli --date of birth--> 1485; doc=chunk-8b206e1cc8d28ba5517b46446041680b (Juan de la Cerda, 2nd Duke of Medinaceli); evidence=Juan de la Cerda, 2nd Duke of Medinaceli, Grandee of Spain, (in full), (1485 – 20 January 1544) was a Spanish nobleman.

## R_69830615744d9e021669（2wiki; score 26; 2 QA）
关系：sukhumala marasri --father--> mongkut

### DEVELOPMENT c2f5b4900baf11ebab90acde48001122
问题：Who is the maternal grandfather of Suddha Dibyaratana?
基准答案：Mongkut
路径：e8da4af326c584f29600；自动完整锚点：True
- hop 1: Suddha Dibyaratana --mother--> Sukhumala Marasri; doc=chunk-11c9fa2fb2964e2ef534048cbaab2b1a (Suddha Dibyaratana); evidence=Her mother was Queen Sukhumala Marasri, fourth Queen Consort and half-sister of King Chulalongkorn.
- hop 2: Sukhumala Marasri --father--> Mongkut; doc=chunk-6acb7dd97cbe84ee7b985a63740a5c25 (Sukhumala Marasri); evidence=Sukhumala Marasri (10 May 1861 – 9 July 1927) was a daughter of King Mongkut (Rama IV) and his concubine, Samli (เจ้าคุณจอมมารดาสำลี).

### VALIDATION ff7fc86c0bda11eba7f7acde48001122
问题：What nationality is Sukhumala Marasri's father?
基准答案：Siam
路径：ef568739bac704e5885d；自动完整锚点：True
- hop 1: Sukhumala Marasri --father--> Mongkut; doc=chunk-6acb7dd97cbe84ee7b985a63740a5c25 (Sukhumala Marasri); evidence=Sukhumala Marasri (10 May 1861 – 9 July 1927) was a daughter of King Mongkut (Rama IV) and his concubine, Samli (เจ้าคุณจอมมารดาสำลี).
- hop 2: Mongkut --country of citizenship--> Siam; doc=chunk-fd58e9bf8f0a1587ebdd01356de0d373 (Mongkut); evidence=Mongkut, also known as King Rama IV, reigning title Phra Chom Klao Chao Yu Hua (18 October 18041 October 1868), was the fourth monarch of Siam (Thailand) under the House of Chakri, ruling from 1851 to 1868.

## R_70bfcdd3d10468678617（2wiki; score 26; 2 QA）
关系：nicholas crispo, lord of syros --father--> francesco i crispo

### DEVELOPMENT 62a714d40bb011ebab90acde48001122
问题：Who is Anthony Crispo, Lord Of Syros's paternal grandfather?
基准答案：Francesco I Crispo
路径：5d703f100927f8655a5f；自动完整锚点：True
- hop 1: Anthony Crispo, Lord of Syros --father--> Nicholas Crispo, Lord of Syros; doc=chunk-f26a4ce05d09189a7ba4b5e611e214f3 (Anthony Crispo, Lord of Syros); evidence=He was the youngest son of Nicholas Crispo, Lord of Syros, and wife Valenza-Eudokia Komnena, and brother of Francesco II, sixteenth Duke of the Archipelago.
- hop 2: Nicholas Crispo, Lord of Syros --father--> Francesco I Crispo; doc=chunk-3db8ff78a4f9c43bb26f22bf60f7ba03 (Nicholas Crispo, Lord of Syros); evidence=He was a son of Francesco I Crispo, tenth Duke of the Archipelago, and wife Fiorenza I Sanudo, Lady of Milos, and brother of Dukes Giacomo I, John II and William II.

### VALIDATION f656c9920bae11ebab90acde48001122
问题：Who is the mother of Nicholas Crispo, Lord Of Syros?
基准答案：Fiorenza Sanudo
路径：efa3908b040ec03123e1；自动完整锚点：True
- hop 1: Nicholas Crispo, Lord of Syros --father--> Francesco I Crispo; doc=chunk-3db8ff78a4f9c43bb26f22bf60f7ba03 (Nicholas Crispo, Lord of Syros); evidence=He was a son of Francesco I Crispo, tenth Duke of the Archipelago, and wife Fiorenza I Sanudo, Lady of Milos, and brother of Dukes Giacomo I, John II and William II.
- hop 2: Francesco I Crispo --spouse--> Fiorenza Sanudo; doc=chunk-23d9ab8606a44cec4f96150a232d2608 (Francesco I Crispo); evidence=He was Lord of Milos, thus a vassal to the Duke of Naxos, as well as his cousin through his marriage to Fiorenza Sanudo, a grand-daughter of the Duke Guglielmo Sanudo.

## R_7334acbd39b54ad981e9（2wiki; score 26; 2 QA）
关系：princess feodora of denmark --father--> prince harald of denmark

### DEVELOPMENT f9a3bf6a0bdb11eba7f7acde48001122
问题：When was Princess Feodora Of Denmark's father born?
基准答案：8 October 1876
路径：fdd7f70ce74d2734d4b5；自动完整锚点：True
- hop 1: Princess Feodora of Denmark --father--> Prince Harald of Denmark; doc=chunk-aae66b58399f29678b280271d2ca329f (Princess Feodora of Denmark); evidence=(3 July 1910 – 17 March 1975) was a Danish princess as a daughter of Prince Harald of Denmark and granddaughter of Frederick VIII of Denmark.
- hop 2: Prince Harald of Denmark --date of birth--> 8 October 1876; doc=chunk-a8f363fd2e0e8f329f61793b4fa8955d (Prince Harald of Denmark); evidence=Prince Harald of Denmark ("Harald Christian Frederik"; 8 October 1876 – 30 March 1949) was a member of the Danish Royal Family.

### VALIDATION 3f5194f00bb011ebab90acde48001122
问题：Who is Prince Harald Of Schaumburg-Lippe's maternal grandfather?
基准答案：Prince Harald of Denmark
路径：b0d04eabe42cf48bf647；自动完整锚点：True
- hop 1: Prince Harald of Schaumburg-Lippe --mother--> Princess Feodora of Denmark; doc=chunk-3b53f9df3d7d48b411f6bd3627d8aed9 (Prince Harald of Schaumburg-Lippe); evidence=Prince Harald of Schaumburg-Lippe (Harald Christian Leopold Gustav; b. 27 March 1948, in Schloss Hagenburg, Niedersachsen) is the third son of Prince Christian of Schaumburg-Lippe and Princess Feodora of Denmark and the great-grandson of Frederick VIII of Denmark, a member of the Danish Royal Family.
- hop 2: Princess Feodora of Denmark --father--> Prince Harald of Denmark; doc=chunk-aae66b58399f29678b280271d2ca329f (Princess Feodora of Denmark); evidence=(3 July 1910 – 17 March 1975) was a Danish princess as a daughter of Prince Harald of Denmark and granddaughter of Frederick VIII of Denmark.

## R_77f38a4348202cbde55d（2wiki; score 26; 2 QA）
关系：infanta elena --mother--> queen sofía of spain

### DEVELOPMENT 853141740baf11ebab90acde48001122
问题：Who is the maternal grandfather of Infanta Elena, Duchess Of Lugo?
基准答案：Paul of Greece
路径：a590cc2c01522ddce278；自动完整锚点：True
- hop 1: Infanta Elena --mother--> Queen Sofía of Spain; doc=chunk-422f9fc178a572cee56ba13f7917a49a (Infanta Elena, Duchess of Lugo); evidence=(Elena María Isabel Dominica de Silos de Borbón y de Grecia; born 20 December 1963) is the first child and elder daughter of King Juan Carlos I of Spain and Queen Sofía of Spain, and third in the line of succession to the Spanish throne.
- hop 2: Queen Sofía of Spain --father--> Paul of Greece; doc=chunk-6253fca76f046ec4e7893e81e1487759 (Queen Sofía of Spain); evidence=Queen Sofía is the first child of King Paul of Greece and Frederica of Hanover.

### VALIDATION 4c070b620bb011ebab90acde48001122
问题：Who is the maternal grandmother of Felipe De Marichalar Y Borbón?
基准答案：Queen Sofía of Spain
路径：9cf2bf91b3857a9a1351；自动完整锚点：True
- hop 1: Felipe de Marichalar y Borbón --mother--> Infanta Elena; doc=chunk-3256e343513c24f0df57dde1daeca43e (Felipe de Marichalar y Borbón); evidence="Don" Felipe Juan Froilán de Todos los Santos de Marichalar y Borbón (born 17 July 1998 in Madrid) is the elder child and only son of the Duchess of Lugo, Infanta Elena of Spain, and "Don" Jaime de Marichalar.
- hop 2: Infanta Elena --mother--> Queen Sofía of Spain; doc=chunk-422f9fc178a572cee56ba13f7917a49a (Infanta Elena, Duchess of Lugo); evidence=(Elena María Isabel Dominica de Silos de Borbón y de Grecia; born 20 December 1963) is the first child and elder daughter of King Juan Carlos I of Spain and Queen Sofía of Spain, and third in the line of succession to the Spanish throne.

## R_7946528091a7e558f4c2（2wiki; score 26; 2 QA）
关系：bolesław ii the generous --father--> casimir i the restorer

### DEVELOPMENT 8b14eee20bdc11eba7f7acde48001122
问题：Where was the place of death of Bolesław Ii The Generous's father?
基准答案：Poznań
路径：41164bbfb2ca3222b8ab；自动完整锚点：True
- hop 1: Bolesław II the Generous --father--> Casimir I the Restorer; doc=chunk-70c50f80225c16d4d5a6140abf4ee228 (Bolesław II the Generous); evidence=Duke Casimir I the Restorer and Maria Dobroniega of Kiev.
- hop 2: Casimir I the Restorer --place of death--> Poznań; doc=chunk-4c333c56abee975d49b4d6d3a02e9ff0 (Casimir I the Restorer); evidence=Casimir I the Restorer (b. Kraków, 25 July 1016 – d. Poznań, 28 November 1058), was Duke of Poland of the Piast dynasty and the "de jure" monarch of the entire country from 1034 until his death.

### VALIDATION 10cd8d240baf11ebab90acde48001122
问题：Who is the paternal grandfather of Mieszko Bolesławowic?
基准答案：Casimir I the Restorer
路径：ec34bb17acb075ba488d；自动完整锚点：True
- hop 1: Mieszko Bolesławowic --father--> Bolesław II the Generous; doc=chunk-69f76846ed916f4c9da380f259d7686d (Mieszko Bolesławowic); evidence=Mieszko Bolesławowic (c. 1069–1089) was the only son of Bolesław II the Generous, King of Poland.
- hop 2: Bolesław II the Generous --father--> Casimir I the Restorer; doc=chunk-70c50f80225c16d4d5a6140abf4ee228 (Bolesław II the Generous); evidence=Duke Casimir I the Restorer and Maria Dobroniega of Kiev.

## R_7e4e2245be16ca1dd1aa（2wiki; score 26; 2 QA）
关系：julia livilla --father--> germanicus

### DEVELOPMENT eb63d1060bae11ebab90acde48001122
问题：Who is the father-in-law of Marcus Vinicius (Consul 30)?
基准答案：Germanicus
路径：de320bb5140185ad969b；自动完整锚点：True
- hop 1: Marcus Vinicius --spouse--> Julia Livilla; doc=chunk-e4ebb81d52aff785e5bd708439fe9de1 (Marcus Vinicius (consul 30)); evidence=Marcus Vinicius (c. 5 BC – AD 46) was a Roman consul and, as husband of Julia Livilla, grandson-in-law ("progener") of the emperor Tiberius.
- hop 2: Julia Livilla --father--> Germanicus; doc=chunk-dfa0e920189682bb6b94a63a89b6c31c (Julia Livilla); evidence=(early AD 18 - late AD 41 or early AD 42) was the youngest child of Germanicus and Agrippina

### VALIDATION f0ec33f00bdd11eba7f7acde48001122
问题：What is the place of birth of Julia Livilla's father?
基准答案：Roman
路径：20d2a03928c4ed9376fc；自动完整锚点：True
- hop 1: Julia Livilla --father--> Germanicus; doc=chunk-dfa0e920189682bb6b94a63a89b6c31c (Julia Livilla); evidence=(early AD 18 - late AD 41 or early AD 42) was the youngest child of Germanicus and Agrippina
- hop 2: Germanicus --place of birth--> Roman; doc=chunk-648396ed2c2576cb109ff454d170ea94 (Germanicus); evidence=Germanicus (Latin: "Germanicus Julius Caesar"; 24 May 15 BC – 10 October AD 19) was a member of the Julio-Claudian dynasty and a prominent general of the Roman Empire, who was known for his campaigns in Germania.

## R_8b786f1f7b976709eac7（2wiki; score 26; 2 QA）
关系：prince andrew of greece and denmark --mother--> olga constantinovna of russia

### DEVELOPMENT 474254660baf11ebab90acde48001122
问题：Who is the maternal grandmother of Prince Andrew Of Greece And Denmark?
基准答案：Princess Alexandra of Saxe-Altenburg
路径：ec1207277106901ea34c；自动完整锚点：True
- hop 1: Prince Andrew of Greece and Denmark --mother--> Olga Constantinovna of Russia; doc=chunk-874e104fd0d1d888cb3aa0ad0d9c946b (Prince Andrew of Greece and Denmark); evidence=Prince Andrew of Greece and Denmark (– 3 December 1944) of the House of Schleswig-Holstein-Sonderburg-Glücksburg, was the seventh child and fourth son of King George I of Greece and Olga Constantinovna of Russia.
- hop 2: Olga Constantinovna of Russia --mother--> Princess Alexandra of Saxe-Altenburg; doc=chunk-503ca2c28f07ac569dc6329e34662af1 (Olga Constantinovna of Russia); evidence=, she was the daughter of Grand Duke Constantine Nikolaievich and his wife, Princess Alexandra of Saxe-Altenburg.

### VALIDATION 6a7763e40bb011ebab90acde48001122
问题：Who is the paternal grandmother of Princess Sophie Of Greece And Denmark?
基准答案：Olga Constantinovna of Russia
路径：0fc544746ec43153ea9a；自动完整锚点：True
- hop 1: Princess Sophie of Greece and Denmark --father--> Prince Andrew of Greece and Denmark; doc=chunk-c52b2848b205509f3fa443f9978a3664 (Princess Sophie of Greece and Denmark); evidence=Princess Sophie of Greece and Denmark (26 June 1914 – 24 November 2001) was the fourth child and youngest daughter of Prince Andrew of Greece and Denmark and Princess Alice of Battenberg.
- hop 2: Prince Andrew of Greece and Denmark --mother--> Olga Constantinovna of Russia; doc=chunk-874e104fd0d1d888cb3aa0ad0d9c946b (Prince Andrew of Greece and Denmark); evidence=Prince Andrew of Greece and Denmark (– 3 December 1944) of the House of Schleswig-Holstein-Sonderburg-Glücksburg, was the seventh child and fourth son of King George I of Greece and Olga Constantinovna of Russia.

## R_9ec37b906062cfc5c6d4（2wiki; score 26; 2 QA）
关系：william nevill, 4th earl of abergavenny --father--> henry nevill, 2nd earl of abergavenny

### DEVELOPMENT 062884f40bb011ebab90acde48001122
问题：Who is Caroline Emily Nevill's paternal grandfather?
基准答案：Henry Nevill, 2nd Earl of Abergavenny
路径：d683dff284eb6d7b31ac；自动完整锚点：True
- hop 1: Caroline Emily Nevill --father--> William Nevill, 4th Earl of Abergavenny; doc=chunk-94f755c516e4dd7d953e239831cf5cfa (Caroline Emily Nevill); evidence=The daughter of William Nevill, 4th Earl of Abergavenny,
she and her sisters Henrietta (1830–1912) and Isabel (1831–1915) were together known as "The Trio" when they exhibited at the London Photographic Society in 1854.
- hop 2: William Nevill, 4th Earl of Abergavenny --father--> Henry Nevill, 2nd Earl of Abergavenny; doc=chunk-e1925dcf57d14e7175bd27bb355ef26a (William Nevill, 4th Earl of Abergavenny); evidence=The fourth son of Henry Nevill, 2nd Earl of Abergavenny, he was ordained in 1816 and occupied two of the family livings until 1844.

### VALIDATION f97902d60bd911eba7f7acde48001122
问题：Where was the place of burial of William Nevill, 4Th Earl Of Abergavenny's father?
基准答案：East Grinstead
路径：471f576d8aee0be0ae8b；自动完整锚点：True
- hop 1: William Nevill, 4th Earl of Abergavenny --father--> Henry Nevill, 2nd Earl of Abergavenny; doc=chunk-e1925dcf57d14e7175bd27bb355ef26a (William Nevill, 4th Earl of Abergavenny); evidence=The fourth son of Henry Nevill, 2nd Earl of Abergavenny, he was ordained in 1816 and occupied two of the family livings until 1844.
- hop 2: Henry Nevill, 2nd Earl of Abergavenny --place of burial--> East Grinstead; doc=chunk-685d797afa16d3abd64b04a4108de135 (Henry Nevill, 2nd Earl of Abergavenny); evidence=In 1803 or 1805, having moved to Eridge Castle, he sold his estate at Kidbrooke, near East Grinstead, to Charles Abbot.

## R_a72df937b66b3bb3f394（2wiki; score 26; 2 QA）
关系：bohemond iii of antioch --father--> raymond of poitiers

### DEVELOPMENT 2f6b0a3a0bb011ebab90acde48001122
问题：Who is the paternal grandfather of Bohemond Iv Of Antioch?
基准答案：Raymond of Poitiers
路径：900cbffd05991386ad47；自动完整锚点：True
- hop 1: Bohemond IV of Antioch --father--> Bohemond III of Antioch; doc=chunk-b083010ef604d206fbb070a7ce0d2fd0 (Bohemond IV of Antioch); evidence=He was the younger son of Bohemond III of Antioch.
- hop 2: Bohemond III of Antioch --father--> Raymond of Poitiers; doc=chunk-2778788c2f4827a443093e068fed0bd7 (Bohemond III of Antioch); evidence=He was the elder son of Constance of Antioch and her first husband, Raymond of Poitiers.

### VALIDATION 77f4e0140bb011ebab90acde48001122
问题：Who is the paternal grandfather of Bohemond Iii Of Antioch?
基准答案：William IX
路径：245942b7b8bffbbcf84b；自动完整锚点：True
- hop 1: Bohemond III of Antioch --father--> Raymond of Poitiers; doc=chunk-2778788c2f4827a443093e068fed0bd7 (Bohemond III of Antioch); evidence=He was the elder son of Constance of Antioch and her first husband, Raymond of Poitiers.
- hop 2: Raymond of Poitiers --father--> William IX; doc=chunk-80817e70fbd2488b0efa079984e10fda (Raymond of Poitiers); evidence=He was the younger son of William IX, Duke of Aquitaine and his wife Philippa, Countess of Toulouse, born in the very year that his father the Duke began his infamous liaison with Dangereuse de Chatelherault.

## R_eeb114dfab9913d795d1（2wiki; score 26; 2 QA）
关系：bernard d'armagnac, count of pardiac --mother--> bonne of berry

### DEVELOPMENT 3a13d0620baf11ebab90acde48001122
问题：Who is the paternal grandmother of Jacques D'Armagnac?
基准答案：Bonne of Berry
路径：68ab4f84992ae937bf0e；自动完整锚点：True
- hop 1: Jacques d'Armagnac --father--> Bernard d'Armagnac, Count of Pardiac; doc=chunk-02d205b1699338024be37372ab8b40cc (Jacques d'Armagnac); evidence=Jacques d'Armagnac (4 August 1477), duke of Nemours, was the son of Bernard d'Armagnac, count of Pardiac, and Eleanor of Bourbon-La Marche.
- hop 2: Bernard d'Armagnac, Count of Pardiac --mother--> Bonne of Berry; doc=chunk-5ef6c7be4bf446b9c7668cd98d9d326c (Bernard d'Armagnac, Count of Pardiac); evidence=Bernard d'Armagnac, Count of Pardiac (died 1462) was a younger son of Bernard VII, Count of Armagnac and Bonne of Berry.

### VALIDATION 91965eba0bda11eba7f7acde48001122
问题：Which country Bernard D'Armagnac, Count Of Pardiac's mother is from?
基准答案：France
路径：dea7ea7bb68384328afa；自动完整锚点：True
- hop 1: Bernard d'Armagnac, Count of Pardiac --mother--> Bonne of Berry; doc=chunk-5ef6c7be4bf446b9c7668cd98d9d326c (Bernard d'Armagnac, Count of Pardiac); evidence=Bernard d'Armagnac, Count of Pardiac (died 1462) was a younger son of Bernard VII, Count of Armagnac and Bonne of Berry.
- hop 2: Bonne of Berry --country of citizenship--> France; doc=chunk-4b653d07baa37892bcc61c24d1dac0ef (Bonne of Berry); evidence=Through her father, she was a granddaughter of John II of France.

## R_4138b3db2cad4acb8c1e（2wiki; score 23; 2 QA）
关系：arthur gore, 1st earl of arran --father--> sir arthur gore, 2nd baronet

### DEVELOPMENT 61964be60bb011ebab90acde48001122
问题：Who is the paternal grandmother of Arthur Gore, 1St Earl Of Arran?
基准答案：Anne Gore
路径：b83ff95b87ea26ece046；自动完整锚点：True
- hop 1: Arthur Gore, 1st Earl of Arran --father--> Sir Arthur Gore, 2nd Baronet; doc=chunk-19b56dc21fa2725970a9286010f50989 (Arthur Gore, 1st Earl of Arran); evidence=Arran was the son of Sir Arthur Gore, 2nd Baronet, and Elizabeth Annesley, and was educated at Trinity College, Dublin.
- hop 2: Sir Arthur Gore, 2nd Baronet --mother--> Anne Gore; doc=chunk-835dd31e143a57aad2c20a88ca01320a (Sir Arthur Gore, 2nd Baronet); evidence=He was the son of Paul Gore, himself son of Sir Arthur Gore, 1st Baronet, and his wife Anne Gore, daughter of Sir John Gore.

### VALIDATION 27e835ee0bb011ebab90acde48001122
问题：Who is Arthur Gore, 2Nd Earl Of Arran's paternal grandfather?
基准答案：Sir Arthur Gore, 2nd Baronet
路径：52f71450b0852941e6a6；自动完整锚点：False
- hop 1: Arthur Saunders Gore, 2nd Earl of Arran --father--> Arthur Gore, 1st Earl of Arran; doc=chunk-1bf93e0a19af9565fe6c4bdf3361ff3f (Arthur Gore, 2nd Earl of Arran); evidence=Arran was the eldest son of Arthur Gore, 1st Earl of Arran, and Jane Saunders.
- hop 2: Arthur Gore, 1st Earl of Arran --father--> Sir Arthur Gore, 2nd Baronet; doc=chunk-19b56dc21fa2725970a9286010f50989 (Arthur Gore, 1st Earl of Arran); evidence=Arran was the son of Sir Arthur Gore, 2nd Baronet, and Elizabeth Annesley, and was educated at Trinity College, Dublin.

## R_729a94eb58395c7367f0（2wiki; score 23; 2 QA）
关系：elisabeth of nuremberg --mother--> elisabeth of meissen

### DEVELOPMENT 249c78b80bde11eba7f7acde48001122
问题：What is the date of death of Elisabeth Of Nuremberg's mother?
基准答案：21 April 1375
路径：67e3d325f328e1dfaea2；自动完整锚点：True
- hop 1: Elisabeth of Nuremberg --mother--> Elisabeth of Meissen; doc=chunk-4d3a5f11115c4259fec92a6f1e56c590 (Elisabeth of Nuremberg); evidence=Elisabeth of Nuremberg (1358 – 26 July 1411) was the daughter of Frederick V, Burgrave of Nuremberg and Elisabeth of Meissen.
- hop 2: Elisabeth of Meissen --date of death--> 21 April 1375; doc=chunk-77fe256e6a579eba32904d59d976df38 (Elisabeth of Meissen); evidence=Elisabeth of Meissen, Burgravine of Nuremberg (22 November 1329 – 21 April 1375) was the daughter of Frederick II, Margrave of Meissen and Mathilde of Bavaria and a member of the House of Wettin.

### VALIDATION 2700de160baf11ebab90acde48001122
问题：Who is Stephen, Count Palatine Of Simmern-Zweibrücken's maternal grandmother?
基准答案：Elisabeth of Meissen
路径：155ae3d223c0233c5114；自动完整锚点：False
- hop 1: Stephen of Simmern-Zweibrücken --mother--> Elisabeth of Nuremberg; doc=chunk-ab05edc24c88b39ccebbc87a31cce68d (Stephen, Count Palatine of Simmern-Zweibrücken); evidence=He was the son of King Rupert of Germany and his wife Elisabeth of Nuremberg.
- hop 2: Elisabeth of Nuremberg --mother--> Elisabeth of Meissen; doc=chunk-4d3a5f11115c4259fec92a6f1e56c590 (Elisabeth of Nuremberg); evidence=Elisabeth of Nuremberg (1358 – 26 July 1411) was the daughter of Frederick V, Burgrave of Nuremberg and Elisabeth of Meissen.

## R_7e40b1314eb8051c4171（2wiki; score 23; 2 QA）
关系：sophie charlotte of württemberg --father--> eberhard iii, duke of württemberg

### DEVELOPMENT e35df97a0bd911eba7f7acde48001122
问题：When was Sophie Charlotte Of Württemberg's father born?
基准答案：16 December 1614
路径：e6f372fc1ebfd8f27d27；自动完整锚点：True
- hop 1: Sophie Charlotte of Württemberg --father--> Eberhard III, Duke of Württemberg; doc=chunk-2052387b1157f1069e8523ecd03ee5c9 (Sophie Charlotte of Württemberg); evidence=Born in Stuttgart, she was the ninth of eleven children of Eberhard III, Duke of Württemberg and his second wife, Countess Marie Dorothea Sophie of Oettingen-Oettingen.
- hop 2: Eberhard III, Duke of Württemberg --date of birth--> 16 December 1614; doc=chunk-0095d210bf2121a33896a1fe6322aab8 (Eberhard III, Duke of Württemberg); evidence=Eberhard III, Duke of Württemberg (16 December 1614 in Stuttgart – 2 July 1674 in Stuttgart) ruled as Duke of Württemberg from 1628 until his death in 1674.

### VALIDATION 84cf37580bb011ebab90acde48001122
问题：Who is John George Ii, Duke Of Saxe-Eisenach's father-in-law?
基准答案：Eberhard III, Duke of Württemberg
路径：ab7a1e81548cb117d1de；自动完整锚点：False
- hop 1: Johann Georg II, Duke of Saxe-Eisenach --spouse--> Sophie Charlotte of Württemberg; doc=chunk-4fcd6c18bb344eb856cbc12d3d41d287 (John George II, Duke of Saxe-Eisenach); evidence=In Kirchheim unter Teck on 20 September 1688 Johann Georg married with Sophie Charlotte of Württemberg.
- hop 2: Sophie Charlotte of Württemberg --father--> Eberhard III, Duke of Württemberg; doc=chunk-2052387b1157f1069e8523ecd03ee5c9 (Sophie Charlotte of Württemberg); evidence=Born in Stuttgart, she was the ninth of eleven children of Eberhard III, Duke of Württemberg and his second wife, Countess Marie Dorothea Sophie of Oettingen-Oettingen.

## R_9facd35e7d3b8e943043（2wiki; score 23; 2 QA）
关系：lorenzo cybo --mother--> maddalena de' medici

### DEVELOPMENT 0360770a0baf11ebab90acde48001122
问题：Who is Giulio Cybo's paternal grandmother?
基准答案：Maddalena de' Medici
路径：c5cc3f6cb15e68305248；自动完整锚点：False
- hop 1: Giulio I Cybo --father--> Lorenzo Cybo; doc=chunk-1baff5e13af3d670d7a5717d588a7ccd (Giulio Cybo); evidence=Born in Rome, he was the son of Ricciarda Malaspina, duchess of Massa and Carrara and Lorenzo Cybo, duke of Ferentillo who changed his name to Cybo-Malaspina, and a great-grandson of Pope Innocent VIII.
- hop 2: Lorenzo Cybo --mother--> Maddalena de' Medici; doc=chunk-f27663a15545f31fbb3159e56b9d8b13 (Lorenzo Cybo); evidence=Born at Sampierdarena (in what is modern Genoa), he was the son of Franceschetto Cybo and Maddalena de' Medici, daughter of "Lorenzo de' Medici" and his uncle was Pope Leo X.

### VALIDATION 593381a80bdd11eba7f7acde48001122
问题：Where was the place of burial of Lorenzo Cybo's mother?
基准答案：St. Peter's Basilica
路径：29655fbfd9553c5c83b5；自动完整锚点：True
- hop 1: Lorenzo Cybo --mother--> Maddalena de' Medici; doc=chunk-f27663a15545f31fbb3159e56b9d8b13 (Lorenzo Cybo); evidence=Born at Sampierdarena (in what is modern Genoa), he was the son of Franceschetto Cybo and Maddalena de' Medici, daughter of "Lorenzo de' Medici" and his uncle was Pope Leo X.
- hop 2: Maddalena de' Medici --place of burial--> St. Peter's Basilica; doc=chunk-b674f378243e04b38387973c2edf8a73 (Maddalena de' Medici (1473–1528)); evidence=She died in Rome, and was buried in St. Peter's Basilica by order of her cousin, Pope Clement VII.

## R_d6d9d9ba1e881c29acf0（2wiki; score 23; 2 QA）
关系：ruth hanna mccormick --father--> mark hanna

### DEVELOPMENT b68527e40bdd11eba7f7acde48001122
问题：Where was the father of Ruth Hanna Mccormick born?
基准答案：Lisbon
路径：dbbeadee5346f6a06c47；自动完整锚点：True
- hop 1: Ruth Hanna McCormick --father--> Mark Hanna; doc=chunk-c94c304e97c8d1540f93c99a0167bc5b (Ruth Hanna McCormick); evidence=She was the daughter of Mark Hanna, a Senator and politician who was instrumental in the election of President William McKinley.
- hop 2: Mark Hanna --place of birth--> Lisbon; doc=chunk-68c7ac54409cef4387e019cbec8222a1 (Mark Hanna); evidence=Hanna was born in New Lisbon (today Lisbon), Ohio, in 1837.

### VALIDATION 85dd56440baf11ebab90acde48001122
问题：Who is Albert G. Simms's father-in-law?
基准答案：Mark Hanna
路径：5647fe1971bdd57e34e4；自动完整锚点：False
- hop 1: Albert Gallatin Simms --spouse--> Ruth Hanna McCormick; doc=chunk-64dd49841c92d6a8f48f44d5e5740055 (Albert G. Simms); evidence=He was the husband of Ruth Hanna McCormick, who served as a United States Representative from Illinois.
- hop 2: Ruth Hanna McCormick --father--> Mark Hanna; doc=chunk-c94c304e97c8d1540f93c99a0167bc5b (Ruth Hanna McCormick); evidence=She was the daughter of Mark Hanna, a Senator and politician who was instrumental in the election of President William McKinley.

## R_0082665f4aef1ccc7829（2wiki; score 20; 2 QA）
关系：johann wilhelm, duke of saxe-jena --father--> bernhard ii, duke of saxe-jena

### DEVELOPMENT 87a715180bb011ebab90acde48001122
问题：Who is Johann Wilhelm, Duke Of Saxe-Jena's mother?
基准答案：Marie Charlotte de la Trémoille
路径：f0cf6549f832b0247a20；自动完整锚点：True
- hop 1: Johann Wilhelm, Duke of Saxe-Jena --father--> Bernhard II, Duke of Saxe-Jena; doc=chunk-54aa656b25b56475f27c5cc171502e82 (Johann Wilhelm, Duke of Saxe-Jena); evidence=He was the youngest but sole surviving son of Bernhard II, Duke of Saxe-Jena by his wife Marie Charlotte, daughter of Henry de La Trémoille, 3rd Duke of Thouars, 2nd Duke of La Tremoille, and Prince of Talmond and Taranto.
- hop 2: Bernhard II, Duke of Saxe-Jena --spouse--> Marie Charlotte de la Trémoille; doc=chunk-b6a60b74e05e169186de04832233861a (Bernhard II, Duke of Saxe-Jena); evidence=The stay in France finally led to his marriage to Marie Charlotte de la Trémoille, daughter of Henri de La Trémoille and Marie de La Tour d'Auvergne.

### VALIDATION b7a543b60bdd11eba7f7acde48001122
问题：Where was the father of Johann Wilhelm, Duke Of Saxe-Jena born?
基准答案：Weimar
路径：47971a2159790fbba6a8；自动完整锚点：True
- hop 1: Johann Wilhelm, Duke of Saxe-Jena --father--> Bernhard II, Duke of Saxe-Jena; doc=chunk-54aa656b25b56475f27c5cc171502e82 (Johann Wilhelm, Duke of Saxe-Jena); evidence=He was the youngest but sole surviving son of Bernhard II, Duke of Saxe-Jena by his wife Marie Charlotte, daughter of Henry de La Trémoille, 3rd Duke of Thouars, 2nd Duke of La Tremoille, and Prince of Talmond and Taranto.
- hop 2: Bernhard II, Duke of Saxe-Jena --place of birth--> Weimar; doc=chunk-b6a60b74e05e169186de04832233861a (Bernhard II, Duke of Saxe-Jena); evidence=Bernhard II, Duke of Saxe-Jena (Weimar, 14 October 1638 – Jena, 3 May 1678), was duke of Saxe-Jena.

## R_012b449a05a053aae552（2wiki; score 20; 2 QA）
关系：bakht-un-nissa begum --father--> humayun

### DEVELOPMENT d1b9b6060bdd11eba7f7acde48001122
问题：What is the place of birth of Bakht-Un-Nissa Begum's father?
基准答案：Kabul
路径：505204f722dcee7e9698；自动完整锚点：True
- hop 1: Bakht-un-Nissa Begum --father--> Humayun; doc=chunk-74cf60c518e682d985ac8887c46c6e83 (Bakht-un-Nissa Begum); evidence=Bakht-un-Nissa Begum (1547 - 2 June 1608), meaning "Fortunate among Women", was a Mughal princess, the daughter of Mughal emperor Humayun.
- hop 2: Humayun --place of birth--> Kabul; doc=chunk-909b5623376d34b04bcaa7dc81030901 (Humayun); evidence=His half-brother Kamran Mirza inherited Kabul and Kandahar, the northernmost parts of their father's empire.

### VALIDATION e441f52a0bda11eba7f7acde48001122
问题：Where was the place of death of Bakht-Un-Nissa Begum's father?
基准答案：Delhi
路径：211b74e785b8ec0b15aa；自动完整锚点：True
- hop 1: Bakht-un-Nissa Begum --father--> Humayun; doc=chunk-74cf60c518e682d985ac8887c46c6e83 (Bakht-un-Nissa Begum); evidence=Bakht-un-Nissa Begum (1547 - 2 June 1608), meaning "Fortunate among Women", was a Mughal princess, the daughter of Mughal emperor Humayun.
- hop 2: Humayun --place of death--> Delhi; doc=chunk-909b5623376d34b04bcaa7dc81030901 (Humayun); evidence=In December 1530, Humayun succeeded his father to the throne of Delhi as ruler of the Mughal territories in the Indian subcontinent.

## R_086217253e95c626ef8f（2wiki; score 20; 2 QA）
关系：bohemond iv of antioch --father--> bohemond iii of antioch

### DEVELOPMENT 2f6b0a3a0bb011ebab90acde48001122
问题：Who is the paternal grandfather of Bohemond Iv Of Antioch?
基准答案：Raymond of Poitiers
路径：900cbffd05991386ad47；自动完整锚点：True
- hop 1: Bohemond IV of Antioch --father--> Bohemond III of Antioch; doc=chunk-b083010ef604d206fbb070a7ce0d2fd0 (Bohemond IV of Antioch); evidence=He was the younger son of Bohemond III of Antioch.
- hop 2: Bohemond III of Antioch --father--> Raymond of Poitiers; doc=chunk-2778788c2f4827a443093e068fed0bd7 (Bohemond III of Antioch); evidence=He was the elder son of Constance of Antioch and her first husband, Raymond of Poitiers.

### VALIDATION 9d53876c0baf11ebab90acde48001122
问题：Who is Bohemond Iv Of Antioch's paternal grandmother?
基准答案：Constance of Antioch
路径：d1110e51d94a2f073dc9；自动完整锚点：True
- hop 1: Bohemond IV of Antioch --father--> Bohemond III of Antioch; doc=chunk-b083010ef604d206fbb070a7ce0d2fd0 (Bohemond IV of Antioch); evidence=He was the younger son of Bohemond III of Antioch.
- hop 2: Bohemond III of Antioch --mother--> Constance of Antioch; doc=chunk-2778788c2f4827a443093e068fed0bd7 (Bohemond III of Antioch); evidence=He was the elder son of Constance of Antioch and her first husband, Raymond of Poitiers.

## R_0c7b7e0b4f6f91a4f453（2wiki; score 20; 2 QA）
关系：joseph ferdinand leopold of bavaria --father--> maximilian ii emanuel

### DEVELOPMENT 1ff759ea0bde11eba7f7acde48001122
问题：Where was the place of death of Joseph Ferdinand Of Bavaria's father?
基准答案：Munich
路径：ae2c0b6f6285c69652ef；自动完整锚点：True
- hop 1: Joseph Ferdinand Leopold of Bavaria --father--> Maximilian II Emanuel; doc=chunk-f79c94c2183ed1285355ff40055bedf7 (Joseph Ferdinand of Bavaria); evidence=Joseph Ferdinand Leopold of Bavaria (28 October 1692 – 6 February 1699) was the son of Maximilian II Emanuel, Elector of Bavaria (1679–1705, 1714–1726) and his first wife, Maria Antonia of Austria, daughter of Leopold I, Holy Roman Emperor, maternal granddaughter of King Philip IV of Spain.
- hop 2: Maximilian II Emanuel --place of death--> Munich; doc=chunk-b581856cadea82c6a4d1ed622f3f5015 (Maximilian II Emanuel, Elector of Bavaria); evidence=He was born in Munich to Ferdinand Maria, Elector of Bavaria and Princess Henriette Adelaide of Savoy (d.1676).

### VALIDATION 168c484e0bb011ebab90acde48001122
问题：Who is the paternal grandmother of Joseph Ferdinand Of Bavaria?
基准答案：Princess Henriette Adelaide of Savoy
路径：a9657114e8390d631c1b；自动完整锚点：True
- hop 1: Joseph Ferdinand Leopold of Bavaria --father--> Maximilian II Emanuel; doc=chunk-f79c94c2183ed1285355ff40055bedf7 (Joseph Ferdinand of Bavaria); evidence=Joseph Ferdinand Leopold of Bavaria (28 October 1692 – 6 February 1699) was the son of Maximilian II Emanuel, Elector of Bavaria (1679–1705, 1714–1726) and his first wife, Maria Antonia of Austria, daughter of Leopold I, Holy Roman Emperor, maternal granddaughter of King Philip IV of Spain.
- hop 2: Maximilian II Emanuel --mother--> Princess Henriette Adelaide of Savoy; doc=chunk-b581856cadea82c6a4d1ed622f3f5015 (Maximilian II Emanuel, Elector of Bavaria); evidence=He was born in Munich to Ferdinand Maria, Elector of Bavaria and Princess Henriette Adelaide of Savoy (d.1676).

## R_0c99dfbe8f339a9c7133（2wiki; score 20; 2 QA）
关系：meketaten --mother--> nefertiti

### DEVELOPMENT addcd4880bd911eba7f7acde48001122
问题：Where did Meketaten's mother die?
基准答案：Amarna
路径：e5f26b5a3063db88fae7；自动完整锚点：True
- hop 1: Meketaten --mother--> Nefertiti; doc=chunk-8dedaec482f3a071a4ff405f8d168668 (Meketaten); evidence=Meketaten ("Behold the Aten" or "Protected by Aten") was the second daughter of six born to the Egyptian Pharaoh Akhenaten and his Great Royal Wife Nefertiti.
- hop 2: Nefertiti --place of death--> Amarna; doc=chunk-27190d8d45a93d0aceaf8431eb4d1a94 (Nefertiti); evidence=If Nefertiti did rule as Pharaoh, her reign was marked by the fall of Amarna and relocation of the capital back to the traditional city of Thebes.

### VALIDATION ec9995820bdc11eba7f7acde48001122
问题：Which country Meketaten's mother is from?
基准答案：Ancient Egypt
路径：418f06b07b0715dd2d12；自动完整锚点：True
- hop 1: Meketaten --mother--> Nefertiti; doc=chunk-8dedaec482f3a071a4ff405f8d168668 (Meketaten); evidence=Meketaten ("Behold the Aten" or "Protected by Aten") was the second daughter of six born to the Egyptian Pharaoh Akhenaten and his Great Royal Wife Nefertiti.
- hop 2: Nefertiti --country of citizenship--> Ancient Egypt; doc=chunk-27190d8d45a93d0aceaf8431eb4d1a94 (Nefertiti); evidence=With her husband, she reigned at what was arguably the wealthiest period of Ancient Egyptian history.

## R_0d4ff13c3e465b4b1fcb（2wiki; score 20; 2 QA）
关系：andrew balding --father--> ian balding

### DEVELOPMENT c74304f20bdd11eba7f7acde48001122
问题：What nationality is Andrew Balding's father?
基准答案：US
路径：2d79f244c65dbee2f8c1；自动完整锚点：True
- hop 1: Andrew Balding --father--> Ian Balding; doc=chunk-38e51a2e472c9509501818902cf5976b (Andrew Balding); evidence=He became a licensed trainer in January 2003, when he succeeded his father Ian Balding.
- hop 2: Ian Balding --country of citizenship--> US; doc=chunk-99d288678cd42e466e29e45b712ad2a5 (Ian Balding); evidence=Ian Balding was born in the US, but his family returned to the UK in 1945.

### VALIDATION 6ae076e40bde11eba7f7acde48001122
问题：Where was the father of Andrew Balding born?
基准答案：US
路径：85bc1247771c62db2338；自动完整锚点：True
- hop 1: Andrew Balding --father--> Ian Balding; doc=chunk-38e51a2e472c9509501818902cf5976b (Andrew Balding); evidence=He became a licensed trainer in January 2003, when he succeeded his father Ian Balding.
- hop 2: Ian Balding --place of birth--> US; doc=chunk-99d288678cd42e466e29e45b712ad2a5 (Ian Balding); evidence=Ian Balding was born in the US, but his family returned to the UK in 1945.

## R_1027ec0201f15929ae49（2wiki; score 20; 2 QA）
关系：princess luise of anhalt-bernburg --mother--> marie friederike of hesse-kassel

### DEVELOPMENT a85e01ea0bdd11eba7f7acde48001122
问题：Where was the place of death of Princess Luise Of Anhalt-Bernburg's mother?
基准答案：Hanau
路径：6b9aa0c2c8b657272235；自动完整锚点：True
- hop 1: Princess Luise of Anhalt-Bernburg --mother--> Marie Friederike of Hesse-Kassel; doc=chunk-4c3d466f027fc41df8935e98503330af (Princess Luise of Anhalt-Bernburg); evidence=As the daughter of Alexius Frederick Christian, Duke of Anhalt-Bernburg and his wife Marie Friederike of Hesse-Kassel, she was a Princess of Anhalt-Bernburg and member of the House of Ascania.
- hop 2: Marie Friederike of Hesse-Kassel --place of death--> Hanau; doc=chunk-59309c614a44db4938fbf4d8f106d295 (Marie Friederike of Hesse-Kassel); evidence=Marie Frederike of Hesse-Kassel (14 September 1768, Hanau – 17 April 1839, Hanau) was a German noblewoman and by marriage Princess and later Duchess of Anhalt-Bernburg.

### VALIDATION 86fcf5a00bd911eba7f7acde48001122
问题：When is Princess Luise Of Anhalt-Bernburg's mother's birthday?
基准答案：14 September 1768
路径：ad700b7d35bb8e8cf870；自动完整锚点：True
- hop 1: Princess Luise of Anhalt-Bernburg --mother--> Marie Friederike of Hesse-Kassel; doc=chunk-4c3d466f027fc41df8935e98503330af (Princess Luise of Anhalt-Bernburg); evidence=As the daughter of Alexius Frederick Christian, Duke of Anhalt-Bernburg and his wife Marie Friederike of Hesse-Kassel, she was a Princess of Anhalt-Bernburg and member of the House of Ascania.
- hop 2: Marie Friederike of Hesse-Kassel --date of birth--> 14 September 1768; doc=chunk-59309c614a44db4938fbf4d8f106d295 (Marie Friederike of Hesse-Kassel); evidence=Marie Frederike of Hesse-Kassel (14 September 1768, Hanau – 17 April 1839, Hanau) was a German noblewoman and by marriage Princess and later Duchess of Anhalt-Bernburg.

## R_136d958fdd92ba8f1d56（2wiki; score 20; 2 QA）
关系：polish-russian war --director--> xawery żuławski

### DEVELOPMENT af7c73c80bdb11eba7f7acde48001122
问题：Where did the director of film Polish-Russian War (Film) study?
基准答案：National Film School in Łódź
路径：d01d13522f3637020e67；自动完整锚点：True
- hop 1: Polish-Russian War --director--> Xawery Żuławski; doc=chunk-e3ac8fa523a9dc829d6cb1ce93e6939a (Polish-Russian War (film)); evidence=(Wojna polsko-ruska) is a 2009 Polish film directed by Xawery Żuławski based on the novel Polish-Russian War under the white-red flag by Dorota Masłowska.
- hop 2: Xawery Żuławski --educated at--> National Film School in Łódź; doc=chunk-3f6fbd3bb86c349a974b957adda8bbb9 (Xawery Żuławski); evidence=In 1995 he graduated National Film School in Łódź.

### VALIDATION 8813f87c0bdd11eba7f7acde48001122
问题：Who is the mother of the director of film Polish-Russian War (Film)?
基准答案：Małgorzata Braunek
路径：78ac7e9b705895094a8b；自动完整锚点：True
- hop 1: Polish-Russian War --director--> Xawery Żuławski; doc=chunk-e3ac8fa523a9dc829d6cb1ce93e6939a (Polish-Russian War (film)); evidence=(Wojna polsko-ruska) is a 2009 Polish film directed by Xawery Żuławski based on the novel Polish-Russian War under the white-red flag by Dorota Masłowska.
- hop 2: Xawery Żuławski --mother--> Małgorzata Braunek; doc=chunk-3f6fbd3bb86c349a974b957adda8bbb9 (Xawery Żuławski); evidence=He is the son of actress Małgorzata Braunek and director Andrzej Żuławski.

## R_144ef6fa74ba4d123c06（2wiki; score 20; 2 QA）
关系：elizabeth of rhuddlan --father--> edward i

### DEVELOPMENT 9a93aae20bdd11eba7f7acde48001122
问题：What nationality is Elizabeth Of Rhuddlan's father?
基准答案：England
路径：c76a6d0fcbe0f29f5c06；自动完整锚点：True
- hop 1: Elizabeth of Rhuddlan --father--> Edward I; doc=chunk-515ab0cd2efd0b61ea93bf5adc76ad19 (Elizabeth of Rhuddlan); evidence=Elizabeth of Rhuddlan (7 August 1282 – 5 May 1316) was the eighth and youngest daughter of King Edward I and Queen Eleanor of Castile.
- hop 2: Edward I --country of citizenship--> England; doc=chunk-41d4d1559730d6c81723c83835cbd156 (Edward I of England); evidence=Edward I (17/18 June 1239 – 7 July 1307), also known as Edward Longshanks and the Hammer of the Scots , was King of England from 1272 to 1307.

### VALIDATION f6e759da0bdb11eba7f7acde48001122
问题：Where was the father of Elizabeth Of Rhuddlan born?
基准答案：Westminster
路径：77008c8c45c8dee51b59；自动完整锚点：True
- hop 1: Elizabeth of Rhuddlan --father--> Edward I; doc=chunk-515ab0cd2efd0b61ea93bf5adc76ad19 (Elizabeth of Rhuddlan); evidence=Elizabeth of Rhuddlan (7 August 1282 – 5 May 1316) was the eighth and youngest daughter of King Edward I and Queen Eleanor of Castile.
- hop 2: Edward I --place of birth--> Westminster; doc=chunk-41d4d1559730d6c81723c83835cbd156 (Edward I of England); evidence=Making a slow return, he reached England in 1274 and was crowned at Westminster Abbey on 19 August.
