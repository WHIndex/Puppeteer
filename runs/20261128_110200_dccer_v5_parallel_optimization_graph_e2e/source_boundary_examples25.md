# V1.2 来源边界修复示例

按原始 Graph 预测顺序取前25个已解析且投影变化的样本，不使用 Gold 或 Reader 结果筛选；不代表独立泛化。

## 1. 7d098c560bda11eba7f7acde48001122

问题：Where does the director of film Working Woman (Film) work at?

关系：employer；规则：UNCHANGED_OR_UNRESOLVED

原始对象：department of cinema and television

修复前投影：department of cinema and television

修复后投影：Department of Cinema and Television

原文：Michal Aviad is director, script writer, producer and senior lecturer at the Department of Cinema and Television, Tel Aviv University.

## 2. c81d185a0baf11ebab90acde48001122

问题：Who is the paternal grandmother of Sudeley Hanbury-Tracy, 3Rd Baron Sudeley?

关系：mother；规则：SOURCE_CONDITIONED_CLAUSE_BOUNDARY

原始对象：the Honourable Henrietta Susanna Tracy, daughter of Henry Tracy, 8th Viscount Tracy

修复前投影：None

修复后投影：Henrietta Susanna Tracy

原文：Hanbury-Tracy was the son of Charles Hanbury-Tracy, 1st Baron Sudeley, and the Honourable Henrietta Susanna Tracy, daughter of Henry Tracy, 8th Viscount Tracy.

## 3. 47133d560bdd11eba7f7acde48001122

问题：What is the cause of death of Suzanne Simone Baptiste Louverture's husband?

关系：spouse；规则：UNIQUE_OBSERVABLE_TITLE_IN_SUPPORT_SPAN

原始对象：Toussaint Louverture and the "Dame-Consort" of the French colony of Saint-Domingue

修复前投影：None

修复后投影：Toussaint Louverture

原文：Suzanne Simone Baptiste Louverture (around 1742 – May 19, 1816 in Agen, France) was the wife of Toussaint Louverture and the "Dame-Consort" of the French colony of Saint-Domingue.

## 4. a2d55f5c0bdd11eba7f7acde48001122

问题：What is the place of birth of Martín Cortés (Son Of Malinche)'s father?

关系：place_of_birth；规则：SOURCE_CONDITIONED_CLAUSE_BOUNDARY

原始对象：Medellín, Spain, to a family of lesser nobility, Cortés chose to pursue adventure and riches in the New World

修复前投影：None

修复后投影：Medellín, Spain

原文：Born in Medellín, Spain, to a family of lesser nobility, Cortés chose to pursue adventure and riches in the New World.

## 5. 72f8f6280bdc11eba7f7acde48001122

问题：Where did the director of film Cloudy Sunday study?

关系：educated_at；规则：SOURCE_CONDITIONED_CLAUSE_BOUNDARY

原始对象：the London Film School

修复前投影：the London Film School

修复后投影：London Film School

原文：He studied at the London Film School.

## 6. 0ade3c6a0baf11ebab90acde48001122

问题：Who is Edward Venables-Vernon-Harcourt's paternal grandfather?

关系：father；规则：SOURCE_CONDITIONED_CLAUSE_BOUNDARY

原始对象：Henry Vernon, of Sudbury, Derbyshire

修复前投影：Henry Vernon, of Sudbury, Derbyshire

修复后投影：Henry Vernon

原文：Vernon was the son of Henry Vernon, of Sudbury, Derbyshire, and his wife Anne, daughter and heiress of Thomas Pigott by his wife Mary, sister and heiress of Sir Peter Venables, Baron of Kinderton, Cheshire.

## 7. 4dd86fb80bdc11eba7f7acde48001122

问题：What is the place of birth of Annette De La Renta's husband?

关系：place_of_birth；规则：UNCHANGED_OR_UNRESOLVED

原始对象：santo domingo

修复前投影：santo domingo

修复后投影：Santo Domingo

原文：Born in Santo Domingo, he was trained by Cristóbal Balenciaga and Antonio del Castillo.

## 8. 0745c7f20bdd11eba7f7acde48001122

问题：Who is the father of the director of film At Five In The Afternoon?

关系：father；规则：UNCHANGED_OR_UNRESOLVED

原始对象：mohsen makhmalbaf

修复前投影：mohsen makhmalbaf

修复后投影：Mohsen Makhmalbaf

原文：She is the daughter of Mohsen Makhmalbaf, the film director and writer.

## 9. 5d2f4c6e0bde11eba7f7acde48001122

问题：Where does Lara Trump's husband work at?

关系：employer；规则：SOURCE_CONDITIONED_CLAUSE_BOUNDARY

原始对象：a number of financial institutions

修复前投影：a number of financial institutions

修复后投影：number of financial institutions

原文：She worked for a number of financial institutions before being appointed to several senior positions in the Department of Transportation under Presidents Ronald Reagan and George H.

## 10. d61d801e0bd911eba7f7acde48001122

问题：Who is the father of the director of film Little Joe (Film)?

关系：father；规则：SOURCE_CONDITIONED_CLAUSE_BOUNDARY

原始对象：Viennese painter Rudolf Hausner, sister of costume designer Tanja Hausner

修复前投影：Viennese painter Rudolf Hausner, sister of costume designer Tanja Hausner

修复后投影：Rudolf Hausner

原文：Jessica Hausner is the daughter of Viennese painter Rudolf Hausner, sister of costume designer Tanja Hausner and half sister of set designer and painter Xenia Hausner.

## 11. 4c17ce2a0bdd11eba7f7acde48001122

问题：Where was the place of death of the director of film Jail Yatra?

关系：place_of_death；规则：SOURCE_CONDITIONED_CLAUSE_BOUNDARY

原始对象：Mumbai, at the age of 73

修复前投影：None

修复后投影：Mumbai

原文：He died on 5 September 2001, while undergoing a heart bypass surgery at Nanavati Hospital, in Mumbai, at the age of 73.

## 12. 1d3a02a40bdc11eba7f7acde48001122

问题：What is the place of birth of Princess Helena Of Nassau's father?

关系：place_of_birth；规则：SOURCE_CONDITIONED_CLAUSE_BOUNDARY

原始对象：Dillenburg as the younger son of Count John V of Nassau- Dillenburg and Landgravine Elisabeth, daughter of Landgrave Henry III of Hesse- Marburg and Anna of Katzenelnbogen

修复前投影：None

修复后投影：Dillenburg

原文：William was born in Dillenburg as the younger son of Count John V of Nassau- Dillenburg and Landgravine Elisabeth, daughter of Landgrave Henry III of Hesse- Marburg and Anna of Katzenelnbogen.

## 13. eb26a9e20baf11ebab90acde48001122

问题：Who is the mother-in-law of Adelaide Of Paris?

关系：mother；规则：UNCHANGED_OR_UNRESOLVED

原始对象：charles the simple

修复前投影：charles the simple

修复后投影：Charles the Simple

原文：She was the second wife of Louis the Stammerer, King of West Francia, and was the mother of Charles the Simple.

## 14. 519cf6dc0baf11ebab90acde48001122

问题：Who is Gisela Of Hungary's mother-in-law?

关系：mother；规则：SOURCE_CONDITIONED_CLAUSE_BOUNDARY

原始对象：his wife, Sarolt, who was descended from the prominent family of the "gyulas

修复前投影：his wife, Sarolt

修复后投影：Sarolt

原文：He was the only son of Grand Prince Géza and his wife, Sarolt, who was descended from the prominent family of the "gyulas".

## 15. 87289e460bdc11eba7f7acde48001122

问题：Who is the father of the director of film American Woman (2018 Film)?

关系：father；规则：SOURCE_CONDITIONED_CLAUSE_BOUNDARY

原始对象：film director Ridley Scott

修复前投影：film director Ridley Scott

修复后投影：Ridley Scott

原文：His father is film director Ridley Scott.

## 16. bf9e1dd80bdb11eba7f7acde48001122

问题：Where was the place of burial of Auguste Tessier's father?

关系：place_of_burial；规则：SOURCE_CONDITIONED_CLAUSE_BOUNDARY

原始对象：the Cimetière Notre-Dame-de-Belmont

修复前投影：the Cimetière Notre-Dame-de-Belmont

修复后投影：Cimetière Notre-Dame-de-Belmont

原文：His published works included: He died in Quebec City in 1892 and was buried in the Cimetière Notre-Dame-de-Belmont.

## 17. 3602458e0bb011ebab90acde48001122

问题：Who is James Lyon, 7Th Earl Of Strathmore And Kinghorne's paternal grandfather?

关系：father；规则：UNCHANGED_OR_UNRESOLVED

原始对象：Patrick Lyon, 3rd Earl of Strathmore

修复前投影：None

修复后投影：Patrick Lyon, 3rd Earl of Strathmore

原文：He was the son of Patrick Lyon, 3rd Earl of Strathmore and Kinghorne.

## 18. 9b8278a20bdd11eba7f7acde48001122

问题：What is the place of birth of the director of film When In Rome (2010 Film)?

关系：place_of_birth；规则：SOURCE_CONDITIONED_CLAUSE_BOUNDARY

原始对象：Hastings, Minnesota and graduated from California State University

修复前投影：Hastings, Minnesota and graduated from California State University

修复后投影：Hastings, Minnesota

原文：Johnson was born in Hastings, Minnesota and graduated from California State University, Long Beach.

## 19. 3bb977160bda11eba7f7acde48001122

问题：Who is the spouse of the director of film California (1947 Film)?

关系：spouse；规则：UNIQUE_OBSERVABLE_TITLE_IN_SUPPORT_SPAN

原始对象：Married and in Love

修复前投影：None

修复后投影：Married and in Love

原文：Married and in Love is a 1940 American film directed by John Farrow.

## 20. 3d2481920bb011ebab90acde48001122

问题：Who is Princess Augusta Of Waldeck-Pyrmont's paternal grandfather?

关系：father；规则：UNIQUE_OBSERVABLE_TITLE_IN_SUPPORT_SPAN

原始对象：George I, Prince of Waldeck and Pyrmont

修复前投影：None

修复后投影：George I, Prince of Waldeck and Pyrmont

原文：He was the son of George I, Prince of Waldeck and Pyrmont and Countess Princess Augusta of Schwarzburg-Sondershausen.

## 21. 6571cca00baf11ebab90acde48001122

问题：Who is Sun Luyu's paternal grandfather?

关系：father；规则：UNIQUE_OBSERVABLE_TITLE_IN_SUPPORT_SPAN

原始对象：Sun Quan, the founding emperor of Wu

修复前投影：Sun Quan, the founding emperor of Wu

修复后投影：Sun Quan

原文：She was the younger daughter of Sun Quan, the founding emperor of Wu, and his concubine Bu Lianshi.

## 22. ffeee7fa0bae11ebab90acde48001122

问题：Who is William Cavendish, 5Th Duke Of Devonshire's paternal grandfather?

关系：father；规则：UNCHANGED_OR_UNRESOLVED

原始对象：William Cavendish, 3rd Duke of Devonshire

修复前投影：None

修复后投影：William Cavendish, 3rd Duke of Devonshire

原文：He was the first son of William Cavendish, 3rd Duke of Devonshire and his wife, the former Catherine Hoskins.

## 23. 82e429da0bb011ebab90acde48001122

问题：Who is Nicholas, Count Of Holstein-Rendsburg's paternal grandfather?

关系：father；规则：UNIQUE_OBSERVABLE_TITLE_IN_SUPPORT_SPAN

原始对象：Henry I, Count of Holstein-Rendsburg (c

修复前投影：Henry I, Count of Holstein-Rendsburg (c

修复后投影：Henry I, Count of Holstein-Rendsburg

原文：His father was Henry I, Count of Holstein-Rendsburg (c.

## 24. 073a6f560bb011ebab90acde48001122

问题：Who is George Milles-Lade, 2Nd Earl Sondes's paternal grandfather?

关系：father；规则：UNCHANGED_OR_UNRESOLVED

原始对象：George Milles, 4th Baron Sondes

修复前投影：None

修复后投影：George Milles, 4th Baron Sondes

原文：Sondes was the son of George Milles, 4th Baron Sondes.

## 25. 29bd8c0c0bb011ebab90acde48001122

问题：Who is the paternal grandfather of William De Ferrers, 4Th Earl Of Derby?

关系：father；规则：UNIQUE_OBSERVABLE_TITLE_IN_SUPPORT_SPAN

原始对象：Robert de Ferrers, 2nd Earl of Derby

修复前投影：None

修复后投影：Robert de Ferrers, 2nd Earl of Derby

原文：William was the son of Robert de Ferrers, 2nd Earl of Derby, and his wife, Margaret Peverel.

