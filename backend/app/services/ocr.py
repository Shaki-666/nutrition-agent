"""Local image OCR and conservative label parsing. No LLM, URLs or cloud upload."""
from functools import lru_cache
from io import BytesIO
from threading import Lock, BoundedSemaphore
from typing import Protocol, Literal
from decimal import Decimal, ROUND_HALF_UP
import re
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field

from app.schemas.api import NutrientRead, OtherNutrient
from app.services.label_regions import OCRCell, orient, split_regions, reading_lines, INGREDIENT_START, METADATA

MAX_BYTES = 5 * 1024 * 1024
Image.MAX_IMAGE_PIXELS = 12_000_000
_lock = Lock()
_slots = BoundedSemaphore(1)


class OCRRegion(BaseModel):
    kind: Literal['nutrition','ingredients','other']
    text: str
    bounds: list[float] | None = None
    confidence: float


class DecodedBarcode(BaseModel):
    value: str
    format: str


class OCRDraft(BaseModel):
    provider: str = "rapidocr-local"
    kind: Literal["nutrition", "ingredients", "barcode"]
    text: str
    name: str | None = None
    brand: str | None = None
    source_label: str | None = None
    source_license: str | None = None
    source_reference: str | None = None
    specification: str | None = None
    barcode: str | None = None
    barcode_format: str | None = None
    decoded_barcodes: list[DecodedBarcode] = Field(default_factory=list)
    quality: Literal['complete','partial','not_found'] = 'not_found'
    regions: list[OCRRegion] = Field(default_factory=list)
    preprocessing: list[str] = Field(default_factory=list)
    image_width: int | None = None
    image_height: int | None = None
    ingredients: str | None = None
    net_content: float | None = None
    net_content_unit: Literal["g", "ml"] | None = None
    label_basis: Literal["per_100g", "per_100ml", "per_serving"] | None = None
    serving_size: float | None = None
    serving_unit: Literal["g", "ml"] | None = None
    nutrients: NutrientRead = Field(default_factory=NutrientRead)
    other_nutrients: dict[str, OtherNutrient] = Field(default_factory=dict)
    confidence: dict[str, float] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    confirmation_required: bool = True


class OCRProvider(Protocol):
    def recognize(self, image: Image.Image) -> list[OCRCell]: ...


class LocalOCRProvider:
    def __init__(self):
        from rapidocr_onnxruntime import RapidOCR
        self.engine = RapidOCR(intra_op_num_threads=1, inter_op_num_threads=1)

    def recognize(self, image):
        import numpy as np
        with _lock:
            result, _ = self.engine(np.asarray(image))
        return [OCRCell(str(text),float(score),box) for box,text,score in result or []]


@lru_cache(maxsize=1)
def get_ocr_provider():
    return LocalOCRProvider()


def decode_image(data: bytes, content_type: str):
    if len(data)>MAX_BYTES:
        raise ValueError("图片超过5MB，请压缩后重试")
    if content_type not in ("image/jpeg", "image/png", "image/webp"):
        raise ValueError("仅支持JPEG、PNG和WebP图片")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error",Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as im:
                if im.format not in ("JPEG","PNG","WEBP") or im.width*im.height>12_000_000 or getattr(im,'n_frames',1)>1:
                    raise ValueError("图片格式、尺寸或帧数不受支持")
                im.load()
                result=ImageOps.exif_transpose(im).convert("RGB")
        result.thumbnail((2200,2200))
        return result
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ValueError("图片损坏、格式不正确或尺寸过大") from None


def round_value(value):
    return float(Decimal(str(value)).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP))


def parse_label(lines, kind):
    draft=OCRDraft(kind=kind,text="\n".join(line for line,_ in lines)[:12000])
    if not lines:
        draft.warnings.append("未识别到完整配料区域，请拍全配料标题和正文，或手动填写" if kind=='ingredients' else "没有识别到营养表区域，请重新拍照或手动填写")
        draft.warnings.append("识别不完整，请手动确认；缺失字段保持未知。")
        return draft
    if kind == "ingredients":
        selected=[];scores=[];started=False
        for line,score in lines:
            match=INGREDIENT_START.search(line)
            if not started:
                if not match:continue
                started=True;line=line[match.end():]
            stop=METADATA.search(line)
            if stop:line=line[:stop.start()]
            if line.strip():selected.append(line.strip());scores.append(score)
            if stop:break
        content=''.join(selected).strip(' \n;；。')
        if content and min(scores)>=.65 and not content.endswith(('、',',','，','（','(')):
            draft.ingredients=content[:6000];draft.confidence['ingredients']=min(scores)
            draft.quality='complete'
        else:
            if content:draft.quality='partial'
            draft.warnings.append('识别不完整：没有可靠的配料标题和连续正文，请裁切配料区域重拍或手动核对。')
        if draft.ingredients and re.search(r"牛奶|乳|大豆|花生|坚果|小麦|麸|蛋|鱼|虾",draft.ingredients):
            draft.warnings.append("含相关配料原文，请核对过敏原标签；OCR不能判断过敏安全")
        draft.warnings.append("配料顺序按识别原文保留，请核对；不据此推算营养")
        return draft
    compact=re.sub(r"\s+","",draft.text)
    bases=set(re.findall(r"每100(g|ml|克|毫升)",compact,re.I))
    units={"g" if b.lower() in ('g','克') else 'ml' for b in bases}
    serving=re.search(r"每份(?:\(?|（)?(\d+(?:\.\d+)?)(g|ml|克|毫升)",compact,re.I)
    if len(units)==1 and not serving:
        draft.label_basis='per_100'+next(iter(units))
    elif not units and '每份' in compact:
        draft.label_basis='per_serving'
        if serving:
            draft.serving_size=float(serving[1]);draft.serving_unit='g' if serving[2].lower() in ('g','克') else 'ml'
        else: draft.warnings.append('每份大小未知，填写实际份量后才能保存')
    else:
        draft.warnings.append('标签基准未知或存在多列基准，请选择正确的一列并手动核对')
    net=re.search(r"净含量[:：]?(\d+(?:\.\d+)?)(kg|ml|g|l|千克|毫升|克|升)",compact,re.I)
    if net:
        unit=net[2].lower();draft.net_content=float(net[1])*(1000 if unit in ('kg','l','千克','升') else 1)
        draft.net_content_unit='ml' if unit in ('ml','l','毫升','升') else 'g'
    name=re.search(r"(?:食品名称|产品名称)[:：]\s*([^\n]+)",draft.text)
    if name:draft.name=name[1].strip()[:120]
    fields={'energy_kcal':('能量|热量','kcal|kj|千焦|千卡'), 'protein_g':('蛋白质','g|克'),
        'fat_g':('(?<!饱和)(?<!反式)脂肪','g|克'),'carbohydrate_g':('碳水化合物|碳水','g|克'),
                'sodium_mg':('钠|Sodium|(?<![A-Za-z])Na','mg|毫克'),'fiber_g':('膳食纤维','g|克')}
    other={'钙':'mg|毫克','铁':'mg|毫克','钾':'mg|毫克','维生素C':'mg|毫克','维生素D':'μg|ug|微克'}
    for key,(names,unit_pattern) in fields.items():
        found=[]
        for line,score in lines:
            clean=re.sub(r"\s+","",line)
            m=re.search(rf'(?:{names})[:：]?(\d+(?:\.\d+)?)(?:({unit_pattern}))(?![A-Za-z%％])',clean,re.I)
            if m:
                value=Decimal(m[1])
                if key=='energy_kcal' and m[2].lower() in ('kj','千焦'):value/=Decimal('4.184')
                found.append((round_value(value),score))
        if len(found)==1 and draft.label_basis:
            setattr(draft.nutrients,key,found[0][0]);draft.confidence[key]=found[0][1]
            if found[0][1]<.9:draft.warnings.append(f'{key}识别置信度较低，请人工检查')
        elif found: draft.warnings.append(f'{key}无法可靠归属标签基准，留空待核对')
    for name,unit_pattern in other.items():
        hits=[]
        for line,score in lines:
            m=re.search(rf'{name}[:：]?(\d+(?:\.\d+)?)(?:{unit_pattern})(?![%％])',re.sub(r"\s+","",line),re.I)
            if m:hits.append((m[1],score))
        if len(hits)==1 and draft.label_basis:
            draft.other_nutrients[name]=OtherNutrient(value=Decimal(hits[0][0]),unit='μg' if name=='维生素D' else 'mg')
            draft.confidence[name]=hits[0][1]
            if hits[0][1]<.9:draft.warnings.append(f'{name}识别置信度较低，请人工检查')
        elif hits:draft.warnings.append(f'{name}无法可靠归属标签基准，留空待核对')
    draft.warnings.append('识别结果仅为草稿，请逐项核对后保存；NRV%不作为营养含量')
    known=sum(getattr(draft.nutrients,key) is not None for key in ('energy_kcal','protein_g','carbohydrate_g','fat_g','sodium_mg'))
    draft.quality='complete' if known==5 and draft.label_basis else 'partial' if known else 'not_found'
    if draft.quality!='complete':draft.warnings.append('识别不完整，请手动核对；缺失字段保持未知。')
    return draft


def recognize(data, content_type, kind):
    if not _slots.acquire(blocking=False):
        raise RuntimeError('识别服务正在处理另一张图片，请稍后重试')
    try:
        image=decode_image(data,content_type)
        if kind=='barcode':
            import zxingcpp
            decoded=[DecodedBarcode(value=b.text,format=b.format.name) for b in zxingcpp.read_barcodes(image,
                formats=zxingcpp.BarcodeFormat.EAN13|zxingcpp.BarcodeFormat.EAN8|zxingcpp.BarcodeFormat.UPCA|zxingcpp.BarcodeFormat.UPCE) if b.valid]
            results=[b.value for b in decoded]
            return OCRDraft(kind=kind,provider='zxing-cpp-local',quality='complete' if len(set(results))==1 else 'not_found',
                decoded_barcodes=decoded,barcode_format=decoded[0].format if len(set(results))==1 else None,
                text="\n".join(results),barcode=results[0] if len(set(results))==1 else None,
                warnings=[] if len(set(results))==1 else ['未找到唯一商品条码，请手动输入或重新拍摄'])
        provider=get_ocr_provider()
        image,cells,steps=orient(image,provider)
        nutrition,ingredients,other,regions,crop_steps=split_regions(image,cells,provider)
        draft=parse_label(nutrition if kind=='nutrition' else ingredients,kind)
        draft.text='\n'.join(t for t,_ in reading_lines(cells))[:12000]
        draft.regions=[OCRRegion.model_validate(r) for r in regions]
        draft.preprocessing=steps+crop_steps
        draft.image_width,draft.image_height=image.width,image.height
        if kind=='nutrition':
            ingredient_draft=parse_label(ingredients,'ingredients')
            draft.ingredients=ingredient_draft.ingredients
            if draft.ingredients:draft.confidence['ingredients']=ingredient_draft.confidence['ingredients']
            compact=re.sub(r'\s+','','\n'.join(t for t,_ in other))
            net=re.search(r'净含量[:：]?(\d+(?:\.\d+)?)(kg|ml|g|l|千克|毫升|克|升)',compact,re.I)
            if net:
                unit=net[2].lower();draft.net_content=float(net[1])*(1000 if unit in ('kg','l','千克','升') else 1)
                draft.net_content_unit='ml' if unit in ('ml','l','毫升','升') else 'g'
            for line,_ in other:
                name=re.search(r'(?:食品名称|产品名称)[:：]\s*([^\n]+)',line)
                if name:draft.name=name[1].strip()[:120];break
        return draft
    finally:
        _slots.release()
