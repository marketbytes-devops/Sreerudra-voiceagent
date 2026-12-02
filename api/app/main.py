from fastapi import FastAPI

app = FastAPI(title="Sreerudra AI Receptionist API")


@app.get("/health")
def health():
    return {"status": "ok"}
