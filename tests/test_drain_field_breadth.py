# tests/test_drain_field_breadth.py
# 드레인은 샤프보다 '이번 분기에 안 쓴 필드'와 '좋은 알파(margin·단일 데이터셋)'를 먼저 본다.
# 2026-10 실측: 샤프순 드레인이 하루 4칸을 anl69_best_pe_ratio 변주에 몰아 47건 중 15건을 차지했다.
from server import worker as w


def _row(i, code, sharpe, margin=0.0002, region='GLB'):
    return {'id': i, 'code': code,
            'metrics': {'sharpe': str(sharpe), 'margin': str(margin), 'region': region}}


def test_fresh_field_beats_higher_sharpe(monkeypatch):
    monkeypatch.setattr(w, '_datasets_used_by_code', lambda code: {'ds'})
    seen = {'anl69_best_pe_ratio'}
    old = _row(1, 'rank(anl69_best_pe_ratio)', 2.4)
    new = _row(2, 'rank(brand_new_field)', 1.2)
    assert max([old, new], key=lambda r: w._drain_key(r, seen)) is new


def test_good_margin_single_dataset_breaks_tie(monkeypatch):
    monkeypatch.setattr(w, '_datasets_used_by_code', lambda code: {'ds'})
    thin = _row(1, 'rank(f1)', 2.0, margin=0.0003)
    good = _row(2, 'rank(f2)', 1.5, margin=0.0011)
    assert max([thin, good], key=lambda r: w._drain_key(r, set())) is good


def test_asi_needs_15bps(monkeypatch):
    monkeypatch.setattr(w, '_datasets_used_by_code', lambda code: {'ds'})
    r = _row(1, 'rank(f1)', 1.5, margin=0.0012, region='ASI')
    assert w._drain_key(r, set())[0] is False
    r = _row(1, 'rank(f1)', 1.5, margin=0.0012, region='GLB')
    assert w._drain_key(r, set())[0] is True


def test_two_datasets_does_not_lose_margin_credit(monkeypatch):
    monkeypatch.setattr(w, '_datasets_used_by_code', lambda code: {'a', 'b'})
    r = _row(1, 'rank(f1)', 1.5, margin=0.002)
    assert w._drain_key(r, set())[0] is True
    assert w._drain_key(r, set())[4] is False


def test_same_fields_fall_back_to_sharpe(monkeypatch):
    monkeypatch.setattr(w, '_datasets_used_by_code', lambda code: {'ds'})
    seen = {'f1'}
    lo, hi = _row(1, 'rank(f1)', 1.3), _row(2, 'ts_rank(f1, 20)', 1.9)
    assert max([lo, hi], key=lambda r: w._drain_key(r, seen)) is hi


def test_turnover_target_and_field_count_break_queue_ties(monkeypatch):
    monkeypatch.setattr(w, '_datasets_used_by_code', lambda code: {'ds'})
    compact = _row(1, 'rank(close)', 1.5, .001)
    complex_row = _row(2, 'rank(close + volume)', 2.2, .001)
    compact['metrics']['turnover'] = '10%'
    complex_row['metrics']['turnover'] = .12
    assert w._drain_key(compact, set()) > w._drain_key(complex_row, set())
    for turnover in (.015, .0999, .1501, None, 0, 'nan'):
        compact['metrics']['turnover'] = turnover
        assert w._drain_key(compact, set()) < w._drain_key(complex_row, set())


def test_queue_cost_units_and_unmeasured():
    from server.criteria import queue_cost_metrics
    assert queue_cost_metrics({'turnover': '10%', 'margin': '10bp'}) == (.10, .001)
    legacy = {'returns': .0504, 'turnover': .10}
    assert not w._low_margin(legacy)
    assert w._drain_key({'id': 1, 'metrics': legacy}, set())[0]
    assert queue_cost_metrics({'turnover': 'nan', 'margin': 'inf'}) == (None, None)


def test_queue_turnover_bands_by_region():
    for region in ('GLB', 'USA', None):
        row = _row(1, 'rank(close)', 2, region=region)
        for turnover in (.015, .0999, .10, .1004, .15, .1501, .20, .30, .70):
            row['metrics']['turnover'] = turnover
            preferred = (.10 <= turnover <= .15 or
                         (region in ('USA', None) and .20 <= turnover <= .30))
            assert w._drain_key(row, set())[1] == preferred, (region, turnover)
