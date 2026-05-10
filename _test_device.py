"""Test /api/model/device endpoint directly"""
import httpx, jwt, json
from shared.config import JWT_SECRET_KEY, JWT_ALGORITHM

# Create a test token
token_data = {"sub": "test", "user_id": 1, "role": "admin", "jti": "test123"}
token = jwt.encode(token_data, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)

print("Token:", token[:30] + "...")

# Test the endpoint
r = httpx.post("http://127.0.0.1:8000/api/model/device",
    json={"device": "cpu"},
    headers={"Authorization": f"Bearer {token}"})

print(f"Status: {r.status_code}")
print(f"Body: {r.text[:500]}")
