from fastapi.testclient import TestClient
from ntp_status_page.api.app import app

client = TestClient(app)
print(client.get("/").status_code)
