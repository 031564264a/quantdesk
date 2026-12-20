import time
import requests
from eth_abi import encode, decode
from Crypto.Hash import keccak

INTERVAL_SEC = 300
ENABLED = True
NAME = 'cx_linea_fork_dust'
CHAIN = 'linea'
RELAY = 'http://127.0.0.1:8545/paper/linea'
PEER = '0x2ac721a69082d753db54e3229d82df7619fd1a03'
PREFIX = '0xc6ff96'
WETH = '0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f'
TEMP = '0x7a541b829750c43e29d5b728ae0418ba5307dc11'
OWNER = '0x612cb58bd4cf3148326ac571251b209e493eaa12'


def digest(s):
    return keccak.new(digest_bits=256, data=s.encode()).digest()


def topic(s):
    return '0x' + digest(s).hex()


def calldata(sig, types=(), args=()):
    return '0x' + (digest(sig)[:4] + encode(types, args)).hex()


LIQ = topic('LiquidationCall(address,address,address,uint256,uint256,address,bool)')
BORROW = topic('Borrow(address,address,address,uint256,uint8,uint256,uint16)')
SWAP = topic('Swap(address,address,int256,int256,uint160,uint128,int24)')
FLASH = topic('FlashLoan(address,address,address,uint256,uint8,uint256,uint16)')


def raw(x):
    return bytes.fromhex(x[2:])


def addr(x):
    return '0x' + x[-40:].lower()


def word(a):
    return '0x' + a[2:].rjust(64, '0')


def parse_liq(log):
    t = log['topics']
    if len(t) != 4 or t[0].lower() != LIQ:
        return None
    amount, seized, who, receipt_token = decode(['uint256','uint256','address','bool'], raw(log['data']))
    return {'pool':log['address'].lower(),'coll':addr(t[1]),'debt':addr(t[2]),'user':addr(t[3]),'amount':amount,'seized':seized,'who':who.lower(),'atoken':receipt_token,'tx':log['transactionHash'],'block':int(log['blockNumber'],16),'index':int(log['transactionIndex'],16)}


class Reader:
    def __init__(self):
        self.end = time.monotonic() + 49
        self.n = 0
        self.session = requests.Session()

    def rpc(self, method, params):
        left = self.end - time.monotonic()
        if left < 1 or self.n >= 52:
            raise TimeoutError('step_budget')
        self.n += 1
        res = self.session.post(RELAY, headers={'X-QD-Caller':NAME}, json={'jsonrpc':'2.0','id':self.n,'method':method,'params':params}, timeout=min(3.5,left/2), allow_redirects=False)
        res.raise_for_status()
        j = res.json()
        if 'error' in j:
            raise ValueError(str(j['error'].get('message','rpc_error'))[:150])
        if j.get('result') is None:
            raise ValueError('empty_rpc_result')
        return j['result']

    def call(self, target, sig, types=(), args=(), outputs=('uint256',), block='latest'):
        result = self.rpc('eth_call',[{'to':target,'data':calldata(sig,types,args)},block])
        return decode(outputs,raw(result))

    def logs(self, start, end, topics, pool=None):
        q = {'fromBlock':hex(start),'toBlock':hex(end),'topics':topics}
        if pool:
            q['address'] = pool
        return self.rpc('eth_getLogs',[q])


def read_example(r, e):
    receipt = r.rpc('eth_getTransactionReceipt',[e['tx']])
    if int(receipt['status'],16) != 1 or receipt['transactionHash'].lower() != e['tx'].lower():
        return None
    logs = receipt['logs']
    events = [parse_liq(x) for x in logs if x.get('topics') and x['topics'][0].lower() == LIQ]
    if len(events) != 1 or events[0] != e or e['who'] != PEER or e['atoken'] or e['debt'] != WETH or e['coll'] == WETH:
        return None
    swaps = [x for x in logs if x.get('topics') and x['topics'][0].lower() == SWAP]
    if len(swaps) != 1:
        return None
    s = swaps[0]
    venue = s['address'].lower()
    a = r.call(venue,'token0()',outputs=['address'])[0].lower()
    b = r.call(venue,'token1()',outputs=['address'])[0].lower()
    if {a,b} != {e['coll'],WETH}:
        return None
    d0,d1,_,_,_ = decode(['int256','int256','uint160','uint128','int24'],raw(s['data']))
    paid,received = (d0,-d1) if a == e['coll'] else (d1,-d0)
    if paid != e['seized'] or received <= e['amount'] or addr(s['topics'][2]) != PEER:
        return None
    flashes = [x for x in logs if x.get('topics') and x['topics'][0].lower() == FLASH and x['address'].lower() == e['pool']]
    if len(flashes) != 1:
        return None
    f = flashes[0]
    if len(f['topics']) != 4 or addr(f['topics'][1]) != PEER or addr(f['topics'][2]) != WETH:
        return None
    initiator,borrowed,mode,premium = decode(['address','uint256','uint8','uint256'],raw(f['data']))
    if initiator.lower() != PEER or borrowed != e['amount'] or mode != 0 or received <= borrowed + premium:
        return None
    dec = r.call(WETH,'decimals()')[0]
    cdec = r.call(e['coll'],'decimals()')[0]
    if dec != 18 or cdec > 36:
        return None
    hf = r.call(e['pool'],'getUserAccountData(address)',['address'],[e['user']],['uint256']*6,hex(e['block']-1))[5]
    if not 0 < hf < 10**18:
        return None
    e.update({'venue':venue,'hf':hf,'coll_decimals':cdec,'swap_out':received,'premium':premium})
    return e


def discover(r,state,head,latest):
    end = min(head,state.get('history_end',head))
    span = state.get('span',1000)
    for _ in range(5):
        if end < max(0,head-90000):
            end = head
        start = max(0,end-span+1)
        try:
            logs = r.logs(start,end,[LIQ],state.get('pool'))
        except ValueError as exc:
            if any(x in str(exc).lower() for x in ('range','limit','blocks','too many')) and span > 50:
                span = max(50,span//2)
                state['span'] = span
                continue
            raise
        for x in reversed(logs):
            if not x['address'].lower().startswith(PREFIX) or x.get('removed'):
                continue
            e = parse_liq(x)
            if not e or e['who'] != PEER:
                continue
            latest['peer_tx'] = e['tx']
            latest['peer_pool'] = e['pool']
            latest['peer_debt'] = e['debt']
            latest['peer_coll'] = e['coll']
            if state.get('pool') and state['pool'] != e['pool']:
                raise ValueError('ambiguous_market')
            state['pool'] = e['pool']
            if e['tx'] in state.get('rejected',[]):
                continue
            example = read_example(r,e)
            if example:
                state['example'] = example
                state['users'] = [example['user']]
                state['borrow_end'] = head
                return example
            state['rejected'] = (state.get('rejected',[]) + [e['tx']])[-80:]
        end = start-1
        state['history_end'] = end
    return None


def scan(r,state,e,head,latest):
    pool = e['pool']
    users = state.setdefault('users',[])
    previous = state.get('head',head-100)
    start = max(0,min(previous+1,head))
    end = min(head,start+state.get('span',1000)-1)
    history = state.get('borrow_end',head)
    ranges = [(start,end)]
    if history >= max(0,head-150000):
        ranges.append((max(0,history-state.get('span',1000)+1),history))
    for i,(lo,hi) in enumerate(ranges):
        logs = r.logs(lo,hi,[[BORROW,LIQ]],pool)
        for x in logs:
            t = x['topics']
            if x.get('removed'):
                continue
            if t[0].lower() == BORROW and len(t) >= 3 and addr(t[1]) == WETH:
                u = addr(t[2])
                if u not in users:
                    users.append(u)
            elif t[0].lower() == LIQ and i == 0:
                actual = parse_liq(x)
                if actual['debt'] != WETH or actual['coll'] != e['coll']:
                    continue
                u = actual['user']
                seen = state.setdefault('seen',{}).pop(u,None)
                race = 'unknown'
                if seen:
                    race = 'won_race' if seen['positive'] and seen['block'] < actual['block'] else 'lost_race'
                latest.setdefault('races',[]).append({'user':u,'race':race,'detected':seen,'actual_block':actual['block'],'tx_index':actual['index'],'tx':actual['tx']})
        if i == 0:
            state['head'] = hi
        else:
            state['borrow_end'] = lo-1
    state['users'] = users[-1200:]
    latest['borrowers'] = len(state['users'])


def runtime(r,state,block):
    deployed = state.get('deployed_contract','')
    if not isinstance(deployed,str) or len(deployed) != 42 or not deployed.startswith('0x'):
        return None
    code = r.rpc('eth_getCode',[deployed,block])
    if len(code) < 100:
        return None
    expected = state.get('reviewed_runtime_hash','').lower()
    actual = '0x'+keccak.new(digest_bits=256,data=raw(code)).hexdigest()
    if not expected or expected != actual:
        return None
    return code


def simulate(r,e,user,amount,head,code,price):
    block = hex(head)
    gasprice = int(r.rpc('eth_gasPrice',[]),16)
    if gasprice <= 0:
        raise ValueError('gas_price')
    override = {TEMP:{'code':code,'state':{'0x'+format(0,'064x'):word(OWNER)}},OWNER:{'balance':hex(10**19)}}
    types = ['address','address','address','address','uint256','uint256']
    sig = 'run(address,address,address,address,uint256,uint256)'
    def build(floor):
        data = calldata(sig,types,[e['pool'],e['venue'],e['coll'],user,amount,floor])
        return {'from':OWNER,'to':TEMP,'data':data,'gas':hex(1800000),'gasPrice':hex(gasprice)}
    tx = build(1)
    row = {'user':user,'block':head,'sim_ok':False,'sim_net_usd':None,'calldata':{'selector':tx['data'][:10],'pool':e['pool'],'venue':e['venue'],'coll':e['coll'],'debt':WETH,'amount':str(amount)}}
    try:
        initial = decode(['uint256'],raw(r.rpc('eth_call',[tx,block,override])))[0]
        gas = int(r.rpc('eth_estimateGas',[tx,block,override]),16)
        if not 21000 <= gas <= 1800000:
            raise ValueError('gas_bounds')
        floor = (gas*gasprice*110+99)//100 + int(10**16/price)+1
        tx = build(floor)
        row['calldata']['minProfit'] = str(floor)
        row['gross_wei'] = str(initial)
        row['gas'] = gas
        row['sim_net_usd'] = (initial-gas*gasprice)*price/10**18
        if initial < floor:
            row['reason'] = 'below_cost_margin'
            return row,None
        actual = decode(['uint256'],raw(r.rpc('eth_call',[tx,block,override])))[0]
        final_gas = int(r.rpc('eth_estimateGas',[tx,block,override]),16)
        if final_gas > 1800000 or final_gas < 21000:
            raise ValueError('gas_bounds')
        net = (actual-final_gas*gasprice)*price/10**18
        row.update({'sim_ok':True,'sim_net_usd':net,'gas':final_gas,'gross_wei':str(actual)})
        if net <= 0.01 or actual < floor or floor <= final_gas*gasprice:
            return row,None
        return row,{'chain':CHAIN,'data':tx['data'],'why':'Lineaの実例と同じ単一プールで換金し、WETH返済後の利益を確認'}
    except ValueError as exc:
        row['reason'] = str(exc)[:150]
        return row,None


def step(state: dict) -> dict:
    r = Reader()
    latest = {'market':'aave_auto_linea_0xc6ff96','peer':PEER,'samples':[],'sim_ok':False,'sim_net_usd':None,'calldata':None}
    out = {'opportunities':0,'est_net_usd':0.0,'positive':0,'errors':0,'latest':latest}
    try:
        if int(r.rpc('eth_chainId',[]),16) != 59144:
            raise ValueError('wrong_chain')
        head = int(r.rpc('eth_blockNumber',[]),16)
        latest['block'] = head
        e = state.get('example') or discover(r,state,head,latest)
        if not e:
            latest['reason'] = 'await_peer_weth_direct_flash_example'
            return out
        latest['evidence'] = e
        scan(r,state,e,head,latest)
        users = state.get('users',[])
        if not users:
            latest['reason'] = 'no_borrowers'
            return out
        code = runtime(r,state,hex(head))
        latest['runtime_available'] = bool(code)
        pool = e['pool']
        reserves = r.call(pool,'getReservesList()',outputs=['address[]'],block=hex(head))[0]
        if e['coll'] not in reserves or WETH not in reserves:
            raise ValueError('reserve_mismatch')
        provider = r.call(pool,'ADDRESSES_PROVIDER()',outputs=['address'],block=hex(head))[0]
        data = r.call(provider,'getPoolDataProvider()',outputs=['address'],block=hex(head))[0]
        if not int(data,16):
            raise ValueError('missing_data_provider')
        pos = state.get('pos',0)%len(users)
        price = None
        for i in range(min(8,len(users))):
            if r.n >= 39 or time.monotonic() > r.end-8:
                break
            u = users[(pos+i)%len(users)]
            state['pos'] = (pos+i+1)%len(users)
            account = r.call(pool,'getUserAccountData(address)',['address'],[u],['uint256']*6,hex(head))
            hf = account[5]
            if not 0 < hf < 10**18 or not account[1]:
                state.setdefault('seen',{}).pop(u,None)
                continue
            if abs(hf-e['hf']) > 5*10**16:
                continue
            def reserve(asset):
                return r.call(data,'getUserReserveData(address,address)',['address','address'],[asset,u],['uint256']*7+['uint40','bool'],hex(head))
            debt = reserve(WETH)
            coll = reserve(e['coll'])
            balance = debt[1]+debt[2]
            if not balance or not coll[0] or not coll[8]:
                continue
            amount = min(e['amount'],balance if hf < 95*10**16 else balance//2)
            if not amount:
                continue
            out['opportunities'] += 1
            seen = state.setdefault('seen',{}).setdefault(u,{'block':head,'time':int(time.time()),'positive':False})
            if not code:
                latest['samples'].append({'user':u,'hf':str(hf),'amount':str(amount),'sim_ok':False,'sim_net_usd':None,'calldata':None,'reason':'reviewed_runtime_unavailable'})
                latest['reason'] = 'reviewed_runtime_unavailable'
                continue
            if price is None:
                if time.monotonic() > r.end-5:
                    break
                j = r.session.get('https://coins.llama.fi/prices/current/coingecko:ethereum',timeout=2,allow_redirects=False).json()['coins']['coingecko:ethereum']
                price = float(j['price'])
                if not 10 < price < 1000000 or abs(time.time()-int(j['timestamp'])) > 900 or float(j.get('confidence',0)) < 0.9:
                    raise ValueError('price_unreliable')
            row,intent = simulate(r,e,u,amount,head,code,price)
            row['hf'] = str(hf)
            latest['samples'].append(row)
            latest.update({k:row[k] for k in ('sim_ok','sim_net_usd','calldata')})
            if intent:
                seen['positive'] = True
                out.update({'positive':1,'est_net_usd':row['sim_net_usd'],'intents':[intent],'sim_positive_step':1})
                break
            if row.get('reason') and 'revert' not in row['reason'].lower() and row['reason'] != 'below_cost_margin':
                out['errors'] += 1
        if not out['opportunities']:
            latest['reason'] = 'no_matching_borrower'
        state['seen'] = {k:v for k,v in state.get('seen',{}).items() if time.time()-v['time'] < 86400}
    except Exception as exc:
        out['errors'] += 1
        latest['error'] = str(exc)[:180]
    finally:
        latest['rpc_calls'] = r.n
        r.session.close()
    return out
