from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter()

@router.get("/learn")
def learn():
    return HTMLResponse("<h1>Learn</h1><p>Coming soon.</p>")