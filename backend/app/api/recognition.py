from typing import Literal
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, Query
from sqlalchemy.orm import Session
from app.db.session import get_session
from app.api.agent import execute
from app.services.barcode import BarcodeService, BarcodeLookupRead
from app.services.openfoodfacts import OpenFoodFactsProvider
from starlette.concurrency import run_in_threadpool
from app.core.auth import require_agent_owner
from app.services.ocr import MAX_BYTES, OCRDraft, recognize

router=APIRouter(prefix='/api/v1/recognition',tags=['local recognition'])


@router.get('/barcodes/{barcode}',response_model=BarcodeLookupRead)
def lookup_barcode(barcode:str,user_id:int=Query(gt=0),decoded_format:str|None=Query(default=None,max_length=32),allow_external:bool=False,
                   session:Session=Depends(get_session),owner:str=Depends(require_agent_owner)):
    return execute(session,lambda:BarcodeService(session,user_id,OpenFoodFactsProvider() if allow_external else None).lookup(barcode,decoded_format))


@router.post('/images',response_model=OCRDraft)
async def image(kind:Literal['nutrition','ingredients','barcode']=Form(...),file:UploadFile=File(...),
                owner:str=Depends(require_agent_owner)):
    try:
        data=await file.read(MAX_BYTES+1)
        return await run_in_threadpool(recognize,data,file.content_type,kind)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None
    except RuntimeError as exc:
        raise HTTPException(429,str(exc)) from None
    except Exception:
        raise HTTPException(503,'本地识别服务不可用，请检查OCR安装，或手动录入') from None
    finally:
        await file.close()
