import uvicorn
from fastapi import FastAPI, Request
import threading
import time
import httpx

app = FastAPI()
@app.get("/")
def root(request: Request):
    return {"server": request.scope.get("server")}

def run_server():
    uvicorn.run(app, host="0.0.0.0", port=8123, log_level="warning")

t = threading.Thread(target=run_server, daemon=True)
t.start()
time.sleep(2)

with httpx.Client() as client:
    print("127.0.0.1:", client.get("http://127.0.0.1:8123/").json())
    print("172.17.30.98:", client.get("http://172.17.30.98:8123/").json())
