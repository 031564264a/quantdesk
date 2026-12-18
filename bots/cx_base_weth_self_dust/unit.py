import time
import requests
from eth_abi import encode, decode
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True
NAME = 'cx_base_weth_self_dust'
URL = 'http://127.0.0.1:8545/paper/base'
MARKET = '0x5f5c479fe590cd4442a05ae4a941dd991a633b8e'
WETH = '0x4200000000000000000000000000000000000006'
MORPHO = '0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb'
PEER = '0x6039b010413ee82c3a7d012e93f57604247e7403'
PROOF = '0x54498581c3315245bbe961b23884f51e6618221658e10acd58510c4f8c61befc'
OWNER = '0x000000000000000000000000000000000000c101'
VIRTUAL = '0x000000000000000000000000000000000000c102'
GAS_ORACLE = '0x420000000000000000000000000000000000000f'


def digest(s):
    return keccak.new(digest_bits=256, data=s.encode()).hexdigest()


def data(sig, types=(), values=()):
    return '0x' + digest(sig)[:8] + encode(list(types), list(values)).hex()


def unpack(types, value):
    return decode(list(types), bytes.fromhex(value[2:]))


def word(n):
    return '0x' + format(n, '064x')


def step(state: dict) -> dict:
    end = time.monotonic() + 48
    latest = {'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'shots': [], 'races': [], 'rpc_calls': 0}
    result = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'latest': latest}

    def remaining():
        t = end - time.monotonic()
        if t < 0.5:
            raise TimeoutError('step_budget')
        return min(3.0, t / 2)

    def rpc(method, params):
        latest['rpc_calls'] += 1
        r = requests.post(URL, headers={'X-QD-Caller': NAME}, json={'jsonrpc': '2.0', 'id': latest['rpc_calls'], 'method': method, 'params': params}, timeout=remaining(), allow_redirects=False)
        r.raise_for_status()
        j = r.json()
        if not isinstance(j, dict) or j.get('result') is None:
            raise ValueError(str(j.get('error', 'empty_result') if isinstance(j, dict) else 'bad_response')[:160])
        return j['result']

    def read(addr, sig, types=(), values=(), outputs=('uint256',), block=None):
        v = rpc('eth_call', [{'to': addr, 'data': data(sig, types, values)}, block or tag])
        return unpack(outputs, v)

    def logs(a, b, topics):
        rows = rpc('eth_getLogs', [{'address': MARKET, 'fromBlock': hex(a), 'toBlock': hex(b), 'topics': topics}])
        if not isinstance(rows, list):
            raise ValueError('bad_logs')
        return [x for x in rows if isinstance(x, dict) and not x.get('removed') and x.get('address', '').lower() == MARKET]

    def liquidation(log):
        if len(log['topics']) == 1:
            return unpack(('address', 'address', 'uint256', 'address', 'uint256'), log['data'])
        if len(log['topics']) == 3:
            amount, collateral, seized = unpack(('uint256', 'address', 'uint256'), log['data'])
            return ('0x' + log['topics'][1][-40:], '0x' + log['topics'][2][-40:], amount, collateral, seized)
        raise ValueError('liquidation_layout')

    try:
        head = int(rpc('eth_blockNumber', []), 16)
        tag = hex(head)
        latest['block'] = head
        latest['observed_at'] = int(time.time())
        liq_topic = '0x' + digest('LiquidateBorrow(address,address,uint256,address,uint256)')
        borrow_topic = '0x' + digest('Borrow(address,uint256,uint256,uint256)')
        if 'reference' not in state:
            receipt = rpc('eth_getTransactionReceipt', [PROOF])
            if receipt.get('status') != '0x1' or receipt.get('transactionHash', '').lower() != PROOF:
                raise ValueError('proof_receipt')
            block = int(receipt['blockNumber'], 16)
            matched = False
            for event in receipt['logs']:
                if event.get('address', '').lower() != MARKET or event.get('topics', [])[:1] != [liq_topic]:
                    continue
                who, user, amount, collateral, seized = liquidation(event)
                if who.lower() == PEER and collateral.lower() == MARKET and amount == 75792603213084 and seized > 0:
                    matched = True
                    break
            if not matched:
                raise ValueError('proof_liquidation_mismatch')
            underlying = read(MARKET, 'underlying()', outputs=('address',))[0]
            controller = read(MARKET, 'comptroller()', outputs=('address',))[0]
            if underlying.lower() != WETH or read(WETH, 'decimals()', outputs=('uint8',))[0] != 18:
                raise ValueError('asset_mismatch')
            ref = {'borrower': user.lower(), 'repay': amount, 'seized': seized, 'block': block, 'controller': controller, 'route': 'Morpho WETH -> liquidateBorrow -> redeem WETH -> Morpho'}
            try:
                prev = hex(block - 1)
                err, liquid, short = read(controller, 'getAccountLiquidity(address)', ('address',), (user,), ('uint256',) * 3, prev)
                debt = read(MARKET, 'borrowBalanceStored(address)', ('address',), (user,), block=prev)[0]
                ref.update({'pre_error': err, 'pre_liquidity': liquid, 'pre_shortfall': short, 'pre_debt': debt})
            except Exception as exc:
                ref['historical_error'] = str(exc)[:120]
            state['reference'] = ref
        ref = state['reference']
        latest['reference'] = ref
        controller = ref['controller']
        watch = state.setdefault('watch', {})
        pending = state.setdefault('pending', {})
        watch.setdefault(ref['borrower'], 0)
        upper = head - 3
        cursor = state.get('cursor', upper - 99)
        if cursor > upper + 1:
            cursor = upper - 24
        for _ in range(5):
            if cursor > upper or end - time.monotonic() < 24:
                break
            stop = min(cursor + 24, upper)
            for event in logs(cursor, stop, [[borrow_topic, liq_topic]]):
                topic = event['topics'][0]
                bn = int(event['blockNumber'], 16)
                if topic == borrow_topic:
                    if len(event['topics']) > 1:
                        user = '0x' + event['topics'][1][-40:]
                        amount, debt, total = unpack(('uint256',) * 3, event['data'])
                    else:
                        user, amount, debt, total = unpack(('address', 'uint256', 'uint256', 'uint256'), event['data'])
                    if 0 < debt <= ref['repay'] * 20:
                        watch.setdefault(user.lower(), 0)
                else:
                    who, user, amount, collateral, seized = liquidation(event)
                    user = user.lower()
                    if collateral.lower() != MARKET:
                        continue
                    watch.setdefault(user, 0)
                    if who.lower() == PEER:
                        latest['peer_repay'] = amount
                    shot = pending.pop(user, None)
                    if shot:
                        race = 'won_race' if shot['block'] + 1 < bn else ('lost_race' if shot['block'] >= bn else 'unknown')
                        latest['races'].append({'borrower': user, 'detected': shot['block'], 'detected_at': shot['time'], 'actual': bn, 'tx_index': int(event['transactionIndex'], 16), 'race': race})
            cursor = stop + 1
            state['cursor'] = cursor
        latest['lag_blocks'] = max(0, upper - cursor + 1)
        if len(watch) > 300:
            for user in sorted(watch, key=watch.get)[:len(watch) - 300]:
                watch.pop(user, None)
        for user in list(pending):
            if head - pending[user]['block'] > 43200:
                pending.pop(user)
                latest['races'].append({'borrower': user, 'race': 'unknown'})
        latest['watching'] = len(watch)
        factor = read(controller, 'closeFactorMantissa()')[0]
        if not 0 < factor <= 10**18:
            raise ValueError('close_factor')
        latest['checked'] = 0
        for user in sorted(watch, key=watch.get)[:8]:
            if end - time.monotonic() < 12:
                break
            watch[user] = int(time.time())
            latest['checked'] += 1
            err, liquid, short = read(controller, 'getAccountLiquidity(address)', ('address',), (user,), ('uint256',) * 3)
            if err or liquid or not short:
                continue
            debt = read(MARKET, 'borrowBalanceCurrent(address)', ('address',), (user,))[0]
            balance = read(MARKET, 'balanceOf(address)', ('address',), (user,))[0]
            repay = min(debt * factor // 10**18, ref['repay'])
            if not repay or not balance:
                continue
            err, seize = read(controller, 'liquidateCalculateSeizeTokens(address,address,uint256)', ('address', 'address', 'uint256'), (MARKET, MARKET, repay), ('uint256', 'uint256'))
            if err or not seize:
                continue
            if seize > balance:
                repay = repay * balance // seize * 999 // 1000
            if not repay:
                continue
            result['opportunities'] += 1
            shot = {'borrower': user, 'block': head, 'shortfall': short, 'debt': debt, 'collateral_units': balance, 'repay': repay, 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown'}
            latest['shots'].append(shot)
            try:
                runtime = state.get('compiled_runtime_hex', '') or RUNTIME
                if not isinstance(runtime, str) or not runtime.startswith('0x') or len(runtime) < 100:
                    raise ValueError('compiled_runtime_unavailable')
                bytes.fromhex(runtime[2:])
                override = {VIRTUAL: {'code': runtime, 'state': {word(0): word(int(OWNER, 16)), word(1): word(int(MARKET, 16)), word(2): word(int(WETH, 16)), word(3): word(int(MORPHO, 16))}}}
                gas_price = int(rpc('eth_gasPrice', []), 16)
                if gas_price <= 0:
                    raise ValueError('gas_price')
                prices = requests.get('https://coins.llama.fi/prices/current/coingecko:ethereum', timeout=remaining(), allow_redirects=False).json()
                quote = prices['coins']['coingecko:ethereum']
                usd = float(quote['price'])
                if not 0 < usd < 1000000 or abs(time.time() - int(quote['timestamp'])) > 1800:
                    raise ValueError('eth_price')
                def simulate(minimum):
                    payload = data('run(address,uint256,uint256)', ('address', 'uint256', 'uint256'), (user, repay, minimum))
                    tx = {'from': OWNER, 'to': VIRTUAL, 'data': payload, 'gas': hex(1400000)}
                    shot['calldata'] = {'selector': payload[:10], 'borrower': user, 'repay': repay, 'minProfit': minimum}
                    latest['calldata'] = shot['calldata']
                    raw = rpc('eth_call', [tx, tag, override])
                    profit, used = unpack(('uint256', 'uint256'), raw)
                    if profit < minimum or not 0 < used < 1400000:
                        raise ValueError('simulation_return')
                    l1 = read(GAS_ORACLE, 'getL1FeeUpperBound(uint256)', ('uint256',), (len(bytes.fromhex(payload[2:])) + 160,))[0]
                    cost = (used + 45000) * gas_price * 115 // 100 + l1
                    return payload, profit, cost, used, l1
                payload, profit, cost, used, l1 = simulate(1)
                minimum = cost + int(10**16 / usd) + 1
                shot.update({'sim_ok': True, 'sim_net_usd': (profit - cost) * usd / 1e18, 'gas': used, 'l1_fee_bound': l1})
                latest.update({'sim_ok': True, 'sim_net_usd': shot['sim_net_usd']})
                if profit < minimum:
                    shot['reason'] = 'below_safety'
                    continue
                shot['sim_ok'] = False
                latest['sim_ok'] = False
                payload, profit, cost, used, l1 = simulate(minimum)
                net = (profit - cost) * usd / 1e18
                shot.update({'sim_ok': True, 'sim_net_usd': net, 'gas': used, 'l1_fee_bound': l1, 'gross_wei': profit})
                latest.update({'sim_ok': True, 'sim_net_usd': net})
                if net > 0.01 and minimum >= cost and user not in pending:
                    pending[user] = {'block': head, 'time': int(time.time())}
                    result.update({'positive': 1, 'est_net_usd': net, 'sim_positive_step': 1, 'intents': [{'chain': 'base', 'data': payload, 'why': 'WETH同一担保の清算を返済・ガス控除後に確認'}]})
                    break
            except Exception as exc:
                shot['error'] = str(exc)[:160]
                result['errors'] += 1
                if shot['error'] == 'compiled_runtime_unavailable':
                    break
    except Exception as exc:
        latest['last_error'] = str(exc)[:180]
        result['errors'] += 1
    return result


# WethSelfDust（live/Contract.sol）の実行後バイトコード。solc 0.8.24（npm の solc-js）・optimizer 200 で作った。
# 12-18 paper-judge：state に compiled_runtime_hex を入れる者がおらず、毎回 compiled_runtime_unavailable で試算できなかったため埋め込んだ。
RUNTIME = '0x608060405234801561000f575f80fd5b5060043610610060575f3560e01c806331f57072146100645780633fc8cef31461007957806380f55605146100a95780638da5cb5b146100bc578063b6fa3b5a146100ce578063d8fbc833146100f6575b5f80fd5b610077610072366004610acb565b610109565b005b60025461008c906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b60015461008c906001600160a01b031681565b5f5461008c906001600160a01b031681565b6100e16100dc366004610b57565b610743565b604080519283526020830191909152016100a0565b60035461008c906001600160a01b031681565b6003546001600160a01b0316331461011f575f80fd5b600454158015906101485750818160405161013b929190610b89565b6040518091039020600454145b610150575f80fd5b5f6004819055808061016484860186610b57565b925092509250818614610175575f80fd5b6002546001546001600160a01b0391821691166101928484610bac565b6040516370a0823160e01b81523060048201526001600160a01b038416906370a0823190602401602060405180830381865afa1580156101d4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906101f89190610bc5565b1015610202575f80fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610246573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061026a9190610bc5565b60015460405163095ea7b360e01b81526001600160a01b0391821660048201525f602482015291925084169063095ea7b3906044016020604051808303815f875af11580156102bb573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102df9190610bdc565b6102e7575f80fd5b60015460405163095ea7b360e01b81526001600160a01b039182166004820152602481018790529084169063095ea7b3906044016020604051808303815f875af1158015610337573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061035b9190610bdc565b610363575f80fd5b600154604051637af1e23160e11b81526001600160a01b0388811660048301526024820188905291821660448201529083169063f5e3c462906064016020604051808303815f875af11580156103bb573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103df9190610bc5565b156103e8575f80fd5b60015460405163095ea7b360e01b81526001600160a01b0391821660048201525f60248201529084169063095ea7b3906044016020604051808303815f875af1158015610437573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061045b9190610bdc565b610463575f80fd5b6040516370a0823160e01b81523060048201525f9082906001600160a01b038516906370a0823190602401602060405180830381865afa1580156104a9573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104cd9190610bc5565b6104d79190610c02565b90505f8111801561054d575060405163db006a7560e01b8152600481018290526001600160a01b0384169063db006a75906024016020604051808303815f875af1158015610527573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061054b9190610bc5565b155b610555575f80fd5b6040516370a0823160e01b815230600482015282906001600160a01b038516906370a0823190602401602060405180830381865afa158015610599573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105bd9190610bc5565b146105c6575f80fd5b6105d08686610bac565b6040516370a0823160e01b81523060048201526001600160a01b038616906370a0823190602401602060405180830381865afa158015610612573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106369190610bc5565b1015610640575f80fd5b60035460405163095ea7b360e01b81526001600160a01b0391821660048201525f60248201529085169063095ea7b3906044016020604051808303815f875af115801561068f573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106b39190610bdc565b6106bb575f80fd5b60035460405163095ea7b360e01b81526001600160a01b039182166004820152602481018890529085169063095ea7b3906044016020604051808303815f875af115801561070b573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061072f9190610bdc565b610737575f80fd5b50505050505050505050565b5f805f5a5f549091506001600160a01b0316331461075f575f80fd5b60045415801561077757506001600160a01b03861615155b61077f575f80fd5b5f8511801561079457506544eed730ed1c8511155b801561079f57505f84115b6107a7575f80fd5b6002546040516370a0823160e01b81523060048201526001600160a01b03909116905f9082906370a0823190602401602060405180830381865afa1580156107f1573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108159190610bc5565b604080516001600160a01b038b166020820152908101899052606081018290529091505f9060800160408051601f198184030181529082905280516020820120600490815560035460025463701195a160e11b85529294506001600160a01b039081169363e0232b4293610890939216918d91879101610c15565b5f604051808303815f87803b1580156108a7575f80fd5b505af11580156108b9573d5f803e3d5ffd5b50506004541591506108cb9050575f80fd5b60035460405163095ea7b360e01b81526001600160a01b0391821660048201525f60248201529084169063095ea7b3906044016020604051808303815f875af115801561091a573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061093e9190610bdc565b610946575f80fd5b6040516370a0823160e01b815230600482015282906001600160a01b038516906370a0823190602401602060405180830381865afa15801561098a573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109ae9190610bc5565b6109b89190610c02565b9550868610156109c6575f80fd5b5f5460405163a9059cbb60e01b81526001600160a01b039182166004820152602481018890529084169063a9059cbb906044016020604051808303815f875af1158015610a15573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a399190610bdc565b610a41575f80fd5b6040516370a0823160e01b815230600482015282906001600160a01b038516906370a0823190602401602060405180830381865afa158015610a85573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610aa99190610bc5565b14610ab2575f80fd5b5a610abd9085610c02565b945050505050935093915050565b5f805f60408486031215610add575f80fd5b83359250602084013567ffffffffffffffff80821115610afb575f80fd5b818601915086601f830112610b0e575f80fd5b813581811115610b1c575f80fd5b876020828501011115610b2d575f80fd5b6020830194508093505050509250925092565b6001600160a01b0381168114610b54575f80fd5b50565b5f805f60608486031215610b69575f80fd5b8335610b7481610b40565b95602085013595506040909401359392505050565b818382375f9101908152919050565b634e487b7160e01b5f52601160045260245ffd5b80820180821115610bbf57610bbf610b98565b92915050565b5f60208284031215610bd5575f80fd5b5051919050565b5f60208284031215610bec575f80fd5b81518015158114610bfb575f80fd5b9392505050565b81810381811115610bbf57610bbf610b98565b60018060a01b03841681525f60208460208401526060604084015283518060608501525f5b81811015610c5657858101830151858201608001528201610c3a565b505f608082860101526080601f19601f8301168501019250505094935050505056fea26469706673582212209963c318ad439121cb80efb7d080cef674223227b4eaa23373d7d16d5b7f7ca364736f6c63430008180033'
