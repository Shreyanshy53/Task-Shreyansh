from datetime import datetime
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from auth import authenticate_user, get_current_user, hash_password
from auth import authenticate_user, get_current_user
from database.db import Base, engine, SessionLocal
from database.models import User, History
from schemas import (
    SignupRequest,
    HistoryItem,
    HistoryResponse,
    LoginRequest,
    LoginResponse,
    PromptRequest,
    PromptResponse,
)

from services.service import generate_llama_response
app = FastAPI(
    title="LLaMA Prompt Backend",
    description="FastAPI backend that sends prompts to Groq LLaMA model and stores history in SQLite.",
    version="1.0.0",
)
origins = [
    "http://localhost:5173",
    "localhost:5173"
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)
@app.post("/register", tags=["Auth"])
def register_user(payload: SignupRequest, db: Session = Depends(get_db)):

    existing = db.query(User).filter(User.username == payload.username).first()
    if existing:
        raise HTTPException(status_code=400, detail="Username already exists")
    new_user = User(
        username=payload.username,
        password=hash_password(payload.password)
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return {"message": "User registered successfully"}

@app.post("/login/", response_model=LoginResponse, tags=["Auth"])
def login(payload: LoginRequest):
    token = authenticate_user(payload.username, payload.password)
    return LoginResponse(access_token=token)
@app.post("/prompt/", response_model=PromptResponse, tags=["Prompt"])
async def send_prompt(
    payload: PromptRequest,
    current_user: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    model_response = await generate_llama_response(payload.prompt)
    history_entry = History(
        username=current_user,
        prompt=payload.prompt,
        response=model_response,
        timestamp=datetime.utcnow(),
    )

    db.add(history_entry)
    db.commit()
    db.refresh(history_entry)

    return PromptResponse(
        prompt=history_entry.prompt,
        response=history_entry.response,
        timestamp=history_entry.timestamp,
    )
@app.get("/history/", response_model=HistoryResponse, tags=["History"])
def get_history(
    current_user: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    entries = (
        db.query(History)
        .filter(History.username == current_user)
        .order_by(History.timestamp)
        .all()
    )
    history_items = [
        HistoryItem(
            timestamp=e.timestamp,
            prompt=e.prompt,
            response=e.response,
        )
        for e in entries
    ]

    return HistoryResponse(history=history_items)
@app.get("/", tags=["Meta"])
def root():
    return {
        "message": "LLaMA backend (with SQLite DB) is running",
        "time": datetime.utcnow().isoformat(),
    }
if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
