"""Register the initial local administrator through the PersonaInsight setup API."""

import httpx

from personainsight.core.credentials import SERVER_URL, secret

if __name__ == "__main__":
    with httpx.Client(base_url=SERVER_URL, trust_env=False) as client:
        if client.get("/auth/setup-status").raise_for_status().json()["needsSetup"]:
            client.post(
                "/auth/register",
                json={
                    "name": "Demo Admin",
                    "email": "admin@example.com",
                    "password": secret("dashboard.password"),
                },
            ).raise_for_status()
