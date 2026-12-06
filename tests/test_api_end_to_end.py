def test_dashboard_and_health_endpoints(client):
    r = client.get("/api/dashboard/overview")
    assert r.status_code == 200
    data = r.json()
    assert data["system_status"] == "OPERATIONAL"
    assert len(data["currency_strength"]) == 8

    h = client.get("/api/health/system")
    assert h.status_code == 200
    assert h.json()["database"]["status"] == "CONNECTED"


def test_end_to_end_inflation_workflow(client):
    # 1. Ingest US inflation headline
    r = client.post(
        "/api/news/ingest",
        json={
            "title": "US inflation comes in above consensus expectations at 3.6%",
            "summary": "Core CPI beats forecast, raising hawkish Fed expectations.",
            "data_mode": "DEMO",
        },
    )
    assert r.status_code == 200
    ev_id = r.json()["event_id"]

    # 2. Generate Event Fingerprint & Historical Matches
    fp = client.post(f"/api/erfe/fingerprint/{ev_id}?pair_symbol=EUR/USD&horizon=1h")
    assert fp.status_code == 200
    assert len(fp.json()["historical_analysis"]["matches"]) > 0

    # 3. Cross-Currency Network
    net = client.get(f"/api/network/cross-currency?event_id={ev_id}")
    assert net.status_code == 200
    assert net.json()["primary_currency"] == "USD"

    # 4. Generate Prediction & Multi-Horizon Timeline
    pred = client.post(
        "/api/predictions/generate",
        json={"event_id": ev_id, "pair_symbol": "EUR/USD", "horizon": "1h", "save_to_db": True},
    )
    assert pred.status_code == 200
    p_data = pred.json()
    assert abs(p_data["bullish_prob"] + p_data["bearish_prob"] + p_data["neutral_prob"] - 1.0) < 0.02

    # 5. AI Explainer
    exp = client.post(
        "/api/explainer/ask",
        json={"question": "Why could this news affect EUR/USD?", "event_id": ev_id, "pair_symbol": "EUR/USD"},
    )
    assert exp.status_code == 200
    assert len(exp.json()["citations"]) >= 2

    # 6. Professor Demo Scenario & Audit Lab
    demo = client.get("/api/demo/professor-scenario")
    assert demo.status_code == 200
    assert len(demo.json()["steps"]) == 7

    audit = client.get("/api/audit/predictions")
    assert audit.status_code == 200
    assert audit.json()["counts"]["total"] > 0


def test_live_status_market_hours_and_apk_download(client):
    live = client.get("/api/live/status")
    assert live.status_code == 200
    data = live.json()
    assert data["market_status"]["status_label"] in ("OPEN", "MARKET CLOSED")
    assert len(data["quotes"]) == 10

    # Test conversational AI on market hours & accuracy
    ask_mkt = client.post("/api/explainer/ask", json={"question": "Is the forex market open or closed right now?"})
    assert ask_mkt.status_code == 200
    assert "OPEN" in ask_mkt.json()["answer"] or "CLOSED" in ask_mkt.json()["answer"]

    ask_acc = client.post("/api/explainer/ask", json={"question": "What is the verified model accuracy?"})
    assert ask_acc.status_code == 200
    assert "Directional Accuracy" in ask_acc.json()["answer"]

    ask_off = client.post("/api/explainer/ask", json={"question": "Who won the cricket match yesterday?"})
    assert ask_off.status_code == 200
    assert ask_off.json()["off_topic"] is True
    assert ask_off.json()["image_url"] == "/static/images/off_topic.jpg"

    # Test WebSocket 1s live feed
    with client.websocket_connect("/ws/live") as ws:
        msg = ws.receive_json()
        assert "market_status" in msg
        assert len(msg["quotes"]) == 10

    # Test real compiled Android APK download
    apk = client.get("/download/apk")
    assert apk.status_code == 200
    assert len(apk.content) > 5000

    # Test Upcoming Economic News & SMC/ICT XAU/USD analysis
    up = client.get("/api/news/upcoming")
    assert up.status_code == 200
    assert up.json()["count"] >= 5

    smc = client.get("/api/smc/XAU/USD")
    assert smc.status_code == 200
    assert smc.json()["pair_symbol"] == "XAU/USD"
    assert "smc_bias" in smc.json()
