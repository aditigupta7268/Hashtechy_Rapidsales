# rapidsales ai pipeline

just a quick api backend for rapidsales. using fastapi, celery for background tasks (whatsapp/email), and redis for caching the voice scripts so we don't hit the llm every time.

also swapped everything to gpt-4o-mini to save a ton of money.

## setup

1. install stuff:
   ```bash
   pip install -r requirements.txt
   ```

2. need redis running locally for celery & caching. easiest way:
   ```bash
   docker run -p 6379:6379 -d redis
   ```
   if you don't run redis it'll just fall back to inline execution and memory dicts, but highly recommend running it.

## running it

start the api server (runs on port 8001 by default):
```bash
python main.py
```

start the celery worker (do this in a different terminal):
```bash
celery -A worker app worker --loglevel=info
```

## testing

swagger docs are at `http://localhost:8001/docs`.

endpoints:
- `POST /campaign/whatsapp` - queues up a whatsapp msg
- `POST /campaign/email` - queues up an email
- `POST /campaign/voice` - sync call (hits redis cache if you send the same payload twice)
- `GET /observability/dashboard` - basic metrics board (hits, misses, latency, money spent, etc)

