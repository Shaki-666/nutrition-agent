from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.api.agent import router as agent_router
from app.api.recognition import router as recognition_router
from app.api.knowledge import router as knowledge_router
from app.api.planning import router as planning_router
from app.api.body import router as body_router
from app.core.auth import require_api_token
from app.core.config import frontend_origins

app = FastAPI(title="Nutrition Agent API", version="0.3.2", separate_input_output_schemas=False)
app.include_router(router, dependencies=[Depends(require_api_token)])
app.include_router(agent_router)
app.include_router(recognition_router)
app.include_router(knowledge_router)
app.include_router(planning_router)
app.include_router(body_router)


@app.middleware("http")
async def limit_image_upload(request, call_next):
    if request.url.path == "/api/v1/recognition/images" and request.method == "POST":
        from fastapi.security import HTTPAuthorizationCredentials
        from fastapi import HTTPException
        from fastapi.responses import JSONResponse
        from app.core.auth import require_agent_owner
        from app.services.ocr import MAX_BYTES
        scheme, _, credential = request.headers.get("authorization", "").partition(" ")
        try:
            require_agent_owner(HTTPAuthorizationCredentials(scheme=scheme, credentials=credential))
        except HTTPException as exc:
            return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
        length=request.headers.get("content-length", "")
        if not length.isdigit() or int(length)>MAX_BYTES+65536:
            return JSONResponse({"detail":"上传总大小超过限制或缺少长度，请压缩图片后重试"},status_code=413)
    return await call_next(request)

# CORS must wrap early upload/auth responses as well as ordinary routes.
app.add_middleware(CORSMiddleware, allow_origins=frontend_origins(), allow_credentials=False,
                   allow_methods=["*"], allow_headers=["Authorization", "Content-Type"])
