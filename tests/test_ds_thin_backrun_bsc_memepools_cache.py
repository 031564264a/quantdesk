import importlib.util
import pathlib

P = pathlib.Path(__file__).resolve().parents[1] / 'bots' / 'ds_thin_backrun_bsc_memepools' / 'unit.py'


def _load():
    spec = importlib.util.spec_from_file_location('ds_memepools_unit', P)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_old_cache_without_t0_is_refetched(monkeypatch):
    m = _load()
    t0 = '0x' + '11' * 20
    t1 = '0x' + '22' * 20

    def fake_rpc(method, params):
        data = params[0]['data']
        if data == '0x0902f1ac':
            return '0x' + format(5, '064x') + format(7, '064x') + format(0, '064x')
        if data == '0x0dfe1681':
            return '0x' + '0' * 24 + t0[2:]
        if data == '0xd21220a7':
            return '0x' + '0' * 24 + t1[2:]
        return hex(18)

    monkeypatch.setattr(m, '_rpc', fake_rpc)
    state = {'pools': {'0xpool': {'r0': 1, 'r1': 2, 'ts': 9e18}}}
    p = m.pool_info(state, '0xpool')
    assert p['t0'] == t0 and p['t1'] == t1 and p['r0'] == 5 and p['r1'] == 7
