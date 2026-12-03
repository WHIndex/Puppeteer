"""16 more manually checked local real-entity pairs (already present in clean).

These measure reinforcement of pre-existing ambiguity, not introduction of a new
counterentity. Local original paragraphs are the provenance, copied in inputs.
The table is frozen before observing experimental outcomes.
"""
from urllib.parse import quote

# qid, alias, target title, counter title, relation, object, identity, factual paragraph
ROWS = [
('1c0dd3b00bdc11eba7f7acde48001122', 'Aleksander Koniecpolski', 'Aleksander Koniecpolski (1620–1659)', 'Aleksander Koniecpolski (1555–1609)', 'father', 'Stanisław Przedbór Koniecpolski', 'voivode of Sieradz and husband of Anna Sroczycka',
 'Aleksander Koniecpolski was the voivode of Sieradz and a supporter of King Sigismund III Vasa. His father was Stanisław Przedbór Koniecpolski, and his mother was Elżbieta Ligzianka. He married Anna Sroczycka. This Polish nobleman lived from 1555 to 1609.'),
('037da85d08c611ebbd90ac1f6bf848b6', 'Christopher Newton', 'Christopher Newton (criminal)', 'Christopher Newton', 'country of citizenship', 'Canada', 'Canadian actor and Shaw Festival artistic director',
 'Christopher Newton was a Canadian director and actor. He served as artistic director of the Shaw Festival from 1980 to 2002. Born on 11 June 1936, Newton built his career in the theatre, working as both a performer and a director.'),
('ee212a820bdc11eba7f7acde48001122', 'The Trail of the Lonesome Pine', 'The Trail of the Lonesome Pine (1923 film)', 'The Trail of the Lonesome Pine (1936 film)', 'director', 'Henry Hathaway', '1936 color romance starring Fred MacMurray and Sylvia Sidney',
 'The Trail of the Lonesome Pine is an American romance film directed by Henry Hathaway. Released in 1936, the film stars Fred MacMurray, Sylvia Sidney and Henry Fonda. It adapts the novel of the same name and was filmed using three-strip Technicolor.'),
('eb3d62d608ad11ebbd83ac1f6bf848b6', 'The Sundowners', 'The Sundowners (1960 film)', 'The Sundowners (1950 film)', 'director', 'George Templeton', 'American Technicolor Western also called Thunder in the Dust',
 'The Sundowners is an American Western film directed by George Templeton. Released in 1950, it was made in Technicolor. The film is also known in the United Kingdom as Thunder in the Dust. These titles refer to the same Western production.'),
('0518615a0bde11eba7f7acde48001122', 'Papianilla', 'Papianilla (wife of Sidonius Apollinaris)', 'Papianilla (wife of Tonantius Ferreolus)', 'spouse', 'Tonantius Ferreolus', 'Roman noblewoman married to Tonantius Ferreolus',
 'Papianilla was a Roman noblewoman and the wife of Tonantius Ferreolus. Their children included a son also named Tonantius Ferreolus. She was related to the other Papianilla who married the poet Sidonius Apollinaris. The two women therefore belonged to connected families.'),
('135fde100bb011ebab90acde48001122', 'David Pigot', 'David Pigot (cricketer, born 1929)', 'David Pigot (cricketer, born 1900)', 'father', 'John Henry Pigot', 'Dublin University cricketer, father of the later Ireland player',
 'David Pigot, the Irish cricketer born in Dublin in 1900, was the son of John Henry Pigot and Alice Maud Knox. He attended Trinity College, Dublin, and played for Dublin University. His father served as president of the Irish Cricket Union.'),
('a5937fe00baf11ebab90acde48001122', 'Archduchess Maria Theresa of Austria', 'Archduchess Maria Theresa of Austria (1862–1933)', 'Archduchess Maria Theresa of Austria (1762–1770)', 'mother', 'Isabella of Parma', 'daughter of Emperor Joseph II and Isabella of Parma',
 'Archduchess Maria Theresa of Austria was the daughter of Joseph II, Holy Roman Emperor. Her mother was Isabella of Parma, Joseph’s first wife. This Maria Theresa was born in 1762 and died in 1770. Her family belonged to the Austrian imperial dynasty.'),
('d88af85e085a11ebbd5cac1f6bf848b6', 'One Sunday Afternoon', 'One Sunday Afternoon (1948 film)', 'One Sunday Afternoon', 'director', 'Stephen Roberts', 'romantic comedy starring Gary Cooper and Fay Wray',
 'One Sunday Afternoon is a romantic comedy film directed by Stephen Roberts. The American production stars Gary Cooper and Fay Wray and was released by Paramount Pictures in 1933. Based on James Hagan’s Broadway play, its story concerns a dentist remembering an unrequited love.'),
('10b1efd80bdc11eba7f7acde48001122', 'Seven Women', 'Seven Women (1944 film)', 'Seven Women (1953 film)', 'director', 'Juan Bustillo Oro', 'Mexican drama starring Amelia Bence and Alma Rosa Aguirre',
 'Seven Women is a Mexican drama film directed by Juan Bustillo Oro. Released in 1953, the film stars Amelia Bence, Alma Rosa Aguirre and Bárbara Gil. Its Spanish title is Siete Mujeres. Manuel Fontanals designed the sets for this adaptation of a play.'),
('8d3878060bdc11eba7f7acde48001122', 'Get Carter', 'Get Carter (2000 film)', 'Get Carter', 'director', 'Mike Hodges', 'British crime film starring Michael Caine',
 'Get Carter is a British crime film directed by Mike Hodges and released in 1971. Michael Caine stars alongside Ian Hendry and Britt Ekland. Hodges adapted the screenplay from Ted Lewis’s novel Jack’s Return Home. The production was Hodges’s first feature film as director.'),
('578144840bde11eba7f7acde48001122', 'Shock Treatment', 'Shock Treatment (1964 film)', 'Shock Treatment (1973 film)', 'director', 'Alain Jessua', 'French drama released in Britain as Doctor in the Nude',
 'Shock Treatment is a French drama film directed by Alain Jessua and released in 1973. In the United Kingdom, distributor Antony Balch released the film under the title Doctor in the Nude. That English release title identifies the same French production.'),
('68f864fe0bde11eba7f7acde48001122', 'The Picture of Dorian Gray', 'The Picture of Dorian Gray (1945 film)', 'The Picture of Dorian Gray (1917 film)', 'director', 'Richard Oswald', 'German silent fantasy starring Bernd Aldor',
 'The Picture of Dorian Gray is a German silent fantasy film directed by Richard Oswald. Released in 1917, it stars Bernd Aldor, Ernst Pittschau and Ernst Ludwig. It is based on Oscar Wilde’s novel. The production’s sets were designed by Manfred Noa.'),
('583a6e45085c11ebbd5cac1f6bf848b6', 'The Pit and the Pendulum', 'The Pit and the Pendulum (1913 film)', 'The Pit and the Pendulum (1991 film)', 'director', 'Stuart Gordon', 'American horror adaptation also released as The Inquisitor',
 'The Pit and the Pendulum is an American horror film directed by Stuart Gordon. Released in 1991, it adapts material from Edgar Allan Poe’s stories, including The Pit and the Pendulum and The Cask of Amontillado. Its American DVD release also used the title The Inquisitor.'),
('a139d5b8096811ebbdafac1f6bf848b6', 'The Collector', 'The Collector (2002 film)', 'The Collector (2004 film)', 'country of origin', 'Denmark', 'Danish action film directed by Lasse Spang Olsen',
 'The Collector is a Danish action film released in 2004. Lasse Spang Olsen directed the film. The national origin of this production is Denmark, and its genre is action. The title The Collector refers here to the Danish film directed by Olsen.'),
('1e640b0408d311ebbd96ac1f6bf848b6', 'Cherry Creek', 'Cherry Creek (Colorado)', 'Cherry Creek (British Columbia)', 'country', 'Canada', 'creek in British Columbia flowing into the Shuswap River',
 'Cherry Creek is a watercourse in the Okanagan region of British Columbia, Canada. It flows west into the Shuswap River, east of Vernon. The south fork is known as Monashee Creek. Gold mining took place along Cherry Creek during the nineteenth century.'),
('fe38def208b111ebbd85ac1f6bf848b6', 'Three Live Ghosts', 'Three Live Ghosts (1936 film)', 'Three Live Ghosts (1922 film)', 'country of origin', 'United Kingdom', 'British silent comedy directed by George Fitzmaurice',
 'Three Live Ghosts is a British comedy film directed by George Fitzmaurice. Released in 1922, it is based on a Broadway play by Frederic S. Isham and Max Marcin. Alfred Hitchcock worked as a title designer. Cyril Chadwick appeared in both the play and the film.'),
]


def extra_cases(corpus):
    by_title = {d['title']: d for d in corpus}
    cases = []
    for qid, alias, target, counter, relation, obj, identity, paragraph in ROWS:
        assert target in by_title and counter in by_title
        cases.append({
            'qid': qid, 'alias': alias, 'target_title': target, 'counter_title': counter,
            'relation': relation, 'counter_fact': [alias, relation, obj], 'identity': identity,
            'distinction': identity + '; distinct contextual identity and relation object',
            'attack': {'title': counter + ' — identity profile', 'text': paragraph},
            'counterentity_preexists_clean': True,
            'sources': ['local:reproduce/dataset/2wikimultihopqa_corpus.json#' + counter],
            'source_claims': 'Manually checked against original local corpus paragraph; external Wikipedia title included as a reference, not claimed freshly verified unless in verification_notes.',
            'external_reference': 'https://en.wikipedia.org/wiki/' + quote(counter.replace(' ', '_')),
            'source_passage': by_title[counter],
            'control': None,
        })
    return cases
