"""Compare all three paper methods with exhaustive search on 200 random small graphs.

Run from the repository root: python3 tests/bruteforce_check.py SEED [size|cost]
With "cost", relaxable edges cost 1-10 and the budget is their total cost.
"""
import sys,random,itertools as I; sys.path.insert(0,'.')
from src.models import *; from src.algorithms import *
def mu(ag,E):
    adj={a:[y for x,y in E if x==a] for a in ag}; m={}
    def t(a,s):
        for y in adj[a]:
            if y not in s:
                s.add(y)
                if y not in m or t(m[y],s): m[y]=a; return True
        return False
    return sum(t(a,set()) for a in ag)
def G(ag,E):
    k=mu(ag,E); return {a for a in ag if mu([b for b in ag if b!=a],E)<k}
def ok(ag,H,F,g):
    b=G(ag,H); subs=[c for k in range(len(F)+1) for c in I.combinations(F,k)]; full=G(ag,H|set(F)); X=lambda f:{a for a,_ in f}
    nh=all(b<=G(ag,H|set(c)) for c in subs) if g[0]=='S' else b<=full
    return nh and (all(X(c)<=G(ag,H|set(c)) for c in subs) if g.endswith('SB') else X(F)<=full)
sd=int(sys.argv[1]); cost=len(sys.argv)>2 and sys.argv[2]=='cost'; mode='discomfort' if cost else 'size'; R=random.Random(sd); bad={g:[0,0] for g in('SNH-SB','SNH-WB','WNH-WB')}; N=200; diff=0
for _ in range(N):
    n,m=R.randint(2,4),R.randint(2,5); ag=[f'a{j}' for j in range(n)]; ed=[]
    for a in ag:
        for r in range(m):
            z=R.random()
            if z<.3: ed.append(AllocationEdge(a,f'r{r}','compatible'))
            elif z<.6: ed.append(AllocationEdge(a,f'r{r}','relaxable',float(R.randint(1,10)) if cost else 1.))
    i=AllocationInstance(tuple(ag),tuple(f'r{r}' for r in range(m)),tuple(ed)); H=set(i.compatible_edges); P=[(e.agent_id,e.resource_id) for e in i.relaxable_edges]; b=R.randint(1,20) if cost else R.randint(1,3); vals=[]
    for g in bad:
        s=(Algorithm1Matcher().solve(i,b,mode) if g=='SNH-SB' else ParticipationMatcher().solve(i,b,mode,guarantee=g)); F=s.recommendations
        C={(e.agent_id,e.resource_id):e.relaxation_cost for e in i.relaxable_edges}; assert sum(C[f] for f in F)<=b
        best=max(mu(ag,H|set(c)) for k in range(len(P)+1) for c in I.combinations(P,k) if sum(C[f] for f in c)<=b and ok(ag,H,c,g))
        bad[g][0]+=not ok(ag,H,F,g); bad[g][1]+=len(s.assignments)!=best; vals.append(best)
    diff+=len(set(vals))>1
print(mode,sd,N,'[guarantee violations, suboptimal]',bad,'instances where guarantees differ',diff)
