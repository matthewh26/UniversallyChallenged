from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from services.db import init_db
from routers import learn, practice, challenge, profile

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.on_event("startup")
def startup():
    init_db()

app.include_router(learn.router)
app.include_router(practice.router)
app.include_router(challenge.router)
app.include_router(profile.router)

@app.get("/")
def root():
    return RedirectResponse(url="/learn")