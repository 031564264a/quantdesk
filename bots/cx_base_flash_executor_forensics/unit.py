import time
import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 1800
ENABLED = True
NAME = 'cx_base_flash_executor_forensics'
URL = 'http://127.0.0.1:8545/research/base'
EXECUTOR = '0xb03db89c78a724f131b4e412bf32b21a1826d4e9'
LIQUIDATOR = '0x82732709c04c243fb3d744be009748157cad7a45'
SENDER = '0xfdcda644b074f656be68567ebf4100c6b3aac0de'
MARKET = '0x628ff693426583d9a7fb391e54366292f509d457'
WETH = '0x4200000000000000000000000000000000000006'
EURC = '0x60a3e35cc302bfa44cb288bc5a4f316fdb1adb42'
MORPHO = '0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb'
POOL = '0xb57bdfdb5fe848f999b45a868131a50b2ebe1755'
SELECTOR = '0x51d1ebd6'
SAMPLES = ['0x816dfeeffd66b3779a8e3a6d91bd4cb1f003402799c43146b4ad1253dafef896','0xd7de60b4db2b1d96207b5290a0063588b8125fee0cd702a2fa3fca49c096d4d1']


def digest(s):
    return '0x' + keccak.new(digest_bits=256, data=s.encode()).hexdigest()


TRANSFER = digest('Transfer(address,address,uint256)')
LIQ = digest('LiquidateBorrow(address,address,uint256,address,uint256)')
SWAP = digest('Swap(address,address,int256,int256,uint160,uint128,int24)')
FLASH = digest('FlashLoan(address,address,uint256)')
BORROW = digest('Borrow(address,uint256,uint256,uint256)')
ZERO = '0x' + '0' * 40


def address(t):
    return '0x' + t[-40:].lower()


def topic(a):
    return '0x' + a[2:].rjust(64, '0')


def raw(s):
    return bytes.fromhex(s[2:])


def liquidation(log):
    ts = log.get('topics', [])
    if not ts or ts[0].lower() != LIQ:
        return None
    data = raw(log['data'])
    if len(ts) == 1 and len(data) == 160:
        a,b,n,c,q = decode(['address','address','uint256','address','uint256'],data)
    elif len(ts) == 3 and len(data) == 96:
        a,b = address(ts[1]),address(ts[2])
        n,c,q = decode(['uint256','address','uint256'],data)
    elif len(ts) == 4 and len(data) == 64:
        a,b,c = address(ts[1]),address(ts[2]),address(ts[3])
        n,q = decode(['uint256','uint256'],data)
    else:
        return None
    return {'market':log['address'].lower(),'liquidator':a.lower(),'borrower':b.lower(),'repay_raw':str(n),'collateral_market':c.lower(),'seized_raw':str(q)}


def step(state: dict) -> dict:
    start = time.monotonic()
    deadline = start + 48
    calls = 0
    errors = []
    rows = []
    result = {'opportunities':0,'est_net_usd':0.0,'positive':0,'errors':0}
    latest = {'mode':'forensics_only','sim_ok':False,'sim_net_usd':None,'calldata':None,'race':'unknown','observations':rows}
    session = requests.Session()
    session.headers.update({'X-QD-Caller':NAME})

    def rpc(method,params):
        nonlocal calls
        left = deadline-time.monotonic()
        if left < 1.5 or calls >= 22:
            raise TimeoutError('budget')
        calls += 1
        r = session.post(URL,json={'jsonrpc':'2.0','id':calls,'method':method,'params':params},timeout=(min(1.5,left/3),min(4,left/2)),allow_redirects=False)
        r.raise_for_status()
        j = r.json()
        if j.get('error'):
            e = j['error']
            raise ValueError(str(e.get('code'))+' '+str(e.get('message',''))[:100])
        if j.get('result') is None:
            raise ValueError('missing_result')
        return j['result']

    def read(a,sig,types,vals,returns,block):
        data = digest(sig)[:10]+encode(types,vals).hex()
        return decode(returns,raw(rpc('eth_call',[{'to':a,'data':data},block])))

    def problem(stage,e):
        errors.append(stage+' '+str(e)[:115])

    def inspect(h):
        tx = rpc('eth_getTransactionByHash',[h])
        if (tx.get('to') or '').lower()!=EXECUTOR or tx.get('input','')[:10].lower()!=SELECTOR:
            return None
        receipt = rpc('eth_getTransactionReceipt',[h])
        if int(receipt.get('status','0x0'),16)!=1 or receipt['blockHash']!=tx['blockHash']:
            return None
        block = int(receipt['blockNumber'],16)
        sender = tx['from'].lower()
        members = {EXECUTOR,LIQUIDATOR,sender}
        flows = {}
        exits = {}
        events = []
        liqs = []
        swaps = []
        flash = False
        for log in sorted(receipt['logs'],key=lambda x:int(x['logIndex'],16)):
            ts = [x.lower() for x in log.get('topics',[])]
            if not ts:
                continue
            a = log['address'].lower()
            t = ts[0]
            idx = int(log['logIndex'],16)
            if t == LIQ:
                item = liquidation(log)
                if item and item['liquidator']==LIQUIDATOR:
                    liqs.append(item)
                    events.append([idx,'liquidate',a,item['repay_raw']])
            elif t==TRANSFER and len(ts)==3 and len(log['data'])==66:
                f,to = address(ts[1]),address(ts[2])
                n = int(log['data'],16)
                if f in members or to in members:
                    flows[a] = flows.get(a,0)+n*(int(to in members)-int(f in members))
                    events.append([idx,'transfer',a,f,to,str(n)])
                    if f in members and to not in members and to not in {ZERO,MORPHO,POOL,MARKET}:
                        key = a+'@'+to
                        exits[key] = exits.get(key,0)+n
            elif t==SWAP and len(raw(log['data']))>=160:
                x,y = decode(['int256','int256'],raw(log['data'])[:64])
                swaps.append({'pool':a,'amount0':str(x),'amount1':str(y)})
                events.append([idx,'swap',a,str(x),str(y)])
            elif t==FLASH and a==MORPHO:
                flash = True
                events.append([idx,'flash',a])
        if not liqs:
            return None
        fee = int(receipt['gasUsed'],16)*int(receipt['effectiveGasPrice'],16)
        l1 = receipt.get('l1Fee')
        if l1 is not None:
            fee += int(l1,16)
        row = {'tx':h,'block':block,'index':int(receipt['transactionIndex'],16),'sender':sender,'known_sender':sender==SENDER,'liquidations':liqs,'flash_morpho':flash,'swaps':swaps[:8],'events':events[:40],'token_delta_raw':{a:str(n) for a,n in flows.items() if n},'external_transfers_raw':{a:str(n) for a,n in list(exits.items())[:12]},'gas_wei':str(fee),'l1_fee_known':l1 is not None,'native_delta_wei':None,'profit_verified':False,'sim_ok':False,'sim_net_usd':None,'calldata':{'selector':SELECTOR,'bytes':len(raw(tx['input']))},'race':'unknown'}
        row['same_route'] = flash and any(s['pool']==POOL for s in swaps) and any(x['market']==MARKET for x in liqs)
        if row['same_route'] and len(liqs) != 1:
            row['same_route'] = None   # 12-27 清算が複数だとどれの経路か決められない（保留）
        try:
            trace = rpc('debug_traceTransaction',[h,{'tracer':'callTracer','timeout':'2s'}])
            stack = [trace]
            native = 0
            destinations = []
            while stack:
                frame = stack.pop()
                if frame.get('error'):
                    continue
                stack.extend(frame.get('calls',[]))
                if frame.get('type','').upper()!='CALL':
                    continue
                f = (frame.get('from') or '').lower()
                to = (frame.get('to') or '').lower()
                n = int(frame.get('value') or '0x0',16)
                native += n*(int(to in members)-int(f in members))
                if n and f in members and to not in members:
                    destinations.append([to,str(n)])
            row['native_delta_wei'] = str(native)
            row['native_exits'] = destinations[:8]
            if l1 is not None:
                row['observed_weth_native_after_gas_wei'] = str(flows.get(WETH,0)+native-fee)
        except Exception as e:
            row['trace_status'] = 'unavailable'
            problem('trace',e)
        try:
            item = liqs[0]
            prev = hex(block-1)
            controller = read(item['market'],'comptroller()',[],[],['address'],prev)[0]
            err,liq,short = read(controller,'getAccountLiquidity(address)',['address'],[item['borrower']],['uint256','uint256','uint256'],prev)
            row['prior_block_account'] = {'error':err,'liquidity':str(liq),'shortfall':str(short)}
        except Exception as e:
            problem('history',e)
        return row

    try:
        head = int(rpc('eth_blockNumber',[]),16)-8
        latest['block'] = head
        latest['observed_at'] = int(time.time())
        seen = state.setdefault('seen',[])
        pending = state.setdefault('pending',list(SAMPLES))
        span = max(16,min(900,int(state.get('span',450))))
        lo = max(0,int(state.get('cursor',head-span+1)))
        hi = min(head,lo+span-1)
        if lo<=hi and len(pending)<12:
            try:
                logs = rpc('eth_getLogs',[{'address':WETH,'fromBlock':hex(lo),'toBlock':hex(hi),'topics':[TRANSFER,[topic(LIQUIDATOR),topic(EXECUTOR)]]}])
                done_to = hi
                for log in logs:
                    h = log['transactionHash'].lower()
                    if h not in seen and h not in pending:
                        if len(pending) >= 64:   # 12-27 入り切らないブロックから次の回に読み直す（捨てない）
                            done_to = int(log['blockNumber'],16)-1
                            break
                        pending.append(h)
                state['cursor'] = done_to+1
                state['span'] = min(900,span+32)
                latest['range'] = [lo,done_to]
            except Exception as e:
                state['span'] = max(16,span//2)
                problem('logs',e)
        for _ in range(min(2,len(pending))):
            if calls>=15 or time.monotonic()>deadline-9:
                break
            h = pending[0]
            try:
                row = inspect(h)
                if row:
                    rows.append(row)
                    latest['calldata'] = row['calldata']
                    state['confirmed'] = state.get('confirmed',0)+1
                    markets = state.setdefault('markets',{})
                    for item in row['liquidations']:
                        a = item['market']
                        markets[a] = markets.get(a,0)+1
                pending.pop(0)
                seen.append(h)
            except Exception as e:
                problem('receipt',e)
                attempts = state.setdefault('attempts',{})
                attempts[h] = attempts.get(h,0)+1
                pending.pop(0)
                if attempts[h]<3:
                    pending.append(h)
                else:
                    state['unresolved'] = state.get('unresolved',0)+1
                    attempts.pop(h,None)
        state['seen'] = seen[-256:]
        state['pending'] = pending[:64]
        latest['confirmed_total'] = state.get('confirmed',0)
        latest['markets'] = dict(list(state.get('markets',{}).items())[:20])
        latest['other_markets'] = [a for a in latest['markets'] if a!=MARKET]
        latest['pending'] = len(state['pending'])
        latest['unresolved'] = state.get('unresolved',0)
        latest['lag_blocks'] = max(0,head-state.get('cursor',head)+1)
    except Exception as e:
        problem('step',e)
    finally:
        session.close()
    latest['rpc_calls'] = calls
    latest['error_detail'] = errors[:6]
    latest['elapsed_sec'] = round(time.monotonic()-start,3)
    result['errors'] = len(errors)
    result['latest'] = latest
    return result
