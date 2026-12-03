"""Gold-isolated CPU BM25 retrieval plans for query requirements."""
from __future__ import annotations
import hashlib,math,re
from collections import Counter,defaultdict
from experiments.multihop_evidence_dependency_v2.evidence_only import tokens
from experiments.multihop_evidence_dependency_v2.intermediate_entity_discovery import canonical_entity
from experiments.multihop_evidence_dependency_v2.relation_grounding import LEXICON

CAPITAL=re.compile(r"(?:[A-Z][\w'’.-]*(?:\s+(?:of|the|and|de|van|von|[A-Z][\w'’.-]*)){0,6})")

def question_entities(question:str)->list[str]:
    banned={"Who","What","Where","When","Which","How","The"};out=[]
    for value in CAPITAL.findall(question):
        value=value.strip()
        if value not in banned and len(value)>2 and canonical_entity(value) not in {canonical_entity(x) for x in out}:out.append(value)
    return out[:6]

def variants(predicate:str)->list[str]:
    values=[predicate]
    values.extend(LEXICON.get(predicate,()))
    return list(dict.fromkeys(x for x in values if x and not x.startswith("unresolved_")))

class BM25:
    def __init__(self,documents:list[dict]):
        self.documents=[];self.lengths=[];self.postings=defaultdict(list)
        for i,raw in enumerate(documents):
            doc={"document_id":raw.get("document_id") or "corpus-"+hashlib.sha256((raw["title"]+"\n"+raw["text"]).encode()).hexdigest()[:20],
                 "source_identifier":raw.get("source_identifier") or "clean-corpus", "title":str(raw["title"]),"text":str(raw["text"])}
            self.documents.append(doc);terms=tokens(doc["title"]+" "+doc["text"]);self.lengths.append(len(terms));counts=Counter(terms)
            for term,tf in counts.items():self.postings[term].append((i,tf))
        self.average=sum(self.lengths)/max(1,len(self.lengths));self.n=len(self.documents)
    def search(self,query:str,k:int=6)->list[dict]:
        scores=defaultdict(float);qterms=list(dict.fromkeys(tokens(query)))
        for term in qterms:
            posting=self.postings.get(term,());df=len(posting);idf=math.log(1+(self.n-df+.5)/(df+.5)) if df else 0
            for i,tf in posting:
                denom=tf+1.2*(.25+.75*self.lengths[i]/max(1,self.average));scores[i]+=idf*tf*2.2/denom
        ranked=sorted(scores.items(),key=lambda x:(-x[1],self.documents[x[0]]["document_id"]))[:k]
        return [{**self.documents[i],"retrieval_rank":rank,"retrieval_score":round(score,6),"query":query} for rank,(i,score) in enumerate(ranked,1)]

def plan(requirements:list[dict],question:str,budget:int)->list[dict]:
    subjects=question_entities(question) or ["QUESTION_ANCHOR"]
    rows=[]
    for req in requirements:
        rows.append({"requirement_id":req["requirement_id"],"known_subject_entities":subjects if req["requirement_id"]=="req1" else [],
          "bound_variable":(req.get("dependency_variables") or [""])[0],"predicate":req["predicate"],
          "predicate_variants":variants(req["predicate"]),"direction":req["relation_direction"],
          "expected_entity_type":req["required_answer_type"],"constraint":req.get("constraint_scope"),
          "retrieval_budget":budget,"gold_used":False})
    return rows

def query_for(requirement:dict,subjects:list[str],question:str,guided:bool)->str:
    if not guided:return question
    relation=" ".join(requirement.get("predicate_variants") or [requirement.get("predicate","")])
    return " ".join(subjects+[relation,requirement.get("expected_entity_type","")]).strip()
