"""値下がりの日の Aave v3 の清算で、勝った相手がどの売り場（工場）・どの道で担保を売ったかを受領書から数え、本番 liq_flash_l2 の routes() と突き合わせる。

使い方（読むだけ・公開 RPC・1 分以内）：
  PYTHONUTF8=1 python tools/scout_winner_venues.py <チェーン> <Pool> <1 ブロックの秒数> <見たい時刻の unix 秒> <1 区間のブロック数>
  例：arbitrum 0x794a61358D6845594F94dc1DB02A252b5b4814aD 0.25 1796424646 900 ／ base 0xA238… 0.2 … 900（Base は 0.2 秒）／ optimism 0x794a… 2 … 150
なぜ：過去の状態の eth_call は公開ノードも中継も断るが、受領書は読める（notes/fb/2026-12-23-2222-flashl2-usdc-route.md の 23:00 の追記）。
"""
import json,subprocess,sys
from collections import Counter,defaultdict
import tempfile
T=tempfile.gettempdir().replace('\\','/')+'/';ch,pool,sec=sys.argv[1],sys.argv[2],float(sys.argv[3])
def q(calls):
    f=T+f'v_{ch}.json';json.dump({"id":"x","chain":ch,"calls":calls},open(f,'w'))
    p=subprocess.run([sys.executable,'tools/rpc_quick.py',ch,'--file',f],capture_output=True)
    try: return json.loads(p.stdout.decode('utf8'))['calls']
    except Exception: print('ERR',p.stdout[:200],p.stderr[-200:]);sys.exit()
LIQ='0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286';V3='0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67'
V4='0x40e9cecb9f5f1f1c5b9c97dec2917b7ee92e57ba5563708daca94dd84ad7112f'
A=int(sys.argv[4])
b=q([{"method":"eth_getBlockByNumber","params":["latest",False]}])[0]['result'];n,t=int(b['number'],16),int(b['timestamp'],16)
for _ in range(3):
    n=n-int((t-A)/sec); b=q([{"method":"eth_getBlockByNumber","params":[hex(n),False]}])[0]['result']; t=int(b['timestamp'],16)
    if abs(t-A)<60: break
W=int(sys.argv[5])
r=q([{"method":"eth_getLogs","params":[{"address":pool,"fromBlock":hex(n+(i-8)*W),"toBlock":hex(n+(i-7)*W-1),"topics":[LIQ]}]} for i in range(16)])
E=[l for c in r for l in (c.get('result') or [])];print(ch,'ブロック',n,'読めた',sum(isinstance(c.get('result'),list) for c in r),'/16 清算',len(E),[str(c.get('error'))[:80] for c in r if c.get('error')][:1])
P=q([{"method":"eth_call","params":[{"to":pool,"data":"0x0542975c"},"latest"]},{"method":"eth_getBlockByNumber","params":["latest",False]}])
D=defaultdict(int)
for l in E: D[l['transactionHash']]+=1
# 返済が大きい順は値段が要るので、担保≠借入の取引から均等に 24 件
H=[h for h in D if any(l['topics'][1]!=l['topics'][2] for l in E if l['transactionHash']==h)];H=H[::max(1,len(H)//24)][:24]
R=q([{"method":"eth_getTransactionReceipt","params":[h]} for h in H]);pc=Counter();txp=[]
for h,c in zip(H,R):
    x=c.get('result')
    if not x: continue
    s=set()
    for l in x['logs']:
        k=l['topics'][0]
        if k==V3: s.add(l['address'].lower())
        elif k==V4: s.add('v4')
        elif k in('0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822','0xb3e2773606abfd36b5bd91394b3a54d1398336c65005baf7bf7a05efeffaf75b'): s.add('v2')
        elif k=='0x19b47279256b2a23a1665c810c8d55a1758940ee09377d4f8d26497a3577dc83': s.add('pcs3:'+l['address'].lower())
        elif k=='0x2170c741c41531aec20e7c107c24eecfdd15e69c9bb0a8dd37b1840b9e0b207b': s.add('balancer')
        elif k=='0xc2c0245e056d5fb095f04cd6373bc770802ebd1e6c918eb78fdef843cdb37b0f': s.add('dodo')
    txp.append((h,s,int(x['gasUsed'],16)*int(x['effectiveGasPrice'],16)/1e18))
    pc.update(s)
A2=[a for a,_ in pc.most_common(40) if a.startswith('0x')];F=q([{"method":"eth_call","params":[{"to":a,"data":"0xc45a0155"},"latest"]} for a in A2]) if A2 else []
fac={a:('0x'+c['result'][-40:])[:10] if len(c.get('result') or '')>=66 else '?' for a,c in zip(A2,F)}
fc=Counter();only=Counter()
for h,s,g in txp:
    k={fac.get(a,a.split(':')[0]) for a in s}; fc.update(k); only[' + '.join(sorted(k)) or 'なし']+=1
print(' 読めた受領書',len(txp),'工場ごとの件数',fc.most_common(9));print(' 組',only.most_common(12))
print(' 例',[(h,sorted(fac.get(a,a) for a in s)) for h,s,g in txp[:4]])

# 勝者の道が、本番 bot の routes() の一覧にあるか
import importlib.util
sp=importlib.util.spec_from_file_location("b","live/bots/liq_flash_l2/bot.py");bot=importlib.util.module_from_spec(sp);sp.loader.exec_module(bot)
cfg=json.load(open('live/bots/liq_flash_l2/targets.json',encoding='utf8')).get(ch) or {"wnative":"0x4200000000000000000000000000000000000006" if ch!='arbitrum' else "0x82aF49447D8a07e3bd95BD0d56f35241523fBab1"}
U=[a for a in A2 if fac.get(a)=='0x1f98431c' or (ch=='base' and fac.get(a)=='0x33128a8f')][:18]
M=q([{"method":"eth_call","params":[{"to":a,"data":d},"latest"]} for a in U for d in('0x0dfe1681','0xd21220a7','0xddca3f43')]) if U else []
inf={a:(('0x'+M[3*i]['result'][-40:]),('0x'+M[3*i+1]['result'][-40:]),int(M[3*i+2]['result'],16)) for i,a in enumerate(U) if all(M[3*i+j].get('result') for j in range(3))}
pair={}
for l in E: pair.setdefault(l['transactionHash'],set()).add(('0x'+l['topics'][1][-40:],'0x'+l['topics'][2][-40:]))
res=Counter();mis=Counter()
for h,s,g in txp:
    pr=[x for x in pair[h] if x[0]!=x[1]]
    if len(pr)!=1 or not s or any(a not in inf for a in s): res['比べられない（複数の組・ほかの売り場）']+=1;continue
    co,de=pr[0]; rs={bytes(p_).hex() for _,p_ in bot.routes(co,de,cfg,ch)}
    def walk(cur,path,left):
        if cur==de: yield path
        for a in left:
            t0,t1,f=inf[a]
            if cur in(t0,t1): 
                n=t1 if cur==t0 else t0; yield from walk(n,path+f.to_bytes(3,'big').hex()+n[2:],left-{a})
    ps=list(walk(co,co[2:],frozenset(s)))
    if any(p_ in rs for p_ in ps): res['一覧にある']+=1
    else:
        res['一覧に無い']+=1
        for p_ in ps[:1]: mis[(co[:8],de[:8],tuple(int(p_[i+40:i+46],16) for i in range(0,len(p_)-40,46)),tuple(p_[i:i+6] for i in range(46,len(p_)-40,46)),h[:12])]+=1
        if not ps: mis[('つながらない',co[:8],de[:8],h[:12])]+=1
print(' 本番の道の一覧と比べて',dict(res)); print(' 無い道',list(mis))
