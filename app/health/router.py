from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/")
def health() -> dict[str, str]:
    return {"message": "Server is alive!"}
