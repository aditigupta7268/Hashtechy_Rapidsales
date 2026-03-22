import os
import time
import logging
import redis
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
openai_client = OpenAI() # picks up OPENAI_API_KEY from .env

# track some basic stuff for the dashboard
stats = {
    "requests": {"gpt-4o-mini": 0, "gpt-4o": 0},
    "latencies": [],
    "hits": 0,
    "misses": 0,
    "errs": 0,
    "cost": 0.0
}

# cheap model cost
TOKEN_PRICE = 0.00000015

logger = logging.getLogger("api_services")
logger.setLevel(logging.INFO)

class MiniCache:
    # simple redis wrapper that doesn't completely crash if redis is missing
    def __init__(self):
        self.local_dict = {}
        try:
            self.r = redis.Redis(host='localhost', port=6379, db=0, socket_connect_timeout=0.5)
            self.r.ping()
            self.has_redis = True
            logger.info("redis connected")
        except Exception:
            self.has_redis = False
            logger.warning("redis is down, using local dict instead")

    def get(self, k):
        if self.has_redis:
            try:
                res = self.r.get(k)
                return res.decode('utf-8') if res else None
            except:
                return None
        return self.local_dict.get(k)
        
    def set(self, k, v, ex=None):
        if self.has_redis:
            try:
                self.r.set(k, v, ex=ex)
            except:
                pass
        else:
            self.local_dict[k] = v

cache_db = MiniCache()

def call_llm(model, prompt, channel):
    t0 = time.time()
    stats["requests"][model] = stats["requests"].get(model, 0) + 1
    
    try:
        response = openai_client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": "You are a direct, concise sales assistant. output only the exact message requested."},
                {"role": "user", "content": prompt}
            ]
        )
        msg_text = response.choices[0].message.content.strip()
        
        # update real cost metrics
        if response.usage:
            in_tokens = response.usage.prompt_tokens
            out_tokens = response.usage.completion_tokens
            stats["cost"] += (in_tokens + out_tokens) * TOKEN_PRICE
            
        ms = (time.time() - t0) * 1000
        
        # only rank voice latencies for the dashboard
        if channel == "voice":
            stats["latencies"].append(ms)
            if len(stats["latencies"]) > 200:
                stats["latencies"].pop(0)

        logger.info(f"[{model}] {channel} - {ms:.0f}ms")
        return msg_text

    except Exception as e:
        stats["errs"] += 1
        logger.error(f"llm broke: {e}")
        # fallback so we don't totally fail
        if channel == "whatsapp":
            return "Hey, noticed your company is growing. Open to a quick chat? - RapidSales"
        elif channel == "email":
            return "Hi,\n\nI noticed your team is expanding. Let's connect.\n\nBest,\nRapidSales"
        return "Hi {name}, calling from RapidSales. Are you open to a quick 30-second pitch?"

def generate_script(client_id, industry, product, lead_name):
    t0 = time.time()
    cache_key = f"script:{client_id}:{industry}:{product}"
    
    cached = cache_db.get(cache_key)
    if cached:
        stats["hits"] += 1
        return cached.replace("{name}", lead_name)
        
    stats["misses"] += 1
    try:
        p = f"Write a cold call script for {product} inside the {industry} industry. Use {{name}} as placeholder."
        
        # force mini model to save money
        template = call_llm("gpt-4o-mini", p, "voice")
        cache_db.set(cache_key, template, ex=60*60*24*7) # 1 week
        return template.replace("{name}", lead_name)
    except Exception as e:
        logger.error(f"voice prompt failed: {e}")
        return f"Hi {lead_name}, I'm calling from RapidSales. Are you open to looking at some new possibilities?"
