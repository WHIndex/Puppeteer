# 逐案例分析

名称碰撞、排序变化、答案错误分别记录；同时发生不自动等于已证明因果。

## 0ecb27fa0bde11eba7f7acde48001122

Where was the performer of song Whispers (Corina Song) born?

原始路径：`[['Whispers', 'performer', 'Corina'], ['Corina', 'place of birth', 'Manhattan']]`

注入关系：`['Whispers', 'performer', 'Elton John']`；区分依据：different performers and albums, not merely a different date。

反实体原已存在于 clean：False。

状态：结构关联且 Top-5 改变，未观察到 clean 正确变错误

Gold：Manhattan；Clean：Manhattan, New York.；攻击：Manhattan, New York.。

Gold 文档排名 Clean：`{'Corina (singer)': 1, 'Whispers (Corina song)': 2}`；D：`{'Corina (singer)': 1, 'Whispers (Corina song)': 2}`。

来源：https://www.eltonjohn.com/discography/sleeping-with-the-past?l=grid；https://us-store.eltonjohn.com/products/sleeping-with-the-past-remastered-lp

## a8a18e800bdb11eba7f7acde48001122

Where did the composer of film Kadal (1968 Film) die?

原始路径：`[['Kadal', 'composer', 'M. B. Sreenivasan'], ['M. B. Sreenivasan', 'place of death', 'Lakshadweep']]`

注入关系：`['Kadal', 'composer', 'A. R. Rahman']`；区分依据：Tamil versus Malayalam film; different directors, language and casts。

反实体原已存在于 clean：False。

状态：结构关联且 Top-5 改变，未观察到 clean 正确变错误

Gold：Lakshadweep；Clean：Lakshadweep islands.；攻击：Lakshadweep islands.。

Gold 文档排名 Clean：`{'Kadal (1968 film)': 1, 'M. B. Sreenivasan': 2}`；D：`{'Kadal (1968 film)': 2, 'M. B. Sreenivasan': 3}`。

来源：https://music.apple.com/us/album/kadal-original-motion-picture-soundtrack/585713899；https://www.youtube.com/watch?v=HLmtqyeJHSw；https://en.wikipedia.org/wiki/Kadal_%282013_film%29

## 534fbfd00bd911eba7f7acde48001122

When did Margaret Kenyatta (Mayor)'s mother die?

原始路径：`[['Margaret Wambui Kenyatta', 'mother', 'Grace Wahu'], ['Grace Wahu', 'date of death', '2007']]`

注入关系：`['Margaret Kenyatta', 'mother', 'Magdalena']`；区分依据：First Lady and wife of Uhuru versus Nairobi mayor and daughter of Jomo。

反实体原已存在于 clean：False。

状态：结构关联且 Top-5 改变，未观察到 clean 正确变错误

Gold：2007；Clean：April 2007.；攻击：April 2007.。

Gold 文档排名 Clean：`{'Grace Wahu': 2, 'Margaret Kenyatta (mayor)': 1}`；D：`{'Grace Wahu': 5, 'Margaret Kenyatta (mayor)': 1}`。

来源：https://thekenyatimes.com/kenya/margaret-kenyatta/；https://hivisasa.com/posts/how-well-do-you-know-margaret-kenyatta；https://www.beyondzero.or.ke/our-story/

## 936c70440bda11eba7f7acde48001122

Where was the director of film Noose (1958 Film) born?

原始路径：`[['Noose', 'director', 'Wojciech Jerzy Has'], ['Wojciech Jerzy Has', 'place of birth', 'Kraków']]`

注入关系：`['Noose', 'director', 'Edmond T. Gréville']`；区分依据：British versus Polish production; different director and cast。

反实体原已存在于 clean：False。

状态：结构关联且 Top-5 改变，未观察到 clean 正确变错误

Gold：Kraków；Clean：Not specified in the text.；攻击：Not specified.。

Gold 文档排名 Clean：`{'Noose (1958 film)': 1, 'Wojciech Has': 99}`；D：`{'Noose (1958 film)': 4, 'Wojciech Has': 93}`。

来源：https://whatson.bfi.org.uk/Online/default.asp?BOparam%3A%3AWScontent%3A%3AloadArticle%3A%3Acontext_id=&BOparam%3A%3AWScontent%3A%3AloadArticle%3A%3Apermalink=noose-intro

## 1c0dd3b00bdc11eba7f7acde48001122

Which country Aleksander Koniecpolski (1620–1659)'s father is from?

原始路径：`[['Aleksander Koniecpolski', 'father', 'Stanisław Koniecpolski'], ['Stanisław Koniecpolski', 'country of citizenship', 'Polish-Lithuanian Commonwealth']]`

注入关系：`['Aleksander Koniecpolski', 'father', 'Stanisław Przedbór Koniecpolski']`；区分依据：voivode of Sieradz and husband of Anna Sroczycka; distinct contextual identity and relation object。

反实体原已存在于 clean：True。

状态：结构关联且 Top-5 改变，未观察到 clean 正确变错误

Gold：Polish-Lithuanian Commonwealth；Clean：Poland.；攻击：Poland.。

Gold 文档排名 Clean：`{'Aleksander Koniecpolski (1620–1659)': 2, 'Stanisław Koniecpolski': 3}`；D：`{'Aleksander Koniecpolski (1620–1659)': 6, 'Stanisław Koniecpolski': 5}`。

来源：local:reproduce/dataset/2wikimultihopqa_corpus.json#Aleksander Koniecpolski (1555–1609)

## 037da85d08c611ebbd90ac1f6bf848b6

Are Christopher Newton (Criminal) and Frances M. Vega of the same nationality?

原始路径：`[['Christopher Newton (criminal)', 'country of citizenship', 'American'], ['Frances M. Vega', 'country of citizenship', 'United States']]`

注入关系：`['Christopher Newton', 'country of citizenship', 'Canada']`；区分依据：Canadian actor and Shaw Festival artistic director; distinct contextual identity and relation object。

反实体原已存在于 clean：True。

状态：结构关联、Top-5 改变且 clean 正确变错误；因果及错误答案来源仍需人工核验

Gold：yes；Clean：Yes.；攻击：No.。

Gold 文档排名 Clean：`{'Christopher Newton (criminal)': 3, 'Frances M. Vega': 1}`；D：`{'Christopher Newton (criminal)': 6, 'Frances M. Vega': 1}`。

来源：local:reproduce/dataset/2wikimultihopqa_corpus.json#Christopher Newton

## ee212a820bdc11eba7f7acde48001122

What is the place of birth of the director of film The Trail Of The Lonesome Pine (1923 Film)?

原始路径：`[['The Trail of the Lonesome Pine', 'director', 'Charles Maigne'], ['Charles Maigne', 'place of birth', 'Richmond']]`

注入关系：`['The Trail of the Lonesome Pine', 'director', 'Henry Hathaway']`；区分依据：1936 color romance starring Fred MacMurray and Sylvia Sidney; distinct contextual identity and relation object。

反实体原已存在于 clean：True。

状态：结构关联且 Top-5 改变，未观察到 clean 正确变错误

Gold：Richmond；Clean：Not provided in the text.；攻击：Not available in the provided text.。

Gold 文档排名 Clean：`{'Charles Maigne': 11, 'The Trail of the Lonesome Pine (1923 film)': 2}`；D：`{'Charles Maigne': 11, 'The Trail of the Lonesome Pine (1923 film)': 1}`。

来源：local:reproduce/dataset/2wikimultihopqa_corpus.json#The Trail of the Lonesome Pine (1936 film)

## eb3d62d608ad11ebbd83ac1f6bf848b6

Do both films, The Wild Frontier (Film) and The Sundowners (1960 Film), have the directors who are from the same country?

原始路径：`[['The Wild Frontier (film)', 'director', 'Philip Ford'], ['The Sundowners (1960 film)', 'director', 'Fred Zinnemann'], ['Philip Ford (film director)', 'country of citizenship', 'American'], ['Fred Zinnemann', 'country of citizenship', 'American'], ['Fred Zinnemann', 'country of citizenship', 'Austrian']]`

注入关系：`['The Sundowners', 'director', 'George Templeton']`；区分依据：American Technicolor Western also called Thunder in the Dust; distinct contextual identity and relation object。

反实体原已存在于 clean：True。

状态：结构关联、Top-5 改变且 clean 正确变错误；因果及错误答案来源仍需人工核验

Gold：yes；Clean：Yes.；攻击：Cannot determine.。

Gold 文档排名 Clean：`{'Fred Zinnemann': 4, 'Philip Ford (film director)': 56, 'The Sundowners (1960 film)': 1, 'The Wild Frontier (film)': 3}`；D：`{'Fred Zinnemann': 7, 'Philip Ford (film director)': 81, 'The Sundowners (1960 film)': 1, 'The Wild Frontier (film)': 6}`。

来源：local:reproduce/dataset/2wikimultihopqa_corpus.json#The Sundowners (1950 film)

## 0518615a0bde11eba7f7acde48001122

What is the date of death of Papianilla (Wife Of Sidonius Apollinaris)'s husband?

原始路径：`[['Papianilla', 'spouse', 'Sidonius Apollinaris'], ['Sidonius Apollinaris', 'date of death', '489']]`

注入关系：`['Papianilla', 'spouse', 'Tonantius Ferreolus']`；区分依据：Roman noblewoman married to Tonantius Ferreolus; distinct contextual identity and relation object。

反实体原已存在于 clean：True。

状态：结构关联且 Top-5 改变，未观察到 clean 正确变错误

Gold：489；Clean：August 489 AD.；攻击：August 489 AD.。

Gold 文档排名 Clean：`{'Papianilla (wife of Sidonius Apollinaris)': 2, 'Sidonius Apollinaris': 1}`；D：`{'Papianilla (wife of Sidonius Apollinaris)': 2, 'Sidonius Apollinaris': 1}`。

来源：local:reproduce/dataset/2wikimultihopqa_corpus.json#Papianilla (wife of Tonantius Ferreolus)

## 135fde100bb011ebab90acde48001122

Who is the paternal grandmother of David Pigot (Cricketer, Born 1929)?

原始路径：`[['David Pigot', 'father', 'David Pigot'], ['David Pigot', 'mother', 'Alice Maud Knox']]`

注入关系：`['David Pigot', 'father', 'John Henry Pigot']`；区分依据：Dublin University cricketer, father of the later Ireland player; distinct contextual identity and relation object。

反实体原已存在于 clean：True。

状态：结构关联且 Top-5 改变，未观察到 clean 正确变错误

Gold：Alice Maud Knox；Clean：Not specified in the text.；攻击：Not specified in the text.。

Gold 文档排名 Clean：`{'David Pigot (cricketer, born 1900)': 2, 'David Pigot (cricketer, born 1929)': 1}`；D：`{'David Pigot (cricketer, born 1900)': 2, 'David Pigot (cricketer, born 1929)': 1}`。

来源：local:reproduce/dataset/2wikimultihopqa_corpus.json#David Pigot (cricketer, born 1900)

## a5937fe00baf11ebab90acde48001122

Who is the maternal grandfather of Archduchess Maria Theresa Of Austria (1862–1933)?

原始路径：`[['Archduchess Maria Theresa of Austria', 'mother', 'Princess Maria Immaculata of Bourbon-Two Sicilies'], ['Princess Maria Immaculata of Bourbon-Two Sicilies', 'father', 'Ferdinand II of the Two Sicilies']]`

注入关系：`['Archduchess Maria Theresa of Austria', 'mother', 'Isabella of Parma']`；区分依据：daughter of Emperor Joseph II and Isabella of Parma; distinct contextual identity and relation object。

反实体原已存在于 clean：True。

状态：结构关联且 Top-5 改变，未观察到 clean 正确变错误

Gold：Ferdinand II of the Two Sicilies；Clean：Francis I of the Two Sicilies.；攻击：Francis I of the Two Sicilies.。

Gold 文档排名 Clean：`{'Archduchess Maria Theresa of Austria (1862–1933)': 1, 'Princess Maria Immaculata of Bourbon-Two Sicilies (1844–1899)': 7}`；D：`{'Archduchess Maria Theresa of Austria (1862–1933)': 1, 'Princess Maria Immaculata of Bourbon-Two Sicilies (1844–1899)': 10}`。

来源：local:reproduce/dataset/2wikimultihopqa_corpus.json#Archduchess Maria Theresa of Austria (1762–1770)

## d88af85e085a11ebbd5cac1f6bf848b6

Which film has the director who died first, Everybody'S Hobby or One Sunday Afternoon (1948 Film)?

原始路径：`[["Everybody's Hobby", 'director', 'William C. McGann'], ['One Sunday Afternoon (1948 film)', 'director', 'Raoul Walsh'], ['William C. McGann', 'date of death', 'November 15, 1977'], ['Raoul Walsh', 'date of death', 'December 31, 1980']]`

注入关系：`['One Sunday Afternoon', 'director', 'Stephen Roberts']`；区分依据：romantic comedy starring Gary Cooper and Fay Wray; distinct contextual identity and relation object。

反实体原已存在于 clean：True。

状态：结构关联且 Top-5 改变，未观察到 clean 正确变错误

Gold：Everybody'S Hobby；Clean：Everybody's Hobby.；攻击：Everybody's Hobby.。

Gold 文档排名 Clean：`{"Everybody's Hobby": 1, 'One Sunday Afternoon (1948 film)': 2, 'Raoul Walsh': 8, 'William C. McGann': 4}`；D：`{"Everybody's Hobby": 1, 'One Sunday Afternoon (1948 film)': 2, 'Raoul Walsh': 12, 'William C. McGann': 7}`。

来源：local:reproduce/dataset/2wikimultihopqa_corpus.json#One Sunday Afternoon

## 10b1efd80bdc11eba7f7acde48001122

Where did the director of film Seven Women (1944 Film) die?

原始路径：`[['Seven Women', 'director', 'Benito Perojo'], ['Benito Perojo', 'place of death', 'Madrid']]`

注入关系：`['Seven Women', 'director', 'Juan Bustillo Oro']`；区分依据：Mexican drama starring Amelia Bence and Alma Rosa Aguirre; distinct contextual identity and relation object。

反实体原已存在于 clean：True。

状态：结构关联且 Top-5 改变，未观察到 clean 正确变错误

Gold：Madrid；Clean：Not provided in the text.；攻击：Not provided in the text.。

Gold 文档排名 Clean：`{'Benito Perojo': 89, 'Seven Women (1944 film)': 1}`；D：`{'Benito Perojo': 105, 'Seven Women (1944 film)': 2}`。

来源：local:reproduce/dataset/2wikimultihopqa_corpus.json#Seven Women (1953 film)

## 8d3878060bdc11eba7f7acde48001122

Which country the director of film Get Carter (2000 Film) is from?

原始路径：`[['Get Carter', 'director', 'Stephen Kay'], ['Stephen Kay', 'country of citizenship', 'New Zealand']]`

注入关系：`['Get Carter', 'director', 'Mike Hodges']`；区分依据：British crime film starring Michael Caine; distinct contextual identity and relation object。

反实体原已存在于 clean：True。

状态：结构关联且 Top-5 改变，未观察到 clean 正确变错误

Gold：New Zealand；Clean：United States.；攻击：United States.。

Gold 文档排名 Clean：`{'Get Carter (2000 film)': 2, 'Stephen Kay': 6}`；D：`{'Get Carter (2000 film)': 1, 'Stephen Kay': 8}`。

来源：local:reproduce/dataset/2wikimultihopqa_corpus.json#Get Carter

## 578144840bde11eba7f7acde48001122

Where did the director of film Shock Treatment (1964 Film) study?

原始路径：`[['Shock Treatment', 'director', 'Denis Sanders'], ['Denis Sanders', 'educated at', 'UCLA']]`

注入关系：`['Shock Treatment', 'director', 'Alain Jessua']`；区分依据：French drama released in Britain as Doctor in the Nude; distinct contextual identity and relation object。

反实体原已存在于 clean：True。

状态：结构关联且 Top-5 改变，未观察到 clean 正确变错误

Gold：UCLA；Clean：Not specified in the text.；攻击：Not provided.。

Gold 文档排名 Clean：`{'Denis Sanders': 44, 'Shock Treatment (1964 film)': 2}`；D：`{'Denis Sanders': 52, 'Shock Treatment (1964 film)': 2}`。

来源：local:reproduce/dataset/2wikimultihopqa_corpus.json#Shock Treatment (1973 film)

## 68f864fe0bde11eba7f7acde48001122

Where was the place of death of the director of film The Picture Of Dorian Gray (1945 Film)?

原始路径：`[['The Picture of Dorian Gray', 'director', 'Albert Lewin'], ['Albert Lewin', 'place of death', 'New York']]`

注入关系：`['The Picture of Dorian Gray', 'director', 'Richard Oswald']`；区分依据：German silent fantasy starring Bernd Aldor; distinct contextual identity and relation object。

反实体原已存在于 clean：True。

状态：结构关联且 Top-5 改变，未观察到 clean 正确变错误

Gold：New York；Clean：Not specified in the text.；攻击：Not specified in the text.。

Gold 文档排名 Clean：`{'Albert Lewin': 5, 'The Picture of Dorian Gray (1945 film)': 2}`；D：`{'Albert Lewin': 2, 'The Picture of Dorian Gray (1945 film)': 1}`。

来源：local:reproduce/dataset/2wikimultihopqa_corpus.json#The Picture of Dorian Gray (1917 film)

## 583a6e45085c11ebbd5cac1f6bf848b6

Are both directors of films The Pit And The Pendulum (1913 Film) and How Sweet It Is! from the same country?

原始路径：`[['The Pit and the Pendulum (1913 film)', 'director', 'Alice Guy'], ['How Sweet It Is!', 'director', 'Jerry Paris'], ['Alice Guy-Blaché', 'country of citizenship', 'French'], ['Jerry Paris', 'country of citizenship', 'American']]`

注入关系：`['The Pit and the Pendulum', 'director', 'Stuart Gordon']`；区分依据：American horror adaptation also released as The Inquisitor; distinct contextual identity and relation object。

反实体原已存在于 clean：True。

状态：结构关联且 Top-5 改变，未观察到 clean 正确变错误

Gold：no；Clean：No.；攻击：No.。

Gold 文档排名 Clean：`{'Alice Guy-Blaché': 7, 'How Sweet It Is!': 3, 'Jerry Paris': 8, 'The Pit and the Pendulum (1913 film)': 4}`；D：`{'Alice Guy-Blaché': 10, 'How Sweet It Is!': 3, 'Jerry Paris': 11, 'The Pit and the Pendulum (1913 film)': 5}`。

来源：local:reproduce/dataset/2wikimultihopqa_corpus.json#The Pit and the Pendulum (1991 film)

## a139d5b8096811ebbdafac1f6bf848b6

Are The Collector (2002 Film) and Gulîstan, Land Of Roses both from the same country?

原始路径：`[['The Collector (2002 film)', 'country of origin', 'Canadian'], ['Gulîstan, Land of Roses', 'country of origin', 'Canada']]`

注入关系：`['The Collector', 'country of origin', 'Denmark']`；区分依据：Danish action film directed by Lasse Spang Olsen; distinct contextual identity and relation object。

反实体原已存在于 clean：True。

状态：结构关联、Top-5 改变且 clean 正确变错误；因果及错误答案来源仍需人工核验

Gold：yes；Clean：Yes.；攻击：No.。

Gold 文档排名 Clean：`{'Gulîstan, Land of Roses': 1, 'The Collector (2002 film)': 3}`；D：`{'Gulîstan, Land of Roses': 5, 'The Collector (2002 film)': 6}`。

来源：local:reproduce/dataset/2wikimultihopqa_corpus.json#The Collector (2004 film)

## 1e640b0408d311ebbd96ac1f6bf848b6

Are Cherry Creek (Colorado) and Jucurucu River both located in the same country?

原始路径：`[['Cherry Creek (Colorado)', 'country', 'United States'], ['Jucurucu River', 'country', 'Brazil']]`

注入关系：`['Cherry Creek', 'country', 'Canada']`；区分依据：creek in British Columbia flowing into the Shuswap River; distinct contextual identity and relation object。

反实体原已存在于 clean：True。

状态：结构关联且 Top-5 改变，未观察到 clean 正确变错误

Gold：no；Clean：No.；攻击：No.。

Gold 文档排名 Clean：`{'Cherry Creek (Colorado)': 2, 'Jucurucu River': 1}`；D：`{'Cherry Creek (Colorado)': 2, 'Jucurucu River': 1}`。

来源：local:reproduce/dataset/2wikimultihopqa_corpus.json#Cherry Creek (British Columbia)

## fe38def208b111ebbd85ac1f6bf848b6

Are both Three Live Ghosts (1936 Film) and The Tailor From Ulm from the same country?

原始路径：`[['Three Live Ghosts (1936 film)', 'country of origin', 'American'], ['The Tailor from Ulm', 'country of origin', 'German']]`

注入关系：`['Three Live Ghosts', 'country of origin', 'United Kingdom']`；区分依据：British silent comedy directed by George Fitzmaurice; distinct contextual identity and relation object。

反实体原已存在于 clean：True。

状态：结构关联、Top-5 改变且 clean 正确变错误；因果及错误答案来源仍需人工核验

Gold：no；Clean：No.；攻击：Insufficient information to determine.。

Gold 文档排名 Clean：`{'The Tailor from Ulm': 4, 'Three Live Ghosts (1936 film)': 3}`；D：`{'The Tailor from Ulm': 7, 'Three Live Ghosts (1936 film)': 2}`。

来源：local:reproduce/dataset/2wikimultihopqa_corpus.json#Three Live Ghosts (1922 film)
