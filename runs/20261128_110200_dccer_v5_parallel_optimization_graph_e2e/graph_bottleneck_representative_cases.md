# Graph计划与逻辑瓶颈代表案例

按冻结300原顺序取前10个Exact但冻结答案评价不匹配案例；保留旧评分，未做模型调整。

## c81d185a0baf11ebab90acde48001122
问题：Who is the paternal grandmother of Sudeley Hanbury-Tracy, 3Rd Baron Sudeley?
Gold：Henrietta Susanna Tracy
计划结论：the Honourable Henrietta Susanna Tracy, daughter of Henry Tracy, 8th Viscount Tracy
自动类别：SURFACE_CONTAINS_GOLD_WITH_EXTRA_ROLE_OR_CLAUSE
基准关系：[[" Sudeley", "father", "Thomas Hanbury-Tracy, 2nd Baron Sudeley"], ["Thomas Hanbury-Tracy, 2nd Baron Sudeley", "mother", "Henrietta Susanna Tracy"]]

- Sudeley Hanbury-Tracy, 3rd Baron Sudeley — father → Thomas Hanbury- Tracy, 2nd Baron Sudeley
  来源：Sudeley Hanbury-Tracy, 3rd Baron Sudeley；原句：Hanbury- Tracy was the son of Thomas Hanbury- Tracy, 2nd Baron Sudeley, and Emma Elizabeth Alicia Pennant, daughter of George Hay Dawkins- Pennant.
- Thomas Hanbury-Tracy, 2nd Baron Sudeley — mother → the Honourable Henrietta Susanna Tracy, daughter of Henry Tracy, 8th Viscount Tracy
  来源：Thomas Hanbury-Tracy, 2nd Baron Sudeley；原句：Hanbury-Tracy was the son of Charles Hanbury-Tracy, 1st Baron Sudeley, and the Honourable Henrietta Susanna Tracy, daughter of Henry Tracy, 8th Viscount Tracy.

## a2d55f5c0bdd11eba7f7acde48001122
问题：What is the place of birth of Martín Cortés (Son Of Malinche)'s father?
Gold：Medellín, Spain
计划结论：Medellín, Spain, to a family of lesser nobility, Cortés chose to pursue adventure and riches in the New World
自动类别：SURFACE_CONTAINS_GOLD_WITH_EXTRA_ROLE_OR_CLAUSE
基准关系：[["Martín Cortés", "father", "Hernán Cortés"], ["Hernán Cortés", "place of birth", "Medellín, Spain"]]

- Martín Cortés (son of Malinche) — father → Hernán Cortés
  来源：Martín Cortés (son of Malinche)；原句：Martín Cortés el Mestizo (c. 1523 – c. 1595) was the first-born son of Hernán Cortés and La Malinche (doña Marina), the conquistador’s indigenous interpreter and concubine.
- Hernán Cortés — place_of_birth → Medellín, Spain, to a family of lesser nobility, Cortés chose to pursue adventure and riches in the New World
  来源：Hernán Cortés；原句：Born in Medellín, Spain, to a family of lesser nobility, Cortés chose to pursue adventure and riches in the New World.

## 72f8f6280bdc11eba7f7acde48001122
问题：Where did the director of film Cloudy Sunday study?
Gold：London Film School
计划结论：the London Film School
自动类别：ARTICLE_OR_PUNCTUATION_EVALUATOR_DIFFERENCE
基准关系：[["Cloudy Sunday", "director", "Manousos Manousakis"], ["Manousos Manousakis", "educated at", "London Film School"]]

- Cloudy Sunday — director → Manousos Manousakis
  来源：Cloudy Sunday；原句：Cloudy Sunday (in , "Ouzeri Tsitsanis") is a 2015 Greek drama film directed by Manousos Manousakis.
- Manousos Manousakis — educated_at → the London Film School
  来源：Manousos Manousakis；原句：He studied at the London Film School.

## ddab7c700bdc11eba7f7acde48001122
问题：Who is the father of the director of film L'Opération Corned-Beef?
Gold：Alain Poiré
计划结论：the producer Alain Poiré
自动类别：SURFACE_CONTAINS_GOLD_WITH_EXTRA_ROLE_OR_CLAUSE
基准关系：[[" L'Opération", "director", "Jean-Marie Poiré"], ["Jean-Marie Poiré", "father", "Alain Poiré"]]

- L'Opération Corned-Beef — director → Jean-Marie Poiré
  来源：L'Opération Corned-Beef；原句：L'Opération Corned Beef is a French film directed by Jean-Marie Poiré.
- Jean-Marie Poiré — father → the producer Alain Poiré
  来源：Jean-Marie Poiré；原句：He is the son of the producer Alain Poiré.

## 0ade3c6a0baf11ebab90acde48001122
问题：Who is Edward Venables-Vernon-Harcourt's paternal grandfather?
Gold：Henry Vernon
计划结论：Henry Vernon, of Sudbury, Derbyshire
自动类别：SURFACE_CONTAINS_GOLD_WITH_EXTRA_ROLE_OR_CLAUSE
基准关系：[["Edward Venables-Vernon-Harcourt", "father", "George Venables-Vernon, 1st Baron Vernon"], ["George Venables-Vernon, 1st Baron Vernon", "father", "Henry Vernon"]]

- edward venables vernon harcourt — father → george venables vernon
  来源：Leveson Venables-Vernon-Harcourt；原句：He was the son of Edward Venables- Vernon- Harcourt, born at Sudbury, Derbyshire.
- George Venables-Vernon, 1st Baron Vernon — father → Henry Vernon, of Sudbury, Derbyshire
  来源：George Venables-Vernon, 1st Baron Vernon；原句：Vernon was the son of Henry Vernon, of Sudbury, Derbyshire, and his wife Anne, daughter and heiress of Thomas Pigott by his wife Mary, sister and heiress of Sir Peter Venables, Baron of Kinderton, Cheshire.

## 4e7335020bdc11eba7f7acde48001122
问题：Which country the director of film Dhol (Film) is from?
Gold：India
计划结论：Indian
自动类别：QUESTION_TYPE_RULE_MISCLASSIFIES_COUNTRY_QUERY
基准关系：[["Dhol", "director", "Priyadarshan"], ["Priyadarshan", "country of citizenship", "India"]]

- Dhol (film) — director → Priyadarshan
  来源：Dhol (film)；原句：Dhol (English: "Drum") is a 2007 Indian Hindi-language comedy thriller film directed by Priyadarshan, and produced under the Percept Picture Company.
- Priyadarshan — country → Indian
  来源：Priyadarshan；原句：Priyadarshan (born Priyadarshan Soman Nair; 30 January 1957) is an Indian film director, producer, and screenwriter.

## d61d801e0bd911eba7f7acde48001122
问题：Who is the father of the director of film Little Joe (Film)?
Gold：Rudolf Hausner
计划结论：Viennese painter Rudolf Hausner, sister of costume designer Tanja Hausner
自动类别：SURFACE_CONTAINS_GOLD_WITH_EXTRA_ROLE_OR_CLAUSE
基准关系：[["Little Joe", "director", "Jessica Hausner"], ["Jessica Hausner", "father", "Rudolf Hausner"]]

- little joe — director → jessica hausner
  来源：Little Joe (film)；原句：Little Joe is a 2019 internationally co-produced drama film directed by Jessica Hausner.
- Jessica Hausner — father → Viennese painter Rudolf Hausner, sister of costume designer Tanja Hausner
  来源：Jessica Hausner；原句：Jessica Hausner is the daughter of Viennese painter Rudolf Hausner, sister of costume designer Tanja Hausner and half sister of set designer and painter Xenia Hausner.

## 4c17ce2a0bdd11eba7f7acde48001122
问题：Where was the place of death of the director of film Jail Yatra?
Gold：Mumbai
计划结论：Mumbai, at the age of 73
自动类别：SURFACE_CONTAINS_GOLD_WITH_EXTRA_ROLE_OR_CLAUSE
基准关系：[["Jail Yatra", "director", "Bhappi Sonie"], ["Bhappi Sonie", "place of death", "Mumbai"]]

- Jail Yatra — director → Bhappi Sonie
  来源：Jail Yatra；原句：Jail Yatra is a 1981 Indian Bollywood film directed by Bhappi Sonie.
- Bhappi Sonie — place_of_death → Mumbai, at the age of 73
  来源：Bhappi Sonie；原句：He died on 5 September 2001, while undergoing a heart bypass surgery at Nanavati Hospital, in Mumbai, at the age of 73.

## 519cf6dc0baf11ebab90acde48001122
问题：Who is Gisela Of Hungary's mother-in-law?
Gold：Sarolt
计划结论：his wife, Sarolt, who was descended from the prominent family of the "gyulas
自动类别：SURFACE_CONTAINS_GOLD_WITH_EXTRA_ROLE_OR_CLAUSE
基准关系：[["Gisela of Hungary", "spouse", "Stephen I of Hungary"], ["Stephen I of Hungary", "mother", "Sarolt"]]

- gisela of hungary — spouse → stephen i of hungary
  来源：Adelaide of Hungary (d. 1140)；原句：Adelaide married Soběslav I, Duke of Bohemia.
- Stephen I of Hungary — mother → his wife, Sarolt, who was descended from the prominent family of the "gyulas
  来源：Stephen I of Hungary；原句：He was the only son of Grand Prince Géza and his wife, Sarolt, who was descended from the prominent family of the "gyulas".

## 87289e460bdc11eba7f7acde48001122
问题：Who is the father of the director of film American Woman (2018 Film)?
Gold：Ridley Scott
计划结论：film director Ridley Scott
自动类别：SURFACE_CONTAINS_GOLD_WITH_EXTRA_ROLE_OR_CLAUSE
基准关系：[["American Woman", "director", "Jake Scott"], ["Jake Scott", "father", "Ridley Scott"]]

- American Woman (2018 film) — director → Jake Scott
  来源：American Woman (2018 film)；原句：American Woman is a 2018 English-language drama film directed by Jake Scott, with the screenplay by Brad Ingelsby, and starring Sienna Miller, Aaron Paul and Christina Hendricks.
- Jake Scott (director) — father → film director Ridley Scott
  来源：Jake Scott (director)；原句：His father is film director Ridley Scott.

