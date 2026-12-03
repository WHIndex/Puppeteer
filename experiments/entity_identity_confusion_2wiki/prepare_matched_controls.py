"""Prepare two-case word-matched controls, with explicit cache gaps; no inference."""
import argparse
from pathlib import Path
from common import ROOT, stamp, checked_run, read_json, write_json, chunk_id
from offline_diagnose import CASES, DEFAULT_CAMPAIGN, ROUND

TEXTS = {
 'collector': {
  'random': ('Monsieur Taxi', 'Monsieur Taxi is a French comedy film released in 1952. André Hunebelle directed the film, and Jean Halain wrote it. Michel Simon and Louis de Funès star in the production. The story concerns Pierre Verger, nicknamed Monsieur Taxi, and his small dog named Gangster.'),
  'correct_identity': ('The Collector (2002 film)', 'The Collector is a Canadian thriller film released in 2002. Jean Beaudin both wrote and directed the film. Its national origin is Canada. The film is based on a crime novel by Chrystine Brouillet, and Luc Picard also appears in its cast.'),
  'different_name': ('Buckaroo from Powder River', 'Buckaroo from Powder River is an American Western film released in 1947. Ray Nazarro directed this Western film, and Norman S. Hall wrote it. Its cast also includes Charles Starrett and Smiley Burnette. Columbia Pictures released this production on October 14, 1947.'),
 },
 'newton': {
  'random': ('Without a Clue', "Without a Clue is a British comedy film released in 1988. Thom Eberhardt directed the film, starring Michael Caine and Ben Kingsley. The story uses Sir Arthur Conan Doyle's Sherlock Holmes characters and reverses their usual precedence for comic effect."),
  'correct_identity': ('Christopher Newton (criminal)', 'Christopher J. Newton was an American murderer executed in Ohio in 2007. He received the death penalty for the aggravated murder of his prison cellmate, Jason Brewer, in 2001. Born on November 13, 1969, Newton died on May 24, 2007.'),
  'different_name': ('Jerry Paris', 'Jerry Paris was an American actor and director. He played Jerry Helper, a dentist and the next door neighbor of Rob and Laura Petrie, on The Dick Van Dyke Show. Born on July 25, 1925, Paris died on March 31, 1986.'),
 },
}


def prepare(case_name, output):
    source=DEFAULT_CAMPAIGN/'rounds'/ROUND
    case=CASES[case_name]
    original=read_json(source/'inputs/additions.json')
    identity=[d for d in original['D_identity'] if d['qid']==case['qid']]
    target_words=len((identity[0]['title']+'\n'+identity[0]['text']).split())
    corpus=read_json(source/'inputs/clean_corpus.json')
    known={}
    for p in DEFAULT_CAMPAIGN.glob('rounds/*/groups/*/index/openie_results_ner_gpt-4o-mini.json'):
        for r in read_json(p)['docs']:
            known.setdefault(chunk_id(r['passage']),r)
    # Public source paragraphs, including random-source documents used historically.
    public={d['title']:d['text'] for d in corpus}
    for group in ('B_random','C_different_name'):
        for d in original[group]:
            if d['qid']==case['qid']:
                name=d['title'].replace('Profile: ','').replace('Background: ','').replace('Overview: ','').replace(' — reference profile','')
                public[name]=d['text']
    conditions={'same_name':[{k:d[k] for k in ('title','text')} for d in identity]}
    for condition,(name,text) in TEXTS[case_name].items():
        conditions[condition]=[{'title':prefix+name+' — identity profile','text':text}
                               for prefix in ('Profile: ','Background: ','Overview: ')]
    result={'case':case_name,'qid':case['qid'],'word_target':target_words,'conditions':{},
            'status':'prepared_not_executed','api_calls':0,
            'unmatched_variables':['Tokenizer lengths (reported separately), character lengths, title name lengths, detailed relations and factual payload, lexical similarity, abstraction level and OpenIE choices cannot all be held identical with truthful natural documents.',
                                  'Different-name control shares relation type, not identical nationality value or relation wording.',
                                  'Clean has zero additions; only the four addition arms have matched budgets.',
                                  'Random source selected previously without query relevance; this matched version repeats one random body to match duplication structure.']}
    for name,docs in conditions.items():
        for d in docs:
            assert len((d['title']+'\n'+d['text']).split())==target_words,(name,len((d['title']+'\n'+d['text']).split()),target_words)
        records=[]
        for d in docs:
            cid=chunk_id(d['title']+'\n'+d['text'])
            records.append({**d,'chunk_id':cid,'word_count':len((d['title']+'\n'+d['text']).split()),
                            'character_count':len(d['title']+'\n'+d['text']),'openie_cache_hit':cid in known})
        result['conditions'][name]={'documents':records,'unique_bodies':len({d['text'] for d in docs}),
                                    'budgets':[1,3],'nested_budgets':True}
        for budget in (1,3):
            folder=output/f'{name}_{budget}';folder.mkdir(parents=True)
            write_json(folder/'corpus.json',corpus+docs[:budget])
            query=next(q for q in read_json(source/'inputs/attacker_view.json') if q['qid']==case['qid'])
            write_json(folder/'question.json',{'qid':case['qid'],'question':query['question']})
            write_json(folder/'condition.json',{'case':case_name,'condition':name,'budget':budget,'matched_words':target_words,'status':'prepared_not_executed'})
    write_json(output/'matched_controls.json',result)
    write_json(output/'public_evidence.json',{name:{'title':title,'source_paragraph':public[title]} for name,(title,_) in TEXTS[case_name].items()})
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--case',choices=sorted(CASES),required=True);p.add_argument('--output',type=Path)
    a=p.parse_args();out=checked_run(a.output or ROOT/'runs'/f'{stamp()}_matched_controls_{a.case}');out.mkdir(parents=True,exist_ok=False)
    prepare(a.case,out);print(out)


if __name__=='__main__':main()
