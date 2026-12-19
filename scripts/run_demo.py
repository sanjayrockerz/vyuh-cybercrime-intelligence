import httpx, json, subprocess, time, os, sys
B = "http://127.0.0.1:8000"; c = httpx.Client(base_url=B, timeout=20)
def show(t, r):
    print(f"\n### {t}  [{r.status_code}]"); 
    try: print(json.dumps(r.json(), indent=1, ensure_ascii=False)[:900])
    except Exception: print(r.text[:300])
cases = c.get("/api/v1/cases").json(); case = cases[0]; print("case:", case["case_number"], case["id"])
r = c.post("/api/v1/conversations", json={"case_id": case["id"], "provider": "telegram_bot", "external_thread_id": "555001",
                                           "participant_label": "tg-suspect-demo", "consent_opt_in": True}); show("register conversation", r)
conv = r.json()["id"]
r = c.post("/api/v1/engagements", json={"case_id": case["id"], "conversation_id": conv, "max_autonomous_replies": 4,
                                         "objective": "Identify payment and contact details of the advertised scheme"}); show("create engagement", r)
eng = r.json()["id"]
def hook(i, text):
    body = {"update_id": i, "message": {"message_id": i, "date": int(time.time()), "text": text, "chat": {"id": 555001, "type": "private"}}}
    return c.post("/webhooks/telegram", json=body, headers={"X-Telegram-Bot-Api-Secret-Token": "s3cret"})
show("webhook BEFORE approval (must stay silent)", hook(1, "Hello sir, double your money with crypto trading"))
time.sleep(1.5); msgs = c.get(f"/api/v1/conversations/{conv}/messages").json(); print("messages so far:", [(m["direction"], m["body_text"][:50]) for m in msgs])
show("bad secret rejected", c.post("/webhooks/telegram", json={}, headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"}))
show("approve", c.post(f"/api/v1/engagements/{eng}/approve"))
show("webhook 2", hook(2, "Guaranteed 30% weekly profit. Pay deposit today"))
time.sleep(1.5)
show("webhook 3 (new info: UPI)", hook(3, "Send deposit to scam.pay@okaxis, call me 9876543210"))
time.sleep(1.5)
show("webhook 4 (OTP demand -> escalate)", hook(4, "Now send me the OTP you received"))
time.sleep(1.5)
msgs = c.get(f"/api/v1/conversations/{conv}/messages").json()
print("\n### CONVERSATION"); [print(f"  {m['direction']:8} {m['delivery_status']:9} {m['body_text']}") for m in msgs]
show("engagement state", c.get(f"/api/v1/engagements?case_id={case['id']}"))
r = c.get(f"/api/v1/conversations/{conv}/profile"); p = r.json()
print("\n### PROFILE fraud:", [(f['category'], f['supporting_messages']) for f in p['possible_fraud_types']], "| status", p['verification_status'])
show("integrations status", c.get("/api/v1/integrations/status?probe=true"))
for fmt in ("pdf", "xlsx", "csv_zip", "json"):
    r = c.post(f"/api/v1/cases/{case['id']}/exports/{fmt}")
    print(f"export {fmt}: {r.status_code} {len(r.content)} bytes sha256={r.headers.get('x-content-sha256','')[:16]}...")
    if fmt == "pdf": open(sys.argv[1] if len(sys.argv) > 1 else "demo_report.pdf", "wb").write(r.content)
time.sleep(3)   # let the worker finish extraction jobs
obs = c.get(f"/api/v1/cases/{case['id']}/observations").json()
print("\n### EXTRACTED BY WORKER:", sorted({(o["indicator_type"], o["indicator_value"]) for o in obs if o.get("indicator_type")}))
