from fastapi import HTTPException, Request


def require_json(request: Request) -> None:
    """415 if body is not application/json."""
    media_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if media_type != "application/json":
        raise HTTPException(415, '"Content-Type" must be "application/json"')
