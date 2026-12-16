import time
import math
import requests
from eth_abi import encode, decode
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True
NAME = 'cx_base_usdbc_dust'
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
EXAMPLE = '0x2c44067ec3b865d87cec4d1db1c1a49970a527d9'
TEMP = '0x0000000000000000000000000000000000c0de91'
OWNER = '0x0000000000000000000000000000000000c0de92'
GPO = '0x420000000000000000000000000000000000000f'


def digest(s):
    return keccak.new(digest_bits=256, data=s.encode()).digest()


def topic(s):
    return '0x' + digest(s).hex()


def data(sig, types=(), args=()):
    return '0x' + (digest(sig)[:4] + encode(types, args)).hex()


def raw(x):
    return bytes.fromhex(x[2:])


def word(n):
    return '0x' + format(n, '064x')


LIQ = topic('LiquidateBorrow(address,address,uint256,address,uint256)')
BORROW = topic('Borrow(address,uint256,uint256,uint256)')
SWAP = topic('Swap(address,address,int256,int256,uint160,uint128,int24)')
FLASH = topic('FlashLoan(address,address,uint256)')


def parse_liq(log):
    if log['address'].lower() != D or log['topics'][0].lower() != LIQ:
        return None
    values = [raw(x) for x in log['topics'][1:]]
    body = raw(log['data'])
    if len(values) not in (0, 1, 2) or len(body) + 32 * len(values) != 160:
        return None
    return decode(['address','address','uint256','address','uint256'], b''.join(values) + body)


def verify_receipt(receipt):
    if not receipt or int(receipt['status'], 16) != 1 or int(receipt['blockNumber'], 16) != 71167640:
        raise ValueError('evidence_receipt')
    seen = False
    flash = False
    swaps = []
    for log in receipt['logs']:
        if not log.get('topics'):
            continue
        a = log['address'].lower()
        t = log['topics'][0].lower()
        if a == D and t == LIQ:
            v = parse_liq(log)
            if v and v[:4] == (PEER, EXAMPLE, 209887, C) and v[4] > 0:
                seen = True
        if a == M and t == FLASH:
            words = b''.join(raw(x) for x in log['topics'][1:]) + raw(log['data'])
            if len(words) == 96:
                caller, token, amount = decode(['address','address','uint256'], words)
                flash = caller == PEER and token == U and amount > 0
        if t == SWAP:
            if a not in (P, Q):
                raise ValueError('unexpected_pool')
            x, y = decode(['int256','int256'], raw(log['data'])[:64])
            swaps.append((a, x, y))
    if not seen or not flash or swaps != [(P,209917,-209887),(Q,160714310040363,-220297)]:
        raise ValueError('evidence_route_mismatch')
    return {'repay': 209887, 'flash_reference': 209917, 'seized_out': 220297, 'block': 71167640}


def step(state: dict) -> dict:
    deadline = time.monotonic() + 48
    latest = {'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown', 'rpc': 0, 'shots': []}
    out = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'latest': latest}
    session = requests.Session()
    session.headers.update({'X-QD-Caller': NAME})

    def remaining():
        left = deadline - time.monotonic()
        if left < 1:
            raise TimeoutError('step_budget')
        return min(3.5, left / 2)

    def rpc(method, params):
        latest['rpc'] += 1
        r = session.post(URL, json={'jsonrpc':'2.0','id':latest['rpc'],'method':method,'params':params}, timeout=remaining())
        r.raise_for_status()
        j = r.json()
        if not isinstance(j, dict) or j.get('result') is None:
            e = j.get('error', {}) if isinstance(j, dict) else {}
            msg = e.get('message', str(e)) if isinstance(e, dict) else str(e)
            raise RuntimeError(method + ' ' + msg[:140])
        return j['result']

    def call(a, sig, types=(), args=(), returns=('uint256',), at=None):
        v = rpc('eth_call', [{'to':a,'data':data(sig,types,args)}, at or block])
        return decode(returns, raw(v))

    def addr(a, sig):
        return call(a, sig, returns=('address',))[0].lower()

    try:
        head = int(rpc('eth_blockNumber', []), 16)
        block = hex(head)
        latest['block'] = head
        latest['detected_at'] = int(time.time())
        if not state.get('reference'):
            reference = verify_receipt(rpc('eth_getTransactionReceipt', [TX]))
            if addr(D,'underlying()') != B or addr(C,'underlying()') != W:
                raise ValueError('underlying_mismatch')
            for a, n in [(U,6),(B,6),(W,18)]:
                if call(a,'decimals()')[0] != n:
                    raise ValueError('decimals_mismatch')
            for a, pair in [(P,(U,B)),(Q,(W,U))]:
                if (addr(a,'token0()'),addr(a,'token1()')) != pair:
                    raise ValueError('pool_pair_mismatch')
            ctl = addr(D,'comptroller()')
            if ctl != addr(C,'comptroller()'):
                raise ValueError('controller_mismatch')
            reference['controller'] = ctl
            state['reference'] = reference
        ref = state['reference']
        ctl = ref['controller']
        latest['reference'] = ref
        watch = state.setdefault('watch', {EXAMPLE:71167640})
        stop = head - 60
        cursor = state.get('cursor', stop - 299)
        width = max(10, min(500, state.get('width', 300)))
        races = state.setdefault('races', {})
        for _ in range(3):
            if cursor > stop:
                break
            end = min(stop, cursor + width - 1)
            try:
                logs = rpc('eth_getLogs', [{'address':D,'fromBlock':hex(cursor),'toBlock':hex(end),'topics':[[BORROW,LIQ]]}])
                if not isinstance(logs, list):
                    raise ValueError('logs_shape')
                for log in logs:
                    if log.get('removed') or not log.get('topics'):
                        continue
                    bn = int(log['blockNumber'],16)
                    if log['topics'][0].lower() == BORROW:
                        src = raw(log['topics'][1]) if len(log['topics']) > 1 else raw(log['data'])[:32]
                        who = decode(['address'],src)[0]
                        watch[who] = bn
                    else:
                        v = parse_liq(log)
                        if not v or v[3] != C:
                            continue
                        who = v[1]
                        watch[who] = bn
                        shot = races.pop(who,None)
                        if shot and bn >= shot['block']:
                            latest['race'] = 'won_race' if bn > shot['block'] + 1 else 'lost_race'
                            latest['race_detail'] = {'detected':shot,'taken_block':bn,'taken_index':int(log['transactionIndex'],16),'tx':log['transactionHash'],'paper_only':True}
                        if v[0] == PEER:
                            latest['peer_repay'] = v[2]
                cursor = end + 1
                state['cursor'] = cursor
                state['width'] = width
            except RuntimeError as e:
                state['width'] = max(10, width // 2)
                latest['log_error'] = str(e)
                out['errors'] += 1
                break
        latest['log_backlog'] = max(0,stop-cursor+1)
        if len(watch) > 300:
            watch = dict(sorted(watch.items(),key=lambda x:x[1],reverse=True)[:300])
            state['watch'] = watch
        latest['watching'] = len(watch)
        for who in list(races):
            if head - races[who]['block'] > 43200:
                del races[who]
        users = list(watch)
        if not users:
            return out
        offset = state.get('offset',0) % len(users)
        users = (users[offset:] + users[:offset])[:6]
        close = call(ctl,'closeFactorMantissa()')[0]
        if not 0 < close <= 10**18:
            raise ValueError('close_factor')
        for who in users:
            if time.monotonic() > deadline - 9:
                break
            state['offset'] = state.get('offset',0) + 1
            err, liquidity, shortfall = call(ctl,'getAccountLiquidity(address)',['address'],[who],['uint256']*3)
            if err or not shortfall or liquidity:
                continue
            debt = call(D,'borrowBalanceCurrent(address)',['address'],[who])[0]
            collateral = call(C,'balanceOf(address)',['address'],[who])[0]
            if not debt or not collateral:
                continue
            repay = min(debt * close // 10**18, ref['repay'])
            if not repay:
                continue
            err, seize = call(ctl,'liquidateCalculateSeizeTokens(address,address,uint256)',['address','address','uint256'],[D,C,repay],['uint256','uint256'])
            if err or not seize:
                continue
            if seize > collateral:
                repay = repay * collateral // seize * 999 // 1000
                if not repay:
                    continue
            out['opportunities'] += 1
            loan = (repay * ref['flash_reference'] * 1005 + ref['repay'] * 1000 - 1) // (ref['repay'] * 1000)
            shot = {'borrower':who,'shortfall':shortfall,'debt':debt,'collateral':collateral,'repay':repay,'loan':loan,'sim_ok':False,'sim_net_usd':None}
            latest['shots'].append(shot)
            code = state.get('runtime_code','')
            if not isinstance(code,str) or not code.startswith('0x') or len(code) < 200:
                shot['reason'] = 'compiled_runtime_unavailable'
                latest['blocked'] = shot['reason']
                out['errors'] += 1
                break
            raw(code)
            if state.get('runtime_contract') != 'BaseDust' or state.get('runtime_version') != '0.8.24':
                raise ValueError('runtime_metadata')
            slots = {word(i):word(int(a,16)) for i,a in enumerate([OWNER,M,D,C,U,B,W,P,Q])}
            override = {TEMP:{'code':code,'state':slots},OWNER:{'balance':hex(10**18)}}
            prices = session.get('https://coins.llama.fi/prices/current/base:' + W + ',base:' + U,timeout=remaining()).json()['coins']
            eth = prices['base:'+W]
            usd = prices['base:'+U]
            if any(abs(time.time()-int(x['timestamp'])) > 1800 or not math.isfinite(float(x['price'])) or float(x['price']) <= 0 for x in (eth,usd)):
                raise ValueError('price_invalid')
            eth_price = float(eth['price'])
            usd_price = float(usd['price'])
            gp = int(rpc('eth_gasPrice',[]),16)
            if gp <= 0:
                raise ValueError('gas_price')
            expiry = int(time.time()) + 90
            def entry(floor):
                return data('run(address,uint256,uint256,uint256,uint256)',['address','uint256','uint256','uint256','uint256'],[who,repay,loan,floor,expiry])
            def simulate(payload):
                tx = {'from':OWNER,'to':TEMP,'data':payload,'gas':hex(1600000),'gasPrice':hex(gp)}
                result = rpc('eth_call',[tx,block,override])
                return decode(['uint256','uint256'],raw(result))
            payload = entry(1)
            shot['calldata'] = {'selector':payload[:10],'borrower':who,'repay':repay,'loan':loan,'minProfit':1,'expiry':expiry}
            latest['calldata'] = shot['calldata']
            try:
                gain, used = simulate(payload)
                if used < 21000 or used > 1600000:
                    raise ValueError('gas_measurement')
                l1 = call(GPO,'getL1FeeUpperBound(uint256)',['uint256'],[len(raw(payload))+180])[0]
                if l1 <= 0:
                    raise ValueError('l1_fee')
                gas = (used + 45000) * 115 // 100
                cost = (gas * gp + l1) * eth_price / 10**18
                floor = math.ceil((cost + 0.01) * 10**6 / usd_price)
                payload = entry(floor)
                shot['calldata']['minProfit'] = floor
                shot['probe_gain'] = gain
                shot['gas_usd'] = cost
                gain, used = simulate(payload)
                gas = (used + 45000) * 115 // 100
                cost = (gas * gp + l1) * eth_price / 10**18
                net = gain * usd_price / 10**6 - cost
                shot.update({'sim_ok':True,'sim_net_usd':net,'gas_units':gas,'gas_usd':cost,'gain':gain})
                latest.update({'sim_ok':True,'sim_net_usd':net,'calldata':shot['calldata']})
                if net >= 0.01 and gain >= floor and time.time() < expiry - 15:
                    out.update({'positive':1,'est_net_usd':net,'sim_positive_step':1,'intents':[{'chain':'base','data':payload,'why':'USDbC小口清算の返済後純益を同一calldataで確認'}]})
                    races[who] = {'block':head,'time':int(time.time()),'net_usd':net}
                    break
            except RuntimeError as e:
                shot['reason'] = str(e)[:160]
                if 'revert' not in str(e).lower():
                    out['errors'] += 1
    except Exception as e:
        out['errors'] += 1
        latest['last_error'] = type(e).__name__ + ' ' + str(e)[:180]
    finally:
        session.close()
    return out
