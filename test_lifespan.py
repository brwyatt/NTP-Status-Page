from fastapi.testclient import TestClient
from ntp_status_page.api.app import app

with TestClient(app) as client:
    response = client.get("/api/v1/time")
    print(response.status_code)
    print(response.json())
