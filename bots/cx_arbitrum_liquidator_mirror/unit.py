import time
import requests
from eth_abi import encode, decode
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True
NAME = 'cx_arbitrum_liquidator_mirror'
URL = 'http://127.0.0.1:8545/paper/arbitrum'
POOL = '0x794a61358d6845594f94dc1db02a252b5b4814ad'
PEER = '0x33de76a8172e84c8bc973b1eb1ad677b2e7bb4d1'
PAPER = '0x000000000000000000000000000000000000c0de'
SEEDS = ['0x538824fb382fd1561acd0c8803d7a60fb4fb153b5f563deda88e08e99821b567', '0x743aff52415a5be4ae7390cff1f686ace6a13e37ea2f391fd54ee4383ae0dbe5']
WETH = '0x82af49447d8a07e3bd95bd0d56f35241523fbab1'


def digest(s):
    return keccak.new(digest_bits=256, data=s.encode()).hexdigest()


def calldata(sig, types, args):
    return '0x' + digest(sig)[:8] + encode(types, args).hex()


LIQ = '0x' + digest('LiquidationCall(address,address,address,uint256,uint256,address,bool)')
BORROW = '0x' + digest('Borrow(address,address,address,uint256,uint8,uint256,uint16)')
SWAP = '0x' + digest('Swap(address,address,int256,int256,uint160,uint128,int24)')


def address(topic):
    return '0x' + topic[-40:].lower()


def raw(value):
    return bytes.fromhex(value[2:])


def liquidation(log):
    t = log['topics']
    if log['address'].lower() != POOL or len(t) != 4 or t[0].lower() != LIQ:
        return None
    paid, seized, who, receipt = decode(['uint256','uint256','address','bool'], raw(log['data']))
    return {'collateral':address(t[1]), 'debt':address(t[2]), 'user':address(t[3]), 'paid':paid, 'seized':seized, 'who':who.lower(), 'atoken':receipt, 'block':int(log['blockNumber'],16), 'index':int(log['transactionIndex'],16), 'tx':log['transactionHash']}


def step(state: dict) -> dict:
    started = time.monotonic()
    latest = {'market':'aave_arbitrum','peer':PEER,'sim_ok':False,'sim_net_usd':None,'calldata':None,'attempts':[],'won_race':0,'lost_race':0,'unknown':0,'rpc':0,'skips':{}}
    out = {'opportunities':0,'est_net_usd':0.0,'positive':0,'errors':0,'latest':latest}
    profiles = state.setdefault('profiles',{})
    watchers = state.setdefault('watchers',{})
    pending = state.setdefault('pending',{})
    seen = state.setdefault('seen',[])
    session = requests.Session()
    session.trust_env = False
    session.headers.update({'X-QD-Caller':NAME})

    def skip(key):
        latest['skips'][key] = latest['skips'].get(key,0) + 1

    def rpc(method, params):
        left = 47 - (time.monotonic()-started)
        if left < 1 or latest['rpc'] >= 52:
            raise TimeoutError('step_budget')
        latest['rpc'] += 1
        r = session.post(URL,json={'jsonrpc':'2.0','id':latest['rpc'],'method':method,'params':params},timeout=min(3.0,left/2),allow_redirects=False)
        r.raise_for_status()
        j = r.json()
        if 'error' in j:
            raise ValueError(str(j['error'].get('message','rpc_error'))[:120])
        return j['result']

    def call(to, data, block):
        return raw(rpc('eth_call',[{'to':to,'data':data},block]))

    def account(user, block):
        data = calldata('getUserAccountData(address)',['address'],[user])
        return decode(['uint256']*6,call(POOL,data,block))

    def token(pool, number, block):
        return decode(['address'],call(pool,'0x'+digest('token'+str(number)+'()')[:8],block))[0].lower()

    def reserve(asset, block):
        payload = calldata('getReserveData(address)',['address'],[asset])
        data = call(POOL,payload,block)
        if len(data) < 352:
            raise ValueError('reserve_layout')
        return [address(data[i*32:(i+1)*32].hex()) for i in (8,9,10)]

    def balance(asset, user, block):
        if int(asset,16) == 0:
            return 0
        return int.from_bytes(call(asset,calldata('balanceOf(address)',['address'],[user]),block),'big')

    def learn(receipt):
        if not receipt or receipt.get('status') != '0x1':
            skip('missing_receipt')
            return
        events = [liquidation(x) for x in receipt['logs'] if x.get('topics') and x['topics'][0].lower() == LIQ]
        events = [x for x in events if x and x['who'] == PEER]
        if len(events) != 1:
            skip('ambiguous_liquidation')
            return
        e = events[0]
        if e['atoken'] or not e['paid'] or not e['seized']:
            skip('unsupported_settlement')
            return
        before = hex(e['block']-1)
        a = account(e['user'],before)
        e['hf_before'] = a[5]
        e['debt_base_before'] = a[1]
        e['collateral_base_before'] = a[0]
        e['route'] = []
        swaps = [x for x in receipt['logs'] if x.get('topics') and x['topics'][0].lower() == SWAP]
        if len(swaps) == 1:
            s = swaps[0]
            p = s['address'].lower()
            t0,t1 = token(p,0,before),token(p,1,before)
            d0,d1 = decode(['int256','int256'],raw(s['data'])[:64])
            if d0*d1 < 0:
                src,dst = (t0,t1) if d0 > 0 else (t1,t0)
                if src == e['collateral'] and dst == e['debt']:
                    e['route'] = [{'pool':p,'in':src,'out':dst,'amount_in':max(d0,d1),'amount_out':-min(d0,d1)}]
        profiles[e['tx']] = e
        watchers[e['user']] = e['block']
        if not e['route']:
            skip('route_unresolved')
        if a[5] >= 10**18:
            skip('preblock_hf_not_liquidatable')

    try:
        head = int(rpc('eth_blockNumber',[]),16)
        block = hex(head)
        latest['block'] = head
        latest['observed_at'] = int(time.time())
        start = max(0,min(head,state.get('cursor',head-1800)+1))
        end = min(head,start+1999)
        logs = rpc('eth_getLogs',[{'address':POOL,'fromBlock':hex(start),'toBlock':hex(end),'topics':[[LIQ,BORROW]]}])
        queue = state.setdefault('queue',list(SEEDS))
        for log in logs:
            if log.get('removed') or not log.get('topics'):
                continue
            t = log['topics']
            if t[0].lower() == BORROW and len(t) >= 3:
                watchers[address(t[2])] = int(log['blockNumber'],16)
                continue
            e = liquidation(log)
            if not e:
                continue
            if e['who'] == PEER and e['tx'] not in queue and e['tx'] not in seen:
                queue.append(e['tx'])
            key = '|'.join([e['user'],e['collateral'],e['debt']])
            prev = pending.get(key)
            if prev and e['block'] >= prev['block']:
                race = 'won_race' if prev['sim_ok'] and prev['net'] > 0 and e['block'] > prev['block'] else 'lost_race'
                latest[race] += 1
                latest.setdefault('race_detail',[]).append({'detected_block':prev['block'],'detected_at':prev['time'],'taken_block':e['block'],'taken_index':e['index'],'tx':e['tx'],'race':race})
                pending.pop(key,None)
            elif not prev:
                latest['unknown'] += 1
        state['cursor'] = end
        latest['scan'] = [start,end]
        for _ in range(min(2,len(queue))):
            h = queue[0]
            try:
                learn(rpc('eth_getTransactionReceipt',[h]))
                queue.pop(0)
                seen.append(h)
            except TimeoutError:
                raise
            except Exception as exc:
                out['errors'] += 1
                latest['learn_error'] = str(exc)[:120]
                queue.append(queue.pop(0))
        state['seen'] = seen[-100:]
        state['profiles'] = dict(list(profiles.items())[-12:])
        state['watchers'] = dict(sorted(watchers.items(),key=lambda x:x[1])[-400:])
        latest['profiles'] = list(state['profiles'].values())[-3:]
        latest['watching'] = len(state['watchers'])
        ready = [p for p in state['profiles'].values() if p['route'] and 0 < p['hf_before'] < 10**18 and p['debt_base_before'] > 0]
        latest['usable_profiles'] = len(ready)
        if not ready:
            skip('no_verified_profile')
            return out
        users = list(state['watchers'])
        offset = state.get('offset',0) % max(1,len(users))
        selected = (users[offset:]+users[:offset])[:12]
        state['offset'] = offset+len(selected)
        for user in selected:
            if time.monotonic()-started > 41 or latest['rpc'] > 40:
                break
            try:
                a = account(user,block)
                if not a[1] or not 0 < a[5] < 10**18:
                    continue
                matches = [p for p in ready if abs(a[5]-p['hf_before']) <= 2*10**16 and p['debt_base_before'] <= a[1]*2 and a[1] <= p['debt_base_before']*2]
                if not matches:
                    skip('outside_peer_conditions')
                    continue
                p = min(matches,key=lambda v:abs(v['hf_before']-a[5]))
                ca = reserve(p['collateral'],block)[0]
                _,stable,variable = reserve(p['debt'],block)
                cb = balance(ca,user,block)
                debt = balance(variable,user,block)+balance(stable,user,block)
                if cb < p['seized'] or debt < p['paid']:
                    skip('insufficient_matching_balance')
                    continue
                amount = p['paid']
                data = calldata('liquidationCall(address,address,address,uint256,bool)',['address','address','address','uint256','bool'],[p['collateral'],p['debt'],user,amount,False])
                tx = {'from':PAPER,'to':POOL,'data':data,'value':'0x0'}
                summary = {'from':PAPER,'to':POOL,'selector':data[:10],'user':user,'collateral':p['collateral'],'debt':p['debt'],'repay_raw':amount,'receive_a_token':False,'route':p['route'],'bytes':len(raw(data))}
                attempt = {'block':head,'at':int(time.time()),'hf':a[5],'source_tx':p['tx'],'calldata':summary,'sim_ok':False,'sim_net_usd':None,'race':'unknown'}
                latest['attempts'].append(attempt)
                latest['calldata'] = summary
                out['opportunities'] += 1
                try:
                    result = rpc('eth_call',[tx,block])
                    if result != '0x':
                        raise ValueError('unexpected_return')
                    attempt['liquidation_call_ok'] = True
                    gas = int(rpc('eth_estimateGas',[tx]),16)
                    price = int(rpc('eth_gasPrice',[]),16)
                    attempt['gas_units'] = gas
                    attempt['gas_wei'] = gas*price
                    attempt['reason'] = 'atomic_swap_not_verified'
                    skip('atomic_swap_not_verified')
                except TimeoutError:
                    raise
                except Exception as exc:
                    attempt['reason'] = str(exc)[:120]
                    if 'revert' in str(exc).lower():
                        skip('liquidation_revert')
                    else:
                        out['errors'] += 1
                key = '|'.join([user,p['collateral'],p['debt']])
                pending.setdefault(key,{'block':head,'time':attempt['at'],'sim_ok':False,'net':0})
                latest['unknown'] += 1
            except TimeoutError:
                raise
            except Exception as exc:
                out['errors'] += 1
                latest['candidate_error'] = str(exc)[:120]
        state['pending'] = {k:v for k,v in pending.items() if time.time()-v['time'] < 86400}
    except TimeoutError:
        skip('budget')
    except Exception as exc:
        out['errors'] += 1
        latest['error'] = str(exc)[:160]
    finally:
        latest['elapsed_sec'] = round(time.monotonic()-started,3)
        session.close()
    return out
