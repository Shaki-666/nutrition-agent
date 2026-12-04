"""Exact product lookup, separate from decoding. No network by default."""
from typing import Literal, Protocol
from uuid import uuid4
from pydantic import BaseModel, Field
from app.repositories.store import Repository
from app.schemas.agent import FoodOption, FoodRef
from app.schemas.api import NutrientRead
from app.services import nutrition as service


class ExternalProductDraft(BaseModel):
    barcode: str
    name: str | None = None
    brand: str | None = None
    specification: str | None = None
    net_content: float | None = Field(default=None,gt=0,le=10000000)
    net_content_unit: Literal['g','ml'] | None = None
    retrieved_at: str | None = None
    source_modified_at: str | None = None
    source: str
    source_license: str
    source_reference: str
    unit: Literal['g','ml'] | None = None
    nutrients_per_100: NutrientRead = Field(default_factory=NutrientRead)
    confirmation_required: Literal[True] = True


class ExternalProductSource(Protocol):
    def lookup(self,barcode:str) -> list[ExternalProductDraft]: ...


class BarcodeSourceCheck(BaseModel):
    source: Literal['personal','local_public','external']
    status: Literal['hit','miss','not_queried','not_configured','unavailable']


class BarcodeLookupRead(BaseModel):
    barcode: str
    decoded_format: str | None = None
    status: Literal['matched_personal','matched_public','matched_external','not_found']
    candidates: list[FoodOption] = Field(default_factory=list)
    external_products: list[ExternalProductDraft] = Field(default_factory=list)
    checks: list[BarcodeSourceCheck] = Field(default_factory=list)
    message: str
    confirmation_required: Literal[True] = True


def aliases(value:str,decoded_format:str|None=None):
    if not value.isascii() or not value.isdigit() or len(value) not in (8,12,13,14):
        raise ValueError('请输入完整EAN-13或UPC-A商品条码；也支持EAN-8/GTIN-14')
    if decoded_format and decoded_format.upper().replace('_','').replace('-','')=='UPCE':
        raise ValueError('UPC-E需展开为完整UPC-A条码后查询，请核对包装或手动补充')
    total=sum(int(n)*(3 if i%2==0 else 1) for i,n in enumerate(reversed(value[:-1])))
    if (10-total%10)%10!=int(value[-1]):raise ValueError('条码校验位不正确，请核对数字或重新扫码')
    codes=[value]
    if len(value)==12:codes.append('0'+value)
    if len(value)==13 and value.startswith('0'):codes.append(value[1:])
    return codes


class BarcodeService:
    def __init__(self,session,user_id,external:ExternalProductSource|None=None):
        self.session,self.user_id,self.external=session,user_id,external
        self.repo=Repository(session)
        service.get_user(session,user_id)

    def lookup(self,value:str,decoded_format:str|None=None):
        codes=aliases(value,decoded_format)
        from app.services.agent import AgentTools
        tools=AgentTools(self.session,self.user_id,uuid4(),'deterministic')
        checks=[]
        for kind,source in [('personal','personal'),('public','local_public')]:
            rows=self.repo.barcode_foods(codes,self.user_id,personal=kind=='personal')
            checks.append(BarcodeSourceCheck(source=source,status='hit' if rows else 'miss'))
            if rows:
                checks.extend(BarcodeSourceCheck(source=s,status='not_queried') for s in (['local_public','external'] if kind=='personal' else ['external']))
                return BarcodeLookupRead(barcode=value,decoded_format=decoded_format,
                    status='matched_personal' if kind=='personal' else 'matched_public',
                    candidates=[tools.get_food_detail(FoodRef(kind=kind,id=r.id)) for r in rows],checks=checks,
                    message='已命中个人食品，请选择核对。' if kind=='personal' else '已命中本地公共食品，请核对来源与包装规格。')
        external=[];external_status='not_configured'
        if self.external:
            try:
                external=[ExternalProductDraft.model_validate(p) for p in self.external.lookup(value)]
                if any(p.barcode not in codes for p in external):raise ValueError('External barcode mismatch')
                external_status='hit' if external else 'miss'
            except Exception:
                external=[];external_status='unavailable'
        checks.append(BarcodeSourceCheck(source='external',status=external_status))
        return BarcodeLookupRead(barcode=value,decoded_format=decoded_format,status='matched_external' if external else 'not_found',
            external_products=external,checks=checks,message='外部商品资料仅为草稿，需核对后保存。' if external else
                '已识别条码，但暂无商品资料，请继续拍照识别或手动补充。'+('外部商品接口不可用。' if external_status=='unavailable' else '外部商品查询未开启。' if external_status=='not_configured' else ''))
