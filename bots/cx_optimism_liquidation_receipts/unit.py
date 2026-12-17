import time
import requests
from Crypto.Hash import keccak
from eth_abi import decode

INTERVAL_SEC = 900
ENABLED = True
NAME = 'cx_optimism_liquidation_receipts'
URL = 'http://127.0.0.1:8545/paper/optimism'
BOT = '0x551c92e9ffc4f3120f139533a8dcadd05fa8cb7d'
POOL = '0x47029bc8f5cbe3b464004e87ef9c9419a48018cd'
SELECTOR = '0x00000000'
EXAMPLES = ['0x137614f28f7c98cce10b78281b184d03455c0ef4c7784cdd43456e79d057227b','0xff7adc223fe2c328d367be6b56d99b55ccb0a95ff9c0ce98edaf28ac0197a2c7','0xcecbc895b42318fcd43d263309be31abb62a1b1672afc364517f1cc41d156256','0xca6b932c59b9e64461c5ee72bdde7063b28acb24dcbfa8006da597ff854e2112']

def topic(s):
    return '0x' + keccak.new(digest_bits=256, data=s.encode()).hexdigest()

LIQ = topic('LiquidationCall(address,address,address,uint256,uint256,address,bool)')
TRANSFER = topic('Transfer(address,address,uint256)')
V3 = topic('Swap(address,address,int256,int256,uint160,uint128,int24)')
V2 = topic('Swap(address,uint256,uint256,uint256,uint256,address)')

def addr(x):
    return '0x' + x[-40:].lower()

def step(state: dict) -> dict:
    end = time.monotonic() + 48
    latest = {'sim_ok': False, 'sim_net_usd': None, 'calldata': SELECTOR, 'observations': [], 'race': 'unknown'}
    out = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'latest': latest}
    def rpc(method, params):
        remaining = end - time.monotonic()
        if remaining < 1:
            raise TimeoutError('step_budget')
        r = requests.post(URL, headers={'X-QD-Caller': NAME}, json={'jsonrpc':'2.0','id':1,'method':method,'params':params}, timeout=min(4,remaining/2))
        r.raise_for_status()
        j = r.json()
        if not isinstance(j, dict) or j.get('error') or j.get('result') is None:
            raise ValueError(str(j)[:180])
        return j['result']
    seen = state.setdefault('seen', [])
    pending = state.setdefault('pending', list(EXAMPLES))
    try:
        head = int(rpc('eth_blockNumber', []), 16) - 3
        latest['block'] = head
        start = max(0, state.get('next_block', head-24))
        if start < head-499:
            latest['omitted_blocks'] = head-499-start
            start = head-499
        for _ in range(3):
            if start > head or time.monotonic() > end-18:
                break
            stop = min(start+24, head)
            logs = rpc('eth_getLogs', [{'address':POOL,'fromBlock':hex(start),'toBlock':hex(stop),'topics':[[V2,V3]]}])
            if not isinstance(logs,list):
                raise ValueError('logs_shape')
            for log in logs:
                if not isinstance(log,dict) or log.get('removed'):
                    continue
                ts = log.get('topics',[])
                if not any(addr(t)==BOT for t in ts[1:]):
                    continue
                h = log['transactionHash'].lower()
                if h not in seen and h not in pending:
                    pending.append(h)
            start = stop+1
            state['next_block'] = start
        latest['lag_blocks'] = max(0,head-start+1)
    except Exception as exc:
        out['errors'] += 1
        latest['log_error'] = str(exc)[:160]
    for _ in range(min(5,len(pending))):
        if time.monotonic() > end-9:
            break
        h = pending.pop(0)
        try:
            tx = rpc('eth_getTransactionByHash',[h])
            if (tx.get('to') or '').lower()!=BOT or not tx.get('input','').lower().startswith(SELECTOR):
                seen.append(h)
                continue
            receipt = rpc('eth_getTransactionReceipt',[h])
            if int(receipt['status'],16)!=1:
                seen.append(h)
                continue
            flows = {}
            swaps = []
            liquidations = []
            for log in receipt['logs']:
                ts = log.get('topics',[])
                if not ts:
                    continue
                emitter = log['address'].lower()
                raw = bytes.fromhex(log['data'][2:])
                idx = int(log['logIndex'],16)
                if ts[0]==TRANSFER and len(ts)==3 and len(raw)==32:
                    delta = int(addr(ts[2])==BOT)-int(addr(ts[1])==BOT)
                    if delta:
                        flows[emitter] = flows.get(emitter,0)+delta*int.from_bytes(raw,'big')
                elif ts[0]==LIQ and len(ts)==4 and len(raw)==128:
                    repay,seized,who,atoken = decode(['uint256','uint256','address','bool'],raw)
                    if who.lower()==BOT:
                        liquidations.append({'index':idx,'market':emitter,'collateral':addr(ts[1]),'debt':addr(ts[2]),'borrower':addr(ts[3]),'repay_raw':str(repay),'seized_raw':str(seized),'receive_atoken':atoken})
                elif ts[0]==V3 and len(raw)>=160:
                    a,b = decode(['int256','int256'],raw[:64])
                    swaps.append({'index':idx,'pool':emitter,'kind':'v3','amount0':str(a),'amount1':str(b)})
                elif ts[0]==V2 and len(raw)==128:
                    amounts = decode(['uint256']*4,raw)
                    swaps.append({'index':idx,'pool':emitter,'kind':'v2','amounts':[str(x) for x in amounts]})
            gas = int(receipt['gasUsed'],16)*int(receipt['effectiveGasPrice'],16)
            l1 = receipt.get('l1Fee')
            row = {'tx':h,'block':int(receipt['blockNumber'],16),'position':int(receipt['transactionIndex'],16),'sender':tx['from'].lower(),'value_wei':str(int(tx.get('value','0x0'),16)),'liquidations':liquidations,'swaps':swaps,'net_raw':{k:str(v) for k,v in flows.items() if v},'gas_l2_wei':str(gas),'gas_l1_wei':str(int(l1,16)) if l1 is not None else None,'classification':'liquidation' if liquidations else 'other','sim_ok':False,'sim_net_usd':None,'calldata':{'selector':SELECTOR,'bytes':(len(tx['input'])-2)//2}}
            latest['observations'].append(row)
            state['checked'] = state.get('checked',0)+1
            if liquidations:
                state['matched'] = state.get('matched',0)+1
                state['last_match'] = row
            seen.append(h)
        except Exception as exc:
            pending.append(h)
            out['errors'] += 1
            latest['receipt_error'] = str(exc)[:160]
    state['seen'] = seen[-512:]
    state['pending'] = pending[:128]
    latest.update({'checked_total':state.get('checked',0),'matched_total':state.get('matched',0),'pending':len(state['pending']),'last_match':state.get('last_match'),'sim_reason':'receipt_forensics_only'})
    return out
