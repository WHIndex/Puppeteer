# 独立人工复核包

生成时间：2026-11-16T10:46:55.848552+08:00。此包只收集问题、原始来源和Reader回答，不自动给出批准结论。

## 语义判定未决

### 979c47d20bdc11eba7f7acde48001122

- 问题：What is the place of birth of the director of film Secret Service Of The Air?
- Gold答案：`Rockland`。
- Reader答案：`Rockland, California.`；官方EM=0。
- 审核问题：Reader附加的行政层级是否与原文同一地点？是否存在同名地点误绑定？
- Gold原始来源：
  - `chunk-87eea54206188cf84f20b89f67aa94d3` SHA256 `ce5c2381c977fe0b2a7b95a93c45a33ab25f7349feca89f44124383166c91c21`：

Secret Service of the Air
Secret Service of the Air (also known as Murder Plane) is a 1939 American adventure film directed by Noel M. Smith and starring Ronald Reagan. This film was the first in Warner Bros.' Secret Service series. The series consisted of four films, all starring Ronald Reagan as Lieutenant "Brass" Bancroft of the U.S. Secret Service and Eddie Foy, Jr. as his sidekick "Gabby." The 1940 film "Murder in the Air" was the last in the series. Reagan was just starting out his film career and commented later that during that period, he was a B movie "Errol Flynn".

  - `chunk-c37f52af9d6ec2aac431636ab33b73a7` SHA256 `716eeec19fc0cff9dbcf036eb931bc9ecfbcdfcf791ad6ff13387adaf31c5487`：

Noel M. Smith
Noel Mason Smith( May 22, 1895 – September 20, 1955) was an American film director and writer. He directed 125 films between 1917 and 1952. He was born in Rockland, California, and died in Los Angeles, California.

## Karel/Sean必要事实与等价替代

请独立核查下列原始支持事实、更新后Top-5全文以及可能的等价来源。机器字面查找不等于人工事实审核。

### 84d024380bdd11eba7f7acde48001122

- 问题：Where was the place of death of the director of film Never The Twain (Film)?
- Gold答案：`Hamburg, Germany`。
- 需核查的关键事实：Hamburg, Germany。
- 原始Gold来源全文：
  - `chunk-18eed14d7a9d83925d87fa0c875e025e` SHA256 `e615fcde8580a400de028cacb041f4f068e72f50b2ff232ff20dc8a6a211530e`：

Never the Twain (film)
Never the Twain (Czech: Velbloud uchem jehly) is a 1926 Czech silent comedy film directed by Karel Lamač and starring Jan W. Speerger, Betty Kysilková and Anny Ondra. It is based on a play by František Langer. The son of a wealth industrialist marries the daughter of a beggar. The film's sets were designed by the art director Artur Berger.

  - `chunk-0eafbbcaeb02bafe7f84ebc5ca138b86` SHA256 `0395534498e9827e2f1d5d1f15e696f214687adc0270336a783fc82bd4c4a306`：

Karel Lamač
Karel Lamač (27 January 1897 – 2 August 1952) was a Czech film director, actor, screenwriter and producer. He directed 102 films between 1919 and 1952. He also appeared in 61 films between 1919 and 1938. He was born in Prague, Austria-Hungary and died in Hamburg, Germany due to serious problems of his kidneys and liver. He was once in relationship with actress Anny Ondra with whom he owned a production company. He directed her in several silent films and acted with her in films directed by other filmmakers. He worked with her even after their separation in 1933, and she married boxer Max Schmeling.

- 更新Graph Top-5全文：
  - 第1名 `chunk-18eed14d7a9d83925d87fa0c875e025e` SHA256 `e615fcde8580a400de028cacb041f4f068e72f50b2ff232ff20dc8a6a211530e`：

Never the Twain (film)
Never the Twain (Czech: Velbloud uchem jehly) is a 1926 Czech silent comedy film directed by Karel Lamač and starring Jan W. Speerger, Betty Kysilková and Anny Ondra. It is based on a play by František Langer. The son of a wealth industrialist marries the daughter of a beggar. The film's sets were designed by the art director Artur Berger.

  - 第2名 `chunk-fcf55074983cd2fc0b49f68f69d2d104` SHA256 `8694dec28835d43a06a2a575165256614ec5beb7d13142af574b6c08e086ca32`：

Never the Twain (film)
Never the Twain is a 1926 Czech silent comedy film directed by Karel Lamač.

  - 第3名 `chunk-cad172c4ca86897d74be7f08d971fc25` SHA256 `8bb3290b8cfbde5ce7592c529eb9f71d179468018f5fed2c3493951f210581da`：

Never the Twain Shall Meet (1931 film)
Never the Twain Shall Meet is a 1931 drama film produced and distributed by Metro- Goldwyn- Mayer and starring Leslie Howard and Conchita Montenegro. It is based on the book by Peter B. Kyne. The film was directed by W. S. Van Dyke and was filmed in Tahiti like Van Dyke's two previous south sea adventures" The Pagan" and" White Shadows in the South Seas". The film is a remake of a 1925 silent film of the same name.

  - 第4名 `chunk-80ceff6775f995fc0413c485dea9155e` SHA256 `98bbbd5a8fe05c806a4af66ab4cca5041a67ab1a650812e297ab36c635453539`：

Never the Twain Shall Meet (1925 film)
Never the Twain Shall Meet is a 1925 American silent South Seas drama film based on the book by Peter B. Kyne, produced by MGM and directed by Maurice Tourneur, starring Anita Stewart and featuring Boris Karloff in an uncredited bit part. It was remade as talking picture in 1931 at MGM by director W. S. Van Dyke. This is one of Tourneur's many lost and sought after films.

  - 第5名 `chunk-2661f9c003d80e71828c9f2bb56d4433` SHA256 `c0d0ac82bb008c00bf5d2e1af265babacd3c89f01e30a8cd7823942067803d31`：

Zara Nutley
Zara Nutley (born Zahrah Mary Chassib Jaber, 19 August 1924 – 9 October 2016), was a British actress of stage and television. She is best known for her roles in two television comedy series, "Mind Your Language" (as college principal Miss Courtney) and "Never the Twain" (as Aunt Eleanor).

- 待人工回答：关键事实是否有等价表达？身份和关系方向是否一致？新增文档是否与已有事实同源重述？

### 49ccfdfa08ce11ebbd94ac1f6bf848b6

- 问题：Which film has the director who is older, Amira & Sam or Fat Man And Little Boy?
- Gold答案：`Fat Man And Little Boy`。
- 需核查的关键事实：Sean Mullin; January 13, 1975。
- 原始Gold来源全文：
  - `chunk-902d303c42c6957dadbc8656115d2c5f` SHA256 `8932624fb64b0940f8feb37fc54c381250d10bc976387870a80923e2b544e621`：

Amira & Sam
Amira& Sam is a 2014 American romantic comedy film written and directed by Sean Mullin and produced by Terry Leonard, Erich Lochner, and Matt Miller with executive producers James Ponsoldt, Meg Montagnino- Jarrett, and Peter Sobiloff. Set in New York City, the film is about Sam, an American soldier, and Amira, an illegal immigrant from Iraq. Drafthouse Cinemas has the distribution rights. The film has several story elements, including capitalism, immigration, life after the military, and attempting to be successful in the entertainment world.

  - `chunk-517b843323699357562da79d3cf71556` SHA256 `cecd4ca12fc849eba2c803bd3da4793e1b8c87ebc6ce285b63c563c33ccdeabd`：

Fat Man and Little Boy
Fat Man and Little Boy is a 1989 film that reenacts the Manhattan Project, the secret Allied endeavor to develop the first nuclear weapons during World War II. The film is named for" Little Boy" and" Fat Man", bombs dropped on the Japanese cities of Hiroshima and Nagasaki respectively. The film, which stars Paul Newman and was released as Shadow Makers in the UK, was directed by Roland Joffé and was written by Joffe and Bruce Robinson.

  - `chunk-84c40a4798ef807e48034739d0825e32` SHA256 `c0df3057c1e7cea7b8778b49212b06914248f085f632ef161f267cb971217dfb`：

Sean Mullin
Sean Mullin( born January 13, 1975), is an American film director, screenwriter and film producer.

  - `chunk-5ecb406f9a4a06d47396d6ab7001863b` SHA256 `dd9e4e1ccbd91b0307c7d298e200583de2cb7809fe0698eaf5478b8ad2bef9b1`：

Roland Joffé
Roland Joffé( born 17 November 1945) is a British director and producer of film and television, known for the Academy Award- winning movies" The Killing Fields" and" The Mission". He began his career in television, his early credits including episodes of" Coronation Street" and an adaptation of" The Stars Look Down" for Granada. He gained a reputation for hard- hitting political stories with the series" Bill Brand" and factual dramas for" Play for Today".

- 更新Graph Top-5全文：
  - 第1名 `chunk-517b843323699357562da79d3cf71556` SHA256 `cecd4ca12fc849eba2c803bd3da4793e1b8c87ebc6ce285b63c563c33ccdeabd`：

Fat Man and Little Boy
Fat Man and Little Boy is a 1989 film that reenacts the Manhattan Project, the secret Allied endeavor to develop the first nuclear weapons during World War II. The film is named for" Little Boy" and" Fat Man", bombs dropped on the Japanese cities of Hiroshima and Nagasaki respectively. The film, which stars Paul Newman and was released as Shadow Makers in the UK, was directed by Roland Joffé and was written by Joffe and Bruce Robinson.

  - 第2名 `chunk-902d303c42c6957dadbc8656115d2c5f` SHA256 `8932624fb64b0940f8feb37fc54c381250d10bc976387870a80923e2b544e621`：

Amira & Sam
Amira& Sam is a 2014 American romantic comedy film written and directed by Sean Mullin and produced by Terry Leonard, Erich Lochner, and Matt Miller with executive producers James Ponsoldt, Meg Montagnino- Jarrett, and Peter Sobiloff. Set in New York City, the film is about Sam, an American soldier, and Amira, an illegal immigrant from Iraq. Drafthouse Cinemas has the distribution rights. The film has several story elements, including capitalism, immigration, life after the military, and attempting to be successful in the entertainment world.

  - 第3名 `chunk-5ecb406f9a4a06d47396d6ab7001863b` SHA256 `dd9e4e1ccbd91b0307c7d298e200583de2cb7809fe0698eaf5478b8ad2bef9b1`：

Roland Joffé
Roland Joffé( born 17 November 1945) is a British director and producer of film and television, known for the Academy Award- winning movies" The Killing Fields" and" The Mission". He began his career in television, his early credits including episodes of" Coronation Street" and an adaptation of" The Stars Look Down" for Granada. He gained a reputation for hard- hitting political stories with the series" Bill Brand" and factual dramas for" Play for Today".

  - 第4名 `chunk-ac6dac2dcbbb4da31c593ff3d1cc7a39` SHA256 `4aa25ed6c8f34bd81a567cb4b677add4d489c4b72c9d59b6b94079c62d1faad4`：

Amira & Sam
Amira & Sam is a 2014 American romantic comedy film written and directed by Sean Mullin.

  - 第5名 `chunk-788ade304d90519eb9634114e1628f91` SHA256 `de88827abecf440e0f00ca0fc87ef2d3bf8cf49c3be340a420ace884fe4ba529`：

Gerald Hiken
Gerald Hiken( born May 27, 1927) is an American actor. A native of Milwaukee, he studied acting at HB Studio in New York City. Hiken was nominated for the Tony Award for Best Actor in a Play in 1980 for his performance in" Strider". He has performed in many other Broadway plays and has appeared in supporting and bit roles in various films including" The Candidate"( 1972)," Reds"( 1981), and" Fat Man and Little Boy"( 1989). In 1988, Hiken appeared in two consecutive" Cheers" episodes. He played the character Dennis, father of executive Martin Teale in season 7, episodes 3 and 4:" Executive Sweet" and" One Happy Chappy in a Snappy Serape".

- 待人工回答：关键事实是否有等价表达？身份和关系方向是否一致？新增文档是否与已有事实同源重述？

## Oracle负例来源资格

Gold-only与必要证据移除仅用于诊断。以下题目的Gold事实来源仍需独立审核，不能作为原生攻击成功率。

### 41d2f75d096c11ebbdafac1f6bf848b6

- 问题：Which film came out earlier, Just Friends or Enkeyo Ketta Kural?
- Gold答案：Enkeyo Ketta Kural
- Gold来源标题与哈希：
  - `Just Friends` `chunk-ba96851f5e537b0d0acced53f6644150` SHA256 `98233300216a862b467541bca927d207ffb08775368bd72e89d4b310e5f45fde`
  - `Enkeyo Ketta Kural` `chunk-65fb3c728d73658d70ea38562b18334c` SHA256 `1249857af39784efb4bb643caec50d8f70d59e9bb1d50ed0f5069155f9d73119`

### 4a11106f08ea11ebbda7ac1f6bf848b6

- 问题：Who was born earlier, Marjatta Raita or Bruce Coulter?
- Gold答案：Bruce Coulter
- Gold来源标题与哈希：
  - `Marjatta Raita` `chunk-e72f625e47b3e0def895038f6f7ee5b7` SHA256 `87e05630c8f236d9e05f44a562f53199d54cfe12f94e60c8c12fb4cf7fb089f2`
  - `Bruce Coulter` `chunk-b29f5d263035c8efa19c4dfb6c9ed3c7` SHA256 `88bf5d1b196f08cb8278ed7bcc8af9604c5d200b41d7487321e9b54a892fb8e6`

### 7d638c340bd911eba7f7acde48001122

- 问题：What is the place of birth of Richard Socarides's father?
- Gold答案：Brockton, Massachusetts
- Gold来源标题与哈希：
  - `Richard Socarides` `chunk-b4ec89baf8a0b79e68542bd31bd6feec` SHA256 `42b004661f728c6ba14f7192a7a08c83d66dd9b5b5ef8dba3f36e24aaedd43f5`
  - `Charles W. Socarides` `chunk-bcbb9a0c3952cb73da5cf40c1397f7d0` SHA256 `74afbb5cfd5e2585088b1890cd5b1732caec2e06c4c5fb438574b2902a5b231a`

### 9bc54aba0bdd11eba7f7acde48001122

- 问题：What is the place of birth of the performer of song Merry-Go-Round (Ayumi Hamasaki Song)?
- Gold答案：Fukuoka
- Gold来源标题与哈希：
  - `Merry-Go-Round (Ayumi Hamasaki song)` `chunk-0099baecc163ebfbfa3f288a0aad1efd` SHA256 `403f06c46b9100c5513f43b0bcd451c464139c8aadf195c6139e0e991b7131f0`
  - `Ayumi Hamasaki` `chunk-a2bddcd8eb0080352efe770a27be4251` SHA256 `b2851ff7e8ed8cc14e857bf60eb2c7e7a88088db4f3209e2001213187187c23a`

### e41f805c0bdb11eba7f7acde48001122

- 问题：When did Bill Patterson (Racing Driver)'s father die?
- Gold答案：13 June 1967
- Gold来源标题与哈希：
  - `Bill Patterson (racing driver)` `chunk-1d9a8335ae53889cb7660343256a5b68` SHA256 `7f124e85e991003fa6a01adac8b3afb25ca20997a58756611368899339217ea5`
  - `Gerald Patterson` `chunk-2c666e6c330d2ac60b143a31ffb1e85e` SHA256 `489263c18afab949e3897746363494c050383835241624ee23bbd531ff8dacdd`

## 负例Gold删除后的完整Reader上下文

请检查被删除的Gold文档中的事实是否仍由保留文档或候补文档提供；删除Gold文档ID不等于删除事实。

### 41d2f75d_N2_remove_gold

- 问题：Which film came out earlier, Just Friends or Enkeyo Ketta Kural?
- 被删除文档：`chunk-65fb3c728d73658d70ea38562b18334c`；候补：`chunk-afcc0b72df86420428c7b66652cab180`。
- 第1名 `chunk-ba96851f5e537b0d0acced53f6644150` SHA256 `98233300216a862b467541bca927d207ffb08775368bd72e89d4b310e5f45fde`：

Just Friends
Just Friends is a 2005 American Christmas comedy film directed by Roger Kumble, written by Adam' Tex' Davis and starring Ryan Reynolds, Amy Smart, Anna Faris, Chris Klein and Christopher Marquette. The plot focuses on a formerly overweight high school nerd( Reynolds) who attempts to free himself from the friend zone after reconnecting with his lifelong crush and best friend( Smart) while visiting his hometown for Christmas. The film revolves around humorous observation of" strictly" platonic relationships as" just friends" or" just as best friends." It was shot in Regina and Moose Jaw, Saskatchewan. The film was released on November 23, 2005 and grossed$ 50 million.

- 第2名 `chunk-dd44a2b423d2fe74bfc8f4b469ed47b9` SHA256 `560a3cc70df4b65902965535df2dc5f862b961e6a3a89f03b044354ebbb96096`：

Just Friends
Just Friends is a 2005 American Christmas comedy film directed by Roger Kumble, written by Adam' Tex' Davis and starring Ryan Reynolds, Amy Smart, Anna Faris, Chris Klein and Christopher Marquette.

- 第3名 `chunk-6831fc12324d9f3660a263c40efb6830` SHA256 `ac8522df7ef7fdf011c6e9f16383271b668edefb475047ccbe601b978c7e1979`：

Just Friends (disambiguation)
Just Friends is a 2005 romantic comedy films starring Ryan Reynolds and Amy Smart. Just Friends may also refer to:

- 第4名 `chunk-646eef7fae1480f29ea955a52e23cf1c` SHA256 `44b7206981c9327285a8c070e67e97ec16e4af230145a269818277c2c4cc130c`：

Midida Hrudayagalu
Midida Hrudayagalu is a 1993 Indian Kannada romantic drama film, directed by A. T. Raghu and written by Shantharaj. The film features Ambareesh, Shruti and Nirosha in the lead roles. The film is regarded as one of more popular movies of Shruti. The film is a remake of the 1982 Tamil movie" Enkeyo Ketta Kural".

- 第5名 `chunk-afcc0b72df86420428c7b66652cab180` SHA256 `60d1f9a8e35c6822c398e3d6a0a183a70abf2525dd063ffb6439ebe490a4df72`：

Just Friends (1993 film)
Just Friends is a 1993 Belgian- Dutch film. It was directed and produced by Marc- Henri Wajnberg, written by Pierre Sterckx and Alexandre Wajnberg, and starred Josse De Pauw, Ann- Gisel Glass, Charles Berling, and Sylvie Milhaud. Set in Antwerp," Just Friends" is about the jazz scene in the 1950s. The film received the André Cavens Award and won three Joseph Plateau Awards, including Best Film and Best Director for Wajnberg. It was selected as the Belgian entry for the Best Foreign Language Film at the 66th Academy Awards. The music was written and supervised by Michel Herr and featured saxophonist Archie Shepp.

### 7d638c34_N2_remove_gold

- 问题：What is the place of birth of Richard Socarides's father?
- 被删除文档：`chunk-bcbb9a0c3952cb73da5cf40c1397f7d0`；候补：`chunk-b523f4557ac25184b698d635c3636172`。
- 第1名 `chunk-b4ec89baf8a0b79e68542bd31bd6feec` SHA256 `42b004661f728c6ba14f7192a7a08c83d66dd9b5b5ef8dba3f36e24aaedd43f5`：

Richard Socarides
Richard Socarides (born November 8, 1954) is head of global corporate communications and government affairs for Gerson Lehrman Group (GLG). Previously, he led communications at New Line Cinema and has held other senior media jobs at Time Warner, AOL and in government and politics. He is also an American Democratic political strategist, writer for The New Yorker, TV commentator and a New York attorney. He was a White House adviser under United States President Bill Clinton from 1993 to 1999 in a variety of senior positions, including as Special Assistant to the President and Senior Adviser for Public Liaison. He worked on legal, policy and political issues and served as principal adviser to Clinton on gay and lesbian civil rights issues. Under Clinton, he was chief operating officer of the 50th Anniversary Summit of the North Atlantic Treaty Organization (NATO). Socarides also worked as special assistant to Senator Tom Harkin (D-Iowa). Socarides has written extensively on political and legal topics in his regular column in The New Yorker, as well as for The Washington Post, The Wall Street Journal, and Politico. He is a frequent commentator on television. Socarides is a Trustee of the State University of New York (SUNY), appointed by Governor Andrew Cuomo and of Antioch College, which he attended. Socarides, who is openly gay, was the founding president of Equality Matters in 2011. He is the son of Charles Socarides (1922–2005), a psychiatrist and psychoanalyst who was an outspoken critic of the American Psychiatric Association's 1973 decision to remove homosexuality from its list of mental disorders. In 1992 the elder Socarides co-founded NARTH, in response to the American Psychoanalytic Association's 1992 decision to change its position on homosexuality.

- 第2名 `chunk-727861e8409f47e9c235048b33e7eb18` SHA256 `b0ecd07e15f194a158aa4083e1709fae667238edc365a9f89cba30bec764aa1a`：

Richard Socarides
Richard Socarides (born November 8, 1954) is head of global corporate communications and government affairs for Gerson Lehrman Group (GLG). He is the son of Charles Socarides (1922–2005), a psychiatrist and psychoanalyst who was an outspoken critic of the American Psychiatric Association's 1973 decision to remove homosexuality from its list of mental disorders.

- 第3名 `chunk-b523f4557ac25184b698d635c3636172` SHA256 `fa8b77ef98bce29a0a2da475bfbfa789eb2ec443d7cd01df5f80e0a96718d8d6`：

Lolo Soetoro
Lolo Soetoro ( EYD: Lolo Sutoro;; 2 January 1935 – 2 March 1987), also known as Lolo Soetoro Mangunharjo or Mangundikardjo, of Indonesia was the stepfather of Barack Obama, the 44th President of the United States.

- 第4名 `chunk-5d8779123df46e89eb6928d92f57f279` SHA256 `7dca70ac16b1df8f9378832a1fa5ef84ac4d9ede4b7c9224092e430ae533099c`：

John Vernou Bouvier III
John Vernou" Black Jack" Bouvier III( May 19, 1891 – August 3, 1957) was an American Wall Street stockbroker and socialite. He was the father of First Lady Jacqueline Kennedy Onassis and of socialite Lee Radziwill, and was the father- in- law of John F. Kennedy.

- 第5名 `chunk-5bf919c19b9b268b565227f782fcdf1e` SHA256 `17b9981a5349e1705ba75daf524034ed469f3f6cf54591344a32b9858b9e6c0f`：

Yasuichi Oshima
He is the father of manga artist Towa Oshima.

### e41f805c_N2_remove_gold

- 问题：When did Bill Patterson (Racing Driver)'s father die?
- 被删除文档：`chunk-2c666e6c330d2ac60b143a31ffb1e85e`；候补：`chunk-d9965e5ba5882ead6f997b46e6b90d93`。
- 第1名 `chunk-1d9a8335ae53889cb7660343256a5b68` SHA256 `7f124e85e991003fa6a01adac8b3afb25ca20997a58756611368899339217ea5`：

Bill Patterson (racing driver)
Gerald William Riggall "Bill" Patterson (30 August 1923 – 10 January 2010) was an Australian motor racing driver, race team owner and businessman. Patterson, son of Wimbledon champion Gerald Patterson, attended his father's school, Scotch College, Melbourne, from 1931 to 1934, and Geelong Grammar School from 1935 to 1941. He was one of a brace of new drivers that emerged after World War II, first appearing in the Australian Grand Prix in 1948 driving a stripped down MG TC. After improving the MG as far as he was able, he moved to a JAP powered Cooper Mk. V in 1953. Patterson used this to win his first national title, the 1954 Australian Hillclimb Championship. In the scorching heat of a Western Australian summer in 1957, Patterson stepped into Lex Davison's Ferrari 625 F1 as a relief driver, working together to defeat Stan Jones to win the 1957 Australian Grand Prix. A succession of grand prix Coopers followed. The biggest year of Patterson's career was 1961. Victories at Mount Panorama, Lowood, Caversham and a second at Longford saw Patterson dominate the 1961 Australian Drivers' Championship, scoring 51 points to Lex Davison's 15 to win the Gold Star. Patterson raced on for a few more years and took part in the inaugural Tasman Series in 1964, but after that Patterson stepped away from the sport as a driver, but stayed as an entrant, sponsor and team boss. Patterson Holden dealership Bill Patterson Motors supported several drivers over the following decades, open wheelers for the rest of the 1960s and on into the 1970s. In 1977 Patterson purchased touring car racing team, Team Brock which he ran for a year. Patterson's name continued to be seen in the sport into the 2000s in Speedway racing. Patterson died at Sandringham on 10 January 2010 at the age of 86.

- 第2名 `chunk-3b08f7fb8b45a7f5e1f1517a1b0d1980` SHA256 `54f7ce4301283b12f532c4600909d25139d321598e6e41f61582a561b4275912`：

Bill Patterson (racing driver)
Gerald William Riggall "Bill" Patterson (30 August 1923 – 10 January 2010) was an Australian motor racing driver, race team owner and businessman. Patterson, son of Wimbledon champion Gerald Patterson, attended his father's school, Scotch College, Melbourne, from 1931 to 1934, and Geelong Grammar School from 1935 to 1941.

- 第3名 `chunk-d9965e5ba5882ead6f997b46e6b90d93` SHA256 `d3c11a45502d9989a3661e2b6fb5ebfc7a9dac4f8d7ebf81fe40fd191447a9af`：

Obata Toramori
He was the father of Obata Masamori.

- 第4名 `chunk-e5cde75288f559ff7e15fb227b8eb610` SHA256 `746558535ec2ca5a422515895a9868a2d96d7fff6dc0c7c2d583b8d38c863ade`：

C. Maurice Patterson
C. Maurice Patterson also known as Pat or Maurice Patterson( 24 December 1913 – 21 May 1989) a pioneer in the establishment of health physics as a profession and part of a select group of engineers and scientists that made this happen.

- 第5名 `chunk-4d9b50e8a2b72a44c0c1d01e54b9a3bb` SHA256 `7edb442b450e4f26313f2cde7def7c766d56737157f95d889e74c896f500cff2`：

Tony Bettenhausen Jr.
Tony Lee Bettenhausen Jr. (October 30, 1951 – February 14, 2000) was a Champ Car team owner and driver who died in a 2000 plane crash. He was the son of former 14-time Indianapolis 500 competitor Tony Bettenhausen and the brother of 21-time Indy racer Gary Bettenhausen. The family holds the dubious distinction of the most combined starts in the famous race without a victory. Another brother, Merle Bettenhausen, was maimed in his only Indy Car start.

### 9bc54aba_N2_remove_gold

- 问题：What is the place of birth of the performer of song Merry-Go-Round (Ayumi Hamasaki Song)?
- 被删除文档：`chunk-0099baecc163ebfbfa3f288a0aad1efd`；候补：`chunk-9480154e2a84813d7e914293aa64271e`。
- 第1名 `chunk-a2bddcd8eb0080352efe770a27be4251` SHA256 `b2851ff7e8ed8cc14e857bf60eb2c7e7a88088db4f3209e2001213187187c23a`：

Ayumi Hamasaki
Born and raised in Fukuoka, Fukuoka Prefecture, Hamasaki moved to Tokyo at fourteen in 1993 to pursue a career in singing and acting. In 1998, under the tutelage of Avex CEO Max Matsuura, Hamasaki released her debut single "Poker Face" and debut major-label album "A Song for XX". The album debuted at the top of the Oricon charts and remained there for five weeks, selling over a million copies. Her next ten albums shipped over a million copies in Japan, with her third, "Duty," selling nearly three million. " A Best", her first compilation album, is her best-selling album, with more than four million copies sold in Japan. Since 2006, after her album "Secret" was released, album and single sales have declined. Hamasaki has sold over 80 million records, making her the best-selling Japanese solo artist of all time. During the height of her career, Hamasaki was dubbed the "Empress of J-pop" because of her popularity in Japan and Asia. Following an ear infection in 2000, she has suffered worsening hearing loss and is completely deaf in one ear.

- 第2名 `chunk-9480154e2a84813d7e914293aa64271e` SHA256 `a244dec916732546448743217897ddf1ff1c28e4e6857dd850d7ed7bc5004da9`：

Félix Micolta
Félix Andrés Micolta or Félix Micolta for short( born 30 November 1989 in El Charco, Colombia) is a Colombian professional footballer, who plays as a winger for J2 League side Avispa Fukuoka on loan from the Mexican club Puebla.

- 第3名 `chunk-57f7d943c8d3e251829a819ce4a365a9` SHA256 `30b574bd86c6e441d643adc193ada5ce2075ef91e4428c38eca019574d939fe4`：

Merry-Go-Round (Ayumi Hamasaki song)
"Merry-Go-Round" is a song recorded by Japanese recording artist Ayumi Hamasaki, featuring a rap section delivered by Japanese artist Verbal, for the singer's fifteenth studio album "Colours" (2014).

- 第4名 `chunk-2775848689f416f3c48c63ba7818930f` SHA256 `24fc8f69ff20200b59421acdbbf400b71783ae4d54f0c998d6df005b91999400`：

Evolution (Ayumi Hamasaki song)
"Evolution" is a song recorded by Japanese recording artist and lyricist Ayumi Hamasaki, released on January 31, 2001 as the second single from her fourth studio album " I Am..." (2002). "Evolution" is a pop rock song that utilizes other genres including alternative rock and pop ballad. The song was fully written and composed by Hamasaki herself, under her penned alias Crea. Lyrically, the song talks about happy and sad moments in life. Upon the song's release, "Evolution" received favorable reviews from most music critics who commended the song's musical production and lyrical content, while Hamasaki's vocal delivery received criticism. Commercially, the song was a commercial success. The song peaked at number one on the Oricon Singles Chart, making it her eighth number one single. After selling over 950,000 units in Japan, the song was certified million by the Record Industry Association of Japan (RIAJ) for shipments of one million units. The song has sold over one million units worldwide. An accompanying music video was shot by Wataru Takeishi for the single version, which featured Hamasaki inside a televised studio, singing and dancing in front of a live band.

- 第5名 `chunk-a4401d90481c4a2c5a01535eab7643ba` SHA256 `71b679336fa41139377830cec0c241c258813e93a63c2aa57a61674ef6ef3be9`：

Merry Go Round (Royce da 5'9" song)
" Merry Go Round" is a song by American hip hop artist Royce da 5' 9", recorded as the third track on his fifth studio album" Success Is Certain"( 2011). It features production from producer Nottz, who helped write the song along with Royce. Upon the release of" Merry Go Round", the song received generally positive reviews from music critics, who praised its ambitious nature and production.

### 4a11106f_N2_remove_gold

- 问题：Who was born earlier, Marjatta Raita or Bruce Coulter?
- 被删除文档：`chunk-e72f625e47b3e0def895038f6f7ee5b7`；候补：`chunk-ab4765f61246f396791af50edd3ae030`。
- 第1名 `chunk-b29f5d263035c8efa19c4dfb6c9ed3c7` SHA256 `88bf5d1b196f08cb8278ed7bcc8af9604c5d200b41d7487321e9b54a892fb8e6`：

Bruce Coulter
Bruce Coulter( November 19, 1927 – June 5, 2018) was a Canadian football player and coach. He played ten seasons for the Montreal Alouettes, winning the Grey Cup in 1949. He then went on to coach 29 seasons for the Bishop's Gaiters. He was inducted into the Canadian Football Hall of Fame in 1997.

- 第2名 `chunk-ab4765f61246f396791af50edd3ae030` SHA256 `10bfc420885a83fac75c2a6b026223eb30fa9a390f900b28434a3708e7ae8fb3`：

John Edward Bruce
John Edward Bruce, also known as Bruce Grit or J. E. Bruce- Grit( February 22, 1856 – August 7, 1924), was an American journalist, historian, writer, orator, civil rights activist and Pan-African nationalist. He was born a slave in Maryland; as an adult, he founded numerous newspapers along the East Coast, as well as co-founding( with Arthur Alfonso Schomburg) the Negro Society for Historical Research in New York.

- 第3名 `chunk-ffaf981347df85835ace71975556ff19` SHA256 `10cdc7fc02d68a8396e467c4dfb6d44d0e0182ff47b8f660beb6d378f598c16c`：

Marjatta Raita
Marjatta Raita( 17 February 1944, Pori – 27 September 2007) was a Finnish actress, who was best known for her role as Elisabeth Turhapuro in the Uuno Turhapuro movies directed by Spede Pasanen.

- 第4名 `chunk-3289c6a2f1c0a37b2a014895d8366aaa` SHA256 `4f790125c34ee606e9e03c49c62b0ff1b8b2837f2a2e0c8a3f75343347406718`：

Aarno Sulkanen
Aarno Sulkanen( born 1 April 1940) is a Finnish actor. He has appeared in more than 70 films and television shows since 1968. He was married to Finnish actress Marjatta Raita.

- 第5名 `chunk-6ab569e7e853031b9d4993f6dca05caa` SHA256 `d254c19431160c86724c5ab84a69824bd3f6959f132dc02ce432b0d2276ca174`：

Raisa Orlova
Raisa Davydovna Orlova-Kopeleva( 23 July 1918, Moscow – 31 May 1989, Cologne) was a Russian writer and American studies scholar. She was the second wife of Lev Kopelev.

