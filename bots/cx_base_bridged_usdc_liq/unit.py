import time
import math
import requests
from eth_abi import encode, decode
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True
NAME = 'cx_base_bridged_usdc_liq'
URL = 'http://127.0.0.1:8545/paper/base'
D = '0x225886c9beb5eee254f79d58bbd80cf9f200d4d0'
C = '0x5f5c479fe590cd4442a05ae4a941dd991a633b8e'
U = '0x833589fcd6edb6e08f4c7c32d4f71b54bda02913'
B = '0xd9aaec86b65d86f6a7b5b1b0c42ffa531710b6ca'
W = '0x4200000000000000000000000000000000000006'
M = '0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb'
P = '0x98c7a2338336d2d354663246f64676009c7bda97'
Q = '0xd0b53d9277642d899df5c87a3966a349a798f224'
PEER = '0x6039b010413ee82c3a7d012e93f57604247e7403'
TX = '0xfd143def5151281c2a42730582fb39f270fd807270b9b406afb045ade01252c1'
USER = '0x2c44067ec3b865d87cec4d1db1c1a49970a527d9'
TEMP = '0x0000000000000000000000000000000000c0d301'
OWNER = '0x0000000000000000000000000000000000c0d302'
GPO = '0x420000000000000000000000000000000000000f'
GAS = 1100000


def digest(s):
    return keccak.new(digest_bits=256, data=s.encode()).digest()


def topic(s):
    return '0x' + digest(s).hex()


def calldata(sig, types=(), values=()):
    return '0x' + (digest(sig)[:4] + encode(list(types), list(values))).hex()


def raw(s):
    if not isinstance(s, str) or not s.startswith('0x'):
        raise ValueError('invalid_hex')
    return bytes.fromhex(s[2:])


LIQ = topic('LiquidateBorrow(address,address,uint256,address,uint256)')
BORROW = topic('Borrow(address,uint256,uint256,uint256)')
SWAP = topic('Swap(address,address,int256,int256,uint160,uint128,int24)')
FLASH = topic('FlashLoan(address,address,uint256)')


def liquidation(log):
    ts = log['topics']
    if log['address'].lower() != D or ts[0].lower() != LIQ:
        return None
    if len(ts) == 1:
        return decode(['address','address','uint256','address','uint256'], raw(log['data']))
    if len(ts) == 3:
        amount, coll, seized = decode(['uint256','address','uint256'], raw(log['data']))
        return ('0x'+ts[1][-40:].lower(), '0x'+ts[2][-40:].lower(), amount, coll, seized)
    if len(ts) == 4:
        amount, seized = decode(['uint256','uint256'], raw(log['data']))
        return ('0x'+ts[1][-40:].lower(), '0x'+ts[2][-40:].lower(), amount, '0x'+ts[3][-40:].lower(), seized)
    raise ValueError('liquidation_layout')


def step(state: dict) -> dict:
    start = time.monotonic()
    latest = {'chain':'base','market':D,'sim_ok':False,'sim_net_usd':None,'calldata':None,'race':[],'attempts':[],'rpc':0}
    out = {'opportunities':0,'est_net_usd':0.0,'positive':0,'errors':0,'latest':latest}
    def remaining():
        t = 49 - (time.monotonic()-start)
        if t < 1:
            raise TimeoutError('step_budget')
        return min(3.5,t)
    def rpc(method, params):
        latest['rpc'] += 1
        if latest['rpc'] > 55:
            raise TimeoutError('rpc_budget')
        j = requests.post(URL,headers={'X-QD-Caller':NAME},json={'jsonrpc':'2.0','id':latest['rpc'],'method':method,'params':params},timeout=remaining()).json()
        if not isinstance(j,dict) or j.get('error') or j.get('result') is None:
            raise RuntimeError(str(j.get('error','missing_result') if isinstance(j,dict) else 'invalid_rpc')[:180])
        return j['result']
    def call(to,sig,types=(),args=(),returns=('uint256',),block=None):
        result = rpc('eth_call',[{'to':to,'data':calldata(sig,types,args)},block or tag])
        vals = decode(list(returns),raw(result))
        return vals[0] if len(vals)==1 else vals
    def addr(to,sig):
        return call(to,sig,returns=('address',)).lower()
    def logs(lo,hi):
        return rpc('eth_getLogs',[{'address':D,'fromBlock':hex(lo),'toBlock':hex(hi),'topics':[[BORROW,LIQ]]}])
    try:
        head = int(rpc('eth_blockNumber',[]),16)
        tag = hex(head)
        latest['block'] = head
        if not state.get('evidence_v1'):
            rec = rpc('eth_getTransactionReceipt',[TX])
            if int(rec['status'],16)!=1 or int(rec['blockNumber'],16)!=71167640:
                raise ValueError('evidence_receipt')
            match = False
            swaps = []
            flash = False
            for log in rec['logs']:
                ts = log.get('topics',[])
                if not ts:
                    continue
                a = log['address'].lower()
                t = ts[0].lower()
                if a==D and t==LIQ:
                    x = liquidation(log)
                    match = match or (x[0]==PEER and x[1]==USER and x[2]==209887 and x[3]==C and x[4]>0)
                if a in (P,Q) and t==SWAP:
                    x,y = decode(['int256','int256'],raw(log['data'])[:64])
                    swaps.append((a,x,y))
                if a==M and t==FLASH and len(ts)>=3:
                    flash = ('0x'+ts[1][-40:].lower()==PEER and '0x'+ts[2][-40:].lower()==U and int(log['data'],16)>0)
            if not match or not flash or swaps != [(P,209917,-209887),(Q,160714310040363,-220297)]:
                raise ValueError('evidence_route_mismatch')
            if [addr(D,'underlying()'),addr(C,'underlying()'),addr(P,'token0()'),addr(P,'token1()'),addr(Q,'token0()'),addr(Q,'token1()')] != [B,W,U,B,W,U]:
                raise ValueError('asset_or_pool_mismatch')
            if [call(a,'decimals()') for a in (U,B,W)] != [6,6,18]:
                raise ValueError('decimals_mismatch')
            ctrl = addr(D,'comptroller()')
            if ctrl != addr(C,'comptroller()'):
                raise ValueError('controller_mismatch')
            hist = hex(71167639)
            prior = call(D,'borrowBalanceStored(address)',['address'],[USER],block=hist)
            e,l,s = call(ctrl,'getAccountLiquidity(address)',['address'],[USER],['uint256']*3,hist)
            if e or not prior or not s or l:
                raise ValueError('historical_shortfall_unconfirmed')
            state['evidence_v1'] = {'ctrl':ctrl,'shortfall':s,'debt':prior,'repay':209887,'route':[P,Q]}
        ref = state['evidence_v1']
        latest['reference'] = ref
        ctrl = ref['ctrl']
        watch = state.setdefault('watch',{})
        shots = state.setdefault('shots',{})
        watch.setdefault(USER,71167640)
        end = head-60
        cursor = state.get('cursor',end-299)
        width = state.get('width',300)
        for _ in range(3):
            if cursor>end:
                break
            high = min(end,cursor+width-1)
            try:
                rows = logs(cursor,high)
            except RuntimeError as exc:
                if width<=10:
                    raise
                width = max(10,width//2)
                state['width'] = width
                latest['range_retry'] = str(exc)[:100]
                continue
            for log in rows:
                if log.get('removed'):
                    continue
                n = int(log['blockNumber'],16)
                ts = log['topics']
                if ts[0].lower()==BORROW:
                    who = ('0x'+ts[1][-40:].lower()) if len(ts)>1 else decode(['address'],raw(log['data'])[:32])[0]
                    watch[who] = n
                else:
                    peer,who,amt,coll,seized = liquidation(log)
                    if coll!=C:
                        continue
                    old = shots.get(who)
                    race = 'unknown'
                    if old and old['block']<n and old['ok']:
                        race = 'won_race'
                    elif old and old['block']>=n:
                        race = 'lost_race'
                    latest['race'].append({'user':who,'detected':old,'taken_block':n,'index':int(log['transactionIndex'],16),'race':race,'peer':peer,'repay':amt})
                    if old and old['block']<=n:
                        shots.pop(who,None)
                    watch[who] = n
            cursor = high+1
            state['cursor'] = cursor
        latest['lag_blocks'] = max(0,end-cursor+1)
        if len(watch)>400:
            watch = dict(sorted(watch.items(),key=lambda z:z[1],reverse=True)[:400])
            state['watch'] = watch
        state['shots'] = shots = {a:v for a,v in shots.items() if head-v['block']<43200}
        users = list(watch)
        latest['watching'] = len(users)
        if not users:
            return out
        pos = state.get('pos',0)%len(users)
        close = call(ctrl,'closeFactorMantissa()')
        if not 0<close<=10**18:
            raise ValueError('close_factor')
        for i in range(min(6,len(users))):
            if time.monotonic()-start>38 or latest['rpc']>42:
                break
            who = users[(pos+i)%len(users)]
            state['pos'] = (pos+i+1)%len(users)
            e,l,s = call(ctrl,'getAccountLiquidity(address)',['address'],[who],['uint256']*3)
            if e or l or not s:
                continue
            debt = call(D,'borrowBalanceStored(address)',['address'],[who])
            bal = call(C,'balanceOf(address)',['address'],[who])
            if not debt or not bal:
                continue
            repay = min(debt*close//10**18,debt*ref['repay']//ref['debt'],209887*10)
            if repay<1:
                continue
            err,seize = call(ctrl,'liquidateCalculateSeizeTokens(address,address,uint256)',['address','address','uint256'],[D,C,repay],['uint256','uint256'])
            if err or not seize:
                continue
            if seize>bal:
                repay = repay*bal//seize*999//1000
            if not repay:
                continue
            out['opportunities'] += 1
            a = {'user':who,'shortfall':s,'debt':debt,'collateral_units':bal,'repay':repay,'block':head,'time':int(time.time()),'sim_ok':False,'sim_net_usd':None}
            latest['attempts'].append(a)
            shots.setdefault(who,{'block':head,'time':a['time'],'ok':False})
            runtime = state.get('runtime_code')
            if not runtime and state.get('deployed_address'):
                runtime = rpc('eth_getCode',[state['deployed_address'],tag])
            if not runtime or len(raw(runtime))<100:
                a['reason'] = 'runtime_code_required'
                latest['reason'] = a['reason']
                out['errors'] += 1
                break
            prices = requests.get('https://coins.llama.fi/prices/current/coingecko:ethereum,base:'+U,timeout=remaining()).json()['coins']
            eth = prices['coingecko:ethereum']
            usd = prices['base:'+U]
            if any(abs(time.time()-float(v['timestamp']))>1800 or not math.isfinite(float(v['price'])) or float(v['price'])<=0 for v in (eth,usd)):
                raise ValueError('price_stale')
            ep,up = float(eth['price']),float(usd['price'])
            gp = int(rpc('eth_gasPrice',[]),16)
            if gp<=0:
                raise ValueError('gas_price')
            max_in = (repay*209917*1005+209887000-1)//209887000
            sig = 'run(address,uint256,uint256,uint256,uint256)'
            types = ['address','uint256','uint256','uint256','uint256']
            expiry = head+30
            def entry(floor):
                return calldata(sig,types,[who,repay,max_in,floor,expiry])
            l1 = call(GPO,'getL1FeeUpperBound(uint256)',['uint256'],[len(raw(entry(1)))+150])
            gas_usd = (GAS*gp+l1)*ep/1e18
            floor = max(1,math.ceil((gas_usd+0.01)*1e6/up))
            data = entry(floor)
            summary = {'selector':data[:10],'bytes':len(raw(data)),'hash':'0x'+keccak.new(digest_bits=256,data=raw(data)).hexdigest(),'repay':repay,'max_in':max_in,'min_profit':floor,'expiry':expiry}
            latest['calldata'] = a['calldata'] = summary
            a['gas_upper_usd'] = gas_usd
            slots = {'0x'+format(i,'064x'):'0x'+format(int(v,16),'064x') for i,v in enumerate([OWNER,M,D,C,U,B,W,P,Q])}
            override = {TEMP:{'code':runtime,'state':slots}}
            tx = {'from':OWNER,'to':TEMP,'gas':hex(GAS),'data':data,'value':'0x0'}
            try:
                result = rpc('eth_call',[tx,tag,override])
                profit = decode(['uint256'],raw(result))[0]
                if profit<floor:
                    raise ValueError('profit_floor')
            except RuntimeError as exc:
                a['reason'] = str(exc)[:150]
                if 'revert' not in str(exc).lower():
                    out['errors'] += 1
                continue
            net = profit*up/1e6-gas_usd
            a.update(sim_ok=True,sim_net_usd=net,profit_raw=profit)
            latest.update(sim_ok=True,sim_net_usd=net)
            if net>0 and int(rpc('eth_blockNumber',[]),16)<=expiry:
                shots[who] = {'block':head,'time':a['time'],'ok':True}
                out.update(positive=1,est_net_usd=net,sim_positive_step=1,intents=[{'chain':'base','data':data,'why':'旧USDC借入を清算し実例の2プールで換金、費用控除後プラス'}])
                break
    except Exception as exc:
        out['errors'] += 1
        latest['last_error'] = type(exc).__name__+': '+str(exc)[:180]
    latest['elapsed_sec'] = round(time.monotonic()-start,3)
    return out
