import pjnu, json
EXPLORE=[15415649,6219512,5334714,8200163,5877820,13101596,14969878,12209665,13151257,15417587,13508897,16030853]
EVAL=[13854647,16125618,15936867,14639483,14498453,15795942,16191919,15452449,12270255,14678731,13645912,14085744,1985788,15415758,16373878]
out={}
for grp,ids in [("explore",EXPLORE),("eval",EVAL)]:
    for pid in ids:
        try:
            d=pjnu.parse(pjnu.fetch(pid))
            out[pid]={"group":grp,"name":d["name"].split(" - fra")[0],"history":d["history"]}
            print(grp,pid,len(d["history"]),out[pid]["name"][:50])
        except Exception as e: print("ERR",pid,e)
json.dump(out,open("../data_prisjakt_3m.json","w"),ensure_ascii=False)
