"""偵察役：Rootstock の Money on Chain（DOC の発行・償還）と Uniswap v3 の値段の差を、ブロックごとに読む（12-24 scout-pc。読むだけ・公開ノード）。

A＝USDT0 で DOC を買って定価で rBTC に戻す、B＝定価で DOC を作って USDT0 に売る、A2・B2＝同じことを MOC のプールで。値は手数料の後の割合（ガスは引いていない。1 回 約 0.0000155 rBTC）。
注意：プールの片側が空のときは式が黒字でも実行できない（2026-12-05 05:49 JST）。必ず本物の試算で確かめる。
使い方：PYTHONUTF8=1 python tools/scout_batch_mocgap.py <始めのブロック> <終わり> <間隔> <出力.json>
"""
import json
import os
import subprocess
import sys
import time

from eth_utils import keccak
from eth_abi import decode, encode


def run(chain, calls):
    """tools/rpc_quick.py に 55 件ずつ渡す"""
    out = []
    for i in range(0, len(calls), 55):
        p = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "rpc_quick.py"), chain, "--file", "-"],
                           input=json.dumps({"calls": calls[i:i + 55]}).encode(), capture_output=True, env=dict(os.environ, PYTHONUTF8="1"))
        out.append(json.loads(p.stdout))
    return out


MC="0xca11bde05977b3631167028862be2a173976ca11"
ST="0xb9C42EFc8ec54490a37cA91c423F7285Fa01e257"
PW="0xaef6fabf3b0c9e5f9d6d5170afc703a633479bbd";PD="0x92f29ba3ef9f2ee02d4b3d0efa25f16972963bfa";PM="0x7cea64466aedf4d3471b13306c9cad457073713b";PWM="0xbe092d38045ef7f9cdc5014278a4239e896bf5ca"
sub=[(ST,"getBitcoinPrice()"),(PW,"slot0()"),(PW,"liquidity()"),(PD,"slot0()"),(PD,"liquidity()"),(PM,"slot0()"),(PM,"liquidity()"),(PWM,"slot0()"),(PWM,"liquidity()"),(MC,"getCurrentBlockTimestamp()"),(ST,"globalCoverage()"),(ST,"docTotalSupply()")]
DATA="0x"+keccak(text="tryAggregate(bool,(address,bytes)[])").hex()[:8]+encode(["bool","(address,bytes)[]"],[False,[(a,keccak(text=s)[:4]) for a,s in sub]]).hex()
def ev(res):
    r=decode(["(bool,bytes)[]"],bytes.fromhex(res[2:]))[0]
    v=[int.from_bytes(x[1][:32],"big") if x[0] and len(x[1])>=32 else None for x in r]
    o=v[0]/1e18
    # token0/1 : WRBTC(0x542)<USDT0(0x779); USDT0(0x779)<DOC(0xE70); MOC(0x9AC)<DOC ; WRBTC<MOC
    q=lambda s:(s/2**96)**2
    w=q(v[1])*1e12            # USDT0 per WRBTC
    d=q(v[3])/1e12            # DOC per USDT0
    md=q(v[5]); wm=q(v[7])    # DOC per MOC, MOC per WRBTC
    A=w*.997*d*.997/o*.9985-1; B=o*.9985/d*.997/w*.997-1
    A2=wm*.997*md*.997/o*.9985-1; B2=o*.9985/md*.997/wm*.997-1
    return dict(t=v[9],o=o,A=A,B=B,A2=A2,B2=B2,w=w,d=d,mw=wm*md,Lw=v[2],Ld=v[4],cov=v[10]/1e18,doc=v[11]/1e18)
def sample(blocks):
    out=[]
    for r in run("rsk",[{"method":"eth_call","params":[{"to":MC,"data":DATA},hex(b)]} for b in blocks]):
        for c in r["calls"]:
            b=int(c["params"][1],16)
            try: x=ev(c["result"]); x["b"]=b; out.append(x)
            except Exception as e: out.append({"b":b,"err":str(c.get("error"))[:100] or str(e)})
    return out
if __name__=="__main__":
    a,b,st=map(int,sys.argv[1:4]); 
    t=time.time(); o=sample(range(a,b,st)); json.dump(o,open(sys.argv[4],"w"))
    print(len(o),sum("err" in x for x in o),round(time.time()-t))
