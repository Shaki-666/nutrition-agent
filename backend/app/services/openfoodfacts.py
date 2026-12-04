"""Optional, read-only OFF basic product drafts. No photos, account or health data."""
from collections import deque
from datetime import datetime,timezone
from functools import lru_cache
from threading import Lock
import json
import os
import re
import time

import httpx
from app.services.barcode import ExternalProductDraft,aliases

FIELDS='code,product_type,product_name,product_name_zh,product_name_en,brands_hierarchy,quantity,obsolete,last_modified_t'
_calls=deque()
_lock=Lock()


def text(value,limit=120):
    return value.strip()[:limit] or None if isinstance(value,str) else None


def _request(barcode,environment,transport=None):
    host='https://world.openfoodfacts.net' if environment=='staging' else 'https://world.openfoodfacts.org'
    if transport is None:
        with _lock:
            now=time.monotonic()
            while _calls and now-_calls[0]>=60:_calls.popleft()
            if len(_calls)>=10:raise RuntimeError('External product request rate limited')
            _calls.append(now)
    agent=os.getenv('OPENFOODFACTS_USER_AGENT','NutritionAgent/0.3.2.9 (local personal prototype)')
    with httpx.Client(timeout=httpx.Timeout(10,connect=3),transport=transport,follow_redirects=False,
        headers={'User-Agent':agent,'Accept':'application/json'},auth=('off','off') if environment=='staging' else None) as client:
        with client.stream('GET',f'{host}/api/v3.6/product/{barcode}.json',params={'fields':FIELDS,'lc':'zh','tags_lc':'zh','product_type':'food'}) as response:
            if response.status_code==404:return None
            response.raise_for_status()
            chunks=[];size=0
            for chunk in response.iter_bytes():
                size+=len(chunk)
                if size>524288:raise ValueError('External product response too large')
                chunks.append(chunk)
            value=json.loads(b''.join(chunks))
            if not isinstance(value,dict):raise ValueError('Invalid external product response')
            return value


@lru_cache(maxsize=128)
def _cached_request(barcode,environment,quarter_hour):
    # Only public product responses; no per-user profiles, photos or diet facts.
    return _request(barcode,environment),datetime.now(timezone.utc).isoformat()


class OpenFoodFactsProvider:
    def __init__(self,*,environment=None,transport=None):
        self.environment=environment or os.getenv('OPENFOODFACTS_ENV','production')
        if self.environment not in ('production','staging'):raise ValueError('Open Food Facts环境配置无效')
        self.transport=transport

    def lookup(self,barcode):
        aliases(barcode)
        if self.transport is not None:
            data=_request(barcode,self.environment,self.transport);retrieved_at=datetime.now(timezone.utc).isoformat()
        else:data,retrieved_at=_cached_request(barcode,self.environment,int(time.time()//900))
        if data is None:return []
        if data.get('status')=='failure':raise ValueError('OFF query did not succeed')
        product=data.get('product')
        if not isinstance(product,dict):raise ValueError('OFF product missing')
        source_code=str(product.get('code') or data.get('code') or '')
        aliases(source_code)
        if source_code.zfill(14)!=barcode.zfill(14):raise ValueError('OFF barcode mismatch')
        if product.get('product_type','food')!='food' or str(product.get('obsolete','')).lower() in ('1','on','true'):
            raise ValueError('OFF product is nonfood or obsolete')
        name=next((text(product.get(k)) for k in ('product_name_zh','product_name','product_name_en') if text(product.get(k))),None)
        brands=[]
        for item in product.get('brands_hierarchy',[]) if isinstance(product.get('brands_hierarchy'),list) else []:
            value=text(item.get('lc_name') or item.get('name')) if isinstance(item,dict) else text(item)
            if value:brands.append(re.sub(r'^[a-z]{2}:','',value))
        specification=text(product.get('quantity'))
        amount=unit=None
        if specification:
            match=re.fullmatch(r'(\d+(?:\.\d+)?)\s*(kg|g|ml|l|千克|克|毫升|升)',specification,re.I)
            if match:
                raw_unit=match[2].lower();amount=float(match[1])*(1000 if raw_unit in ('kg','l','千克','升') else 1)
                if not 0<amount<=10000000:amount=None
                else:unit='ml' if raw_unit in ('l','ml','毫升','升') else 'g'
        modified=None
        try:
            value=product.get('last_modified_t')
            if value is not None:modified=datetime.fromtimestamp(float(value),timezone.utc).isoformat()
        except (ValueError,TypeError,OverflowError,OSError):pass
        # OFF's nutrient basis and OCR facts stay separate. This V1 imports
        # identity/package drafts only; nutrition and price deliberately unknown.
        return [ExternalProductDraft(barcode=barcode,name=name,brand=(', '.join(brands)[:120] or None),
            specification=specification,net_content=amount,net_content_unit=unit,
            retrieved_at=retrieved_at,source_modified_at=modified,
            source='Open Food Facts（社区资料，待核对）',source_license='ODbL 1.0 / Database Contents License 1.0',
            source_reference=f'https://world.openfoodfacts.org/product/{source_code}')]
