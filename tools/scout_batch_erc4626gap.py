"""偵察役：Curve の工場の全プールから「ERC4626 の持ち分と、その元の通貨」が両方入ったものを拾い、定価との差を見る（12-24 scout-pc）。

読むだけ。RPC は tools/rpc_quick.py（公開ノード）だけを呼ぶ。ログは読まない（状態だけ）。
2 通りを比べる：持ち分をプールで買って戻す（previewRedeem）／元の通貨から作ってプールで売る（previewMint）。
**プラスでも取れるとは限らない**：戻すのに待ち日数がある・止まっている・持ち主の制限があるものが大半。
プラスの行は、プール自身を from にした redeem の eth_call と、cooldownDuration() などで必ず確かめる。
根拠：notes/ledger/batch-20261224-1125-erc4626-pool-gap-scout-pc.md。トークンの名前は出さない（命令文を入れたものがある）。

使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_erc4626gap.py base arbitrum ethereum
出力：残り（元の通貨の枚数・ガスの前） 向き 量 プール 持ち分 元の通貨 プールの持ち分 プールの元の通貨
"""
import concurrent.futures as cf
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scout_batch_lrtgap import enc, w0  # noqa: E402
from scout_batch_ptgap import addr as ad, mcall  # noqa: E402

AP="0x5ffe7FB82894076ECB99A30D6A32e969e6e35E98"
FALL={'sonic':['0x7c2085419be6a04f4ad88ea91bc9f5c6e6c463d8'],'hyperevm':['0x604388bb1159afd21eb5191ce22b4decdee2ae22'],'plasma':['0x8271e06e5887fe5ba05234f5315c19f3ec90e8ad'],'monad':['0x8271e06e5887fe5ba05234f5315c19f3ec90e8ad']}
def go(ch):
    ids=mcall(ch,[(AP,enc('get_address(uint256)',[i])) for i in (3,6,7,8,11,12,13)])
    src=[a for a in {ad(x) for x in ids} if a and int(a,16)]+FALL.get(ch,[])
    r=mcall(ch,[(a,enc('pool_count()',[])) for a in src]); cnt=[w0(x) for x in r]
    q=[(a,enc('pool_list(uint256)',[i])) for a,c in zip(src,cnt) for i in range(min(c,3500))]
    P=sorted({ad(x) for x in mcall(ch,q) if ad(x) and int(ad(x),16)})
    r=mcall(ch,[(p,enc('coins(uint256)',[i])) for p in P for i in range(4)])
    C={p:[ad(r[4*j+i]) for i in range(4)] for j,p in enumerate(P)}
    T=sorted({c for v in C.values() for c in v if c})
    r=mcall(ch,[(t,enc('asset()',[])) for t in T]); A={t:ad(x) for t,x in zip(T,r) if ad(x) and int(ad(x),16) and len(x[1])==32}
    r=mcall(ch,[(t,enc('decimals()',[])) for t in T]); dc={t:w0(x) for t,x in zip(T,r)}
    L=[(p,s,a,C[p].index(s),C[p].index(a)) for p in P for s in C[p] if s in A for a in [A[s]] if a in C[p]]
    bal=mcall(ch,[(p,enc('balances(uint256)',[k])) for p,s,a,i,j in L for k in (i,j)])
    K=[(l,w0(bal[2*n]),w0(bal[2*n+1])) for n,l in enumerate(L)]
    fr=(1e-4,1e-3,.01,.05,.15,.4,1)
    q=[]
    for (p,s,a,i,j),bs,ba in K:
        for f in fr:
            for sg in ('get_dy(int128,int128,uint256)','get_dy(uint256,uint256,uint256)'):
                q+=[(p,enc(sg,[j,i,max(1,int(ba*f))])),(p,enc(sg,[i,j,max(1,int(bs*f))]))]
    r=mcall(ch,q); q2=[];m=4*len(fr)
    for n,((p,s,a,i,j),bs,ba) in enumerate(K):
        for h,f in enumerate(fr):
            b=n*m+4*h; sh=max(w0(r[b]),w0(r[b+2])); q2+=[(s,enc('previewRedeem(uint256)',[sh])),(s,enc('previewMint(uint256)',[max(1,int(bs*f))]))]
    r2=mcall(ch,q2); o=[]
    for n,((p,s,a,i,j),bs,ba) in enumerate(K):
        best=(0,'')
        for h,f in enumerate(fr):
            g=w0(r2[2*(n*len(fr)+h)])-max(1,int(ba*f))
            if g>best[0]: best=(g,'買って戻す',int(ba*f))
            c=w0(r2[2*(n*len(fr)+h)+1]); out=max(w0(r[n*m+4*h+1]),w0(r[n*m+4*h+3])); 
            if c and out-c>best[0]: best=(out-c,'作って売る',c)
        o.append((best[0]/10**dc[a],best[1],best[2]/10**dc[a] if len(best)>2 else 0,p,s,a,round(bs/10**dc[s],1),round(ba/10**dc[a],1)))
    o.sort(reverse=True)
    return ch,sum(cnt),len(P),len(T),len(A),len(L),o
if __name__=="__main__":
    for r in cf.ThreadPoolExecutor(6).map(lambda c:(go(c)),sys.argv[1:]):
        print('##',*r[:-1]); [print('  ',z) for z in r[-1][:9]]; sys.stdout.flush()
