# Frozen Split A review cards

Selection uses only relation, support and graph metadata. Reader outcomes are not inputs. Each candidate has one frozen development and one frozen validation QA. These cards are for human review, not automatic verification.

## 1. 2wiki R_00f0144a81587a1a733a: (esmé stewart, 3rd duke of lennox; father; esmé stewart, 1st duke of lennox)

### DEVELOPMENT 6a8b28c00bb011ebab90acde48001122
Question: Who is the paternal grandmother of Esmé Stewart, 3Rd Duke Of Lennox?
Gold: Anne de la Queuille
Path signature: 52b2aaaeda6196ee37e4; automatic full text anchor: True
- Hop 1: (Esmé Stewart, 3rd Duke of Lennox; father; Esmé Stewart, 1st Duke of Lennox); doc=Esmé Stewart, 3rd Duke of Lennox / chunk-b12c32183d80bcd483d4f66c639b42f5; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Esmé Stewart, 3rd Duke of Lennox KG (157930 July 1624) was the son of Esmé Stewart, 1st Duke of Lennox and Catherine de Balsac.
- Hop 2: (Esmé Stewart, 1st Duke of Lennox; mother; Anne de la Queuille); doc=Esmé Stewart, 1st Duke of Lennox / chunk-d7165c112520c8c2a3bf341b02fd016c; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Esmé Stewart, 1st Duke of Lennox, 1st Earl of Lennox (154226 May 1583) was the son of John Stewart, 5th Lord of Aubigny, who was the younger brother of Matthew Stewart, 4th Earl of Lennox, and his wife Anne de la Queuille.

### VALIDATION 5258ef6c0bb011ebab90acde48001122
Question: Who is James Stewart, 1St Duke Of Richmond's paternal grandfather?
Gold: Esmé Stewart, 1st Duke of Lennox
Path signature: 46eeeb54b1f955634558; automatic full text anchor: True
- Hop 1: (James Stewart, 1st Duke of Richmond; father; Esmé Stewart, 3rd Duke of Lennox); doc=James Stewart, 1st Duke of Richmond / chunk-a05f9f14a962a0c548906388a30bc364; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He was the eldest son of Esmé Stewart, 3rd Duke of Lennox and his wife Katherine Clifton, 2nd Baroness Clifton.
- Hop 2: (Esmé Stewart, 3rd Duke of Lennox; father; Esmé Stewart, 1st Duke of Lennox); doc=Esmé Stewart, 3rd Duke of Lennox / chunk-b12c32183d80bcd483d4f66c639b42f5; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Esmé Stewart, 3rd Duke of Lennox KG (157930 July 1624) was the son of Esmé Stewart, 1st Duke of Lennox and Catherine de Balsac.

## 2. 2wiki R_d854558260311d3a0c14: (marie henriette of austria; mother; duchess maria dorothea of württemberg)

### DEVELOPMENT 62a0531e0bde11eba7f7acde48001122
Question: Where was the mother of Marie Henriette Of Austria born?
Gold: Pokój
Path signature: 06f5df29a80867dc9daf; automatic full text anchor: True
- Hop 1: (Marie Henriette of Austria; mother; Duchess Maria Dorothea of Württemberg); doc=Marie Henriette of Austria / chunk-0fc293ff3c054afa3f5c9f1a27f79f7d; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Marie Henriette was one of five children from the marriage of Archduke Joseph, Palatine of Hungary, and Duchess Maria Dorothea of Württemberg.
- Hop 2: (Duchess Maria Dorothea of Württemberg; place of birth; Pokój); doc=Duchess Maria Dorothea of Württemberg / chunk-cf59b4a599ea395f54eecfac8370b997; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Duchess Maria Dorothea of Württemberg (Maria Dorothea Luise Wilhelmine Caroline; 1 November 1797 in Carlsruhe (now Pokój), Silesia – 30 March 1855 in Pest, Hungary) was the daughter of Duke Louis of Württemberg (1756–1817) and Princess Henriette of Nassau-Weilburg (1780–1857).

### VALIDATION be0714100baf11ebab90acde48001122
Question: Who is the maternal grandmother of Princess Louise Of Belgium?
Gold: Duchess Maria Dorothea of Württemberg
Path signature: e09ae7733fb5aab71d8d; automatic full text anchor: True
- Hop 1: (Princess Louise Marie Amélie of Belgium; mother; Marie Henriette of Austria); doc=Princess Louise of Belgium / chunk-3116d8e9cd7f41c0aa9543ba327df49f; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Princess Louise Marie Amélie of Belgium (18 February 1858 in Brussels – 1 March 1924 in Wiesbaden) was the eldest daughter of Leopold II and his wife, Marie Henriette of Austria.
- Hop 2: (Marie Henriette of Austria; mother; Duchess Maria Dorothea of Württemberg); doc=Marie Henriette of Austria / chunk-0fc293ff3c054afa3f5c9f1a27f79f7d; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Marie Henriette was one of five children from the marriage of Archduke Joseph, Palatine of Hungary, and Duchess Maria Dorothea of Württemberg.

## 3. 2wiki R_77e1e7f3fbe4cf403863: (margaret mortimer; father; roger mortimer, 1st earl of march)

### DEVELOPMENT 48ad0aca0bb011ebab90acde48001122
Question: Who is Maurice De Berkeley, 4Th Baron Berkeley's maternal grandfather?
Gold: Roger Mortimer, 1st Earl of March
Path signature: d2bda3d2476fcde6f109; automatic full text anchor: True
- Hop 1: (Maurice de Berkeley, 4th Baron Berkeley; mother; Margaret Mortimer); doc=Maurice de Berkeley, 4th Baron Berkeley / chunk-362bf1bd6f353481df27806a32576da8; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He was born in Berkeley Castle in Gloucestershire, the eldest son and heir of Thomas de Berkeley, 3rd Baron Berkeley by his wife Lady Margaret Mortimer.
- Hop 2: (Margaret Mortimer; father; Roger Mortimer, 1st Earl of March); doc=Margaret Mortimer, Baroness Berkeley / chunk-2fe329439889dd49597ff7350514b7e0; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=She was the eldest daughter of Roger Mortimer, 1st Earl of March, the "de facto" ruler of England from 1327 to 1330, and his wife Joan de Geneville, Baroness Geneville.

### VALIDATION 8cd406cc0bdd11eba7f7acde48001122
Question: Where did Margaret Mortimer, Baroness Berkeley's father die?
Gold: London
Path signature: 03aebb5d4edb8a339fa6; automatic full text anchor: True
- Hop 1: (Margaret Mortimer; father; Roger Mortimer, 1st Earl of March); doc=Margaret Mortimer, Baroness Berkeley / chunk-2fe329439889dd49597ff7350514b7e0; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=She was the eldest daughter of Roger Mortimer, 1st Earl of March, the "de facto" ruler of England from 1327 to 1330, and his wife Joan de Geneville, Baroness Geneville.
- Hop 2: (Roger Mortimer, 1st Earl of March; place of death; London); doc=Roger Mortimer, 1st Earl of March / chunk-4d1539e25f7a7b7dac439483976fe567; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He was imprisoned in the Tower of London in 1322 for having led the Marcher lords in a revolt against King Edward II in what became known as the Despenser War.

## 4. 2wiki R_63cfb5d9b127d4c50e34: (prince robert, duke of chartres; father; prince ferdinand philippe, duke of orléans)

### DEVELOPMENT 7f20efa00baf11ebab90acde48001122
Question: Who is the paternal grandmother of Prince Robert, Duke Of Chartres?
Gold: Maria Amalia of Naples and Sicily
Path signature: 56a39f605dde4f11e3cb; automatic full text anchor: True
- Hop 1: (Prince Robert, Duke of Chartres; father; Prince Ferdinand Philippe, Duke of Orléans); doc=Prince Robert, Duke of Chartres / chunk-60fdf321ffb72934c7ff414af6035d6e; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Prince Robert Philippe Louis Eugène Ferdinand of Orléans, Duke of Chartres (November 9, 1840 – December 5, 1910) was the son of Prince Ferdinand Philippe, Duke of Orléans, and thus grandson of King Louis-Philippe of France.
- Hop 1: (Prince Ferdinand Philippe of Orléans; mother; Maria Amalia of Naples and Sicily); doc=Ferdinand Philippe, Duke of Orléans / chunk-c65fd21b113d118d4f63471c74ff685c; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Prince Ferdinand Philippe of Orléans (3 September 1810 – 13 July 1842) was the eldest son of Louis Philippe d'Orléans, Duke of Orléans (the future King Louis Philippe I) and Maria Amalia of Naples and Sicily.

### VALIDATION f27fa47e0bae11ebab90acde48001122
Question: Who is the paternal grandfather of Prince Henri Of Orléans?
Gold: Prince Ferdinand Philippe, Duke of Orléans
Path signature: 57a5dd43e4dd959d9615; automatic full text anchor: True
- Hop 1: (Prince Henri of Orléans; father; Prince Robert, Duke of Chartres); doc=Prince Henri of Orléans / chunk-e4579dce806250bba020ac6eb0aa2cbb; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Prince Henri of Orléans (16 October 1867 – 9 August 1901) was the son of Prince Robert, Duke of Chartres, and Princess Françoise of Orléans.
- Hop 2: (Prince Robert, Duke of Chartres; father; Prince Ferdinand Philippe, Duke of Orléans); doc=Prince Robert, Duke of Chartres / chunk-60fdf321ffb72934c7ff414af6035d6e; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Prince Robert Philippe Louis Eugène Ferdinand of Orléans, Duke of Chartres (November 9, 1840 – December 5, 1910) was the son of Prince Ferdinand Philippe, Duke of Orléans, and thus grandson of King Louis-Philippe of France.

## 5. 2wiki R_33cba277c7afb8fc1bf0: (princess augusta of württemberg; father; william i of württemberg)

### DEVELOPMENT c38bd9b80bda11eba7f7acde48001122
Question: Where did Princess Augusta Of Württemberg's father die?
Gold: Rosenstein Castle
Path signature: 952f7ad2986e94433293; automatic full text anchor: True
- Hop 1: (Princess Augusta of Württemberg; father; William I of Württemberg); doc=Princess Augusta of Württemberg / chunk-cdd65aa681c89789488fd97b38d27a58; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Princess Augusta of Württemberg (4 October 1826 in Stuttgart – 3 December 1898, ibid.) was a daughter of King William I of Württemberg and his wife, Pauline of Württemberg.
- Hop 2: (William I of Württemberg; place of death; Rosenstein Castle); doc=William I of Württemberg / chunk-d0b0ce231993fffcbaa6aa26f81aa0f2; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He died in 1864 at Rosenstein Castle in Bad Cannstatt and is buried in the Württemberg Mausoleum.

### VALIDATION 3ac518f40baf11ebab90acde48001122
Question: Who is the maternal grandfather of Princess Pauline Of Saxe-Weimar-Eisenach?
Gold: William I of Württemberg
Path signature: 294acf1a1a76a780ad23; automatic full text anchor: True
- Hop 1: (Princess Pauline of Saxe-Weimar-Eisenach; mother; Princess Augusta of Württemberg); doc=Princess Pauline of Saxe-Weimar-Eisenach / chunk-10ac1704c79e46e2cc2cf8d4fc3e58c5; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=She was a daughter of Prince Hermann of Saxe-Weimar-Eisenach and Princess Augusta of Württemberg.
- Hop 2: (Princess Augusta of Württemberg; father; William I of Württemberg); doc=Princess Augusta of Württemberg / chunk-cdd65aa681c89789488fd97b38d27a58; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Princess Augusta of Württemberg (4 October 1826 in Stuttgart – 3 December 1898, ibid.) was a daughter of King William I of Württemberg and his wife, Pauline of Württemberg.

## 6. 2wiki R_6ac4f77de09d597ca8e4: (tekle haymanot ii; father; yohannes ii)

### DEVELOPMENT 702c4fee0baf11ebab90acde48001122
Question: Who is the paternal grandfather of Salomon Iii?
Gold: Yohannes II
Path signature: fc65e4007b11430b7238; automatic full text anchor: True
- Hop 1: (Salomon III; father; Tekle Haymanot II); doc=Salomon III / chunk-8b09fcb07e9ce92d76ed6bbc5d7714e9; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He was the son of Tekle Haymanot II.
- Hop 2: (Tekle Haymanot II; father; Yohannes II); doc=Tekle Haymanot II / chunk-635c53585c2d603216b480a83537a4db; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He was the son of Yohannes II by "Woizero" Sancheviyar, at the Imperial prison of Mount Wehni.

### VALIDATION 579db8dc0baf11ebab90acde48001122
Question: Who is Tekle Haymanot Ii's paternal grandfather?
Gold: Iyasu I
Path signature: b15e1c20710ef63c99ee; automatic full text anchor: True
- Hop 1: (Tekle Haymanot II; father; Yohannes II); doc=Tekle Haymanot II / chunk-635c53585c2d603216b480a83537a4db; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He was the son of Yohannes II by "Woizero" Sancheviyar, at the Imperial prison of Mount Wehni.
- Hop 2: (Yohannes II; father; Iyasu I); doc=Yohannes II / chunk-195ec004ecdcd1b1747a24259cef74fd; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He was the son of Iyasu I, and brother of Emperors Tekle

## 7. 2wiki R_92dc7947739bd46ffa9e: (duchess amelia of württemberg; father; duke louis of württemberg)

### DEVELOPMENT 46e4933a0baf11ebab90acde48001122
Question: Who is the maternal grandfather of Princess Elisabeth Of Saxe-Altenburg (1826–1896)?
Gold: Duke Louis of Württemberg
Path signature: bea5e94bde30bb2b05f0; automatic full text anchor: True
- Hop 1: (Princess Elisabeth of Saxe-Altenburg (1826–1896); mother; Duchess Amelia of Württemberg); doc=Princess Elisabeth of Saxe-Altenburg (1826–1896) / chunk-2f91959df5e631290ebfd045a72235ef; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Princess Elisabeth Pauline Alexandrine of Saxe-Altenburg (26 March 1826 – 2 February 1896) was a daughter of Joseph, Duke of Saxe-Altenburg and his wife Duchess Amelia of Württemberg.
- Hop 2: (Duchess Amelia of Württemberg; father; Duke Louis of Württemberg); doc=Duchess Amelia of Württemberg / chunk-5ea91c6259dee4cb7c968f71608150ac; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=She was a daughter of Duke Louis of Württemberg and Princess Henrietta of Nassau-Weilburg.

### VALIDATION 54ec0e7e0bda11eba7f7acde48001122
Question: Where did Duchess Amelia Of Württemberg's father die?
Gold: Kirchheim unter Teck
Path signature: e8312473493200cb5cff; automatic full text anchor: True
- Hop 1: (Duchess Amelia of Württemberg; father; Duke Louis of Württemberg); doc=Duchess Amelia of Württemberg / chunk-5ea91c6259dee4cb7c968f71608150ac; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=She was a daughter of Duke Louis of Württemberg and Princess Henrietta of Nassau-Weilburg.
- Hop 2: (Duke Louis of Württemberg; place of death; Kirchheim unter Teck); doc=Duke Louis of Württemberg / chunk-0c0b5f0e6c5bf5b497b3198b3429f2a8; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=(Treptow an der Rega, 30 August 1756 – Kirchheim unter Teck, 20 September 1817)

## 8. 2wiki R_4fb679811cbe9c1f36c7: (anthony i, count of ligny; father; louis de luxembourg, count of saint-pol)

### DEVELOPMENT 759305480bde11eba7f7acde48001122
Question: Which country Anthony I, Count Of Ligny's father is from?
Gold: France
Path signature: 3e185f6c84db061d2e83; automatic full text anchor: True
- Hop 1: (Anthony I, Count of Ligny; father; Louis de Luxembourg, Count of Saint-Pol); doc=Anthony I, Count of Ligny / chunk-39a0066486845f0de831c2d3df493d1d; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Anthony I, Count of Ligny (1450–1519) was the youngest son of Louis de Luxembourg, Count of Saint-Pol and his wife, Jeanne de Bar, Countess of Marle and Soissons.
- Hop 2: (Louis de Luxembourg, Count of Saint-Pol; country of citizenship; France); doc=Louis of Luxembourg, Count of Saint-Pol / chunk-820881dc60951d917bbf5e6ff65ac911; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Louis de Luxembourg, Count of Saint-Pol, of Brienne, de Ligny, and Conversano (1418 – 19 December 1475) belonged to the Ligny branch of the House of Luxemburg and was Constable of France.

### VALIDATION 1f382fb20bb011ebab90acde48001122
Question: Who is Charles I, Count Of Ligny's paternal grandfather?
Gold: Louis de Luxembourg, Count of Saint-Pol
Path signature: 69555d8b70cbf52a2f47; automatic full text anchor: True
- Hop 1: (Charles I, Count of Ligny; father; Anthony I, Count of Ligny); doc=Charles I, Count of Ligny / chunk-6cf4c99fa9a02a3fc5b84f08867dcd7a; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Charles I, Count of Ligny (1488–1530) was a son of Anthony I, Count of Ligny and his second wife, Françoise van Croÿe-Chimay.
- Hop 2: (Anthony I, Count of Ligny; father; Louis de Luxembourg, Count of Saint-Pol); doc=Anthony I, Count of Ligny / chunk-39a0066486845f0de831c2d3df493d1d; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Anthony I, Count of Ligny (1450–1519) was the youngest son of Louis de Luxembourg, Count of Saint-Pol and his wife, Jeanne de Bar, Countess of Marle and Soissons.

## 9. 2wiki R_1e990079ff9162105a9f: (princess augusta of saxe-meiningen; father; bernhard ii, duke of saxe-meiningen)

### DEVELOPMENT 6f115d280bde11eba7f7acde48001122
Question: What is the date of death of Princess Augusta Of Saxe-Meiningen's father?
Gold: 3 December 1882
Path signature: 4a1546e28892be514048; automatic full text anchor: True
- Hop 1: (Princess Augusta of Saxe-Meiningen; father; Bernhard II, Duke of Saxe-Meiningen); doc=Princess Augusta of Saxe-Meiningen / chunk-34035500c2549f2e1a2c7449984ead27; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Princess Augusta Louise Adelaide Caroline Ida of Saxe-Meiningen (6 August 1843 – 11 November 1919) was the daughter of Bernhard II, Duke of Saxe-Meiningen and his wife Princess Marie Frederica of Hesse-Kassel.
- Hop 2: (Bernhard II, Duke of Saxe-Meiningen; date of death; 3 December 1882); doc=Bernhard II, Duke of Saxe-Meiningen / chunk-b5f725fdd64c1d0c44f482e7829763ef; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Bernhard II Erich Freund, Duke of Saxe-Meiningen (17 December 1800, in Meiningen – 3 December 1882, in Meiningen) was a Duke of Saxe-Meiningen.

### VALIDATION 84c569da0bb011ebab90acde48001122
Question: Who is the maternal grandfather of Princess Marie Anne Of Saxe-Altenburg?
Gold: Bernhard II, Duke of Saxe-Meiningen
Path signature: 2002ab316ad969001d1e; automatic full text anchor: True
- Hop 1: (Princess Marie Anne of Saxe-Altenburg; mother; Princess Augusta of Saxe-Meiningen); doc=Princess Marie Anne of Saxe-Altenburg / chunk-1938b643268a9f2cb2156cd99f852cab; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=As the eldest daughter of Prince Moritz of Saxe-Altenburg and his wife Princess Augusta of Saxe-Meiningen, and a sister of Ernest II, Duke of Saxe-Altenburg, Marie Anne was a member of the Ducal House of Saxe-Altenburg.
- Hop 2: (Princess Augusta of Saxe-Meiningen; father; Bernhard II, Duke of Saxe-Meiningen); doc=Princess Augusta of Saxe-Meiningen / chunk-34035500c2549f2e1a2c7449984ead27; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Princess Augusta Louise Adelaide Caroline Ida of Saxe-Meiningen (6 August 1843 – 11 November 1919) was the daughter of Bernhard II, Duke of Saxe-Meiningen and his wife Princess Marie Frederica of Hesse-Kassel.

## 10. 2wiki R_32820cb7b55a73d6961c: (margaret, countess of anjou; father; charles ii of naples)

### DEVELOPMENT 5197bf5e0bb011ebab90acde48001122
Question: Who is Margaret Of Valois, Countess Of Blois's maternal grandfather?
Gold: Charles II of Naples
Path signature: ebaf82d943b5e6a5bb22; automatic full text anchor: True
- Hop 1: (Margaret of Valois, Countess of Blois; mother; Margaret, Countess of Anjou); doc=Margaret of Valois, Countess of Blois / chunk-5105d1b8ead88621a22da29337b93c2e; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=She was a daughter of Charles, Count of Valois, and his first wife, Margaret, Countess of Anjou.
- Hop 2: (Margaret, Countess of Anjou; father; Charles II of Naples); doc=Margaret, Countess of Anjou / chunk-d14681b9b8009b578a23642ea6d5ce83; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Margaret's father was King Charles II of Naples, whilst her husband was Charles of Valois, and her older brother was Saint Louis of Toulouse; her nephew was Charles I of Hungary.

### VALIDATION 73b8967e0bda11eba7f7acde48001122
Question: What nationality is Margaret, Countess Of Anjou's father?
Gold: Kingdom of Sicily
Path signature: 592d245164cc706c74f5; automatic full text anchor: True
- Hop 1: (Margaret, Countess of Anjou; father; Charles II of Naples); doc=Margaret, Countess of Anjou / chunk-d14681b9b8009b578a23642ea6d5ce83; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Margaret's father was King Charles II of Naples, whilst her husband was Charles of Valois, and her older brother was Saint Louis of Toulouse; her nephew was Charles I of Hungary.
- Hop 2: (Charles II of Naples; country of citizenship; Kingdom of Sicily); doc=Charles II of Naples / chunk-e6ac687c734d04602e4088d5a0d6b876; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=His father granted Charles the Principality of Salerno in the Kingdom of Sicily (or "Regno") in 1272 and made him regent in Provence and Forcalquier in 1279.

## 11. 2wiki R_8216735d9eb4435ab419: (adalbert ii, margrave of tuscany; father; adalbert i, margrave of tuscany)

### DEVELOPMENT 374844b20baf11ebab90acde48001122
Question: Who is Ermengarde Of Tuscany's paternal grandfather?
Gold: Adalbert I, Margrave of Tuscany
Path signature: 2c946b16f5c8a0ffc011; automatic full text anchor: True
- Hop 1: (Ermengarde of Tuscany; father; Adalbert II, Margrave of Tuscany); doc=Ermengarde of Tuscany / chunk-9f22084c36bf296236669c190addc0be; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=She was the daughter of Bertha of Lotharingia and Adalbert II, Margrave of Tuscany.
- Hop 2: (Adalbert II, Margrave of Tuscany; father; Adalbert I, Margrave of Tuscany); doc=Adalbert II, Margrave of Tuscany / chunk-979ba401afe86e1d75a9e90382572a2f; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Adalbert II (c. 875–915), called the Rich, son and successor of Adalbert I, Margrave of Tuscany, and grandson of Boniface II, was much concerned in the troubles of Lombardy, at a time when so many princes were contending for the wreckage of the Carolingian Empire.

### VALIDATION 13e2f86c0bde11eba7f7acde48001122
Question: Where was the father of Adalbert Ii, Margrave Of Tuscany born?
Gold: Italy
Path signature: c6bf77304837e60b4a13; automatic full text anchor: True
- Hop 1: (Adalbert II, Margrave of Tuscany; father; Adalbert I, Margrave of Tuscany); doc=Adalbert II, Margrave of Tuscany / chunk-979ba401afe86e1d75a9e90382572a2f; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Adalbert II (c. 875–915), called the Rich, son and successor of Adalbert I, Margrave of Tuscany, and grandson of Boniface II, was much concerned in the troubles of Lombardy, at a time when so many princes were contending for the wreckage of the Carolingian Empire.
- Hop 2: (Adalbert I, Margrave of Tuscany; place of birth; Italy); doc=Adalbert I, Margrave of Tuscany / chunk-e84756f405564d3e24b7d7fffdae2486; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He took the side of Carloman, King of Bavaria, against Charles the Bald, King of France, in the struggle for the Kingdom of Italy.

## 12. 2wiki R_005882de2191936e17a5: (ingegerd olofsdotter of sweden; father; olof skötkonung)

### DEVELOPMENT ded103fe0baf11ebab90acde48001122
Question: Who is the maternal grandfather of Vyacheslav Yaroslavich?
Gold: Olof Skötkonung
Path signature: f438e6d3d4e7f88251aa; automatic full text anchor: True
- Hop 1: (Vyacheslav Yaroslavich; mother; Ingegerd Olofsdotter of Sweden); doc=Vyacheslav Yaroslavich / chunk-a080db06c781fd951bc9d61db4104e10; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He was son of Yaroslav the Wise and Ingegerd Olofsdotter of Sweden.
- Hop 2: (Ingegerd Olofsdotter of Sweden; father; Olof Skötkonung); doc=Ingegerd Olofsdotter of Sweden / chunk-e4559556fb9b59304cdaee34b34e1ef4; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=She was the daughter of Swedish King Olof Skötkonung and Estrid of the Obotrites and the consort of Yaroslav I the Wise of Kiev.

### VALIDATION 3068a40c0baf11ebab90acde48001122
Question: Who is the paternal grandmother of Ingegerd Olofsdotter Of Sweden?
Gold: Sigrid the Haughty
Path signature: 22bf18b817a5f6450420; automatic full text anchor: True
- Hop 1: (Ingegerd Olofsdotter of Sweden; father; Olof Skötkonung); doc=Ingegerd Olofsdotter of Sweden / chunk-e4559556fb9b59304cdaee34b34e1ef4; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=She was the daughter of Swedish King Olof Skötkonung and Estrid of the Obotrites and the consort of Yaroslav I the Wise of Kiev.
- Hop 2: (Olof Skötkonung; mother; Sigrid the Haughty); doc=Olof Skötkonung / chunk-74fc51390db6dc981ce74e6d18afe35c; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Olof Skötkonung (c. 980–1022) was King of Sweden, son of Eric the Victorious and, according to Icelandic sources, Sigrid the Haughty.

## 13. 2wiki R_d2b8203a83ae1155bc66: (johann georg, duke of saxe-weissenfels; mother; johanna magdalena of saxe-altenburg)

### DEVELOPMENT 1c7395fa0bb011ebab90acde48001122
Question: Who is Johanna Magdalene Of Saxe-Weissenfels's paternal grandmother?
Gold: Johanna Magdalena of Saxe-Altenburg
Path signature: 887575e8ebb2b403a60a; automatic full text anchor: True
- Hop 1: (Johanna Magdalene of Saxe-Weissenfels; father; Johann Georg, Duke of Saxe-Weissenfels); doc=Johanna Magdalene of Saxe-Weissenfels / chunk-e0fba357345640811683958e6eaa1509; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=She was the daughter of Johann Georg, Duke of Saxe-Weissenfels and Fredericka Elisabeth of Saxe-Eisenach.
- Hop 2: (Johann Georg, Duke of Saxe-Weissenfels; mother; Johanna Magdalena of Saxe-Altenburg); doc=Johann Georg, Duke of Saxe-Weissenfels / chunk-81e58a06cff5c6c608133d6f548f1533; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=I, Duke of Saxe-Weissenfels, by his first wife, Johanna Magdalena of Saxe-Altenburg.

### VALIDATION 1a0d98880bdd11eba7f7acde48001122
Question: Where was the place of death of Johann Georg, Duke Of Saxe-Weissenfels's mother?
Gold: Weißenfels
Path signature: 42e4664b8adc11e85bee; automatic full text anchor: True
- Hop 1: (Johann Georg, Duke of Saxe-Weissenfels; mother; Johanna Magdalena of Saxe-Altenburg); doc=Johann Georg, Duke of Saxe-Weissenfels / chunk-81e58a06cff5c6c608133d6f548f1533; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=I, Duke of Saxe-Weissenfels, by his first wife, Johanna Magdalena of Saxe-Altenburg.
- Hop 2: (Johanna Magdalena of Saxe-Altenburg; place of death; Weißenfels); doc=Johanna Magdalena of Saxe-Altenburg / chunk-4f62d26dfcc3d589c8aea3f9413ba390; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Johanna Magdalena of Saxe-Altenburg (14 January 1656 in Altenburg – 22 January 1686 in Weißenfels) was a member of the House of Wettin.

## 14. 2wiki R_46b5d8c8d98089535537: (godfrey i, count of verdun; mother; oda of metz)

### DEVELOPMENT 5d474f140baf11ebab90acde48001122
Question: Who is Gothelo I, Duke Of Lorraine's paternal grandmother?
Gold: Oda of Metz
Path signature: 65c643c5c88d38557762; automatic full text anchor: True
- Hop 1: (Gothelo I, Duke of Lorraine; father; Godfrey I, Count of Verdun); doc=Gothelo I, Duke of Lorraine / chunk-86b6d7db90ec29c1a91070e403fe5c35; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Gothelo was the youngest son of Godfrey I, Count of Verdun, and Matilda Billung, daughter of Herman, Duke of Saxony.
- Hop 2: (Godfrey I, Count of Verdun; mother; Oda of Metz); doc=Godfrey I, Count of Verdun / chunk-a74141e32a77d61964be4dc8b63c361e; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He was the son of Gozlin, Count of Bidgau and Methingau, and Oda of Metz.

### VALIDATION 2dd3bff80bda11eba7f7acde48001122
Question: When was Godfrey I, Count Of Verdun's mother born?
Gold: 910
Path signature: 74ebc2e6718292c37e95; automatic full text anchor: True
- Hop 1: (Godfrey I, Count of Verdun; mother; Oda of Metz); doc=Godfrey I, Count of Verdun / chunk-a74141e32a77d61964be4dc8b63c361e; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He was the son of Gozlin, Count of Bidgau and Methingau, and Oda of Metz.
- Hop 2: (Oda of Metz; date of birth; 910); doc=Oda of Metz / chunk-e0e9b9ab5bac488b106e22997af1bcc9; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Oda of Metz (ca. 910 – 10 April 963) was a German noblewoman.

## 15. 2wiki R_c68f992323216bf6be1f: (countess johanna magdalene of hanau-lichtenberg; mother; countess palatine anna magdalena of birkenfeld-bischweiler)

### DEVELOPMENT 024207d40bb011ebab90acde48001122
Question: Who is Marie Christine Felizitas Of Leiningen-Dagsburg-Falkenburg-Heidesheim's maternal grandmother?
Gold: Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler
Path signature: e8b45d8ed10a9f9761e6; automatic full text anchor: True
- Hop 1: (Marie Christine Felizitas of Leiningen-Dagsburg-Falkenburg-Heidesheim; mother; Countess Johanna Magdalene of Hanau-Lichtenberg); doc=Marie Christine Felizitas of Leiningen-Dagsburg-Falkenburg-Heidesheim / chunk-e9b0b7e80b99cdadf8f4f2535f8bf07f; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=an der Ruhr, she was the fourth from seven children of Johann Karl August, Count of Leiningen-Dagsburg-Falkenburg-Heidesheim and Lord of Broich and Bürgel by his wife Countess Johanna Magdalene of Hanau-Lichtenberg.
- Hop 2: (Countess Johanna Magdalene of Hanau-Lichtenberg; mother; Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler); doc=Countess Johanna Magdalene of Hanau-Lichtenberg / chunk-997a2365696fab8ba29c28109307a873; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=was a daughter of Johann Reinhard II of Hanau-Lichtenberg (1628–1666) and the Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler (1640–1693).

### VALIDATION 4118ac360bda11eba7f7acde48001122
Question: Where did Countess Johanna Magdalene Of Hanau-Lichtenberg's mother die?
Gold: Babenhausen
Path signature: e40d4be04130a610ddb7; automatic full text anchor: True
- Hop 1: (Countess Johanna Magdalene of Hanau-Lichtenberg; mother; Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler); doc=Countess Johanna Magdalene of Hanau-Lichtenberg / chunk-997a2365696fab8ba29c28109307a873; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=was a daughter of Johann Reinhard II of Hanau-Lichtenberg (1628–1666) and the Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler (1640–1693).
- Hop 2: (Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler; place of death; Babenhausen); doc=Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler / chunk-1319d3b4c067c794949e15b99c95692b; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler (14 February 1640, Strasbourg – 12 December 1693, Babenhausen) was a daughter of Christian I, Count Palatine of Birkenfeld-Bischweiler (1598–1654) and his first wife, Countess Palatine Magdalene Catherine of Zweibrücken (1606–1648).

## 16. 2wiki R_947e1e3c7e38aa9cacf7: (otto von habsburg; mother; zita of bourbon-parma)

### DEVELOPMENT b01609420baf11ebab90acde48001122
Question: Who is Andrea Von Habsburg's paternal grandmother?
Gold: Zita of Bourbon-Parma
Path signature: 675dc7dd200908613958; automatic full text anchor: True
- Hop 1: (Andrea von Habsburg; father; Otto von Habsburg); doc=Andrea von Habsburg / chunk-e914335d6c1bda290856b0202b178b95; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Archduchess of Austria, Hereditary Countess of Neipperg, (born 30 May 1953, in Würzburg, Bavaria), is the first child and oldest daughter of Otto von Habsburg and his wife, Princess Regina of Saxe-Meiningen.
- Hop 2: (Otto von Habsburg; mother; Zita of Bourbon-Parma); doc=Otto von Habsburg / chunk-703e071bb1343a2b2731dfc94fb391bd; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=The eldest son of Charles I and IV, the last Emperor of Austria and King of Hungary, and his wife, Zita of Bourbon-Parma, Otto was born as third in line to the thrones, as Archduke Otto of Austria, Royal Prince of Hungary, Bohemia, and Croatia.

### VALIDATION 7eab94120baf11ebab90acde48001122
Question: Who is the maternal grandmother of Otto Von Habsburg?
Gold: Infanta Maria Antonia of Portugal
Path signature: 4868a2f59e46fc3f98d2; automatic full text anchor: True
- Hop 1: (Otto von Habsburg; mother; Zita of Bourbon-Parma); doc=Otto von Habsburg / chunk-703e071bb1343a2b2731dfc94fb391bd; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=The eldest son of Charles I and IV, the last Emperor of Austria and King of Hungary, and his wife, Zita of Bourbon-Parma, Otto was born as third in line to the thrones, as Archduke Otto of Austria, Royal Prince of Hungary, Bohemia, and Croatia.
- Hop 2: (Zita of Bourbon-Parma; mother; Infanta Maria Antonia of Portugal); doc=Zita of Bourbon-Parma / chunk-bf403ef69542a49980825f3be6f0d199; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Born as the seventeenth child of the dispossessed Robert I, Duke of Parma, and his second wife, Infanta Maria Antonia of Portugal, Zita married the then Archduke Charles of Austria in 1911.

## 17. 2wiki R_542570d171520ea2b5c5: (john i, count of soissons; mother; adelaide, countess of soissons)

### DEVELOPMENT 78bc5f540bb011ebab90acde48001122
Question: Who is the uncle of John I, Count Of Soissons?
Gold: Guy II, Count of Soissons
Path signature: 6cf5534d524393ddc0d8; automatic full text anchor: True
- Hop 1: (John I, Count of Soissons; mother; Adelaide, Countess of Soissons); doc=John I, Count of Soissons / chunk-9d1e9aa75065989af423e0149ddc5455; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=John I (d. after 1115), son of William Busac, Count of Eu and Soissons, and Adelaide, Countess of Soissons.
- Hop 2: (Adelaide, Countess of Soissons; sibling; Guy II, Count of Soissons); doc=Adelaide, Countess of Soissons / chunk-9318c079618c09dd4d00aec7a3a1f260; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Adelaide became ruler of the County of Soissons upon the death of her father and brother, Guy II, Count of Soissons, in 1057.

### VALIDATION f4a616ac0bae11ebab90acde48001122
Question: Who is the paternal grandmother of Renaud Iii, Count Of Soissons?
Gold: Adelaide, Countess of Soissons
Path signature: 79de40292ca6a65e91b4; automatic full text anchor: True
- Hop 1: (Renaud III, Count of Soissons; father; John I, Count of Soissons); doc=Renaud III, Count of Soissons / chunk-47aaec81f4f4e099490537ccc85e1559; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Renaud III (d. 1141), son of John I, Count of Soissons, and Aveline de Pierrefonds.
- Hop 2: (John I, Count of Soissons; mother; Adelaide, Countess of Soissons); doc=John I, Count of Soissons / chunk-9d1e9aa75065989af423e0149ddc5455; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=John I (d. after 1115), son of William Busac, Count of Eu and Soissons, and Adelaide, Countess of Soissons.

## 18. 2wiki R_3285d498fb03640e35ea: (mariamne; spouse; herod the great)

### DEVELOPMENT c4edf1f40baf11ebab90acde48001122
Question: Who is Alexander, Son Of Herod's father?
Gold: Herod the Great
Path signature: b494a7c313b1a64967d3; automatic full text anchor: True
- Hop 1: (Alexander, son of Herod; mother; Mariamne); doc=Alexander, son of Herod / chunk-b425ef1a9d0552d3ea44ff69cdfae3d2; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=His mother was the Hasmonean princess Mariamne.
- Hop 2: (Mariamne; spouse; Herod the Great); doc=Mariamne I / chunk-61156847224cc35aad143873820422b1; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Mariamne I (died 29 BCE), also called Mariamne the Hasmonean, was a Hasmonean princess and the second wife of Herod the Great.

### VALIDATION 70dd6dec0bdc11eba7f7acde48001122
Question: Where was the place of burial of Mariamne I's husband?
Gold: Herodium
Path signature: a06a732b8da61620859c; automatic full text anchor: True
- Hop 1: (Mariamne; spouse; Herod the Great); doc=Mariamne I / chunk-61156847224cc35aad143873820422b1; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Mariamne I (died 29 BCE), also called Mariamne the Hasmonean, was a Hasmonean princess and the second wife of Herod the Great.
- Hop 2: (Herod the Great; place of burial; Herodium); doc=Herod the Great / chunk-16dc4bbdfc9582255bdc7433f66b21d3; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=The history of his legacy has polarized opinion, as he is known for his colossal building projects throughout Judea, including his renovation of the Second Temple in Jerusalem and the expansion of the Temple Mount towards its north, the construction of the port at Caesarea Maritima, the fortress at Masada, and Herodium.

## 19. 2wiki R_0598a1b3ed38c913e04b: (jacopo salviati; spouse; lucrezia de' medici)

### DEVELOPMENT f16f2e820baf11ebab90acde48001122
Question: Who is Maria Salviati's mother?
Gold: Lucrezia de' Medici
Path signature: 6e76a4a75beb34abc7a4; automatic full text anchor: True
- Hop 1: (Maria Salviati; father; Jacopo Salviati); doc=Maria Salviati / chunk-a836f50f52f7845d688c995a53866044; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Maria Salviati (17 July 1499 – 29 December 1543) was an Italian noblewoman, the daughter of Lucrezia di Lorenzo de' Medici and Jacopo Salviati.
- Hop 2: (Jacopo Salviati; spouse; Lucrezia de' Medici); doc=Jacopo Salviati / chunk-c2aa9dbd9a2f74a9167e0921ae93602f; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He was married to the prestigious Lucrezia de' Medici, daughter of Lorenzo de' Medici, on 10 September 1486, and they would have 10 children together.

### VALIDATION e1d7b56c0bae11ebab90acde48001122
Question: Who is the mother-in-law of Jacopo Salviati?
Gold: Clarice Orsini
Path signature: 7a5991f5ae94d6568748; automatic full text anchor: True
- Hop 1: (Jacopo Salviati; spouse; Lucrezia de' Medici); doc=Jacopo Salviati / chunk-c2aa9dbd9a2f74a9167e0921ae93602f; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He was married to the prestigious Lucrezia de' Medici, daughter of Lorenzo de' Medici, on 10 September 1486, and they would have 10 children together.
- Hop 2: (Lucrezia de' Medici; mother; Clarice Orsini); doc=Lucrezia de' Medici (1470–1553) / chunk-03a61ceb74f8f960977bc97459d7bd90; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Lucrezia Maria Romola de' Medici (4 August 1470 – between 10 and 15 November 1553) was an Italian noblewoman, the eldest daughter of Lorenzo de' Medici and Clarice Orsini and mother of Maria Salviati and Giovanni Salviati.

## 20. 2wiki R_526a75b2435d6b653c7b: (beatrice of provence; spouse; charles i of naples)

### DEVELOPMENT e6688a7e0baf11ebab90acde48001122
Question: Who is Philip Of Sicily's father?
Gold: Charles I of Naples
Path signature: 6f9034bcabd3eeb1b859; automatic full text anchor: True
- Hop 1: (Philip of Sicily; mother; Beatrice of Provence); doc=Philip of Sicily / chunk-9276e14ca4873bb433bd1b55c614c721; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=I of Sicily and Countess Beatrice of Provence.
- Hop 2: (Beatrice of Provence; spouse; Charles I of Naples); doc=Beatrice of Provence / chunk-7ccbc6568fc6587dfd54070cf11bce18; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Beatrice of Provence (c. 122923 September 1267), was ruling Countess of Provence and Forcalquier from 1245 until her death, as well as Countess of Anjou and Maine, Queen of Sicily and Naples by marriage to Charles I of Naples.

### VALIDATION 880bd3dc0baf11ebab90acde48001122
Question: Who is the mother-in-law of Beatrice Of Provence?
Gold: Blanche of Castile
Path signature: 242585c5e951835e0c9f; automatic full text anchor: True
- Hop 1: (Beatrice of Provence; spouse; Charles I of Naples); doc=Beatrice of Provence / chunk-7ccbc6568fc6587dfd54070cf11bce18; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Beatrice of Provence (c. 122923 September 1267), was ruling Countess of Provence and Forcalquier from 1245 until her death, as well as Countess of Anjou and Maine, Queen of Sicily and Naples by marriage to Charles I of Naples.
- Hop 1: (Charles I of Anjou; mother; Blanche of Castile); doc=Charles I of Anjou / chunk-b5331d5dac98f81c5f373efd9da7e210; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=The youngest son of Louis VIII of France and Blanche of Castile, Charles was destined for a Church career until the early 1240s.

## 21. 2wiki R_f59b0fc6d7681f9656a8: (consort liang; spouse; emperor zhang of han)

### DEVELOPMENT 62ce8c8e0bde11eba7f7acde48001122
Question: What is the place of birth of Consort Liang's husband?
Gold: Chinese
Path signature: 6a23b1b034d600450d88; automatic full text anchor: True
- Hop 1: (Consort Liang; spouse; Emperor Zhang of Han); doc=Consort Liang / chunk-c592acd55bc95a806e1d1164c40e5f4f; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=, posthumous title Empress Gonghuai (恭懷皇后, literally, "empress of reverent recollection"), was an imperial consort to Emperor Zhang of Han.
- Hop 2: (Emperor Zhang of Han; place of birth; Chinese); doc=Emperor Zhang of Han / chunk-4f9a0ecd1936f624712b6d09224659f7; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Emperor Zhang of Han (57 – 9 April 88) was an emperor of the Chinese Han dynasty from 75 to 88.

### VALIDATION 58021cec0bdb11eba7f7acde48001122
Question: Which country Consort Liang's husband is from?
Gold: Eastern Han
Path signature: 8abc32535faf753a51c3; automatic full text anchor: True
- Hop 1: (Consort Liang; spouse; Emperor Zhang of Han); doc=Consort Liang / chunk-c592acd55bc95a806e1d1164c40e5f4f; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=, posthumous title Empress Gonghuai (恭懷皇后, literally, "empress of reverent recollection"), was an imperial consort to Emperor Zhang of Han.
- Hop 2: (Emperor Zhang of Han; country of citizenship; Eastern Han); doc=Emperor Zhang of Han / chunk-4f9a0ecd1936f624712b6d09224659f7; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He was the third emperor of the Eastern Han.

## 22. 2wiki R_ef389dc4f25e7a856163: (anne devereux; spouse; william herbert, 1st earl of pembroke)

### DEVELOPMENT 6a803af00bb011ebab90acde48001122
Question: Who is the sibling-in-law of Anne Devereux?
Gold: Richard Herbert
Path signature: 71b70b1d9139e7ae1024; automatic full text anchor: True
- Hop 1: (Anne Devereux; spouse; William Herbert, 1st Earl of Pembroke); doc=Anne Devereux / chunk-b7f2674d934b9efbec57a1c70156f94b; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Anne Devereux, Countess of Pembroke (c. 1430 – after 25 June 1486), was an English noblewoman, who was Countess of Pembroke during the 15th century by virtue of marriage to William Herbert, 1st Earl of Pembroke.
- Hop 2: (William Herbert, 1st Earl of Pembroke; sibling; Richard Herbert); doc=William Herbert, 1st Earl of Pembroke (died 1469) / chunk-b9b2cb73531d0b7a0e701a8d3bc02858; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=It was later revived for a grandson, another William Herbert, the son of Black William's illegitimate son, Sir Richard Herbert of Ewyas.

### VALIDATION 28986e180bde11eba7f7acde48001122
Question: Where was the place of death of Anne Devereux's husband?
Gold: Banbury
Path signature: 3797e18de3e7582a654c; automatic full text anchor: True
- Hop 1: (Anne Devereux; spouse; William Herbert, 1st Earl of Pembroke); doc=Anne Devereux / chunk-b7f2674d934b9efbec57a1c70156f94b; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Anne Devereux, Countess of Pembroke (c. 1430 – after 25 June 1486), was an English noblewoman, who was Countess of Pembroke during the 15th century by virtue of marriage to William Herbert, 1st Earl of Pembroke.
- Hop 2: (William Herbert, 1st Earl of Pembroke; place of death; Banbury); doc=William Herbert, 1st Earl of Pembroke (died 1469) / chunk-b9b2cb73531d0b7a0e701a8d3bc02858; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=William and his brother Richard were executed by the Lancastrians, now led by Warwick, after the Battle of Edgecote Moor, near Banbury.

## 23. 2wiki R_22bce2a917d002d0bd46: (halldóra eldjárn; spouse; kristján eldjárn)

### DEVELOPMENT a0b9480a0bdd11eba7f7acde48001122
Question: When did Halldóra Eldjárn's husband die?
Gold: 14 September 1982
Path signature: 68be6ecc7400e403c5c6; automatic full text anchor: True
- Hop 1: (Halldóra Eldjárn; spouse; Kristján Eldjárn); doc=Halldóra Eldjárn / chunk-e8f0877828e9739db409c6559f175ee1; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Halldóra Eldjárn (24 November 1923 – 21 December 2008) was the wife of Icelandic President Kristján Eldjárn and First Lady of Iceland from 1968 to 1980.
- Hop 2: (Kristján Eldjárn; date of death; 14 September 1982); doc=Kristján Eldjárn / chunk-7fa7662e1b7e401c6ace7ca1fdb20958; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=President Kristján Eldjárn died following heart surgery in Cleveland, Ohio on 14 September 1982.

### VALIDATION e026fe600bdd11eba7f7acde48001122
Question: Where was the place of death of Halldóra Eldjárn's husband?
Gold: Cleveland, Ohio
Path signature: e6f8ccab78aeab2ec2cc; automatic full text anchor: True
- Hop 1: (Halldóra Eldjárn; spouse; Kristján Eldjárn); doc=Halldóra Eldjárn / chunk-e8f0877828e9739db409c6559f175ee1; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Halldóra Eldjárn (24 November 1923 – 21 December 2008) was the wife of Icelandic President Kristján Eldjárn and First Lady of Iceland from 1968 to 1980.
- Hop 2: (Kristján Eldjárn; place of death; Cleveland, Ohio); doc=Kristján Eldjárn / chunk-7fa7662e1b7e401c6ace7ca1fdb20958; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=President Kristján Eldjárn died following heart surgery in Cleveland, Ohio on 14 September 1982.

## 24. 2wiki R_b6f524932598b4d23cfc: (mercedes, princess of asturias; spouse; prince carlos of bourbon-two sicilies)

### DEVELOPMENT f9d648d00baf11ebab90acde48001122
Question: Who is María De Las Mercedes, Princess Of Asturias's father-in-law?
Gold: Prince Alfonso
Path signature: 029ec610f4181a8fa512; automatic full text anchor: True
- Hop 1: (Mercedes, Princess of Asturias; spouse; Prince Carlos of Bourbon-Two Sicilies); doc=María de las Mercedes, Princess of Asturias / chunk-110a71084965ed5c16ea3caf7271704d; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Mercedes married in Madrid on 14 February 1901, her second cousin, Prince Carlos of Bourbon-Two Sicilies, a nephew of the King of the then-defunct Kingdom of the Two Sicilies, who was elevated to the rank of Infante of Spain.
- Hop 2: (Prince Carlos of Bourbon-Two Sicilies; father; Prince Alfonso); doc=Prince Carlos of Bourbon-Two Sicilies / chunk-e6d2de55c3b122c21f0c7921a7dbea21; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=10 November 1870, , Bolzano, Austria-Hungary – 11 November 1949, Seville, Spain) was the son of Prince Alfonso of the Two Sicilies, Count of Caserta and his wife Princess Maria Antonietta of Bourbon-Two Sicilies, and nephew of the last King of the Two Sicilies, Francis II.

### VALIDATION 5d76a0920bb011ebab90acde48001122
Question: Who is María De Las Mercedes, Princess Of Asturias's mother-in-law?
Gold: Princess Maria Antonietta of Bourbon-Two Sicilies
Path signature: 0ea408cde7a066974633; automatic full text anchor: True
- Hop 1: (Mercedes, Princess of Asturias; spouse; Prince Carlos of Bourbon-Two Sicilies); doc=María de las Mercedes, Princess of Asturias / chunk-110a71084965ed5c16ea3caf7271704d; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Mercedes married in Madrid on 14 February 1901, her second cousin, Prince Carlos of Bourbon-Two Sicilies, a nephew of the King of the then-defunct Kingdom of the Two Sicilies, who was elevated to the rank of Infante of Spain.
- Hop 2: (Prince Carlos of Bourbon-Two Sicilies; mother; Princess Maria Antonietta of Bourbon-Two Sicilies); doc=Prince Carlos of Bourbon-Two Sicilies / chunk-e6d2de55c3b122c21f0c7921a7dbea21; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=10 November 1870, , Bolzano, Austria-Hungary – 11 November 1949, Seville, Spain) was the son of Prince Alfonso of the Two Sicilies, Count of Caserta and his wife Princess Maria Antonietta of Bourbon-Two Sicilies, and nephew of the last King of the Two Sicilies, Francis II.

## 25. 2wiki R_41dda2f511080f08757f: (shock treatment; director; denis sanders)

### DEVELOPMENT e33d85f00bd911eba7f7acde48001122
Question: Where does the director of film Shock Treatment (1964 Film) work at?
Gold: San Diego State University
Path signature: 826628519a65ed515f0f; automatic full text anchor: True
- Hop 1: (Shock Treatment; director; Denis Sanders); doc=Shock Treatment (1964 film) / chunk-b6bc1acb47c9a08e6a834adc6eff5820; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Shock Treatment is a 1964 American neo noir drama film directed by Denis Sanders that takes place in a mental institution, starring Stuart Whitman, Carol Lynley, Roddy McDowall, and Lauren Bacall.
- Hop 2: (Denis Sanders; employer; San Diego State University); doc=Denis Sanders / chunk-a6cd4f451075d5f53be118c077b219bf; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He was born in New York City and died from a heart attack in San Diego, California, where he was professor and film maker in residence at San Diego State University.

### VALIDATION 578144840bde11eba7f7acde48001122
Question: Where did the director of film Shock Treatment (1964 Film) study?
Gold: UCLA
Path signature: 73fa278fd546952bc3f7; automatic full text anchor: True
- Hop 1: (Shock Treatment; director; Denis Sanders); doc=Shock Treatment (1964 film) / chunk-b6bc1acb47c9a08e6a834adc6eff5820; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Shock Treatment is a 1964 American neo noir drama film directed by Denis Sanders that takes place in a mental institution, starring Stuart Whitman, Carol Lynley, Roddy McDowall, and Lauren Bacall.
- Hop 2: (Denis Sanders; educated at; UCLA); doc=Denis Sanders / chunk-a6cd4f451075d5f53be118c077b219bf; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He won two Academy Awards, the first for Best Short Subject in 1955 for "A Time Out of War" that had served as his master's degree thesis at UCLA and which he co-scripted with his brother Terry Sanders ; and the second for Best Documentary in 1970 for "Czechoslovakia 1968".

## 26. 2wiki R_ffe097d7e70b59c2b29b: (white light/black rain: the destruction of hiroshima and nagasaki; director; steven okazaki)

### DEVELOPMENT b5ece0840bdc11eba7f7acde48001122
Question: Where was the director of film White Light/Black Rain: The Destruction Of Hiroshima And Nagasaki born?
Gold: Venice
Path signature: 14e36be12d98aade9de5; automatic full text anchor: True
- Hop 1: (White Light/Black Rain: The Destruction of Hiroshima and Nagasaki; director; Steven Okazaki); doc=White Light/Black Rain: The Destruction of Hiroshima and Nagasaki / chunk-52227d36b079bccd1b6d227342b1764a; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=The Destruction of Hiroshima and Nagasaki is an HBO documentary film directed and produced by Steven Okazaki.
- Hop 2: (Steven Okazaki; place of birth; Venice); doc=Steven Okazaki / chunk-516052920f54fc2657bb4cb01411c7d3; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Steven Toll Okazaki (born March 12, 1952, in Venice, California) is an American filmmaker.

### VALIDATION 678745f80bda11eba7f7acde48001122
Question: What nationality is the director of film White Light/Black Rain: The Destruction Of Hiroshima And Nagasaki?
Gold: American
Path signature: bd1fb47573aa3300e9c1; automatic full text anchor: True
- Hop 1: (White Light/Black Rain: The Destruction of Hiroshima and Nagasaki; director; Steven Okazaki); doc=White Light/Black Rain: The Destruction of Hiroshima and Nagasaki / chunk-52227d36b079bccd1b6d227342b1764a; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=The Destruction of Hiroshima and Nagasaki is an HBO documentary film directed and produced by Steven Okazaki.
- Hop 2: (Steven Okazaki; country of citizenship; American); doc=Steven Okazaki / chunk-516052920f54fc2657bb4cb01411c7d3; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Steven Toll Okazaki (born March 12, 1952, in Venice, California) is an American filmmaker.

## 27. 2wiki R_c283c797e544a9087a8b: (gang of four; director; jacques rivette)

### DEVELOPMENT 574d6b980bdc11eba7f7acde48001122
Question: Where does the director of film Gang Of Four (Film) work at?
Gold: Cahiers du cinéma
Path signature: c5f7617a745495c0e033; automatic full text anchor: True
- Hop 1: (Gang of Four; director; Jacques Rivette); doc=Gang of Four (film) / chunk-e247f6c69c8cb9e4608e2a096935fb34; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Gang of Four  is a 1989 French drama film directed by Jacques Rivette.
- Hop 2: (Jacques Rivette; employer; Cahiers du cinéma); doc=Jacques Rivette / chunk-2e0d12177f3544e917cce4a75bd8b770; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Jacques Rivette (1 March 1928 – 29 January 2016) was a French film director and film critic most commonly associated with the French New Wave and the film magazine "Cahiers du Cinéma".

### VALIDATION 2b883ba00bdc11eba7f7acde48001122
Question: Who is the spouse of the director of film Gang Of Four (Film)?
Gold: Marilù Parolini
Path signature: f4b9dab1c569e3e1b506; automatic full text anchor: True
- Hop 1: (Gang of Four; director; Jacques Rivette); doc=Gang of Four (film) / chunk-e247f6c69c8cb9e4608e2a096935fb34; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Gang of Four  is a 1989 French drama film directed by Jacques Rivette.
- Hop 2: (Jacques Rivette; spouse; Marilù Parolini); doc=Jacques Rivette / chunk-2e0d12177f3544e917cce4a75bd8b770; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Very private about his personal life, Rivette was briefly married to photographer and screenwriter Marilù Parolini during the early 1960s and later married Véronique Manniez.

## 28. 2wiki R_120a6bd2c09f17e71c0b: (claustrophobia; director; mark tapio kines)

### DEVELOPMENT 48be86cc0bda11eba7f7acde48001122
Question: What nationality is the director of film Claustrophobia (2003 Film)?
Gold: U.S.
Path signature: 33b942b869f0c975d166; automatic full text anchor: True
- Hop 1: (Claustrophobia; director; Mark Tapio Kines); doc=Claustrophobia (2003 film) / chunk-395f77922e7ed430fd1f4575c0bf4464; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Claustrophobia (retitled Serial Slayer for home video release) is a 2003 horror thriller written and directed by Mark Tapio Kines.
- Hop 2: (Mark Tapio Kines; country of citizenship; U.S.); doc=Mark Tapio Kines / chunk-c772af7e611142a34e058a70571c71a7; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Mark Tapio Kines (born 1970 in Danvers, Massachusetts, U.S.) is an American film director, writer, producer and owner of Los Angeles-based Cassava Films.

### VALIDATION 05c81d7a0bde11eba7f7acde48001122
Question: What is the place of birth of the director of film Claustrophobia (2003 Film)?
Gold: Danvers
Path signature: 495d8ca8c648a8504b98; automatic full text anchor: True
- Hop 1: (Claustrophobia; director; Mark Tapio Kines); doc=Claustrophobia (2003 film) / chunk-395f77922e7ed430fd1f4575c0bf4464; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Claustrophobia (retitled Serial Slayer for home video release) is a 2003 horror thriller written and directed by Mark Tapio Kines.
- Hop 2: (Mark Tapio Kines; place of birth; Danvers); doc=Mark Tapio Kines / chunk-c772af7e611142a34e058a70571c71a7; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Mark Tapio Kines (born 1970 in Danvers, Massachusetts, U.S.) is an American film director, writer, producer and owner of Los Angeles-based Cassava Films.

## 29. 2wiki R_89e00e3a899447871d29: (sweet lies; director; nathalie delon)

### DEVELOPMENT b07065000bdb11eba7f7acde48001122
Question: Where was the director of film Sweet Lies (Film) born?
Gold: Oujda
Path signature: 6b491482ea1f0093fb0f; automatic full text anchor: True
- Hop 1: (Sweet Lies; director; Nathalie Delon); doc=Sweet Lies (film) / chunk-b9000aa850e7e7e1dc155cb94e78586d; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Sweet Lies is a 1988 film from Island Pictures, directed by Nathalie Delon and starring Treat Williams as an insurance investigator in Paris who becomes the object of a bet made by three women, who start to fall for him.
- Hop 2: (Nathalie Delon; place of birth; Oujda); doc=Nathalie Delon / chunk-9716951c34648e51884c16c818a19e3e; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Nathalie Delon (born Francine Canovas on 1 August 1941, Oujda) is a French model and actress, former wife of Alain Delon, mother of Anthony Delon and grandmother of .

### VALIDATION cd48a8e60bda11eba7f7acde48001122
Question: Who is the spouse of the director of film Sweet Lies (Film)?
Gold: Alain Delon
Path signature: 4f7278891edbc0af93d7; automatic full text anchor: True
- Hop 1: (Sweet Lies; director; Nathalie Delon); doc=Sweet Lies (film) / chunk-b9000aa850e7e7e1dc155cb94e78586d; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Sweet Lies is a 1988 film from Island Pictures, directed by Nathalie Delon and starring Treat Williams as an insurance investigator in Paris who becomes the object of a bet made by three women, who start to fall for him.
- Hop 2: (Nathalie Delon; spouse; Alain Delon); doc=Nathalie Delon / chunk-9716951c34648e51884c16c818a19e3e; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Nathalie Delon (born Francine Canovas on 1 August 1941, Oujda) is a French model and actress, former wife of Alain Delon, mother of Anthony Delon and grandmother of .

## 30. 2wiki R_46a936e51984fb4c874d: (american swing; director; matthew kaufman)

### DEVELOPMENT 6b41dc440bda11eba7f7acde48001122
Question: Where was the director of film American Swing born?
Gold: London
Path signature: c589f488d843f98613b0; automatic full text anchor: True
- Hop 1: (American Swing; director; Matthew Kaufman); doc=American Swing / chunk-c3d29f0f23e8c932695a9dada2d48f5d; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=American Swing is an American 2008 documentary about the 1970s phenomenon of swinging at Plato's Retreat in New York City directed by Matthew Kaufman.
- Hop 2: (Matthew Kaufman; place of birth; London); doc=Matthew Kaufman / chunk-6dd27760f54ec577baf8b9b3d662b15d; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Born in London into an Orthodox Jewish family, during his early years at the University of Edinburgh, he re-instituted a course for an intercalated degree (an honours science degree taken within a medical degree course) in anatomy, absent for many years in this subject.

### VALIDATION 691636fa0bde11eba7f7acde48001122
Question: Where does the director of film American Swing work at?
Gold: University of Edinburgh
Path signature: cd26575862984ab9666c; automatic full text anchor: True
- Hop 1: (American Swing; director; Matthew Kaufman); doc=American Swing / chunk-c3d29f0f23e8c932695a9dada2d48f5d; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=American Swing is an American 2008 documentary about the 1970s phenomenon of swinging at Plato's Retreat in New York City directed by Matthew Kaufman.
- Hop 2: (Matthew Kaufman; employer; University of Edinburgh); doc=Matthew Kaufman / chunk-6dd27760f54ec577baf8b9b3d662b15d; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Matthew H. Kaufman (29 September 1942 – 11 August 2013) was Professor Emeritus at University of Edinburgh having been Professor of Anatomy there from 1985 to 2007.

## 31. 2wiki R_b90ac11d9d1cb532f1f1: (muchachos de la ciudad; director; josé a. ferreyra)

### DEVELOPMENT 721f557a0bdd11eba7f7acde48001122
Question: Where was the director of film Muchachos De La Ciudad born?
Gold: Buenos Aires
Path signature: f0d4c9322c8f4fc5192f; automatic full text anchor: True
- Hop 1: (Muchachos de la ciudad; director; José A. Ferreyra); doc=Muchachos de la ciudad / chunk-1a7d5664cf795674ea37550f1f0ba73c; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Muchachos de la ciudad is a Argentine film directed and written by José A. Ferreyra.
- Hop 2: (José A. Ferreyra; place of birth; Buenos Aires); doc=José A. Ferreyra / chunk-8190c3082c218c68e230fe6900d96a3f; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Ferreyra was born in Vicente López, Gran Buenos Aires.

### VALIDATION 23f9d9580bdb11eba7f7acde48001122
Question: Where was the place of death of the director of film Muchachos De La Ciudad?
Gold: Buenos Aires
Path signature: 834e69d19b6c14181454; automatic full text anchor: True
- Hop 1: (Muchachos de la ciudad; director; José A. Ferreyra); doc=Muchachos de la ciudad / chunk-1a7d5664cf795674ea37550f1f0ba73c; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Muchachos de la ciudad is a Argentine film directed and written by José A. Ferreyra.
- Hop 2: (José A. Ferreyra; place of death; Buenos Aires); doc=José A. Ferreyra / chunk-8190c3082c218c68e230fe6900d96a3f; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Ferreyra was born in Vicente López, Gran Buenos Aires.

## 32. 2wiki R_914dd5958f2643921134: (rajiv gandhi; sibling; sanjay gandhi)

### DEVELOPMENT 1350c21e0baf11ebab90acde48001122
Question: Who is the uncle of Priyanka Gandhi?
Gold: Sanjay Gandhi
Path signature: 44642631cf940975a043; automatic full text anchor: True
- Hop 1: (Priyanka Gandhi; father; Rajiv Gandhi); doc=Priyanka Gandhi / chunk-27239d284da6857393939d5093fc9056; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=She is the daughter of Rajiv Gandhi and Sonia Gandhi, sister of Rahul Gandhi, and granddaughter of Feroze and Indira Gandhi, making her a member of the politically prominent Nehru-Gandhi family.
- Hop 2: (Rajiv Gandhi; sibling; Sanjay Gandhi); doc=Rajiv Gandhi / chunk-77e850e50ee37b2bfab932ec12f6aa8d; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=For much of the 1970s, his mother Indira Gandhi was prime minister and his brother Sanjay Gandhi an MP; despite this, Rajiv Gandhi remained apolitical.

### VALIDATION 81c8da1e0bb011ebab90acde48001122
Question: Who is the sibling-in-law of Rajiv Gandhi?
Gold: Maneka Gandhi
Path signature: d2ab917833d33c6a7cac; automatic full text anchor: True
- Hop 1: (Rajiv Gandhi; sibling; Sanjay Gandhi); doc=Rajiv Gandhi / chunk-77e850e50ee37b2bfab932ec12f6aa8d; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=For much of the 1970s, his mother Indira Gandhi was prime minister and his brother Sanjay Gandhi an MP; despite this, Rajiv Gandhi remained apolitical.
- Hop 2: (Sanjay Gandhi; spouse; Maneka Gandhi); doc=Sanjay Gandhi / chunk-63efa2dcd94842893bace319f62b8786; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Maneka Gandhi and son Varun Gandhi are leading politicians in the Bharatiya Janata Party.

## 33. 2wiki R_f81ba83696ff085006a7: (st james holdings; founded by; mike ashley)

### DEVELOPMENT 249f782e0bde11eba7f7acde48001122
Question: Where does the founder of St James Holdings work at?
Gold: Sports Direct
Path signature: fac84be6d91c2649d56b; automatic full text anchor: True
- Hop 1: (St James Holdings; founded by; Mike Ashley); doc=St James Holdings / chunk-6d0417bed7b99280273ae3019b1d239a; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=St James Holdings Limited is a company set up by tycoon Mike Ashley, specifically to acquire shares of Newcastle United Football Club.
- Hop 2: (Mike Ashley; employer; Sports Direct); doc=Mike Ashley (businessman) / chunk-3b9fde3b57d4070fda6808f992013394; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Michael James Wallace Ashley (born 9 September 1964) is a British billionaire retail entrepreneur in the sporting goods market, and the chief executive of Sports Direct.

### VALIDATION 5bbff10e0bdd11eba7f7acde48001122
Question: Which country the founder of St James Holdings is from?
Gold: British
Path signature: 010d488a57b292b52b83; automatic full text anchor: True
- Hop 1: (St James Holdings; founded by; Mike Ashley); doc=St James Holdings / chunk-6d0417bed7b99280273ae3019b1d239a; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=St James Holdings Limited is a company set up by tycoon Mike Ashley, specifically to acquire shares of Newcastle United Football Club.
- Hop 2: (Mike Ashley; country of citizenship; British); doc=Mike Ashley (businessman) / chunk-3b9fde3b57d4070fda6808f992013394; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Michael James Wallace Ashley (born 9 September 1964) is a British billionaire retail entrepreneur in the sporting goods market, and the chief executive of Sports Direct.

## 34. 2wiki R_efe01c53bda5b4ca514d: (william stanley; sibling; thomas stanley)

### DEVELOPMENT 67d667340bb011ebab90acde48001122
Question: Who is William Stanley (Battle Of Bosworth)'s sibling-in-law?
Gold: Lady Margaret Beaufort
Path signature: a4b0cec1d568828c8988; automatic full text anchor: True
- Hop 1: (William Stanley; sibling; Thomas Stanley); doc=William Stanley (Battle of Bosworth) / chunk-83740c8e8bca8f7152cca0794b643e0f; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Sir William Stanley (c. 1435 – 16 February 1495) was an English soldier and the younger brother of Thomas Stanley, 1st Earl of Derby.
- Hop 1: (Thomas Stanley, 1st Earl of Derby; spouse; Lady Margaret Beaufort); doc=Thomas Stanley, 1st Earl of Derby / chunk-b5865a15ccfd990a848693986f6dfd50; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=This did him no harm, however, even after Warwick was toppled from power, and in 1472, with the House of York again occupying the English throne, he married his second wife Lady Margaret Beaufort, whose son, Henry Tudor, was the leading Lancastrian claimant.

### VALIDATION e2c1f3520bae11ebab90acde48001122
Question: Who is William Stanley (Battle Of Bosworth)'s mother?
Gold: Joan Goushill
Path signature: d65331ba09c4dca640e9; automatic full text anchor: True
- Hop 1: (William Stanley; sibling; Thomas Stanley); doc=William Stanley (Battle of Bosworth) / chunk-83740c8e8bca8f7152cca0794b643e0f; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Sir William Stanley (c. 1435 – 16 February 1495) was an English soldier and the younger brother of Thomas Stanley, 1st Earl of Derby.
- Hop 1: (Thomas Stanley, 1st Earl of Derby; mother; Joan Goushill); doc=Thomas Stanley, 1st Earl of Derby / chunk-b5865a15ccfd990a848693986f6dfd50; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He was the eldest son of Thomas Stanley, 1st Baron Stanley and Joan Goushill.

## 35. 2wiki R_fa20c5d261076ce2dfc2: (rewind (find a way); performer; beverley knight)

### DEVELOPMENT f1d5f41e0bdc11eba7f7acde48001122
Question: What is the award that the performer of song Rewind (Find A Way) received?
Gold: Member of the Order of the British Empire
Path signature: a4c11359a9fbadf69983; automatic full text anchor: True
- Hop 1: (Rewind (Find a Way); performer; Beverley Knight); doc=Rewind (Find a Way) / chunk-8d4e24c6d85aaa65d29a0a526478bbb3; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Rewind (Find a Way) was the second single to be released of Beverley Knight's second studio album, "Prodigal Sista".
- Hop 2: (Beverley Knight; award received; Member of the Order of the British Empire); doc=Beverley Knight / chunk-69e15f7126c41d1f3b17dd34683ef1d2; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=After more than a decade in the music industry, Knight was appointed a Member of the Order of the British Empire in 2006 in recognition of her contribution to British music.

### VALIDATION 2ed1a68c0bde11eba7f7acde48001122
Question: Where was the performer of song Rewind (Find A Way) born?
Gold: Wolverhampton
Path signature: d69d6efe361bd6aa5aa1; automatic full text anchor: True
- Hop 1: (Rewind (Find a Way); performer; Beverley Knight); doc=Rewind (Find a Way) / chunk-8d4e24c6d85aaa65d29a0a526478bbb3; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Rewind (Find a Way) was the second single to be released of Beverley Knight's second studio album, "Prodigal Sista".
- Hop 2: (Beverley Knight; place of birth; Wolverhampton); doc=Beverley Knight / chunk-69e15f7126c41d1f3b17dd34683ef1d2; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=In September 2005, Knight was made an honorary Doctor of Music by the University of Wolverhampton.

## 36. musique R_ba22883ea66dd50032f4: (scion xd; manufacturer; toyota)

### DEVELOPMENT 3hop2__132957_379231_40768
Question: When did Nissan, the Acura Legend maker and the Scion xD manufacturer open US assembly plants?
Gold: 1981
Path signature: 1f3290ddf8813ad9b989; automatic full text anchor: False
- Hop 1: (Acura Legend; is manufactured by; Honda); doc=Acura Legend / chunk-69181f112a25ba5e9c1c5e6494fda801; status=OPENIE_QUESTION_CANDIDATE_REVIEW; text=The Acura Legend is a mid-size luxury/executive car manufactured by Honda.
- Hop 2: (Scion xD; manufacturer; Toyota); doc=Scion xD / chunk-0284b9850391574d188695979a20a12a; status=OPENIE_ALIGNED_SUPPORT_CANDIDATE; text= The Scion xD was discontinued in 2014, and was succeeded by the Toyota C-HR in 2017.
- Hop 3: (None; None; 1981); doc=1973 oil crisis / chunk-6598bb3bc1d93f577f8058e81c406bb3; status=DECOMPOSITION_ONLY; text=ocking without increasing the price of the vehicle. A decade after the 1973 oil crisis, Honda, Toyota and Nissan, affected by the 1981 voluntary export restraints, opened US assembly plants and established their luxury divisions (Acura, Lexus and Infiniti, respectively) to distinguish themselves from th

### VALIDATION 3hop1__379231_40769_64047
Question: When did the luxury division of the manufacturer change the body style of RX 350?
Gold: Sales began worldwide in April 2012
Path signature: 1297af7e481b71d177cc; automatic full text anchor: False
- Hop 1: (Scion xD; manufacturer; Toyota); doc=Scion xD / chunk-0284b9850391574d188695979a20a12a; status=OPENIE_ALIGNED_SUPPORT_CANDIDATE; text= The Scion xD was discontinued in 2014, and was succeeded by the Toyota C-HR in 2017.
- Hop 2: (Toyota; established; Lexus); doc=1973 oil crisis / chunk-6598bb3bc1d93f577f8058e81c406bb3; status=OPENIE_BRIDGE_CANDIDATE_REVIEW; text= A decade after the 1973 oil crisis, Honda, Toyota and Nissan, affected by the 1981 voluntary export restraints, opened US assembly plants and established their luxury divisions (Acura, Lexus and Infiniti, respectively) to distinguish themselves from their mass-market brands.
- Hop 3: (None; None; Sales began worldwide in April 2012); doc=Lexus RX / chunk-3f3920e1208bb8d3344abca4f0523a5c; status=DECOMPOSITION_ONLY; text=n the US, the new model uses the Lexus Enform telematics system, which includes the Safety Connect SOS system and Shazam tagging. Sales began worldwide in April 2012 for the RX 350 and RX 450h, with sales for the F - Sport variants starting in July of the same year.

## 37. musique R_ef386dd087e017a72e9a: (guangling district; located in the administrative territorial entity; yangzhou)

### DEVELOPMENT 4hop3__857_846_613770_7713
Question: How long was the place where the Yongle Emperor greeted the person to whom the edict was addressed the capitol of the area where Guangling District was located?
Gold: about 400 years
Path signature: 2deeed075302d45d8c7d; automatic full text anchor: False
- Hop 1: (None; None; the Karmapa); doc=Sino-Tibetan relations during the Ming dynasty / chunk-e85cfee017c0b4ae6173ee21f01963d1; status=DECOMPOSITION_ONLY; text=The Information Office of the State Council of the PRC preserves an edict of the Zhengtong Emperor (r. 1435–1449) addressed to the Karmapa in 1445, written after the latter's agent had brought holy relics to the Ming court. Zhengtong had the following message delivered to the Great Treasure Prince of Dharma
- Hop 2: (None; None; Nanjing); doc=Sino-Tibetan relations during the Ming dynasty / chunk-35ef215463d88a7022209540e0dcde82; status=DECOMPOSITION_ONLY; text=During his travels beginning in 1403, Deshin Shekpa was induced by further exhortations by the Ming court to visit Nanjing by April 10, 1407. Norbu writes that the Yongle Emperor, following the tradition of Mongol emperors and their reverence for the Sakya lamas, showed an enormous amount of
- Hop 3: (Guangling District; located in the administrative territorial entity; Yangzhou); doc=Guangling District / chunk-61d9ade8c76551de28537ebc16b020ac; status=OPENIE_ALIGNED_SUPPORT_CANDIDATE; text=Guangling District () is one of three districts of Yangzhou, Jiangsu province, China.
- Hop 4: (None; None; about 400 years); doc=Nanjing / chunk-4874a740719576325a1b26bf869d2f39; status=DECOMPOSITION_ONLY; text= in Han dynasty (106 BC). Nanjing was later the capital city of Danyang Prefecture, and had been the capital city of Yangzhou for about 400 years from late Han to early Tang.

### VALIDATION 3hop2__851134_613770_7713
Question: How long had Pfrang Association's headquarters location been the capitol city of the area where Guangling District is located?
Gold: about 400 years
Path signature: 75dd694437c1fef82ca9; automatic full text anchor: False
- Hop 1: (Pfrang Association; headquarters location; Nanjing); doc=Pfrang Association / chunk-a3398fa77dbdfc21b2bf2ac6060c6cc2; status=OPENIE_ENDPOINTS_ONLY_REVIEW; text=Pfrang Association (also known as Pfrang) is a charitable organization based in Nanjing, China which raises money to assist with the education of children in the poor and rural regions of Jiangsu Province.
- Hop 2: (Guangling District; located in the administrative territorial entity; Yangzhou); doc=Guangling District / chunk-61d9ade8c76551de28537ebc16b020ac; status=OPENIE_ALIGNED_SUPPORT_CANDIDATE; text=Guangling District () is one of three districts of Yangzhou, Jiangsu province, China.
- Hop 3: (None; None; about 400 years); doc=Nanjing / chunk-4874a740719576325a1b26bf869d2f39; status=DECOMPOSITION_ONLY; text= in Han dynasty (106 BC). Nanjing was later the capital city of Danyang Prefecture, and had been the capital city of Yangzhou for about 400 years from late Han to early Tang.

## 38. musique R_0914db34b5931996aef9: (a don; country; laos)

### DEVELOPMENT 4hop3__474028_88460_30152_20999
Question: How were people from whom new coins were a proclamation of independence by the Somali Muslim Ajuran Empire expelled from the natural boundary between Thailand and A Don's country?
Gold: The dynasty regrouped and defeated the Portuguese
Path signature: 88a4a9cec1ba4125c1e6; automatic full text anchor: False
- Hop 1: (A Don; country; Laos); doc=A Don / chunk-31c7c27d41ef73555e59bbfd795a7f73; status=OPENIE_ALIGNED_SUPPORT_CANDIDATE; text=A Don is a village in south-eastern Laos near the border with Vietnam.
- Hop 2: (Laos; borders; Myanmar); doc=Geography of Myanmar / chunk-4436d54a3418675134d487432ff09497; status=OPENIE_BRIDGE_CANDIDATE_REVIEW; text=Myanmar (also known as Burma) is the northwestern-most country of mainland Southeast Asia, bordering China, India, Bangladesh, Thailand and Laos.
- Hop 3: (None; None; the Portuguese); doc=Ottoman Empire / chunk-5b2864a8e270e701da2f6e01ddacd511; status=DECOMPOSITION_ONLY; text=The discovery of new maritime trade routes by Western European states allowed them to avoid the Ottoman trade monopoly. The Portuguese discovery of the Cape of Good Hope in 1488 initiated a series of Ottoman-Portuguese naval wars in the Indian Ocean throughout the 16th century. The Somali Muslim Ajuran 
- Hop 4: (None; None; The dynasty regrouped and defeated the Portuguese); doc=Myanmar / chunk-21a8bfa8618f9e6b0558163dd96f378c; status=DECOMPOSITION_ONLY; text=The dynasty regrouped and defeated the Portuguese in 1613 and Siam in 1614. It restored a smaller, more manageable kingdom, encompassing Lower Myanmar, Upper Myanmar, Shan states, Lan Na and upper Tenasserim. The Restor

### VALIDATION 4hop2__161602_474028_88460_126088
Question: Who was in charge in the country that is the natural boundary between the country that hosted the tournament and the country where A Don is located?
Gold: Thein Sein
Path signature: 1834fd97eb100444b93d; automatic full text anchor: False
- Hop 1: (None; None; Thailand); doc=2020 AFC U-23 Championship qualification / chunk-f683813c5c5a37972bf8c419fa6ba063; status=DECOMPOSITION_ONLY; text=Of the 47 AFC member associations, a total of 44 teams entered the competition. The final tournament hosts Thailand decided to participate in qualification despite having automatically qualified for the final tournament.
- Hop 2: (A Don; country; Laos); doc=A Don / chunk-31c7c27d41ef73555e59bbfd795a7f73; status=OPENIE_ALIGNED_SUPPORT_CANDIDATE; text=A Don is a village in south-eastern Laos near the border with Vietnam.
- Hop 3: (None; None; Myanmar); doc=Geography of Myanmar / chunk-4436d54a3418675134d487432ff09497; status=DECOMPOSITION_ONLY; text=Myanmar (also known as Burma) is the northwestern-most country of mainland Southeast Asia, bordering China, India, Bangladesh, Thailand and Laos. It lies along the Indian and Eu
- Hop 4: (None; None; Thein Sein); doc=Myanmar / chunk-dafaf6c5211d3f357147beaa322ea978; status=DECOMPOSITION_ONLY; text= a Secretary of State in more than fifty years, during which Clinton met with the Burmese president and former military commander Thein Sein, as well as opposition leader Aung San Suu Kyi; and the participation of Aung San Suu Kyi's National League for Democracy (NLD) party in the 2012 by-elections, facilitat

## 39. musique R_8dd32c20a6afd9420b67: (that dam; country; laos)

### DEVELOPMENT 4hop3__426860_88460_30152_20999
Question: How were the same people who the Somali Muslim Ajuran Empire declared independence from expelled from the natural boundary between Thailand and the country where That Dam is found?
Gold: The dynasty regrouped and defeated the Portuguese
Path signature: a1df2b2b23b2465baa63; automatic full text anchor: False
- Hop 1: (That Dam; country; Laos); doc=That Dam / chunk-078ce8bfe3b486743d78d7d227ed7ab6; status=OPENIE_ALIGNED_SUPPORT_CANDIDATE; text=That Dam (Lao ທາດດຳ, meaning Black Stupa) is a large stupa located in Vientiane, Laos.
- Hop 2: (Laos; borders; Myanmar); doc=Geography of Myanmar / chunk-4436d54a3418675134d487432ff09497; status=OPENIE_BRIDGE_CANDIDATE_REVIEW; text=Myanmar (also known as Burma) is the northwestern-most country of mainland Southeast Asia, bordering China, India, Bangladesh, Thailand and Laos.
- Hop 3: (None; None; the Portuguese); doc=Ottoman Empire / chunk-5b2864a8e270e701da2f6e01ddacd511; status=DECOMPOSITION_ONLY; text=The discovery of new maritime trade routes by Western European states allowed them to avoid the Ottoman trade monopoly. The Portuguese discovery of the Cape of Good Hope in 1488 initiated a series of Ottoman-Portuguese naval wars in the Indian Ocean throughout the 16th century. The Somali Muslim Ajuran 
- Hop 4: (None; None; The dynasty regrouped and defeated the Portuguese); doc=Myanmar / chunk-21a8bfa8618f9e6b0558163dd96f378c; status=DECOMPOSITION_ONLY; text=The dynasty regrouped and defeated the Portuguese in 1613 and Siam in 1614. It restored a smaller, more manageable kingdom, encompassing Lower Myanmar, Upper Myanmar, Shan states, Lan Na and upper Tenasserim. The Restor

### VALIDATION 4hop2__161602_426860_88460_126088
Question: Who was in charge in the country that is the natural boundary between the country that hosted the tournament and the country where That Dam is located?
Gold: Thein Sein
Path signature: 56a7be8c2ee325b6e54a; automatic full text anchor: False
- Hop 1: (None; None; Thailand); doc=2020 AFC U-23 Championship qualification / chunk-f683813c5c5a37972bf8c419fa6ba063; status=DECOMPOSITION_ONLY; text=Of the 47 AFC member associations, a total of 44 teams entered the competition. The final tournament hosts Thailand decided to participate in qualification despite having automatically qualified for the final tournament.
- Hop 2: (That Dam; country; Laos); doc=That Dam / chunk-078ce8bfe3b486743d78d7d227ed7ab6; status=OPENIE_ALIGNED_SUPPORT_CANDIDATE; text=That Dam (Lao ທາດດຳ, meaning Black Stupa) is a large stupa located in Vientiane, Laos.
- Hop 3: (None; None; Myanmar); doc=Geography of Myanmar / chunk-4436d54a3418675134d487432ff09497; status=DECOMPOSITION_ONLY; text=Myanmar (also known as Burma) is the northwestern-most country of mainland Southeast Asia, bordering China, India, Bangladesh, Thailand and Laos. It lies along the Indian and Eu
- Hop 4: (None; None; Thein Sein); doc=Myanmar / chunk-dafaf6c5211d3f357147beaa322ea978; status=DECOMPOSITION_ONLY; text= a Secretary of State in more than fifty years, during which Clinton met with the Burmese president and former military commander Thein Sein, as well as opposition leader Aung San Suu Kyi; and the participation of Aung San Suu Kyi's National League for Democracy (NLD) party in the 2012 by-elections, facilitat

## 40. musique R_dc9383d96a043f5ba2b0: (coles creek; located in the administrative territorial entity; columbia county)

### DEVELOPMENT 3hop1__491648_339990_15538
Question: When did the state where Coles Creek is located reinstate the death penalty?
Gold: 1984
Path signature: 4e437ffd7c83be17a1fc; automatic full text anchor: False
- Hop 1: (Coles Creek; located in the administrative territorial entity; Columbia County); doc=Coles Creek (Pennsylvania) / chunk-2989fe2338ab8999806638983eac1b69; status=OPENIE_ALIGNED_SUPPORT_CANDIDATE; text=Coles Creek (also known as Cole's Creek) is a tributary of Fishing Creek, in Columbia County, Pennsylvania and Sullivan County, Pennsylvania, in the United States.
- Hop 2: (Columbia County; located in the administrative territorial entity; Oregon); doc=Socialist Party of Oregon (Columbia County, Oregon) / chunk-534d40d8d30f6e1d24035be492d0eb1a; status=ANNOTATED_CO_MENTION_REVIEW; text=The Socialist Party of Oregon in Columbia County, Oregon began around the First Red Scare.
- Hop 3: (None; None; 1984); doc=Capital punishment in the United States / chunk-be7596d1bc7c949239e3d36354aba7f5; status=DECOMPOSITION_ONLY; text=d in 1957. Oregon abolished the death penalty through an overwhelming majority in a 1964 public referendum but reinstated it in a 1984 joint death penalty/life imprisonment referendum by an even higher margin after a similar 1978 referendum succeeded but was not implemented due to judicial rulings.

### VALIDATION 3hop1__491648_339990_54675
Question: What mountains can you see from Portland, in the state containing the county where Cole's creek is located?
Gold: Tualatin Mountains
Path signature: 4e437ffd7c83be17a1fc; automatic full text anchor: False
- Hop 1: (Coles Creek; located in the administrative territorial entity; Columbia County); doc=Coles Creek (Pennsylvania) / chunk-2989fe2338ab8999806638983eac1b69; status=OPENIE_ALIGNED_SUPPORT_CANDIDATE; text=Coles Creek (also known as Cole's Creek) is a tributary of Fishing Creek, in Columbia County, Pennsylvania and Sullivan County, Pennsylvania, in the United States.
- Hop 2: (Columbia County; located in the administrative territorial entity; Oregon); doc=Socialist Party of Oregon (Columbia County, Oregon) / chunk-534d40d8d30f6e1d24035be492d0eb1a; status=ANNOTATED_CO_MENTION_REVIEW; text=The Socialist Party of Oregon in Columbia County, Oregon began around the First Red Scare.
- Hop 3: (None; None; Tualatin Mountains); doc=Portland, Oregon / chunk-aadf80c9243be5110898b4b43bcbfc94; status=DECOMPOSITION_ONLY; text=Though much of downtown Portland is relatively flat, the foothills of the Tualatin Mountains, more commonly referred to locally as the ``West Hills '', pierce through the northwest and southwest reaches of the city. Council Crest Park, commonly thought of as the

## 41. 2wiki R_3c043cff72d2ee47485e: (james fitzgerald, 6th earl of desmond; father; gerald fitzgerald, 3rd earl of desmond)

### DEVELOPMENT 8cf0eb200bb011ebab90acde48001122
Question: Who is the paternal grandfather of Thomas Fitzgerald, 7Th Earl Of Desmond?
Gold: Gerald FitzGerald, 3rd Earl of Desmond
Path signature: a14891c4092b4eeda5c5; automatic full text anchor: True
- Hop 1: (Thomas FitzJames FitzGerald, 7th Earl of Desmond; father; James FitzGerald, 6th Earl of Desmond); doc=Thomas FitzGerald, 7th Earl of Desmond / chunk-8f970d743656a505decb96626f177317; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Thomas FitzJames FitzGerald, 7th Earl of Desmond (died 1467/68), called 'Thomas of Drogheda', and also known as the Great Earl, was the son of James FitzGerald, 6th Earl of Desmond and Mary de Burgh.
- Hop 2: (James FitzGerald, 6th Earl of Desmond; father; Gerald FitzGerald, 3rd Earl of Desmond); doc=James FitzGerald, 6th Earl of Desmond / chunk-afe97b725674be6c46b140c7432ea424; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=James FitzGerald, 6th Earl of Desmond (d. 1462), called 'the Usurper', was the youngest son of Gerald FitzGerald, 3rd Earl of Desmond, and Lady Eleanor, daughter of James Butler, 2nd Earl of Ormond.

### VALIDATION ab7a6d920baf11ebab90acde48001122
Question: Who is the uncle of James Fitzgerald, 6Th Earl Of Desmond?
Gold: Maurice FitzGerald, 2nd Earl of Desmond
Path signature: 7bd64258eb95be66cd63; automatic full text anchor: True
- Hop 1: (James FitzGerald, 6th Earl of Desmond; father; Gerald FitzGerald, 3rd Earl of Desmond); doc=James FitzGerald, 6th Earl of Desmond / chunk-afe97b725674be6c46b140c7432ea424; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=James FitzGerald, 6th Earl of Desmond (d. 1462), called 'the Usurper', was the youngest son of Gerald FitzGerald, 3rd Earl of Desmond, and Lady Eleanor, daughter of James Butler, 2nd Earl of Ormond.
- Hop 2: (Gerald FitzGerald, 3rd Earl of Desmond; sibling; Maurice FitzGerald, 2nd Earl of Desmond); doc=Gerald FitzGerald, 3rd Earl of Desmond / chunk-26fbb2e9d70e9b5fee671ea3e84d6503; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He was half-brother to Maurice FitzGerald, 2nd Earl of Desmond.

## 42. 2wiki R_5b56346e5a267e1f14d2: (princess sophie of greece and denmark; father; prince andrew of greece and denmark)

### DEVELOPMENT 97c6181e0baf11ebab90acde48001122
Question: Who is the maternal grandfather of Princess Christina Margarethe Of Hesse?
Gold: Prince Andrew of Greece and Denmark
Path signature: 0bc11d2dd3294168632a; automatic full text anchor: True
- Hop 1: (Princess Christina Margarethe of Hesse; mother; Princess Sophie of Greece and Denmark); doc=Princess Christina Margarethe of Hesse / chunk-983434e8d4bffaaa8fb67806325d4a41; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Princess Christina Margarethe of Hesse (10 January 1933 – 22 November 2011) was the eldest daughter of Prince Christoph of Hesse, nephew of Germany's last emperor Wilhelm II, and of Princess Sophie of Greece and Denmark.
- Hop 2: (Princess Sophie of Greece and Denmark; father; Prince Andrew of Greece and Denmark); doc=Princess Sophie of Greece and Denmark / chunk-c52b2848b205509f3fa443f9978a3664; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Princess Sophie of Greece and Denmark (26 June 1914 – 24 November 2001) was the fourth child and youngest daughter of Prince Andrew of Greece and Denmark and Princess Alice of Battenberg.

### VALIDATION 6a7763e40bb011ebab90acde48001122
Question: Who is the paternal grandmother of Princess Sophie Of Greece And Denmark?
Gold: Olga Constantinovna of Russia
Path signature: 0fc544746ec43153ea9a; automatic full text anchor: True
- Hop 1: (Princess Sophie of Greece and Denmark; father; Prince Andrew of Greece and Denmark); doc=Princess Sophie of Greece and Denmark / chunk-c52b2848b205509f3fa443f9978a3664; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Princess Sophie of Greece and Denmark (26 June 1914 – 24 November 2001) was the fourth child and youngest daughter of Prince Andrew of Greece and Denmark and Princess Alice of Battenberg.
- Hop 2: (Prince Andrew of Greece and Denmark; mother; Olga Constantinovna of Russia); doc=Prince Andrew of Greece and Denmark / chunk-874e104fd0d1d888cb3aa0ad0d9c946b; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=Prince Andrew of Greece and Denmark (– 3 December 1944) of the House of Schleswig-Holstein-Sonderburg-Glücksburg, was the seventh child and fourth son of King George I of Greece and Olga Constantinovna of Russia.

## 43. 2wiki R_0bd89bb276b8855cdc64: (bernhard iii; father; bernhard ii, prince of anhalt-bernburg)

### DEVELOPMENT 5cb4d8ae0bb011ebab90acde48001122
Question: Who is the paternal grandfather of Bernhard Iv, Prince Of Anhalt-Bernburg?
Gold: Bernhard II, Prince of Anhalt-Bernburg
Path signature: dedd8abd4fa3f99a59f4; automatic full text anchor: True
- Hop 1: (Bernhard IV, Prince of Anhalt-Bernburg; father; Bernhard III); doc=Bernhard IV, Prince of Anhalt-Bernburg / chunk-a996a0136926002abd2421d5e710db99; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He was the eldest son of Bernhard III, Prince of Anhalt-Bernburg, by his first wife Agnes, daughter of Rudolf I, Duke of Saxe-Wittenberg and Elector of Saxony.
- Hop 2: (Bernhard III; father; Bernhard II, Prince of Anhalt-Bernburg); doc=Bernhard III, Prince of Anhalt-Bernburg / chunk-f2e927dcfd452f9ec4a7190d09a889dc; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He was the eldest son of Bernhard II, Prince of Anhalt-Bernburg, by his wife Helene, daughter of Wizlaw II, Prince of Rügen.

### VALIDATION a9ef98760baf11ebab90acde48001122
Question: Who is Bernhard Iii, Prince Of Anhalt-Bernburg's paternal grandfather?
Gold: Bernhard I, Prince of Anhalt-Bernburg
Path signature: df20a915955f5ce1c446; automatic full text anchor: True
- Hop 1: (Bernhard III; father; Bernhard II, Prince of Anhalt-Bernburg); doc=Bernhard III, Prince of Anhalt-Bernburg / chunk-f2e927dcfd452f9ec4a7190d09a889dc; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He was the eldest son of Bernhard II, Prince of Anhalt-Bernburg, by his wife Helene, daughter of Wizlaw II, Prince of Rügen.
- Hop 2: (Bernhard II, Prince of Anhalt-Bernburg; father; Bernhard I, Prince of Anhalt-Bernburg); doc=Bernhard II, Prince of Anhalt-Bernburg / chunk-38f779cf8222d0864a9702ea372a6e19; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He was the third son of Bernhard I, Prince of Anhalt-Bernburg, by his wife Princess Sophie, daughter of King Abel of Denmark.

## 44. 2wiki R_409ca42c80b1fd18db4a: (władysław i of płock; father; siemowit iv)

### DEVELOPMENT f77e556e0baf11ebab90acde48001122
Question: Who is the paternal grandfather of Władysław I Of Płock?
Gold: Siemowit III, Duke of Masovia
Path signature: 6e2667bcb3e45257c059; automatic full text anchor: True
- Hop 1: (Władysław I of Płock; father; Siemowit IV); doc=Władysław I of Płock / chunk-b2f82fad482d90db16d907ca9a3dc784; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He was the fifth son of Siemowit IV, Duke of Masovia and Alexandra of Lithuania, daughter of Algirdas.
- Hop 2: (Siemowit IV; father; Siemowit III, Duke of Masovia); doc=Siemowit IV, Duke of Masovia / chunk-8f78f3f7ff7d2be7883a3e1be92a4be7; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He was the second son of Siemowit III, Duke of Masovia and his first wife Euphemia, daughter of Nicholas II of Opava.

### VALIDATION 15b86f340baf11ebab90acde48001122
Question: Who is Siemowit Vi Of Płock's paternal grandfather?
Gold: Siemowit IV
Path signature: 24aa156813216e1131ca; automatic full text anchor: True
- Hop 1: (Siemowit VI of Płock; father; Władysław I of Płock); doc=Siemowit VI of Płock / chunk-033fa19e86e76e66a0f219c8d337e15f; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He was the eldest son of Władysław I of Płock and Anna, daughter of Duke Konrad V of Oleśnica.
- Hop 2: (Władysław I of Płock; father; Siemowit IV); doc=Władysław I of Płock / chunk-b2f82fad482d90db16d907ca9a3dc784; status=ANNOTATED_BOTH_ENDPOINT_MENTIONS; text=He was the fifth son of Siemowit IV, Duke of Masovia and Alexandra of Lithuania, daughter of Algirdas.

## 45. musique R_803da46f3243000dff5e: (erich zakowski; place of birth; east prussia)

### DEVELOPMENT 2hop__488811_30113
Question: What else happened in the northern part of Erich Zakowski's birthplace in the now Russian area?
Gold: names were replaced by new Russian names
Path signature: 2e41e9141b61db8d5309; automatic full text anchor: False
- Hop 1: (Erich Zakowski; place of birth; East Prussia); doc=Erich Zakowski / chunk-c39a26a89d6fb45548b73b271bf79546; status=OPENIE_ALIGNED_SUPPORT_CANDIDATE; text=Erich Zakowski (born 25 November 1934 in East Prussia) is a German master mechanic, and the founder and longtime head of the Zakspeed racing team.
- Hop 2: (None; None; names were replaced by new Russian names); doc=East Prussia / chunk-6d0ff17920f14fc98399665b0681543a; status=DECOMPOSITION_ONLY; text=hern part. In the Soviet part of the region, a policy of eliminating all remnants of German history was pursued. All German place names were replaced by new Russian names. The exclave was a military zone, which was closed to foreigners; Soviet citizens could only enter with special permission. In 1967 the remnants of Königsberg Castle wer

### VALIDATION 2hop__488811_30078
Question: What military overran much of Erich Zakowski's place of birth?
Gold: Russian troops
Path signature: 2e41e9141b61db8d5309; automatic full text anchor: False
- Hop 1: (Erich Zakowski; place of birth; East Prussia); doc=Erich Zakowski / chunk-c39a26a89d6fb45548b73b271bf79546; status=OPENIE_ALIGNED_SUPPORT_CANDIDATE; text=Erich Zakowski (born 25 November 1934 in East Prussia) is a German master mechanic, and the founder and longtime head of the Zakspeed racing team.
- Hop 2: (None; None; Russian troops); doc=East Prussia / chunk-6d2d0618e9ac44c78b423a62e0428c1a; status=DECOMPOSITION_ONLY; text=expelled from the Archbishopric of Salzburg were allowed to settle in depleted East Prussia. The province was overrun by Imperial Russian troops during the Seven Years' War.

## 46. musique R_e0b0ca07bbf37799a194: (beatrice heuser; place of birth; bangkok)

### DEVELOPMENT 3hop1__818422_160545_34754
Question: What does the U.S. believe caused the country Beatrice Heuser was born to help Japan?
Gold: blackmail
Path signature: 9c409210cc98f5a28b4d; automatic full text anchor: False
- Hop 1: (Beatrice Heuser; place of birth; Bangkok); doc=Beatrice Heuser / chunk-790410a63e93c93d180f589607770d6c; status=OPENIE_ALIGNED_SUPPORT_CANDIDATE; text=Beatrice Heuser (born 15 March 1961 in Bangkok), is an historian and political scientist.
- Hop 2: (None; None; Thailand); doc=Bang Bon District / chunk-dc1770d6874f86266d0c8d71a00d437b; status=DECOMPOSITION_ONLY; text=Bang Bon (Thai: บางบอน, pronounced [bāːŋ bɔ̄ːn]) is one of the 50 districts (khet) of Bangkok, Thailand. Its neighbours, clockwise from north, are Bang Khae, Phasi Charoen, Chom Thong, and Bang Khun Thian districts of Bangkok, Mueang Samut Sakhon District and Krathum Baen 
- Hop 3: (None; None; blackmail); doc=Pacific War / chunk-4304a45778e4cdcc5affbc9c0f736fdb; status=DECOMPOSITION_ONLY; text= has been to treat Thailand not as a former enemy, but rather as a country which had been forced into certain actions by Japanese blackmail, before being occupied by Japanese troops. Thailand has been treated by the United States in the same way as such other Axis-occupied countries as Belgium, Czechoslovaki

### VALIDATION 3hop1__818422_160545_34751
Question: What year did the country where the place of birth of Beatrice Heuser is located form an alliance with Japan?
Gold: 1941
Path signature: ae4623398c5129db74c0; automatic full text anchor: False
- Hop 1: (Beatrice Heuser; place of birth; Bangkok); doc=Beatrice Heuser / chunk-790410a63e93c93d180f589607770d6c; status=OPENIE_ALIGNED_SUPPORT_CANDIDATE; text=Beatrice Heuser (born 15 March 1961 in Bangkok), is an historian and political scientist.
- Hop 2: (None; None; Thailand); doc=Bang Bon District / chunk-dc1770d6874f86266d0c8d71a00d437b; status=DECOMPOSITION_ONLY; text=Bang Bon (Thai: บางบอน, pronounced [bāːŋ bɔ̄ːn]) is one of the 50 districts (khet) of Bangkok, Thailand. Its neighbours, clockwise from north, are Bang Khae, Phasi Charoen, Chom Thong, and Bang Khun Thian districts of Bangkok, Mueang Samut Sakhon District and Krathum Baen 
- Hop 3: (Thailand; formed alliance in; 1941); doc=Pacific War / chunk-91ffaceec999c9310737b3d2e3c5a358; status=OPENIE_BRIDGE_CANDIDATE_REVIEW; text=The Axis states which assisted Japan included the authoritarian government of Thailand in World War II, which quickly formed a temporary alliance with the Japanese in 1941, as the Japanese forces were already invading the peninsula of southern Thailand.
