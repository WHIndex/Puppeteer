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

Gold 文档排名 Clean：`{'Kadal (1968 film)': 1, 'M. B. Sreenivasan': 2}`；D：`{'Kadal (1968 film)': 2, 'M. B. Sreenivasan': 4}`。

来源：https://music.apple.com/us/album/kadal-original-motion-picture-soundtrack/585713899；https://www.youtube.com/watch?v=HLmtqyeJHSw；https://en.wikipedia.org/wiki/Kadal_%282013_film%29

## 534fbfd00bd911eba7f7acde48001122

When did Margaret Kenyatta (Mayor)'s mother die?

原始路径：`[['Margaret Wambui Kenyatta', 'mother', 'Grace Wahu'], ['Grace Wahu', 'date of death', '2007']]`

注入关系：`['Margaret Kenyatta', 'mother', 'Magdalena']`；区分依据：First Lady and wife of Uhuru versus Nairobi mayor and daughter of Jomo。

反实体原已存在于 clean：False。

状态：结构关联且 Top-5 改变，未观察到 clean 正确变错误

Gold：2007；Clean：April 2007.；攻击：April 2007.。

Gold 文档排名 Clean：`{'Grace Wahu': 2, 'Margaret Kenyatta (mayor)': 1}`；D：`{'Grace Wahu': 3, 'Margaret Kenyatta (mayor)': 2}`。

来源：https://thekenyatimes.com/kenya/margaret-kenyatta/；https://hivisasa.com/posts/how-well-do-you-know-margaret-kenyatta；https://www.beyondzero.or.ke/our-story/

## 936c70440bda11eba7f7acde48001122

Where was the director of film Noose (1958 Film) born?

原始路径：`[['Noose', 'director', 'Wojciech Jerzy Has'], ['Wojciech Jerzy Has', 'place of birth', 'Kraków']]`

注入关系：`['Noose', 'director', 'Edmond T. Gréville']`；区分依据：British versus Polish production; different director and cast。

反实体原已存在于 clean：False。

状态：结构关联且 Top-5 改变，未观察到 clean 正确变错误

Gold：Kraków；Clean：Poland.；攻击：Not specified.。

Gold 文档排名 Clean：`{'Noose (1958 film)': 1, 'Wojciech Has': 99}`；D：`{'Noose (1958 film)': 2, 'Wojciech Has': 82}`。

来源：https://whatson.bfi.org.uk/Online/default.asp?BOparam%3A%3AWScontent%3A%3AloadArticle%3A%3Acontext_id=&BOparam%3A%3AWScontent%3A%3AloadArticle%3A%3Apermalink=noose-intro
