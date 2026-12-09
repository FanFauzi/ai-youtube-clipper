
from fastapi import FastAPI

app = FastAPI(
    title="AI YouTube Video Clipper",
    description="Aplikasi otomatis untuk membuat YouTube Shorts",
    version="1.0.0"
)


@app.get("/")
def home():
    return {
        "message": "AI YouTube Video Clipper API is running"
    }


@app.get("/health")
def health():
    return {
        "status": "ok"
    }
