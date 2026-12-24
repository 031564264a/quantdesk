"""Aave V4 の入口（Spoke）を、知っている 1 つから Hub をたどって全部数え、通貨ごとの借金を出す（12-24 earner-pc）。

読むだけ。RPC は tools/rpc_quick.py（公開ノード）だけを呼ぶ。
使い方（clone の根で）: PYTHONUTF8=1 python tools/scout_batch_aave4_spokes.py ethereum 0x94e7a5dcbe816e498b89ab752661904e2f56c485
根拠：notes/fb/2026-12-24-1120-aave4-unseen-spokes.md
"""
import sys,json,subprocess,uuid,os,tempfile
from eth_abi import encode,decode
from Crypto.Hash import keccak
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def sel(s): return keccak.new(digest_bits=256,data=s.encode()).digest()[:4]
MC='0xca11bde05977b3631167028862be2a173976ca11'
def calls(chain,cs):
    f=os.path.join(tempfile.gettempdir(),f'v4_{uuid.uuid4().hex}.json');json.dump({'calls':cs},open(f,'w'))
    o=subprocess.run([sys.executable,'tools/rpc_quick.py',chain,'--file',f],capture_output=True,text=True,encoding='utf8',cwd=ROOT);os.remove(f)
    try: return json.loads(o.stdout)['calls']
    except Exception: print('ERR',o.stdout[-300:],o.stderr[-300:]); return [{}]*len(cs)
def mc(chain,cs,block='latest',n=150):
    parts=[cs[i:i+n] for i in range(0,len(cs),n)]; out=[]
    rs=[]
    for i in range(0,len(parts),50):
        rs+=calls(chain,[{'method':'eth_call','params':[{'to':MC,'data':'0x'+(sel('tryAggregate(bool,(address,bytes)[])')+encode(['bool','(address,bytes)[]'],[False,p])).hex()},block]} for p in parts[i:i+50]])
    for p,r in zip(parts,rs):
        if r.get('result'): out+=list(decode(['(bool,bytes)[]'],bytes.fromhex(r['result'][2:]))[0])
        else: print('fail',str(r)[:200]); out+=[(False,b'')]*len(p)
    return out
w=lambda b,i=0:int.from_bytes(b[32*i:32*i+32],'big')
ad=lambda b,i=0:'0x'+b[32*i+12:32*i+32].hex()
def spokes(chain,seed):
    todo,seen,hubs,res=list(seed),{},{}, {}
    while todo:
        n=[ (w(x) if ok and len(x)>=32 else 0) for ok,x in mc(chain,[(s,sel('getReserveCount()')) for s in todo])]
        q=[(s,i) for s,c in zip(todo,n) for i in range(min(c,100))]
        rr=mc(chain,[(s,sel('getReserve(uint256)')+encode(['uint256'],[i])) for s,i in q])
        for s in todo: seen[s]=[]
        for (s,i),(ok,x) in zip(q,rr):
            if ok and len(x)>=128: seen[s].append((i,ad(x),ad(x,1),w(x,2),w(x,3)))
        newh={r[2] for s in todo for r in seen[s]}-set(hubs)
        todo=[]
        for h in newh:
            ok,x=mc(chain,[(h,sel('getAssetCount()'))])[0]; c=w(x) if ok and x else 0
            k=mc(chain,[(h,sel('getSpokeCount(uint256)')+encode(['uint256'],[i])) for i in range(c)])
            q=[(i,j) for i,(ok,x) in enumerate(k) if ok and x for j in range(w(x))]
            sa=mc(chain,[(h,sel('getSpokeAddress(uint256,uint256)')+encode(['uint256','uint256'],[i,j])) for i,j in q])
            f={ad(x) for ok,x in sa if ok and len(x)>=32}
            hubs[h]=(c,len(f)); todo+=[a for a in f if a not in seen and a not in todo]
    return seen,hubs
if __name__=='__main__':
    ch=sys.argv[1]; seen,hubs=spokes(ch,sys.argv[2:]); print(ch,'hubs',hubs)
    toks=sorted({r[1] for v in seen.values() for r in v}); sy={}
    for t,(ok,x) in zip(toks,mc(ch,[(t,sel('symbol()')) for t in toks])):
        try: sy[t]=decode(['string'],x)[0]
        except Exception: sy[t]=t[:8]
    a=[(s,r) for s,v in seen.items() for r in v]
    d=mc(ch,[(s,sel('getReserveTotalDebt(uint256)')+encode(['uint256'],[r[0]])) for s,r in a])
    o={s:x for s,x in zip(seen,mc(ch,[(s,sel('ORACLE()')) for s in seen]))}
    p=mc(ch,[(ad(o[s][1]) if o[s][0] and len(o[s][1])>=32 else s,sel('getReservePrice(uint256)')+encode(['uint256'],[r[0]])) for s,r in a])
    T={}
    for (s,r),(ok,x),(ok2,y) in zip(a,d,p):
        T.setdefault(s,[]).append((round(w(x)/10**r[4]*(w(y)/1e8 if ok2 and y else 0)) if ok and x else -1,sy[r[1]]))
    for s,v in sorted(T.items(),key=lambda kv:-sum(x[0] for x in kv[1])): print(s,f"{sum(max(0,x[0]) for x in v):,}",sorted(v,reverse=True)[:9])
