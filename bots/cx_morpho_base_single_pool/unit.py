import time
import requests
from Crypto.Hash import keccak
from eth_abi import encode, decode

INTERVAL_SEC = 600
ENABLED = True
NAME = 'cx_morpho_base_single_pool'
URL = 'http://127.0.0.1:8545/paper/base'
M = '0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb'
PEER = '0x1a19a7efc4ff70c6330eec58c2a75d3134d00005'
WETH = '0x4200000000000000000000000000000000000006'
SIM = '0x0000000000000000000000000000000000c0de91'
OWNER = '0x0000000000000000000000000000000000c0de92'
PARAM = '(address,address,address,address,uint256)'

def digest(s):
    return keccak.new(digest_bits=256, data=s.encode()).digest()

def topic(s):
    return '0x' + digest(s).hex()

def data(sig, types=(), values=()):
    return '0x' + (digest(sig)[:4] + encode(list(types), list(values))).hex()

def word(a):
    return '0x' + a[2:].lower().zfill(64)

def raw(x):
    return bytes.fromhex(x[2:])

LIQ = topic('Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)')
BORROW = topic('Borrow(bytes32,address,address,address,uint256,uint256)')
SWAP = topic('Swap(address,address,int256,int256,uint160,uint128,int24)')
TRANSFER = topic('Transfer(address,address,uint256)')

class Relay:
    def __init__(self):
        self.end = time.monotonic() + 49
        self.n = 0
        self.s = requests.Session()
        self.s.headers.update({'X-QD-Caller': NAME})

    def rpc(self, method, params):
        left = self.end - time.monotonic()
        if left < 1 or self.n >= 65:
            raise TimeoutError('step_budget')
        self.n += 1
        r = self.s.post(URL, json={'jsonrpc':'2.0','id':self.n,'method':method,'params':params}, timeout=min(3.5,left))
        r.raise_for_status()
        j = r.json()
        if not isinstance(j,dict) or j.get('error') or j.get('result') is None:
            raise ValueError(str(j.get('error','empty_result') if isinstance(j,dict) else 'invalid_response')[:180])
        return j['result']

    def call(self, address, sig, types, values, out, block):
        result = self.rpc('eth_call',[{'to':address,'data':data(sig,types,values)},block])
        return decode(out,raw(result))

    def logs(self, lo, hi, topics):
        return self.rpc('eth_getLogs',[{'address':M,'fromBlock':hex(lo),'toBlock':hex(hi),'topics':topics}])

def market(r, mid, block):
    p = r.call(M,'idToMarketParams(bytes32)',['bytes32'],[raw(mid)],['address','address','address','address','uint256'],block)
    if '0x'+keccak.new(digest_bits=256,data=encode([PARAM],[p])).hexdigest() != mid.lower():
        raise ValueError('market_id_mismatch')
    return p

def learn(r, log, block):
    t = log['topics']
    if len(t)!=4 or t[2].lower()!=word(PEER):
        return None
    mid = t[1].lower()
    amounts = decode(['uint256']*5,raw(log['data']))
    repaid, shares, seized = amounts[:3]
    if not repaid or not shares or not seized or amounts[3]:
        return None
    receipt = r.rpc('eth_getTransactionReceipt',[log['transactionHash']])
    if int(receipt['status'],16)!=1:
        return None
    ls = receipt['logs']
    if sum(1 for x in ls if x['address'].lower()==M and x['topics'] and x['topics'][0].lower()==LIQ)!=1:
        return None
    swaps = [x for x in ls if x['topics'] and x['topics'][0].lower()==SWAP]
    if len(swaps)!=1:
        return None
    p = market(r,mid,block)
    pool = swaps[0]['address'].lower()
    token0 = r.call(pool,'token0()',[],[],['address'],block)[0]
    token1 = r.call(pool,'token1()',[],[],['address'],block)[0]
    if {token0,token1}!={p[0],p[1]}:
        return None
    a,b = decode(['int256','int256'],raw(swaps[0]['data'])[:64])
    amount_in,amount_out = (a,-b) if token0==p[1] else (b,-a)
    if amount_in!=seized or amount_out<=repaid:
        return None
    def moved(token,src,dst,amount):
        return any(x['address'].lower()==token and len(x['topics'])==3 and x['topics'][0].lower()==TRANSFER and x['topics'][1].lower()==word(src) and x['topics'][2].lower()==word(dst) and int(x['data'],16)==amount for x in ls)
    if not moved(p[1],PEER,pool,amount_in) or not moved(p[0],pool,PEER,amount_out):
        return None
    user = '0x'+t[3][-40:].lower()
    before = hex(int(log['blockNumber'],16)-1)
    pos = r.call(M,'position(bytes32,address)',['bytes32','address'],[raw(mid),user],['uint256','uint128','uint128'],before)
    if pos[1]<shares or not pos[2]:
        return None
    return {'mid':mid,'pool':pool,'tx':log['transactionHash'],'block':int(log['blockNumber'],16),'user':user,'repaid':repaid,'shares':shares,'prior_shares':pos[1],'seized':seized,'out':amount_out,'params':list(p)}

def price_usd(token, r):
    left = r.end-time.monotonic()
    if left<2:
        raise TimeoutError('price_budget')
    ids = list(dict.fromkeys(['base:'+token,'base:'+WETH]))
    response = requests.get('https://coins.llama.fi/prices/current/'+','.join(ids),timeout=min(left,4))
    response.raise_for_status()
    coins = response.json()['coins']
    values=[]
    for k in ['base:'+token,'base:'+WETH]:
        c=coins[k]
        v=float(c['price'])
        if not 0<v<1e9 or abs(time.time()-float(c['timestamp']))>1800 or float(c.get('confidence',1))<0.8:
            raise ValueError('price_unusable')
        values.append(v)
    return values

def step(state: dict) -> dict:
    r=Relay()
    latest={'sim_ok':False,'sim_net_usd':None,'calldata':None,'race':'unknown','attempts':[]}
    out={'opportunities':0,'est_net_usd':0.0,'positive':0,'errors':0,'latest':latest}
    try:
        head=int(r.rpc('eth_blockNumber',[]),16)
        height=head-3
        block=hex(height)
        latest.update(block=height,observed_at=int(time.time()))
        ref=state.get('reference')
        if not ref:
            end=min(height,int(state.get('learn_end',height)))
            span=min(500,int(state.get('span',500)))
            for _ in range(8):
                if end<height-43200:
                    state['learn_end']=height
                    break
                lo=max(0,end-span+1)
                try:
                    logs=r.logs(lo,end,[LIQ,None,word(PEER)])
                except ValueError:
                    state['span']=max(10,span//2)
                    raise
                for event in reversed(logs):
                    ref=learn(r,event,block)
                    if ref:
                        state['reference']=ref
                        state['users']=[ref['user']]
                        state['scan_end']=height
                        break
                if ref:
                    break
                end=lo-1
                state['learn_end']=end
            if not ref:
                latest['reason']='no_verified_direct_route_yet'
                return out
        latest['reference']=ref
        mid=ref['mid']
        p=market(r,mid,block)
        if list(p)!=ref['params']:
            raise ValueError('params_changed')
        users=state.setdefault('users',[])
        end=min(height,int(state.get('scan_end',height)))
        if end<height-43200:
            end=height
        span=min(500,int(state.get('span',500)))
        for _ in range(3):
            lo=max(0,end-span+1)
            try:
                logs=r.logs(lo,end,[[BORROW,LIQ],mid])
            except ValueError:
                state['span']=max(10,span//2)
                raise
            for event in logs:
                ts=event['topics']
                if ts[0].lower()==BORROW:
                    user='0x'+ts[2][-40:].lower()
                else:
                    user='0x'+ts[3][-40:].lower()
                    shot=state.get('shots',{}).get(user)
                    if shot:
                        taken=int(event['blockNumber'],16)
                        if taken>=shot['block']:
                            latest['race']={'result':'won_race' if taken>shot['block']+1 else 'unknown','observed_block':shot['block'],'taken_block':taken,'index':int(event['transactionIndex'],16),'tx':event['transactionHash']}
                            state['shots'].pop(user,None)
                if user not in users:
                    users.append(user)
            end=lo-1
            state['scan_end']=end
        state['users']=users=users[-600:]
        latest['watching']=len(users)
        m=r.call(M,'market(bytes32)',['bytes32'],[raw(mid)],['uint128']*6,block)
        oracle=r.call(p[2],'price()',[],[],['uint256'],block)[0]
        if not oracle or not m[3]:
            latest['reason']='empty_market_or_price'
            return out
        decimals=r.call(p[0],'decimals()',[],[],['uint8'],block)[0]
        if decimals>36:
            raise ValueError('decimals_out_of_range')
        start=int(state.get('cursor',0))%max(1,len(users))
        for i in range(min(12,len(users))):
            if time.monotonic()>r.end-8:
                break
            user=users[(start+i)%len(users)]
            state['cursor']=(start+i+1)%len(users)
            pos=r.call(M,'position(bytes32,address)',['bytes32','address'],[raw(mid),user],['uint256','uint128','uint128'],block)
            debt=(pos[1]*(m[2]+1)+m[3]+1000000-1)//(m[3]+1000000)
            limit=(pos[2]*oracle//10**36)*p[4]//10**18
            if not debt or not pos[2] or debt<=limit:
                continue
            shares=min(pos[1],max(1,pos[1]*ref['shares']//ref['prior_shares']))
            repay=(shares*(m[2]+1)+m[3]+1000000-1)//(m[3]+1000000)
            if repay>ref['repaid']*3 or repay*3<ref['repaid']:
                continue
            out['opportunities']+=1
            row={'user':user,'health':limit/debt,'repay':repay,'shares':shares,'collateral':pos[2],'sim_ok':False,'sim_net_usd':None}
            latest['attempts'].append(row)
            runtime=state.get('runtime_code','')
            if not isinstance(runtime,str) or not runtime.startswith('0x') or len(runtime)<100:
                row['reason']='compiled_runtime_unavailable'
                latest['reason']=row['reason']
                continue
            loan_price,eth_price=price_usd(p[0],r)
            gas_price=int(r.rpc('eth_gasPrice',[]),16)
            if gas_price<=0:
                raise ValueError('invalid_gas_price')
            expiry=height+30
            override={SIM:{'code':runtime,'stateDiff':{'0x'+'00'*32:word(OWNER),'0x'+format(1,'064x'):word(M)}}}
            def transaction(minimum):
                payload=data('run('+PARAM+',address,address,uint256,uint256,uint256,uint256)',[PARAM,'address','address','uint256','uint256','uint256','uint256'],[p,user,ref['pool'],shares,repay*101//100+2,minimum,expiry])
                return {'from':OWNER,'to':SIM,'data':payload,'gas':hex(1500000)}
            tx=transaction(1)
            row['calldata']={'selector':tx['data'][:10],'market':mid,'pool':ref['pool'],'borrower':user,'shares':shares,'expiry':expiry}
            latest['calldata']=row['calldata']
            try:
                preview=decode(['uint256','uint256'],raw(r.rpc('eth_call',[tx,block,override])))
                gas=preview[1]+65000
                if gas>1500000:
                    raise ValueError('gas_cap')
                fee_oracle='0x420000000000000000000000000000000000000f'
                l1=r.call(fee_oracle,'getL1FeeUpperBound(uint256)',['uint256'],[len(raw(tx['data']))+140],['uint256'],block)[0]
                gas_usd=(gas*gas_price+l1)*eth_price/1e18
                minimum=int((gas_usd+0.01)*10**decimals/loan_price)+1
                tx=transaction(minimum)
                row['calldata']['minProfit']=minimum
                row['calldata']['hash']='0x'+keccak.new(digest_bits=256,data=raw(tx['data'])).hexdigest()
                profit,used=decode(['uint256','uint256'],raw(r.rpc('eth_call',[tx,block,override])))
                cost=((used+65000)*gas_price+l1)*eth_price/1e18
                net=profit*loan_price/10**decimals-cost
                row.update(sim_ok=True,sim_net_usd=net,gas_usd=cost,profit_raw=profit)
                latest.update(sim_ok=True,sim_net_usd=net)
                if net>0.01 and profit>=minimum and used+65000<=1500000:
                    shots=state.setdefault('shots',{})
                    if user in shots and shots[user]['expiry']>=height:
                        row['reason']='already_counted'
                        continue
                    shots[user]={'block':height,'expiry':expiry,'time':int(time.time())}
                    out.update(positive=1,est_net_usd=net,sim_positive_step=1,intents=[{'chain':'base','data':tx['data'],'why':'Morpho単一V3経路の返済後利益を確認'}])
                    break
            except (ValueError,requests.RequestException) as e:
                row['reason']=str(e)[:160]
                if 'revert' not in str(e).lower():
                    out['errors']+=1
        if not out['opportunities']:
            latest['reason']='no_matching_unhealthy_borrower'
    except Exception as e:
        out['errors']+=1
        latest['last_error']=str(e)[:200]
    finally:
        latest['rpc_calls']=r.n
        r.s.close()
    return out
