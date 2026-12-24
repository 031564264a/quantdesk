"""偵察役：ether.fi の即時の引き出し（weETH → stETH）の輪が、そのブロックの状態で何 ETH の黒字かを見積もる（12-24 scout-pc）。

読むだけ。RPC は tools/rpc_quick.py（公開ノード）だけを呼ぶ。1 ブロック 2 呼び出し。
WETH → weETH（Uniswap v3 の 0.01%・0.05%、Curve）→ 窓口（手数料 0.1%）→ stETH → ETH（Curve の 2 つ）を、量 8 通りで計算する。
出る数字はガスと作り手への払いの前。根拠：notes/earners/2026-12-24-ethereum-etherfi-instant-redeem-arb。

使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_lrtgap.py latest
  PYTHONUTF8=1 python tools/scout_batch_lrtgap.py 26559870 26559890 1      始め 終わり 間隔
出力：ブロック (残りの stETH, best, (黒字 ETH, 量, 買う所の番号, 売る所の番号), [量ごとの黒字])
"""
import json,subprocess,os,uuid,sys
from Crypto.Hash import keccak
import tempfile
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S=tempfile.gettempdir()
def k(s): 
    h=keccak.new(digest_bits=256); h.update(s.encode()); return h.hexdigest()
def enc(sig,args):
    out="0x"+k(sig)[:8]
    for a in args:
        if isinstance(a,str): out+=a[2:].lower().rjust(64,"0")
        else: out+=hex(a%(1<<256))[2:].rjust(64,"0")
    return out
def batch(chain,calls):
    """calls: list of (method,params)"""
    res=[]
    for i in range(0,len(calls),55):
        f=os.path.join(S,"q_"+uuid.uuid4().hex+".json")
        json.dump({"calls":[{"method":m,"params":p} for m,p in calls[i:i+55]]},open(f,"w"))
        o=subprocess.run([sys.executable,"tools/rpc_quick.py",chain,"--file",f],capture_output=True,text=True,encoding="utf-8",cwd=ROOT)
        os.remove(f)
        try: d=json.loads(o.stdout); res+=d.get("calls") or []
        except Exception: res+= [{"error":(o.stdout+o.stderr)[-300:]}]*len(calls[i:i+55])
    return res
from eth_abi import encode,decode
import sys
A=10**18
MC="0xcA11bde05977b3631167028862bE2a173976CA11"; Q="0x61fFE014bA17989E743c5F6cB21bF9697530B21e"
WETH="0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"; we="0xCd5fE23C85820F7B72D0926FC9b05b43E359b7ee"
CV="0xdb74dfdd3bb46be8ce6c33dc9d82777bcfc3ded5"; C1="0xdc24316b9ae028f1497c275eb9192a3ea0f67022"; C2="0x21e27a5e5513d6e65c4f830167390997aa84843a"
RM="0xDadEf1fFBFeaAB4f68A9fD181395F68b4e4E7Ae0"; stE="0xae7ab96520DE3A18E5e111B5EaAb095312D7fE84"
SZ=[2,10,30,60,100,250,500,1000]
def mc(calls):
    return "0x82ad56cb"+encode(["(address,bool,bytes)[]"],[[(t,True,bytes.fromhex(d[2:])) for t,d in calls]]).hex()
def un(h):
    return decode(["(bool,bytes)[]"],bytes.fromhex(h[2:]))[0]
def w0(x): return int.from_bytes(x[1][:32],"big") if x[0] and len(x[1])>=32 else 0
def scan(blocks,chain="ethereum"):
    c1=[(we,enc("getRate()",[])),(RM,enc("totalRedeemableAmount(address)",[stE]))]
    for s in SZ:
        for f in (100,500): c1.append((Q,enc("quoteExactInputSingle((address,address,uint256,uint24,uint160))",[WETH,we,s*A,f,0])))
        c1.append((CV,enc("get_dy(int128,int128,uint256)",[0,1,s*A])))
    r=batch(chain,[("eth_call",[{"to":MC,"data":mc(c1)},hex(b) if isinstance(b,int) else b]) for b in blocks])
    R1={};q=[];ks=[]
    for b,x in zip(blocks,r):
        if not x.get("result"): R1[b]=None; continue
        o=un(x["result"]); rate=w0(o[0]); best=[]
        for i,s in enumerate(SZ):
            v=[w0(o[2+3*i+j]) for j in range(3)]; m=max(v); best.append((m,v.index(m),m*rate//A*999//1000))
        R1[b]=(rate,w0(o[1]),best)
        c2=[]
        for m,j,st in best:
            for c in (C1,C2): c2.append((c,enc("get_dy(int128,int128,uint256)",[1,0,st])))
        q.append(("eth_call",[{"to":MC,"data":mc(c2)},hex(b) if isinstance(b,int) else b])); ks.append(b)
    r=batch(chain,q); out={}
    for b,x in zip(ks,r):
        if not x.get("result"): out[b]=None; continue
        o=un(x["result"]); rows=[]
        for i,s in enumerate(SZ):
            v=[w0(o[2*i+j]) for j in range(2)]; m=max(v)
            rows.append((round(m/1e18-s,4),s,R1[b][2][i][1],v.index(m)))
        out[b]=(R1[b][1]/1e18,max(rows),rows)
    for b in blocks:
        if R1[b] is None: out[b]=None
    return out
if __name__=="__main__":
    a=sys.argv[1:]
    bl=["latest"] if a[0]=="latest" else list(range(int(a[0]),int(a[1]),int(a[2])))
    o=scan(bl)
    for b in bl:
        x=o.get(b); print(b, None if x is None else (round(x[0]),"best",x[1],[r[0] for r in x[2]]))
