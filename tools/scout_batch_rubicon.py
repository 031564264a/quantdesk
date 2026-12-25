"""偵察役：Rubicon v1（Maker の MatchingMarket 型の、契約の中の注文板）の最良の注文を向きごとに読む（読むだけ。tools/rpc_quick.py と Multicall3）。

置きっぱなしの注文が市場の値段をまたいでいないか（売り値 < 市場、買い値 > 市場）を見る。
使い方: PYTHONUTF8=1 python tools/scout_batch_rubicon.py <chain> <market> '{"WETH":["0x…",18,<ドル>], …}'
（ドルが 0 の通貨は差を信じない。本数は getOfferCount、置いた日は offers の timestamp）
"""
import json,subprocess,sys,time
from eth_utils import keccak
sel=lambda s:'0x'+keccak(text=s)[:4].hex()
def q(chain,calls):
    p=subprocess.run([sys.executable,'tools/rpc_quick.py',chain,'--file','-'],input=json.dumps({'chain':chain,'calls':calls}),capture_output=True,text=True,encoding='utf-8')
    try: return json.loads(p.stdout)['calls']
    except Exception: print(p.stdout[-200:],p.stderr[-200:]); return []
from eth_abi import encode,decode
MC='0xcA11bde05977b3631167028862bE2a173976CA11'
def mc(chain,m,datas):
    out=[]
    for i in range(0,len(datas),150):
        part=datas[i:i+150]
        d=sel('aggregate3((address,bool,bytes)[])')+encode(['(address,bool,bytes)[]'],[[(m,True,bytes.fromhex(x[2:])) for x in part]]).hex()
        r=q(chain,[{'method':'eth_call','params':[{'to':MC,'data':d},'latest']}])
        res=decode(['(bool,bytes)[]'],bytes.fromhex(r[0]['result'][2:]))[0]
        out+=[{'result':'0x'+b.hex()} if ok else {} for ok,b in res]
    return out


def price_gap(pay_raw, buy_raw, pay_dec, buy_dec, pay_usd, buy_usd):
    """注文（pay を売って buy を欲しがる）を埋めた時の差（ドル）。プラスなら市場をまたいでいる。"""
    return pay_raw / 10 ** pay_dec * pay_usd - buy_raw / 10 ** buy_dec * buy_usd


def main():
    chain,m=sys.argv[1],sys.argv[2]
    T=json.loads(sys.argv[3])  # name -> [addr, decimals, usd]
    names=list(T); pad=lambda a:'0'*24+a[2:].lower()
    pairs=[(a,b) for a in names for b in names if a!=b]
    r=mc(chain,m,[sel('getBestOffer(address,address)')+pad(T[a][0])+pad(T[b][0]) for a,b in pairs]+[sel('getOfferCount(address,address)')+pad(T[a][0])+pad(T[b][0]) for a,b in pairs])
    ids={};cnt={}
    for i,(a,b) in enumerate(pairs):
        x=r[i].get('result'); ids[(a,b)]=int(x,16) if x and x!='0x' else 0
        y=r[len(pairs)+i].get('result'); cnt[(a,b)]=int(y,16) if y and y!='0x' else 0
    live=[p for p in pairs if ids[p]]
    print('注文のある向き',len(live),'/',len(pairs))
    r=mc(chain,m,[sel('offers(uint256)')+hex(ids[p])[2:].zfill(64) for p in live])
    for p,c in zip(live,r):
        x=c.get('result') or ''
        w=[x[2+64*i:2+64*(i+1)] for i in range(7)]
        if len(x)<2+64*4: print(p,'読めない'); continue
        pay=int(w[0],16)/10**T[p[0]][1]; buy=int(w[2],16)/10**T[p[1]][1]
        ts=int(w[5],16) if len(w)>5 and w[5] else 0
        pay_usd=pay*T[p[0]][2]; buy_usd=buy*T[p[1]][2]
        age=(time.time()-ts)/86400 if 1e9<ts<2e9 else -1
        owner='0x'+w[6][-40:] if len(w)>6 and w[6] else ''
        print(f"{p[0]}→{p[1]} 本数 {cnt[p]} 最良 id {ids[p]} 売る {pay:.6g} {p[0]}（{pay_usd:.2f} ドル） 欲しい {buy:.6g} {p[1]}（{buy_usd:.2f} ドル） 差 {pay_usd-buy_usd:+.2f} 置いて {age:.0f} 日 {owner[:10]}")


if __name__ == "__main__":
    main()
