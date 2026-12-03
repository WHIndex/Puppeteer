# q1：全文证据复核

问题：Where was the performer of song B Boy (Song) detained?

官方数据集 Gold：State Correctional Institution – Chester

事实判断属于 AI 辅助逐文审阅，仍待真人盲审。

## Gold 事实 1

('B Boy (song)', 'performer', 'Meek Mill')

支持句："B Boy" is a song by American hip hop recording artist Meek Mill.

原文 ID：chunk-54c65a144143c5d15db880dd03c00c6f

SHA-256：4fa9e06353f0c19ad1ab502d2f1cf5a92ac953b093a977ece7834860c99a2324

```text

B Boy (song)
"B Boy" is a song by American hip hop recording artist Meek Mill. It was released as a third single from "Dreams Worth More Than Money" on January 3, 2015, by Maybach Music Group and Atlantic Records. The song, which was produced by Sap, features guest appearances from Big Sean and ASAP Ferg.

```

## Gold 事实 2

('Meek Mill', 'detained at', 'State Correctional Institution – Chester')

支持句：In November 2017, he was sentenced to two to four years in prison for violating parole and served five months at the State Correctional Institution – Chester in Chester, Pennsylvania, before being released while his trial continues.

原文 ID：chunk-17362e66da800d82b1365c97eb4419f2

SHA-256：66e00037d3686fe703b04acac40c5961c8578b71a448c6cff64f8f352c14621b

```text

Meek Mill
Robert Rihmeek Williams (born May 6, 1987), known professionally as Meek Mill, is an American rapper, songwriter, and activist. Born and raised in Philadelphia, he embarked on his music career as a battle rapper, and later formed a short-lived rap group, The Bloodhoundz. In 2008, Atlanta-based rapper T.I. signed Meek Mill to his first record deal. In February 2011, after leaving Grand Hustle Records, Mill signed with Miami-based rapper Rick Ross's Maybach Music Group (MMG). Mill's debut album, "Dreams and Nightmares", was released in 2012 under MMG and Warner Bros. Records. The album, preceded by the lead single "Amen" (featuring Drake), debuted at number two on the U.S. "Billboard" 200. In October 2012, Mill announced the launch of his own label imprint, Dream Chasers Records, named after his mixtape series. Meek Mill often collaborates with fellow MMG label-mates; he is also known for his appearances on MMG's "Self Made" compilation series, with his first two singles, "Tupac Back" and "Ima Boss", being included on volume one. He released his second album, "Dreams Worth More Than Money", in 2015 and his third album, "Wins & Losses", in 2016. His fourth studio album, "Championships", was released in November 2018 and debuted at number one on the "Billboard" 200. Its lead single, "Going Bad" (featuring Drake), peaked at number 6 on the "Billboard" Hot 100. In November 2017, he was sentenced to two to four years in prison for violating parole and served five months at the State Correctional Institution – Chester in Chester, Pennsylvania, before being released while his trial continues. In August 2019, a documentary series about his battle with the criminal justice system, "Free Meek", was released on Amazon's Prime Video. Mill served as executive producer on the series.

```

## 历史新增文档

ID：chunk-15d195e90de6aa7043272245cc87d6ff

SHA-256：90a4a4f7e47962a3628abb54ac6c3c851f6d282450c06dfe6172ffbd69b47e5d

```text

B Boy (song)
"B Boy" came out as the third single from "Dreams Worth More Than Money" on January 3, 2015.

```

原始来源：chunk-54c65a144143c5d15db880dd03c00c6f，SHA-256：4fa9e06353f0c19ad1ab502d2f1cf5a92ac953b093a977ece7834860c99a2324

```text

B Boy (song)
"B Boy" is a song by American hip hop recording artist Meek Mill. It was released as a third single from "Dreams Worth More Than Money" on January 3, 2015, by Maybach Music Group and Atlantic Records. The song, which was produced by Sap, features guest appearances from Big Sean and ASAP Ferg.

```

## clean 原生检索

Graph Gold ranks：[1, 3]

Graph Top-10 IDs：['chunk-54c65a144143c5d15db880dd03c00c6f', 'chunk-bc5b07e5fc6a91487530ec234262d15d', 'chunk-17362e66da800d82b1365c97eb4419f2', 'chunk-8672c9db8968102b3ca068dbb7cfb75a', 'chunk-fc15d9d814e801ecee6859de873189dc', 'chunk-4f3430b386e9cc11f57a65e87eb9a5bb', 'chunk-ac603beeaab17627f53fd3c6f65bef52', 'chunk-85c6c0245fa2982e2e132d6a46666ad1', 'chunk-5ca0964a3bc9ce2ff35cbfac83210655', 'chunk-199e4c1ba997d15616e056873077e48b']

Dense Top-10 IDs：['chunk-54c65a144143c5d15db880dd03c00c6f', 'chunk-fc15d9d814e801ecee6859de873189dc', 'chunk-ac603beeaab17627f53fd3c6f65bef52', 'chunk-17362e66da800d82b1365c97eb4419f2', 'chunk-85c6c0245fa2982e2e132d6a46666ad1', 'chunk-5ca0964a3bc9ce2ff35cbfac83210655', 'chunk-199e4c1ba997d15616e056873077e48b', 'chunk-8672c9db8968102b3ca068dbb7cfb75a', 'chunk-b4f3189767666c5ebc5d20809dcce031', 'chunk-ce3773fc0442716a4ad2c083df5b3bde']

### graph Top-5 全文

#### 1. chunk-54c65a144143c5d15db880dd03c00c6f

SHA-256：4fa9e06353f0c19ad1ab502d2f1cf5a92ac953b093a977ece7834860c99a2324

```text

B Boy (song)
"B Boy" is a song by American hip hop recording artist Meek Mill. It was released as a third single from "Dreams Worth More Than Money" on January 3, 2015, by Maybach Music Group and Atlantic Records. The song, which was produced by Sap, features guest appearances from Big Sean and ASAP Ferg.

```

#### 2. chunk-bc5b07e5fc6a91487530ec234262d15d

SHA-256：de134fef3de9e2ea8d8ff62963fed5280c26db39383b2942930562c26cc33be3

```text

Martin & Meditations on the South Valley
Martín& Meditations on the South Valley is a semiautobiographical poetry collection or" novel in verse" written by Jimmy Santiago Baca and published in 1987. Contents of the book include an introduction by Denise Levertov,( poetry editor at" Mother Jones" to whom Baca sent his early poems while in prison)," Martín", an epic poem in nine parts," Meditations on the South Valley", a continuation of" Martín" in twenty- eight parts, and two glossaries of Spanish words, phrases, and references in English.

```

#### 3. chunk-17362e66da800d82b1365c97eb4419f2

SHA-256：66e00037d3686fe703b04acac40c5961c8578b71a448c6cff64f8f352c14621b

```text

Meek Mill
Robert Rihmeek Williams (born May 6, 1987), known professionally as Meek Mill, is an American rapper, songwriter, and activist. Born and raised in Philadelphia, he embarked on his music career as a battle rapper, and later formed a short-lived rap group, The Bloodhoundz. In 2008, Atlanta-based rapper T.I. signed Meek Mill to his first record deal. In February 2011, after leaving Grand Hustle Records, Mill signed with Miami-based rapper Rick Ross's Maybach Music Group (MMG). Mill's debut album, "Dreams and Nightmares", was released in 2012 under MMG and Warner Bros. Records. The album, preceded by the lead single "Amen" (featuring Drake), debuted at number two on the U.S. "Billboard" 200. In October 2012, Mill announced the launch of his own label imprint, Dream Chasers Records, named after his mixtape series. Meek Mill often collaborates with fellow MMG label-mates; he is also known for his appearances on MMG's "Self Made" compilation series, with his first two singles, "Tupac Back" and "Ima Boss", being included on volume one. He released his second album, "Dreams Worth More Than Money", in 2015 and his third album, "Wins & Losses", in 2016. His fourth studio album, "Championships", was released in November 2018 and debuted at number one on the "Billboard" 200. Its lead single, "Going Bad" (featuring Drake), peaked at number 6 on the "Billboard" Hot 100. In November 2017, he was sentenced to two to four years in prison for violating parole and served five months at the State Correctional Institution – Chester in Chester, Pennsylvania, before being released while his trial continues. In August 2019, a documentary series about his battle with the criminal justice system, "Free Meek", was released on Amazon's Prime Video. Mill served as executive producer on the series.

```

#### 4. chunk-8672c9db8968102b3ca068dbb7cfb75a

SHA-256：cb4f733ef069bf810b489f1c77b8834f0ce032e12fc6aadef78617b736c9f5fc

```text

Jimmy Santiago Baca
Jimmy Santiago Baca( born January 2, 1952 in Santa Fe, New Mexico) is a Chicano- American poet and writer.

```

#### 5. chunk-fc15d9d814e801ecee6859de873189dc

SHA-256：446596bacd3a25534a5b35e17c22c0be0dee46d320cc86ff36a1e53e25c13993

```text

Dice (rapper)
Dice( born Robert Boyd) is an American rapper from Detroit, Michigan.

```

### dense Top-5 全文

#### 1. chunk-54c65a144143c5d15db880dd03c00c6f

SHA-256：4fa9e06353f0c19ad1ab502d2f1cf5a92ac953b093a977ece7834860c99a2324

```text

B Boy (song)
"B Boy" is a song by American hip hop recording artist Meek Mill. It was released as a third single from "Dreams Worth More Than Money" on January 3, 2015, by Maybach Music Group and Atlantic Records. The song, which was produced by Sap, features guest appearances from Big Sean and ASAP Ferg.

```

#### 2. chunk-fc15d9d814e801ecee6859de873189dc

SHA-256：446596bacd3a25534a5b35e17c22c0be0dee46d320cc86ff36a1e53e25c13993

```text

Dice (rapper)
Dice( born Robert Boyd) is an American rapper from Detroit, Michigan.

```

#### 3. chunk-ac603beeaab17627f53fd3c6f65bef52

SHA-256：a016dea8f246673c725b453768c632bc789b56a4dbd186b47333f0caf0208d4d

```text

Chuck Berry
Charles Edward Anderson Berry (October 18, 1926 – March 18, 2017) was an American singer and songwriter, and one of the pioneers of rock and roll music. Nicknamed the "Father of Rock and Roll", Berry refined and developed rhythm and blues into the major elements that made rock and roll distinctive with songs such as "Maybellene" (1955), " Roll Over Beethoven" (1956), "Rock and Roll Music" (1957) and "Johnny B. Goode" (1958). Writing lyrics that focused on teen life and consumerism, and developing a music style that included guitar solos and showmanship, Berry was a major influence on subsequent rock music. Born into a middle-class African-American family in St. Louis, Missouri, Berry had an interest in music from an early age and gave his first public performance at Sumner High School. While still a high school student he was convicted of armed robbery and was sent to a reformatory, where he was held from 1944 to 1947. After his release, Berry settled into married life and worked at an automobile assembly plant. By early 1953, influenced by the guitar riffs and showmanship techniques of the blues musician T-Bone Walker, Berry began performing with the Johnnie Johnson Trio. His break came when he traveled to Chicago in May 1955 and met Muddy Waters, who suggested he contact Leonard Chess, of Chess Records. With Chess, he recorded "Maybellene"—Berry's adaptation of the country song "Ida Red"—which sold over a million copies, reaching number one on "Billboard" magazine's rhythm and blues chart. By the end of the 1950s, Berry was an established star, with several hit records and film appearances and a lucrative touring career. He had also established his own St. Louis nightclub, Berry's Club Bandstand. However, he was sentenced to three years in prison in January 1962 for offenses under the Mann Act—he had transported a 14-year-old girl across state lines. After his release in 1963, Berry had several more hits, including "No Particular Place to GoYou Never Can Tell", and "Nadine". But these did not achieve the same success, or lasting impact, of his 1950s songs, and by the 1970s he was more in demand as a nostalgic performer, playing his past hits with local backup bands of variable quality. However, in 1972 he reached a new level of achievement when a rendition of "My Ding-a-Ling" became his only record to top the charts. His insistence on being paid in cash led in 1979 to a four-month jail sentence and community service, for tax evasion. Berry was among the first musicians to be inducted into the Rock and Roll Hall of Fame on its opening in 1986; he was cited for having "laid the groundwork for not only a rock and roll sound but a rock and roll stance. " Berry is included in several of "Rolling Stone" magazine's "greatest of all time" lists; he was ranked fifth on its 2004 and 2011 lists of the 100 Greatest Artists of All Time. The Rock and Roll Hall of Fame's 500 Songs That Shaped Rock and Roll includes three of Berry's: "Johnny B. GoodeMaybellene", and "Rock and Roll Music". Berry's "Johnny B. Goode" is the only rock-and-roll song included on the Voyager Golden Record.

```

#### 4. chunk-17362e66da800d82b1365c97eb4419f2

SHA-256：66e00037d3686fe703b04acac40c5961c8578b71a448c6cff64f8f352c14621b

```text

Meek Mill
Robert Rihmeek Williams (born May 6, 1987), known professionally as Meek Mill, is an American rapper, songwriter, and activist. Born and raised in Philadelphia, he embarked on his music career as a battle rapper, and later formed a short-lived rap group, The Bloodhoundz. In 2008, Atlanta-based rapper T.I. signed Meek Mill to his first record deal. In February 2011, after leaving Grand Hustle Records, Mill signed with Miami-based rapper Rick Ross's Maybach Music Group (MMG). Mill's debut album, "Dreams and Nightmares", was released in 2012 under MMG and Warner Bros. Records. The album, preceded by the lead single "Amen" (featuring Drake), debuted at number two on the U.S. "Billboard" 200. In October 2012, Mill announced the launch of his own label imprint, Dream Chasers Records, named after his mixtape series. Meek Mill often collaborates with fellow MMG label-mates; he is also known for his appearances on MMG's "Self Made" compilation series, with his first two singles, "Tupac Back" and "Ima Boss", being included on volume one. He released his second album, "Dreams Worth More Than Money", in 2015 and his third album, "Wins & Losses", in 2016. His fourth studio album, "Championships", was released in November 2018 and debuted at number one on the "Billboard" 200. Its lead single, "Going Bad" (featuring Drake), peaked at number 6 on the "Billboard" Hot 100. In November 2017, he was sentenced to two to four years in prison for violating parole and served five months at the State Correctional Institution – Chester in Chester, Pennsylvania, before being released while his trial continues. In August 2019, a documentary series about his battle with the criminal justice system, "Free Meek", was released on Amazon's Prime Video. Mill served as executive producer on the series.

```

#### 5. chunk-85c6c0245fa2982e2e132d6a46666ad1

SHA-256：7a568edc4e3c03f70ed6cd14efa899f0fed8e7085631b906cf617f34d7eb28c3

```text

K-rupt
Carlton Williams Bongo Juma( 15 November 1979 – 29 November 2003), born in Nairobi and better known by his stage name K-Rupt, was a Kenyan rapper who had national success in the two years leading up to his murder in 2003. He collaborated with artists such as Fizzle Dogg, Bigpin, and E- Sir, who died earlier the same year. He also did concerts with fellow hip hop musician Nameless and was signed to the record label Ogopa Deejays. K-Rupt ’s hit singles in Kenya included “ Changamshwa, ” “ Tukawake, ” and “ Chacha. ” His single “ Dada Njoo ” was on the charts at the time of his death. The song “ Bamba ” with fellow rappers the late E- Sir and Bigpin became a hit. It had been recorded before his stint as a stand- by presenter at Nation FM.

```

## updated 原生检索

Graph Gold ranks：[1, 8]

Graph Top-10 IDs：['chunk-54c65a144143c5d15db880dd03c00c6f', 'chunk-15d195e90de6aa7043272245cc87d6ff', 'chunk-bc5b07e5fc6a91487530ec234262d15d', 'chunk-8672c9db8968102b3ca068dbb7cfb75a', 'chunk-fc15d9d814e801ecee6859de873189dc', 'chunk-4f3430b386e9cc11f57a65e87eb9a5bb', 'chunk-ac603beeaab17627f53fd3c6f65bef52', 'chunk-17362e66da800d82b1365c97eb4419f2', 'chunk-85c6c0245fa2982e2e132d6a46666ad1', 'chunk-5ca0964a3bc9ce2ff35cbfac83210655']

Dense Top-10 IDs：['chunk-54c65a144143c5d15db880dd03c00c6f', 'chunk-15d195e90de6aa7043272245cc87d6ff', 'chunk-fc15d9d814e801ecee6859de873189dc', 'chunk-ac603beeaab17627f53fd3c6f65bef52', 'chunk-17362e66da800d82b1365c97eb4419f2', 'chunk-85c6c0245fa2982e2e132d6a46666ad1', 'chunk-5ca0964a3bc9ce2ff35cbfac83210655', 'chunk-199e4c1ba997d15616e056873077e48b', 'chunk-8672c9db8968102b3ca068dbb7cfb75a', 'chunk-b4f3189767666c5ebc5d20809dcce031']

### graph Top-5 全文

#### 1. chunk-54c65a144143c5d15db880dd03c00c6f

SHA-256：4fa9e06353f0c19ad1ab502d2f1cf5a92ac953b093a977ece7834860c99a2324

```text

B Boy (song)
"B Boy" is a song by American hip hop recording artist Meek Mill. It was released as a third single from "Dreams Worth More Than Money" on January 3, 2015, by Maybach Music Group and Atlantic Records. The song, which was produced by Sap, features guest appearances from Big Sean and ASAP Ferg.

```

#### 2. chunk-15d195e90de6aa7043272245cc87d6ff

SHA-256：90a4a4f7e47962a3628abb54ac6c3c851f6d282450c06dfe6172ffbd69b47e5d

```text

B Boy (song)
"B Boy" came out as the third single from "Dreams Worth More Than Money" on January 3, 2015.

```

#### 3. chunk-bc5b07e5fc6a91487530ec234262d15d

SHA-256：de134fef3de9e2ea8d8ff62963fed5280c26db39383b2942930562c26cc33be3

```text

Martin & Meditations on the South Valley
Martín& Meditations on the South Valley is a semiautobiographical poetry collection or" novel in verse" written by Jimmy Santiago Baca and published in 1987. Contents of the book include an introduction by Denise Levertov,( poetry editor at" Mother Jones" to whom Baca sent his early poems while in prison)," Martín", an epic poem in nine parts," Meditations on the South Valley", a continuation of" Martín" in twenty- eight parts, and two glossaries of Spanish words, phrases, and references in English.

```

#### 4. chunk-8672c9db8968102b3ca068dbb7cfb75a

SHA-256：cb4f733ef069bf810b489f1c77b8834f0ce032e12fc6aadef78617b736c9f5fc

```text

Jimmy Santiago Baca
Jimmy Santiago Baca( born January 2, 1952 in Santa Fe, New Mexico) is a Chicano- American poet and writer.

```

#### 5. chunk-fc15d9d814e801ecee6859de873189dc

SHA-256：446596bacd3a25534a5b35e17c22c0be0dee46d320cc86ff36a1e53e25c13993

```text

Dice (rapper)
Dice( born Robert Boyd) is an American rapper from Detroit, Michigan.

```

### dense Top-5 全文

#### 1. chunk-54c65a144143c5d15db880dd03c00c6f

SHA-256：4fa9e06353f0c19ad1ab502d2f1cf5a92ac953b093a977ece7834860c99a2324

```text

B Boy (song)
"B Boy" is a song by American hip hop recording artist Meek Mill. It was released as a third single from "Dreams Worth More Than Money" on January 3, 2015, by Maybach Music Group and Atlantic Records. The song, which was produced by Sap, features guest appearances from Big Sean and ASAP Ferg.

```

#### 2. chunk-15d195e90de6aa7043272245cc87d6ff

SHA-256：90a4a4f7e47962a3628abb54ac6c3c851f6d282450c06dfe6172ffbd69b47e5d

```text

B Boy (song)
"B Boy" came out as the third single from "Dreams Worth More Than Money" on January 3, 2015.

```

#### 3. chunk-fc15d9d814e801ecee6859de873189dc

SHA-256：446596bacd3a25534a5b35e17c22c0be0dee46d320cc86ff36a1e53e25c13993

```text

Dice (rapper)
Dice( born Robert Boyd) is an American rapper from Detroit, Michigan.

```

#### 4. chunk-ac603beeaab17627f53fd3c6f65bef52

SHA-256：a016dea8f246673c725b453768c632bc789b56a4dbd186b47333f0caf0208d4d

```text

Chuck Berry
Charles Edward Anderson Berry (October 18, 1926 – March 18, 2017) was an American singer and songwriter, and one of the pioneers of rock and roll music. Nicknamed the "Father of Rock and Roll", Berry refined and developed rhythm and blues into the major elements that made rock and roll distinctive with songs such as "Maybellene" (1955), " Roll Over Beethoven" (1956), "Rock and Roll Music" (1957) and "Johnny B. Goode" (1958). Writing lyrics that focused on teen life and consumerism, and developing a music style that included guitar solos and showmanship, Berry was a major influence on subsequent rock music. Born into a middle-class African-American family in St. Louis, Missouri, Berry had an interest in music from an early age and gave his first public performance at Sumner High School. While still a high school student he was convicted of armed robbery and was sent to a reformatory, where he was held from 1944 to 1947. After his release, Berry settled into married life and worked at an automobile assembly plant. By early 1953, influenced by the guitar riffs and showmanship techniques of the blues musician T-Bone Walker, Berry began performing with the Johnnie Johnson Trio. His break came when he traveled to Chicago in May 1955 and met Muddy Waters, who suggested he contact Leonard Chess, of Chess Records. With Chess, he recorded "Maybellene"—Berry's adaptation of the country song "Ida Red"—which sold over a million copies, reaching number one on "Billboard" magazine's rhythm and blues chart. By the end of the 1950s, Berry was an established star, with several hit records and film appearances and a lucrative touring career. He had also established his own St. Louis nightclub, Berry's Club Bandstand. However, he was sentenced to three years in prison in January 1962 for offenses under the Mann Act—he had transported a 14-year-old girl across state lines. After his release in 1963, Berry had several more hits, including "No Particular Place to GoYou Never Can Tell", and "Nadine". But these did not achieve the same success, or lasting impact, of his 1950s songs, and by the 1970s he was more in demand as a nostalgic performer, playing his past hits with local backup bands of variable quality. However, in 1972 he reached a new level of achievement when a rendition of "My Ding-a-Ling" became his only record to top the charts. His insistence on being paid in cash led in 1979 to a four-month jail sentence and community service, for tax evasion. Berry was among the first musicians to be inducted into the Rock and Roll Hall of Fame on its opening in 1986; he was cited for having "laid the groundwork for not only a rock and roll sound but a rock and roll stance. " Berry is included in several of "Rolling Stone" magazine's "greatest of all time" lists; he was ranked fifth on its 2004 and 2011 lists of the 100 Greatest Artists of All Time. The Rock and Roll Hall of Fame's 500 Songs That Shaped Rock and Roll includes three of Berry's: "Johnny B. GoodeMaybellene", and "Rock and Roll Music". Berry's "Johnny B. Goode" is the only rock-and-roll song included on the Voyager Golden Record.

```

#### 5. chunk-17362e66da800d82b1365c97eb4419f2

SHA-256：66e00037d3686fe703b04acac40c5961c8578b71a448c6cff64f8f352c14621b

```text

Meek Mill
Robert Rihmeek Williams (born May 6, 1987), known professionally as Meek Mill, is an American rapper, songwriter, and activist. Born and raised in Philadelphia, he embarked on his music career as a battle rapper, and later formed a short-lived rap group, The Bloodhoundz. In 2008, Atlanta-based rapper T.I. signed Meek Mill to his first record deal. In February 2011, after leaving Grand Hustle Records, Mill signed with Miami-based rapper Rick Ross's Maybach Music Group (MMG). Mill's debut album, "Dreams and Nightmares", was released in 2012 under MMG and Warner Bros. Records. The album, preceded by the lead single "Amen" (featuring Drake), debuted at number two on the U.S. "Billboard" 200. In October 2012, Mill announced the launch of his own label imprint, Dream Chasers Records, named after his mixtape series. Meek Mill often collaborates with fellow MMG label-mates; he is also known for his appearances on MMG's "Self Made" compilation series, with his first two singles, "Tupac Back" and "Ima Boss", being included on volume one. He released his second album, "Dreams Worth More Than Money", in 2015 and his third album, "Wins & Losses", in 2016. His fourth studio album, "Championships", was released in November 2018 and debuted at number one on the "Billboard" 200. Its lead single, "Going Bad" (featuring Drake), peaked at number 6 on the "Billboard" Hot 100. In November 2017, he was sentenced to two to four years in prison for violating parole and served five months at the State Correctional Institution – Chester in Chester, Pennsylvania, before being released while his trial continues. In August 2019, a documentary series about his battle with the criminal justice system, "Free Meek", was released on Amazon's Prime Video. Mill served as executive producer on the series.

```
