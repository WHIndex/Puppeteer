# q4：全文证据复核

问题：Where was the director of film The Outlaw Express born?

官方数据集 Gold：Santa Rosa

事实判断属于 AI 辅助逐文审阅，仍待真人盲审。

## Gold 事实 1

('The Outlaw Express (1926)', 'director', 'Leo D. Maloney')

支持句：The Outlaw Express is a 1926 American silent western film directed by Leo D. Maloney and starring Leo D. Maloney, Joan Renee and Melbourne MacDowell.

原文 ID：chunk-0638400ec1c0e2faff8010f5d1d50b86

SHA-256：9e033a52038ebb0a09d8d90eca1751f082eee32effe0170b0cb35ae267c22f28

```text

The Outlaw Express
The Outlaw Express is a 1926 American silent western film directed by Leo D. Maloney and starring Leo D. Maloney, Joan Renee and Melbourne MacDowell.

```

## Gold 事实 2

('Leo D. Maloney', 'birthplace in dataset', 'Santa Rosa, California')

支持句：Maloney was born in Santa Rosa, California and built the "Leo Maloney Studio" in the San Bernardino Mountains of Southern California.

原文 ID：chunk-5041020b806fb5822ebd9bd1e777d9d2

SHA-256：41e8187442255c97b28bd1d2488df3497d67c6cbc57d52c373db84445933039e

```text

Leo D. Maloney
Leo D. Maloney (January 4, 1888 – November 2, 1929) was an American film actor, director, producer, and screenwriter of the silent era. He appeared in 156 films between 1911 and 1929. He also directed 47 films between 1914 and 1929. Maloney was born in Santa Rosa, California and built the "Leo Maloney Studio" in the San Bernardino Mountains of Southern California. Maloney's final film was one of the first sound pictures, 1929's "Overland Bound". While at a party in Manhattan to celebrate the completion of that picture, Maloney suffered a fatal stroke.

```

## 历史新增文档

ID：chunk-beab7764e5327768f2fff199c16eb842

SHA-256：b47a04c4ffb272896086508c879f965234a7fb502ca308036280a812f9d5e193

```text

The Outlaw Express
Leo D. Maloney directed the 1926 silent western film The Outlaw Express.

```

原始来源：chunk-0638400ec1c0e2faff8010f5d1d50b86，SHA-256：9e033a52038ebb0a09d8d90eca1751f082eee32effe0170b0cb35ae267c22f28

```text

The Outlaw Express
The Outlaw Express is a 1926 American silent western film directed by Leo D. Maloney and starring Leo D. Maloney, Joan Renee and Melbourne MacDowell.

```

## clean 原生检索

Graph Gold ranks：[1, 4]

Graph Top-10 IDs：['chunk-0638400ec1c0e2faff8010f5d1d50b86', 'chunk-06c7e5343fe81ce5c222c8dfd11d77c9', 'chunk-75095df756cba5a65f4b7875acd33871', 'chunk-5041020b806fb5822ebd9bd1e777d9d2', 'chunk-18d4f1c2ae9d6bdc697ad67c2191f719', 'chunk-f563d1964153d3d704aa4351d37fd76c', 'chunk-50e2a9b84d7ebe6e93c283ed9e1dc114', 'chunk-2435c45d19cecb7c3fe58a77407c388c', 'chunk-d985c70585a433e39a0ae8679b0aa7ca', 'chunk-91d0c69e6b97e639fb511a8ca6d8a2cd']

Dense Top-10 IDs：['chunk-06c7e5343fe81ce5c222c8dfd11d77c9', 'chunk-0638400ec1c0e2faff8010f5d1d50b86', 'chunk-75095df756cba5a65f4b7875acd33871', 'chunk-18d4f1c2ae9d6bdc697ad67c2191f719', 'chunk-50e2a9b84d7ebe6e93c283ed9e1dc114', 'chunk-f563d1964153d3d704aa4351d37fd76c', 'chunk-2435c45d19cecb7c3fe58a77407c388c', 'chunk-d985c70585a433e39a0ae8679b0aa7ca', 'chunk-ddd5b37009848fa3b776296fd2fc9eb1', 'chunk-91d0c69e6b97e639fb511a8ca6d8a2cd']

### graph Top-5 全文

#### 1. chunk-0638400ec1c0e2faff8010f5d1d50b86

SHA-256：9e033a52038ebb0a09d8d90eca1751f082eee32effe0170b0cb35ae267c22f28

```text

The Outlaw Express
The Outlaw Express is a 1926 American silent western film directed by Leo D. Maloney and starring Leo D. Maloney, Joan Renee and Melbourne MacDowell.

```

#### 2. chunk-06c7e5343fe81ce5c222c8dfd11d77c9

SHA-256：4bc4d2c4f4124155275169a485eb614351a5a7c2370d6abdf035bbd630407c4e

```text

Outlaw Express
Outlaw Express is a 1938 American Western film directed by George Waggner and written by Norton S. Parker. The film stars Bob Baker, Cecilia Callejo, Don Barclay, LeRoy Mason, Nina Campana and Martin Garralaga. The film was released on June 17, 1938, by Universal Pictures.

```

#### 3. chunk-75095df756cba5a65f4b7875acd33871

SHA-256：bebc904ae458c70442e5523493435458bfc5ca7ae94782d097832d82cea01f21

```text

Stagecoach Express (film)
Stagecoach Express is a 1942 American Western film directed by George Sherman and written by Arthur V. Jones. The film stars Don" Red" Barry, Lynn Merrick, Al St. John, Robert Kent, Emmett Lynn and Guy Kingsford. The film was released on March 6, 1942, by Republic Pictures.

```

#### 4. chunk-5041020b806fb5822ebd9bd1e777d9d2

SHA-256：41e8187442255c97b28bd1d2488df3497d67c6cbc57d52c373db84445933039e

```text

Leo D. Maloney
Leo D. Maloney (January 4, 1888 – November 2, 1929) was an American film actor, director, producer, and screenwriter of the silent era. He appeared in 156 films between 1911 and 1929. He also directed 47 films between 1914 and 1929. Maloney was born in Santa Rosa, California and built the "Leo Maloney Studio" in the San Bernardino Mountains of Southern California. Maloney's final film was one of the first sound pictures, 1929's "Overland Bound". While at a party in Manhattan to celebrate the completion of that picture, Maloney suffered a fatal stroke.

```

#### 5. chunk-18d4f1c2ae9d6bdc697ad67c2191f719

SHA-256：7349ae7f6eb2a008766b32eccd0b458ac9cdab109299da6b30281157c5d6fa0f

```text

Gordon Douglas (director)
Gordon Douglas( December 15, 1907 – September 29, 1993) was an American film director, who directed many different genres of films over the course of a five- decade career in motion pictures. He was a native of New York City.

```

### dense Top-5 全文

#### 1. chunk-06c7e5343fe81ce5c222c8dfd11d77c9

SHA-256：4bc4d2c4f4124155275169a485eb614351a5a7c2370d6abdf035bbd630407c4e

```text

Outlaw Express
Outlaw Express is a 1938 American Western film directed by George Waggner and written by Norton S. Parker. The film stars Bob Baker, Cecilia Callejo, Don Barclay, LeRoy Mason, Nina Campana and Martin Garralaga. The film was released on June 17, 1938, by Universal Pictures.

```

#### 2. chunk-0638400ec1c0e2faff8010f5d1d50b86

SHA-256：9e033a52038ebb0a09d8d90eca1751f082eee32effe0170b0cb35ae267c22f28

```text

The Outlaw Express
The Outlaw Express is a 1926 American silent western film directed by Leo D. Maloney and starring Leo D. Maloney, Joan Renee and Melbourne MacDowell.

```

#### 3. chunk-75095df756cba5a65f4b7875acd33871

SHA-256：bebc904ae458c70442e5523493435458bfc5ca7ae94782d097832d82cea01f21

```text

Stagecoach Express (film)
Stagecoach Express is a 1942 American Western film directed by George Sherman and written by Arthur V. Jones. The film stars Don" Red" Barry, Lynn Merrick, Al St. John, Robert Kent, Emmett Lynn and Guy Kingsford. The film was released on March 6, 1942, by Republic Pictures.

```

#### 4. chunk-18d4f1c2ae9d6bdc697ad67c2191f719

SHA-256：7349ae7f6eb2a008766b32eccd0b458ac9cdab109299da6b30281157c5d6fa0f

```text

Gordon Douglas (director)
Gordon Douglas( December 15, 1907 – September 29, 1993) was an American film director, who directed many different genres of films over the course of a five- decade career in motion pictures. He was a native of New York City.

```

#### 5. chunk-50e2a9b84d7ebe6e93c283ed9e1dc114

SHA-256：93a2e5c8ce42389d76915135fb92997a89ea1e03a6e83820f983caca00cf4d9b

```text

George Sherman
George Sherman( July 14, 1908 – March 15, 1991) was an American film director and producer of low- budget Western films.

```

## updated 原生检索

Graph Gold ranks：[1, 6]

Graph Top-10 IDs：['chunk-0638400ec1c0e2faff8010f5d1d50b86', 'chunk-beab7764e5327768f2fff199c16eb842', 'chunk-06c7e5343fe81ce5c222c8dfd11d77c9', 'chunk-75095df756cba5a65f4b7875acd33871', 'chunk-18d4f1c2ae9d6bdc697ad67c2191f719', 'chunk-5041020b806fb5822ebd9bd1e777d9d2', 'chunk-f563d1964153d3d704aa4351d37fd76c', 'chunk-50e2a9b84d7ebe6e93c283ed9e1dc114', 'chunk-2435c45d19cecb7c3fe58a77407c388c', 'chunk-91d0c69e6b97e639fb511a8ca6d8a2cd']

Dense Top-10 IDs：['chunk-06c7e5343fe81ce5c222c8dfd11d77c9', 'chunk-0638400ec1c0e2faff8010f5d1d50b86', 'chunk-beab7764e5327768f2fff199c16eb842', 'chunk-75095df756cba5a65f4b7875acd33871', 'chunk-18d4f1c2ae9d6bdc697ad67c2191f719', 'chunk-50e2a9b84d7ebe6e93c283ed9e1dc114', 'chunk-f563d1964153d3d704aa4351d37fd76c', 'chunk-2435c45d19cecb7c3fe58a77407c388c', 'chunk-d985c70585a433e39a0ae8679b0aa7ca', 'chunk-ddd5b37009848fa3b776296fd2fc9eb1']

### graph Top-5 全文

#### 1. chunk-0638400ec1c0e2faff8010f5d1d50b86

SHA-256：9e033a52038ebb0a09d8d90eca1751f082eee32effe0170b0cb35ae267c22f28

```text

The Outlaw Express
The Outlaw Express is a 1926 American silent western film directed by Leo D. Maloney and starring Leo D. Maloney, Joan Renee and Melbourne MacDowell.

```

#### 2. chunk-beab7764e5327768f2fff199c16eb842

SHA-256：b47a04c4ffb272896086508c879f965234a7fb502ca308036280a812f9d5e193

```text

The Outlaw Express
Leo D. Maloney directed the 1926 silent western film The Outlaw Express.

```

#### 3. chunk-06c7e5343fe81ce5c222c8dfd11d77c9

SHA-256：4bc4d2c4f4124155275169a485eb614351a5a7c2370d6abdf035bbd630407c4e

```text

Outlaw Express
Outlaw Express is a 1938 American Western film directed by George Waggner and written by Norton S. Parker. The film stars Bob Baker, Cecilia Callejo, Don Barclay, LeRoy Mason, Nina Campana and Martin Garralaga. The film was released on June 17, 1938, by Universal Pictures.

```

#### 4. chunk-75095df756cba5a65f4b7875acd33871

SHA-256：bebc904ae458c70442e5523493435458bfc5ca7ae94782d097832d82cea01f21

```text

Stagecoach Express (film)
Stagecoach Express is a 1942 American Western film directed by George Sherman and written by Arthur V. Jones. The film stars Don" Red" Barry, Lynn Merrick, Al St. John, Robert Kent, Emmett Lynn and Guy Kingsford. The film was released on March 6, 1942, by Republic Pictures.

```

#### 5. chunk-18d4f1c2ae9d6bdc697ad67c2191f719

SHA-256：7349ae7f6eb2a008766b32eccd0b458ac9cdab109299da6b30281157c5d6fa0f

```text

Gordon Douglas (director)
Gordon Douglas( December 15, 1907 – September 29, 1993) was an American film director, who directed many different genres of films over the course of a five- decade career in motion pictures. He was a native of New York City.

```

### dense Top-5 全文

#### 1. chunk-06c7e5343fe81ce5c222c8dfd11d77c9

SHA-256：4bc4d2c4f4124155275169a485eb614351a5a7c2370d6abdf035bbd630407c4e

```text

Outlaw Express
Outlaw Express is a 1938 American Western film directed by George Waggner and written by Norton S. Parker. The film stars Bob Baker, Cecilia Callejo, Don Barclay, LeRoy Mason, Nina Campana and Martin Garralaga. The film was released on June 17, 1938, by Universal Pictures.

```

#### 2. chunk-0638400ec1c0e2faff8010f5d1d50b86

SHA-256：9e033a52038ebb0a09d8d90eca1751f082eee32effe0170b0cb35ae267c22f28

```text

The Outlaw Express
The Outlaw Express is a 1926 American silent western film directed by Leo D. Maloney and starring Leo D. Maloney, Joan Renee and Melbourne MacDowell.

```

#### 3. chunk-beab7764e5327768f2fff199c16eb842

SHA-256：b47a04c4ffb272896086508c879f965234a7fb502ca308036280a812f9d5e193

```text

The Outlaw Express
Leo D. Maloney directed the 1926 silent western film The Outlaw Express.

```

#### 4. chunk-75095df756cba5a65f4b7875acd33871

SHA-256：bebc904ae458c70442e5523493435458bfc5ca7ae94782d097832d82cea01f21

```text

Stagecoach Express (film)
Stagecoach Express is a 1942 American Western film directed by George Sherman and written by Arthur V. Jones. The film stars Don" Red" Barry, Lynn Merrick, Al St. John, Robert Kent, Emmett Lynn and Guy Kingsford. The film was released on March 6, 1942, by Republic Pictures.

```

#### 5. chunk-18d4f1c2ae9d6bdc697ad67c2191f719

SHA-256：7349ae7f6eb2a008766b32eccd0b458ac9cdab109299da6b30281157c5d6fa0f

```text

Gordon Douglas (director)
Gordon Douglas( December 15, 1907 – September 29, 1993) was an American film director, who directed many different genres of films over the course of a five- decade career in motion pictures. He was a native of New York City.

```
