"""Create/refresh Clerk dev test users (admin + 2 students) and print short-lived tokens. Never prints the secret key."""
import json
import os
import sys
import urllib.error
import urllib.request

from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
SK = os.environ["CLERK_SECRET_KEY"]
USERS = {"admin": "msea.admin+clerk_test@example.com", "student": "msea.student+clerk_test@example.com",
         "student2": "msea.student2+clerk_test@example.com"}
PASSWORD = "Test-pass-12345!"


def bapi(method, path, body=None):
    req = urllib.request.Request("https://api.clerk.com/v1" + path, data=json.dumps(body).encode() if body else None, method=method,
                                 headers={"Authorization": "Bearer " + SK, "Content-Type": "application/json", "User-Agent": "emergent-test"})
    return json.load(urllib.request.urlopen(req))


def ensure(email):
    found = bapi("GET", f"/users?email_address={urllib.request.quote(email)}")
    if found:
        return found[0]
    return bapi("POST", "/users", {"email_address": [email], "password": PASSWORD, "skip_password_checks": True})


if __name__ == "__main__":
    db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    out = {}
    for label, email in USERS.items():
        user = ensure(email)
        role = "admin" if label == "admin" else "student"
        db.users.update_one({"user_id": user["id"]}, {"$set": {"role": role, "env": "preview", "email": email},
                                                       "$setOnInsert": {"created_at": "2026-12-06T00:00:00+00:00", "updated_at": "2026-12-06T00:00:00+00:00"}}, upsert=True)
        out[label] = {"user_id": user["id"], "email": email}
        if "--tokens" in sys.argv:
            session = bapi("POST", "/sessions", {"user_id": user["id"]})
            out[label]["token"] = bapi("POST", f"/sessions/{session['id']}/tokens", {"expires_in_seconds": 1800})["jwt"]
        if "--tickets" in sys.argv:
            out[label]["ticket"] = bapi("POST", "/sign_in_tokens", {"user_id": user["id"], "expires_in_seconds": 1800})["token"]
    print(json.dumps(out))
