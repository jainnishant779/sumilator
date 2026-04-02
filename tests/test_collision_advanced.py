from protocols.collision import CollisionEngine, OnAirFrame


def _frame(fid: str, sf: int, rssi: float, start: float = 0.0, end: float = 100.0, freq: float = 868.1):
    return OnAirFrame(
        tx_id=f"tx_{fid}",
        frame_id=fid,
        start_ms=start,
        end_ms=end,
        freq_mhz=freq,
        sf=sf,
        bw_khz=125.0,
        rssi_dbm=rssi,
    )


def test_co_sf_capture_survives():
    eng = CollisionEngine(enable_capture=True, capture_threshold_db=6.0, enable_cross_sf=True)
    target = _frame("a", sf=7, rssi=-80.0)
    interferer = _frame("b", sf=7, rssi=-90.0, start=10.0, end=120.0)

    res = eng.check_pair(target, interferer)
    assert res["overlap"] is True
    assert res["type"] == "co_sf_capture"
    assert res["target_survives"] is True


def test_co_sf_collision_when_below_capture():
    eng = CollisionEngine(enable_capture=True, capture_threshold_db=6.0, enable_cross_sf=True)
    target = _frame("a", sf=7, rssi=-88.0)
    interferer = _frame("b", sf=7, rssi=-90.0, start=10.0, end=120.0)

    res = eng.check_pair(target, interferer)
    assert res["overlap"] is True
    assert res["type"] == "co_sf_collision"
    assert res["target_survives"] is False


def test_cross_sf_can_collide_when_enabled():
    eng = CollisionEngine(enable_capture=True, capture_threshold_db=6.0, enable_cross_sf=True)
    target = _frame("a", sf=7, rssi=-90.0)
    interferer = _frame("b", sf=8, rssi=-90.0, start=10.0, end=120.0)

    res = eng.check_pair(target, interferer)
    assert res["overlap"] is True
    assert res["type"] == "cross_sf_collision"
    assert res["target_survives"] is False


def test_cross_sf_orthogonal_when_disabled():
    eng = CollisionEngine(enable_capture=True, capture_threshold_db=6.0, enable_cross_sf=False)
    target = _frame("a", sf=7, rssi=-90.0)
    interferer = _frame("b", sf=8, rssi=-90.0, start=10.0, end=120.0)

    res = eng.check_pair(target, interferer)
    assert res["overlap"] is True
    assert res["type"] == "sf_orthogonal"
    assert res["target_survives"] is True
