from fastapi import FastAPI

app = FastAPI(title="enovaia")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
