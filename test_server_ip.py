import asyncio
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

app = FastAPI()

@app.get("/")
async def root(request: Request):
    return {"server": request.scope.get("server")}

client = TestClient(app)
print(client.get("/").json())
