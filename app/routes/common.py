from fastapi import HTTPException, Request, UploadFile

from ..services import Services
from ..storage import ID_RE



def services(request: Request) -> Services:
    return request.app.state.services


def check_id(value: str | None, what: str = "id") -> str | None:
    if value is not None and not ID_RE.match(value):
        raise HTTPException(404, f"{what} not found")
    return value


async def read_upload(upload: UploadFile | None, what: str, max_mb: float) -> bytes | None:
    """Read an uploaded file, refusing anything over the size limit without loading it all."""
    if upload is None:
        return None
    limit = int(max_mb * 1024 * 1024)
    chunks, size = [], 0
    while True:
        chunk = await upload.read(1024 * 1024)
        if not chunk:
            break
        size += len(chunk)
        if size > limit:
            raise HTTPException(413, f"The {what} is over {max_mb:g} MB.")
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        raise HTTPException(400, f"The {what} is empty.")
    return data
