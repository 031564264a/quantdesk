import time
import requests
from eth_abi import encode, decode
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True
NAME = 'cx_base_cbeth_weth_dust'
URL = 'http://127.0.0.1:8545/paper/base'
M = '0x5f5c479fe590cd4442a05ae4a941dd991a633b8e'
C = '0x6c91beeceedda2089307fab818e12757948bf489'
W = '0x4200000000000000000000000000000000000006'
A = '0x2ae3f1ec7f1f5012cfeab0185bfc7aa3cf0dec22'
P = '0xa9dafa443a02fbc907cb0093276b3e6f4ef02a46'
F = '0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb'
ACTOR = '0x6039b010413ee82c3a7d012e93f57604247e7403'
TX = '0xf8b9dd5b7f4842ef7f6af59bd78579b2594656888c2486e57ef371136b4c8596'
VIRTUAL = '0x0000000000000000000000000000000000cbe711'
OWNER = '0x0000000000000000000000000000000000cbe712'
ENTRY = 'run(address,uint256,uint256,uint256)'

def digest(s):
    return keccak.new(digest_bits=256,data=s.encode()).hexdigest()

def data(sig,types=(),args=()):
    return '0x'+digest(sig)[:8]+encode(list(types),list(args)).hex()

def unpack(types,x):
    return decode(list(types),bytes.fromhex(x[2:]))

def step(state: dict) -> dict:
    end = time.monotonic()+48
    r = {'opportunities':0,'est_net_usd':0.0,'positive':0,'errors':0,'latest':{'sim_ok':False,'sim_net_usd':None,'calldata':None,'race':'unknown','rpc_calls':0,'attempts':[]}}
    z = r['latest']
    def rpc(method,params):
        left = end-time.monotonic()
        if left < 1: raise TimeoutError('step_budget')
        z['rpc_calls'] += 1
        j = requests.post(URL,json={'jsonrpc':'2.0','id':z['rpc_calls'],'method':method,'params':params},headers={'X-QD-Caller':NAME},timeout=min(3,left/2),allow_redirects=False).json()
        if not isinstance(j,dict) or 'result' not in j or j['result'] is None:
            raise ValueError(method+' failed')
        return j['result']
    def call(to,sig,types=(),args=(),out=('uint256',),at=None):
        return unpack(out,rpc('eth_call',[{'to':to,'data':data(sig,types,args)},at or block]))
    def addr(to,sig):
        return call(to,sig,out=('address',))[0].lower()
    try:
        height = int(rpc('eth_blockNumber',[]),16)
        block = hex(height)
        z['block'] = height
        z['observed_at'] = int(time.time())
        liq = '0x'+digest('LiquidateBorrow(address,address,uint256,address,uint256)')
        borrow = '0x'+digest('Borrow(address,uint256,uint256,uint256)')
        swap = '0x'+digest('Swap(address,address,int256,int256,uint160,uint128,int24)')
        if not state.get('verified_cbeth'):
            receipt = rpc('eth_getTransactionReceipt',[TX])
            if receipt.get('status')!='0x1' or receipt.get('transactionHash','').lower()!=TX: raise ValueError('receipt')
            found = False
            traded = False
            for e in receipt['logs']:
                topics = e.get('topics',[])
                if not topics: continue
                if e['address'].lower()==M and topics[0].lower()==liq:
                    who,user,amount,coll,seized = unpack(('address','address','uint256','address','uint256'),e['data'])
                    if who.lower()==ACTOR and coll.lower()==C and amount==135851003487874 and seized>0:
                        found = True
                        refuser = user.lower()
                        refamount = amount
                if e['address'].lower()==P and topics[0].lower()==swap:
                    x,y = unpack(('int256','int256'),e['data'][:130])
                    if x==124600685003492 and y==-142618215793732: traded=True
            if not found or not traded: raise ValueError('route_mismatch')
            if addr(M,'underlying()')!=W or addr(C,'underlying()')!=A or addr(P,'token0()')!=A or addr(P,'token1()')!=W: raise ValueError('asset_mismatch')
            if call(W,'decimals()')[0]!=18 or call(A,'decimals()')[0]!=18: raise ValueError('decimals')
            ctrl = addr(M,'comptroller()')
            if ctrl!=addr(C,'comptroller()'): raise ValueError('controller')
            prev = hex(int(receipt['blockNumber'],16)-1)
            err,liq0,short = call(ctrl,'getAccountLiquidity(address)',('address',),(refuser,),('uint256','uint256','uint256'),prev)
            debt0 = call(M,'borrowBalanceStored(address)',('address',),(refuser,),at=prev)[0]
            if err or not short or debt0<refamount: raise ValueError('historical_health_unverified')
            state['verified_cbeth']={'ctrl':ctrl,'user':refuser,'amount':refamount,'debt':debt0,'shortfall':short,'block':int(receipt['blockNumber'],16)}
        ref = state['verified_cbeth']
        z['reference'] = ref
        ctrl = ref['ctrl']
        watch = state.setdefault('watch',{})
        watch.setdefault(ref['user'],ref['block'])
        cursor = min(height,state.get('cursor',height-149))
        if height-cursor>1200:
            z['skipped_blocks']=height-cursor-1200
            cursor=height-1200
        for _ in range(12):
            if cursor>=height or time.monotonic()>end-24: break
            hi = min(height,cursor+25)
            logs = rpc('eth_getLogs',[{'address':M,'fromBlock':hex(cursor+1),'toBlock':hex(hi),'topics':[[borrow,liq]]}])
            if not isinstance(logs,list): raise ValueError('log_shape')
            for e in logs:
                if e.get('removed'): continue
                n = int(e['blockNumber'],16)
                if e['topics'][0].lower()==borrow:
                    u = unpack(('address','uint256','uint256','uint256'),e['data'])[0].lower()
                    watch[u]=n
                else:
                    who,u,amt,c,seize = unpack(('address','address','uint256','address','uint256'),e['data'])
                    u=u.lower()
                    if c.lower()!=C: continue
                    watch[u]=n
                    shot=state.get('shots',{}).pop(u,None)
                    z['last_liquidation']={'block':n,'index':int(e['transactionIndex'],16),'liquidator':who,'amount':amt,'borrower':u,'detection':shot}
                    if shot:
                        z['race']='won_race' if shot['block']<n-1 else ('lost_race' if shot['block']>=n else 'unknown')
            cursor=hi
            state['cursor']=cursor
        z['lag_blocks']=height-cursor
        if len(watch)>300:
            watch=dict(sorted(watch.items(),key=lambda p:p[1],reverse=True)[:300])
            state['watch']=watch
        z['watching']=len(watch)
        factor=call(ctrl,'closeFactorMantissa()')[0]
        if not 0<factor<=10**18: raise ValueError('close_factor')
        users=list(watch)
        offset=state.get('offset',0)%max(1,len(users))
        for i,u in enumerate((users[offset:]+users[:offset])[:6]):
            if time.monotonic()>end-12: break
            state['offset']=(offset+i+1)%len(users)
            err,free,short=call(ctrl,'getAccountLiquidity(address)',('address',),(u,),('uint256','uint256','uint256'))
            if err or not short or free: continue
            debt=call(M,'borrowBalanceCurrent(address)',('address',),(u,))[0]
            bal=call(C,'balanceOf(address)',('address',),(u,))[0]
            if not debt or not bal: continue
            amount=min(debt*factor//10**18,debt*ref['amount']//ref['debt'],ref['amount'])
            if amount<1: continue
            err,seize=call(ctrl,'liquidateCalculateSeizeTokens(address,address,uint256)',('address','address','uint256'),(M,C,amount),('uint256','uint256'))
            if err or not seize: continue
            if seize>bal: amount=amount*bal//seize*999//1000
            if not amount: continue
            r['opportunities']+=1
            item={'borrower':u,'shortfall':short,'debt':debt,'repay':amount,'collateral_balance':bal,'sim_ok':False,'sim_net_usd':None,'calldata':{'entry':ENTRY,'borrower':u,'amount':amount,'pool':P}}
            z['attempts'].append(item)
            z['calldata']=item['calldata']
            runtime=state.get('compiled_runtime_hex','')
            if not isinstance(runtime,str) or not runtime.startswith('0x') or len(runtime)<100:
                item['reason']='compiled_runtime_unavailable'
                z['reason']=item['reason']
                r['errors']+=1
                break
            bytes.fromhex(runtime[2:])
            storage={'0x'+format(i,'064x'):'0x'+a[2:].rjust(64,'0') for i,a in enumerate((OWNER,F,M,C,W,A,P))}
            override={VIRTUAL:{'code':runtime,'state':storage},OWNER:{'balance':hex(10**19)}}
            gasprice=int(rpc('eth_gasPrice',[]),16)
            if gasprice<=0: raise ValueError('gas_price')
            left=end-time.monotonic()
            if left<5: raise TimeoutError('price_budget')
            coin=requests.get('https://coins.llama.fi/prices/current/coingecko:ethereum',timeout=2,allow_redirects=False).json()['coins']['coingecko:ethereum']
            price=float(coin['price'])
            if not 0<price<1000000 or abs(time.time()-int(coin['timestamp']))>1800: raise ValueError('price_invalid')
            expiry=height+12
            def simulate(minimum):
                payload=data(ENTRY,('address','uint256','uint256','uint256'),(u,amount,minimum,expiry))
                tx={'from':OWNER,'to':VIRTUAL,'data':payload,'gas':hex(1800000),'value':'0x0'}
                gross=unpack(('uint256',),rpc('eth_call',[tx,block,override]))[0]
                gas=int(rpc('eth_estimateGas',[tx,block,override]),16)
                if not 21000<=gas<=1800000: raise ValueError('gas_limit')
                l1=call('0x420000000000000000000000000000000000000f','getL1Fee(bytes)',('bytes',),(bytes.fromhex(payload[2:])+bytes([255])*160,))[0]
                return payload,gross,(gas*gasprice+l1)*115//100,gas
            try:
                payload,gross,cost,gas=simulate(1)
                minimum=cost+int(0.01*10**18/price)+1
                item.update(sim_ok=True,sim_net_usd=(gross-cost)*price/10**18,gas=gas)
                z.update(sim_ok=True,sim_net_usd=item['sim_net_usd'])
                if gross<minimum: continue
                payload,gross,cost,gas=simulate(minimum)
                net=(gross-cost)*price/10**18
                item.update(sim_net_usd=net,gas=gas,min_profit=minimum)
                item['calldata'].update(selector=payload[:10],expiry=expiry,min_profit=minimum)
                z.update(sim_net_usd=net,calldata=item['calldata'])
                if net<=0.01 or gross<minimum or minimum<=cost: continue
                if int(rpc('eth_blockNumber',[]),16)>expiry-2: continue
                shots=state.setdefault('shots',{})
                if u in shots and shots[u]['amount']==amount: continue
                shots[u]={'block':height,'time':z['observed_at'],'amount':amount}
                r.update(positive=1,positive_verified=1,est_net_usd=net,sim_positive_step=1,intents=[{'chain':'base','data':payload,'why':'cbETH担保のWETH小口清算を同一経路で試算済み'}])
                break
            except Exception as exc:
                item['reason']=str(exc)[:100]
                item['sim_ok']=False
                z['sim_ok']=False
                r['errors']+=1
    except Exception as exc:
        r['errors']+=1
        z['last_error']=str(exc)[:120]
    return r
