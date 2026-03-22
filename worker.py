from celery import Celery
from services import call_llm
from database import SessionLocal, CampaignLog
import logging

logger = logging.getLogger("celery_worker")
logger.setLevel(logging.INFO)

# setup celery pointing to local redis db 0
app = Celery('rapid_sales_tasks', broker='redis://127.0.0.1:6379/0')

# so we don't crash instantly if redis isn't booted up yet
app.conf.broker_connection_retry_on_startup = True

@app.task(bind=True, max_retries=3)
def trigger_whatsapp(self, lead_id, ctx):
    try:
        msg = call_llm("gpt-4o-mini", f"context: {ctx}", "whatsapp")
        # TODO: wire this up to twilio or something later
        logger.info(f"wa message looks good for {lead_id}: {msg}")
        
        # log to database
        db = SessionLocal()
        db.add(CampaignLog(lead_id=lead_id, channel="whatsapp", generated_text=msg))
        db.commit()
        db.close()
        
        return msg
    except Exception as e:
        logger.warning(f"wa failed on {lead_id}: {e}. retrying...")
        raise self.retry(exc=e, countdown=2 ** self.request.retries)

@app.task(bind=True, max_retries=3)
def trigger_email(self, lead_id, ctx):
    try:
        msg = call_llm("gpt-4o-mini", f"context: {ctx}", "email")
        # TODO: hook into sendgrid or similar
        logger.info(f"email generated for {lead_id}")
        
        # log to database
        db = SessionLocal()
        db.add(CampaignLog(lead_id=lead_id, channel="email", generated_text=msg))
        db.commit()
        db.close()
        
        return msg
    except Exception as e:
        logger.warning(f"email failed on {lead_id}: {e}. retrying...")
        raise self.retry(exc=e, countdown=2 ** self.request.retries)
