"""Train a small Bradley–Terry-style linear reward model from human preferences.

This is a reward-model baseline, not policy optimization or LLM fine-tuning.
Case-level splitting avoids train/test leakage between reviews of a single case.
"""
import argparse
import json
import math
import random
from pathlib import Path
from .evaluator import load_cases, evaluate_response

FEATURES = ("rule_score", "token_f1", "cosine", "precision", "recall", "length")
def features(case, response):
    r = evaluate_response(case, response)
    return [r["rule_score"]/100, r["nlp"]["f1"], r["nlp"]["cosine"],
            r["nlp"]["precision"], r["nlp"]["recall"], min(1.0,r["word_count"]/200)]

def sigmoid(x):
    return 1/(1+math.exp(-max(-60,min(60,x))))

def fit_preferences(rows, cases, *, seed=42, epochs=500, lr=.08, l2=.01):
    lookup = {c["id"]:c for c in cases}
    groups = {}
    for row in rows:
        cid = row.get("metadata",{}).get("case_id")
        if row.get("metadata",{}).get("source") != "human_review" or cid not in lookup:
            continue
        chosen, rejected = row.get("chosen"), row.get("rejected")
        if not isinstance(chosen,str) or not isinstance(rejected,str) or chosen == rejected:
            continue
        c = lookup[cid]
        x, y = features(c,chosen), features(c,rejected)
        groups.setdefault(cid,[]).append([a-b for a,b in zip(x,y)])
    if len(groups)<5:
        raise ValueError("At least five distinct reviewed cases with usable A/B preferences are required.")
    ids=sorted(groups)
    random.Random(seed).shuffle(ids)
    n_test=max(1,round(len(ids)*.2))
    test_ids,train_ids=ids[:n_test],ids[n_test:]
    train=[d for cid in train_ids for d in groups[cid]]
    test=[d for cid in test_ids for d in groups[cid]]
    weights=[0.]*len(FEATURES)
    for _ in range(epochs):
        gradient=[l2*w for w in weights]
        for d in train:
            p=sigmoid(sum(w*v for w,v in zip(weights,d)))
            for i,v in enumerate(d):
                gradient[i]+=(p-1)*v/len(train)
        weights=[w-lr*g for w,g in zip(weights,gradient)]
    def metrics(data):
        probabilities=[sigmoid(sum(w*v for w,v in zip(weights,d))) for d in data]
        return {"pairs":len(data),"accuracy":round(sum(p>.5 for p in probabilities)/len(data),4),
                "log_loss":round(-sum(math.log(max(p,1e-12)) for p in probabilities)/len(data),4)}
    return {"model":"linear pairwise reward baseline","feature_names":FEATURES,
            "weights":[round(w,8) for w in weights],"seed":seed,"epochs":epochs,
            "train_case_ids":train_ids,"test_case_ids":test_ids,"train":metrics(train),"test":metrics(test),
            "warning":"Small, reference-dependent baseline; not an independent evaluation or a trained LLM."}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("preferences",type=Path)
    p.add_argument("--output",type=Path,default=Path("runtime/reward-model.json"))
    args=p.parse_args()
    rows=[json.loads(line) for line in args.preferences.read_text(encoding="utf-8").splitlines() if line.strip()]
    try:
        result=fit_preferences(rows,load_cases())
    except ValueError as e:
        p.error(str(e))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,indent=2))

if __name__=="__main__":
    main()
