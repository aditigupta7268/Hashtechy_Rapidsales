from fastapi import FastAPI, BackgroundTasks, Depends
import uvicorn
from pydantic import BaseModel
from sqlalchemy.orm import Session
from database import Lead, CampaignLog, get_db
from services import generate_script, stats
from worker import trigger_whatsapp, trigger_email
import statistics

app = FastAPI(title="RapidSales API")

class LeadData(BaseModel):
    client_id: str
    industry: str
    product_category: str
    lead_id: str
    lead_name: str
    client_context: str

def save_lead_if_new(req: LeadData, db: Session):
    # casual check so we don't blow up on duplicates
    existing = db.query(Lead).filter(Lead.lead_id == req.lead_id).first()
    if not existing:
        new_lead = Lead(
            client_id=req.client_id,
            industry=req.industry,
            product_category=req.product_category,
            lead_id=req.lead_id,
            lead_name=req.lead_name,
            client_context=req.client_context
        )
        db.add(new_lead)
        db.commit()

@app.post("/campaign/whatsapp")
def send_wa(req: LeadData, db: Session = Depends(get_db)):
    save_lead_if_new(req, db)
    # toss it to celery so it doesn't block the api
    try:
        trigger_whatsapp.delay(req.lead_id, req.client_context)
    except Exception:
        # temp fallback for local dev if celery is down
        trigger_whatsapp(req.lead_id, req.client_context)
    
    return {"status": "enqueued", "type": "wa", "id": req.lead_id}

@app.post("/campaign/email")
def send_email(req: LeadData, db: Session = Depends(get_db)):
    save_lead_if_new(req, db)
    # same as whatsapp, shove into background
    try:
        trigger_email.delay(req.lead_id, req.client_context)
    except Exception:
        trigger_email(req.lead_id, req.client_context)
        
    return {"status": "enqueued", "type": "email", "id": req.lead_id}

@app.post("/campaign/voice")
def get_script(req: LeadData, db: Session = Depends(get_db)):
    save_lead_if_new(req, db)
    
    # has to be sync for the dialer, but should hit redis cache mostly
    script_text = generate_script(
        req.client_id,
        req.industry,
        req.product_category,
        req.lead_name
    )
    
    # save generated output to db so we have a record
    db.add(CampaignLog(lead_id=req.lead_id, channel="voice", generated_text=script_text))
    db.commit()
    
    return {"ok": True, "script": script_text}

@app.get("/observability/dashboard")
def dashboard_metrics():
    # calculate basic stats
    lats = stats["latencies"]
    
    p50 = statistics.median(lats) if lats else 0
    p90 = 0
    if lats:
        try:
            p90 = statistics.quantiles(lats, n=10)[8] 
        except:
            p90 = max(lats)
            
    total_cache = stats["hits"] + stats["misses"]
    hit_rate = (stats["hits"] / total_cache * 100) if total_cache > 0 else 0
    
    total_calls = sum(stats["requests"].values())
    err_rate = (stats["errs"] / total_calls * 100) if total_calls > 0 else 0

    return {
        "1_llm_request_volume_by_model": stats["requests"],
        "2_voice_latency_ms": {
            "p50": round(p50, 2),
            "p90": round(p90, 2)
        },
        "3_cache_hit_rate_percent": round(hit_rate, 2),
        "4_llm_error_rate_percent": round(err_rate, 2),
        "5_estimated_total_cost_usd": round(stats["cost"], 5)
    }

if __name__ == "__main__":
    # run on 8001 as requested
    uvicorn.run("main:app", host="0.0.0.0", port=8001, reload=True)
