import time
import requests
from eth_abi import encode, decode
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True
NAME = 'cx_optimism_dust_liquidation'
URL = 'http://127.0.0.1:8545/paper/optimism'
POOL = '0x794a61358d6845594f94dc1db02a252b5b4814ad'
PEER = '0x551c92e9ffc4f3120f139533a8dcadd05fa8cb7d'
WETH = '0x4200000000000000000000000000000000000006'
GPO = '0x420000000000000000000000000000000000000f'
VIRTUAL = '0x0000000000000000000000000000000000c0de71'
OWNER = '0x0000000000000000000000000000000000c0de72'
EXAMPLE = '0x137614f28f7c98cce10b78281b184d03455c0ef4c7784cdd43456e79d057227b'
ZERO = '0x' + '00' * 20


def digest(s):
    return keccak.new(digest_bits=256, data=s.encode()).digest()


def topic(s):
    return '0x' + digest(s).hex()


LIQ = topic('LiquidationCall(address,address,address,uint256,uint256,address,bool)')
BORROW = topic('Borrow(address,address,address,uint256,uint8,uint256,uint16)')
SWAP = topic('Swap(address,address,int256,int256,uint160,uint128,int24)')


def data(sig, types=(), args=()):
    return '0x' + (digest(sig)[:4] + encode(list(types), list(args))).hex()


def raw(s):
    return bytes.fromhex(s[2:])


def address(s):
    return '0x' + s[-40:].lower()


def step(state: dict) -> dict:
    end = time.monotonic() + 49
    out = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'latest': {'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown'}}
    latest = out['latest']
    calls = 0
    def rpc(method, params):
        nonlocal calls
        left = end - time.monotonic()
        if left < 1 or calls >= 38:
            raise TimeoutError('step_budget')
        calls += 1
        r = requests.post(URL, headers={'X-QD-Caller': NAME}, json={'jsonrpc':'2.0','id':calls,'method':method,'params':params}, timeout=min(3.5, left), allow_redirects=False)
        r.raise_for_status()
        j = r.json()
        if not isinstance(j, dict) or j.get('error') or j.get('result') is None:
            raise ValueError(str(j.get('error','empty_result') if isinstance(j,dict) else 'invalid_response')[:150])
        return j['result']
    def call(to, d, block, types):
        return decode(types, raw(rpc('eth_call',[{'to':to,'data':d},block])))
    def word(to, sig, block):
        return call(to, data(sig), block, ['uint256'])[0]
    def logs(a,b):
        v = rpc('eth_getLogs',[{'address':POOL,'fromBlock':hex(a),'toBlock':hex(b),'topics':[[LIQ,BORROW]]}])
        if not isinstance(v,list):
            raise ValueError('invalid_logs')
        return [x for x in v if isinstance(x,dict) and not x.get('removed')]
    def health(u,b):
        return call(POOL,data('getUserAccountData(address)',['address'],[u]),b,['uint256']*6)
    def learn(ev, receipt):
        t = ev['topics']
        if len(t) != 4 or t[0].lower() != LIQ or ev['address'].lower() != POOL:
            return
        amount, seized, who, atoken = decode(['uint256','uint256','address','bool'],raw(ev['data']))
        if who.lower() != PEER or atoken or not amount or not seized:
            return
        coll, debt, user = [address(x) for x in t[1:]]
        block = int(ev['blockNumber'],16)
        swaps = [x for x in receipt['logs'] if isinstance(x,dict) and x.get('topics') and x['topics'][0].lower() == SWAP]
        venue = ZERO
        if coll != debt:
            if len(swaps) != 1:
                latest['route_skip'] = 'not_single_v3'
                return
            sw = swaps[0]
            venue = sw['address'].lower()
            a = call(venue,data('token0()'),hex(block),['address'])[0].lower()
            b = call(venue,data('token1()'),hex(block),['address'])[0].lower()
            x,y = decode(['int256','int256'],raw(sw['data'])[:64])
            if not ((a == coll and b == debt and x > 0 > y) or (b == coll and a == debt and y > 0 > x)):
                latest['route_skip'] = 'swap_direction'
                return
            if max(x,y) > seized or -min(x,y) < amount:
                latest['route_skip'] = 'amount_mismatch'
                return
        elif swaps:
            return
        before = health(user,hex(block-1))
        if not before[1] or not 0 < before[5] < 10**18:
            latest['route_skip'] = 'pre_block_health_unconfirmed'
            return
        dc = word(coll,'decimals()',hex(block))
        dd = word(debt,'decimals()',hex(block))
        if max(dc,dd) > 36:
            return
        route = {'coll':coll,'debt':debt,'venue':venue,'amount':amount,'seized':seized,'hf':before[5],'debt_base':before[1],'coll_base':before[0],'decimals':dd,'coll_decimals':dc,'tx':ev['transactionHash'],'block':block,'user':user}
        routes = state.setdefault('routes',{})
        k = coll + ':' + debt
        if k not in routes or routes[k]['block'] <= block:
            routes[k] = route
        state['routes'] = dict(sorted(routes.items(),key=lambda x:x[1]['block'],reverse=True)[:8])
        latest['learned'] = route
    try:
        head = int(rpc('eth_blockNumber',[]),16)
        block = hex(head)
        latest['block'] = head
        watch = state.setdefault('watch',{})
        if not state.get('example_checked'):
            receipt = rpc('eth_getTransactionReceipt',[EXAMPLE])
            for e in receipt.get('logs',[]):
                if isinstance(e,dict) and e.get('topics') and e['topics'][0].lower() == LIQ:
                    learn(e,receipt)
            state['example_checked'] = True
        cursor = min(state.get('cursor',head-299),head)
        history = min(state.get('history',head-300),head-300)
        windows = []
        for _ in range(3):
            if cursor > head:
                break
            stop = min(cursor+99,head)
            windows.append((cursor,stop,False))
            cursor = stop+1
        for _ in range(2):
            if history < 1 or history < head-43200:
                history = head-300
            windows.append((max(0,history-99),history,True))
            history -= 100
        for a,b,old in windows:
            if time.monotonic() > end-24:
                break
            try:
                events = logs(a,b)
            except Exception as exc:
                out['errors'] += 1
                latest['log_error'] = str(exc)[:150]
                break
            for ev in events:
                t = ev.get('topics',[])
                if len(t) < 3:
                    continue
                if t[0].lower() == BORROW:
                    u = address(t[2])
                    debt = address(t[1])
                    k = u + ':' + debt
                    watch[k] = max(watch.get(k,0),int(ev['blockNumber'],16))
                elif t[0].lower() == LIQ and len(t) == 4:
                    u = address(t[3])
                    seen = state.setdefault('seen',{}).pop(u,None)
                    if seen:
                        taken = int(ev['blockNumber'],16)
                        latest['race'] = 'won_race' if seen['block'] < taken and seen['sim'] else 'lost_race' if seen['block'] >= taken else 'unknown'
                        latest['race_detail'] = {'found_block':seen['block'],'found_at':seen['time'],'taken_block':taken,'index':int(ev['transactionIndex'],16),'tx':ev['transactionHash']}
                    who = decode(['uint256','uint256','address','bool'],raw(ev['data']))[2]
                    if who.lower() == PEER and calls < 22:
                        receipt = rpc('eth_getTransactionReceipt',[ev['transactionHash']])
                        learn(ev,receipt)
            if old:
                state['history'] = a-1
            else:
                state['cursor'] = b+1
        state['watch'] = dict(sorted(watch.items(),key=lambda x:x[1],reverse=True)[:1500])
        routes = list(state.get('routes',{}).values())
        latest['routes'] = len(routes)
        latest['watching'] = len(state['watch'])
        if not routes:
            latest['reason'] = 'awaiting_verified_peer_liquidation'
            return out
        candidates = [(k.split(':')[0],r) for k in state['watch'] for r in routes if k.split(':')[1] == r['debt']]
        if not candidates:
            latest['reason'] = 'no_matching_borrow'
            return out
        pos = state.get('position',0) % len(candidates)
        for i in range(min(6,len(candidates))):
            if time.monotonic() > end-17 or calls >= 26:
                break
            user,r = candidates[(pos+i)%len(candidates)]
            state['position'] = (pos+i+1)%len(candidates)
            h = health(user,block)
            if not h[1] or not 0 < h[5] < 10**18 or h[5] > r['hf'] or h[1] > r['debt_base']*3:
                continue
            provider = call(POOL,data('ADDRESSES_PROVIDER()'),block,['address'])[0]
            oracle = call(provider,data('getPriceOracle()'),block,['address'])[0]
            def price(token):
                return call(oracle,data('getAssetPrice(address)',['address'],[token]),block,['uint256'])[0]
            debt_price = price(r['debt'])
            eth_price = price(WETH)
            base = word(oracle,'BASE_CURRENCY_UNIT()',block)
            if min(debt_price,eth_price,base) <= 0:
                raise ValueError('price_unavailable')
            amount = min(r['amount'],h[1]*10**r['decimals']//debt_price)
            if amount <= 0:
                continue
            out['opportunities'] += 1
            latest.update({'borrower':user,'hf':h[5],'collateral':r['coll'],'debt':r['debt'],'venue':r['venue'],'repay':amount,'evidence_tx':r['tx'],'detected_at':int(time.time())})
            state.setdefault('seen',{})[user] = {'block':head,'time':latest['detected_at'],'sim':False}
            state['seen'] = dict(list(state['seen'].items())[-200:])
            runtime = state.get('compiled_runtime','')
            if not isinstance(runtime,str) or not runtime.startswith('0x') or len(runtime) < 100:
                latest['reason'] = 'compiled_runtime_unavailable'
                break
            raw(runtime)
            gas_price = int(rpc('eth_gasPrice',[]),16)
            if gas_price <= 0:
                raise ValueError('gas_price_unavailable')
            unit = 10**r['decimals']
            def entry(minimum):
                return data('execute(address,address,address,address,uint256,uint256,uint256)',['address','address','address','address','uint256','uint256','uint256'],[user,r['coll'],r['debt'],r['venue'],amount,minimum,head+12])
            def tx(d):
                return {'from':OWNER,'to':VIRTUAL,'data':d,'gas':hex(1500000),'gasPrice':hex(gas_price)}
            def slot(n):
                return '0x'+format(n,'064x')
            override = {VIRTUAL:{'code':runtime,'state':{slot(0):slot(int(OWNER,16)),slot(1):slot(int(POOL,16))}},OWNER:{'balance':hex(10**19)}}
            def simulate(d):
                return decode(['uint256'],raw(rpc('eth_call',[tx(d),block,override])))[0]
            probe = entry(1)
            latest['calldata'] = {'selector':probe[:10],'bytes':len(raw(probe)),'deadline_block':head+12}
            try:
                gross = simulate(probe)
                gas = int(rpc('eth_estimateGas',[tx(probe),block,override]),16)
                if not 21000 <= gas <= 1500000:
                    raise ValueError('gas_out_of_range')
                l1 = call(GPO,data('getL1FeeUpperBound(uint256)',['uint256'],[len(raw(probe))+160]),block,['uint256'])[0]
                if l1 <= 0:
                    raise ValueError('l1_fee_unavailable')
                fee = (gas*gas_price*12+9)//10 + l1
                cost = (fee*eth_price*unit + 10**18*debt_price-1)//(10**18*debt_price)
                safety = (base*unit+100*debt_price-1)//(100*debt_price)
                minimum = cost+safety
                latest.update({'gas':gas,'gas_price':gas_price,'l1_fee_wei':l1,'gross_raw':gross,'min_profit':minimum,'sim_net_usd':(gross-cost)*debt_price/(unit*base)})
                if gross < minimum:
                    latest['reason'] = 'below_cost_and_safety'
                    break
                final = entry(minimum)
                latest['calldata'] = {'selector':final[:10],'bytes':len(raw(final)),'deadline_block':head+12,'min_profit':minimum}
                actual = simulate(final)
                final_gas = int(rpc('eth_estimateGas',[tx(final),block,override]),16)
                if not 21000 <= final_gas <= 1500000:
                    raise ValueError('final_gas_out_of_range')
                final_fee = (final_gas*gas_price*12+9)//10+l1
                net = actual*debt_price/(unit*base)-final_fee*eth_price/(10**18*base)
                latest.update({'sim_ok':True,'sim_net_usd':net,'gas':final_gas,'gross_raw':actual})
                if net >= 0.01 and actual >= minimum and int(rpc('eth_blockNumber',[]),16) <= head+12:
                    out.update({'est_net_usd':net,'positive':1,'sim_positive_step':1,'intents':[{'chain':'optimism','data':final,'why':'実測経路の清算を同一calldataで試算し費用控除後に黒字'}]})
                    state['seen'][user]['sim'] = True
                break
            except Exception as exc:
                latest['reason'] = 'simulation_failed'
                latest['sim_error'] = str(exc)[:160]
                if 'revert' not in str(exc).lower():
                    out['errors'] += 1
                break
    except Exception as exc:
        out['errors'] += 1
        latest['last_error'] = str(exc)[:160]
    finally:
        latest['rpc_calls'] = calls
        latest['elapsed_sec'] = round(49-end+time.monotonic(),3)
    return out
