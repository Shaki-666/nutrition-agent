"""User-confirmed reference prices, separately from real purchases."""
from datetime import datetime
from decimal import Decimal
import re

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import FoodPrice
from app.repositories.store import Repository
from app.services import nutrition as service


class PriceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    price_cny: Decimal = Field(ge=0, le=1000000, decimal_places=2)
    basis_amount: Decimal = Field(gt=0, le=100000, decimal_places=2)
    basis_unit: str = Field(pattern=r"^(g|ml|个|盒|袋|瓶|份)$")
    unit_content: Decimal | None = Field(default=None, gt=0, le=100000, decimal_places=2)
    content_unit: str | None = Field(default=None, pattern=r"^(g|ml)$")
    is_free: bool = False
    kind: str = Field(default="reference", pattern=r"^(reference|purchase)$")

    @model_validator(mode="after")
    def validate_price(self):
        if (self.price_cny == 0) != self.is_free:
            raise ValueError("0元必须明确选择免费")
        if self.basis_unit not in ("g", "ml"):
            if self.unit_content is None or self.content_unit is None:
                raise ValueError("个/盒等单位需要你填写每单位的实际重量或净含量")
        elif self.unit_content is not None or self.content_unit is not None:
            raise ValueError("g/ml基准不需要额外的单位换算")
        return self

    def snapshot(self, unit):
        basis = self.basis_amount
        normalized = self.basis_unit
        if normalized not in ("g", "ml"):
            normalized = self.content_unit
            basis *= self.unit_content
        if normalized != unit:
            raise ValueError("价格单位须与营养标签一致，不能将ml当作g")
        if basis > 100000:
            raise ValueError("价格基准数量过大")
        return {"price_cny": format(self.price_cny.normalize(), "f"), "amount": format(basis.normalize(), "f"), "unit": unit,
                "kind": self.kind, "source": "用户确认输入"}


def parse_price(text):
    """Extract only literal user amounts; count units never acquire guessed weights."""
    money = re.search(r"(\d+(?:\.\d+)?)\s*元", text)
    if not money:
        return None
    result = {"price_cny": money[1], "is_free": bool(re.search(r"明确免费|免费", text)) and Decimal(money[1]) == 0, "kind": "reference"}
    number = r"(\d+(?:\.\d+)?|一|两|二|半)"
    counted = re.search(rf"元\s*[/／]\s*{number}?\s*(个|盒|袋|瓶|份)", text)
    before = re.search(rf"{number}\s*(个|盒|袋|瓶|份)\s*$", text[:money.start()])
    each = re.search(r"每(个|盒|袋|瓶|份)", text)
    count = counted or before
    if count or each:
        unit = count[2] if count else each[1]
        result.update(basis_amount=str(service._quantity(count[1])) if count and count[1] else "1", basis_unit=unit)
        content = re.search(rf"每{unit}\s*(?:净含量)?[:：]?\s*(\d+(?:\.\d+)?)\s*(kg|ml|g|l|千克|毫升|克|升)", text, re.I)
        if not content and result['basis_amount']=="1":
            content = re.search(r"净含量[:：]?\s*(\d+(?:\.\d+)?)\s*(kg|ml|g|l|千克|毫升|克|升)", text,re.I)
        if content:
            normalized={"克":"g","千克":"kg","毫升":"ml","升":"l"}.get(content[2].lower(),content[2].lower())
            result.update(unit_content=str(Decimal(content[1])*(1000 if normalized in ('kg','l') else 1)),content_unit='g' if normalized in ('g','kg') else 'ml')
    else:
        basis = re.search(r"(\d+(?:\.\d+)?)\s*(kg|ml|g|l|千克|毫升|克|升)", text, re.I)
        if basis:
            unit = {"克": "g", "千克": "kg", "毫升": "ml", "升": "l"}.get(basis[2].lower(), basis[2].lower())
            result.update(basis_amount=str(Decimal(basis[1]) * (1000 if unit in ("kg", "l") else 1)),
                          basis_unit="g" if unit in ("g", "kg") else "ml")
    # Incomplete count conversion remains a draft, never a validated price or a write.
    return result


def save_price(session, user_id, ref, data, unit):
    repo = Repository(session)
    food = repo.user_food(ref.id, user_id) if ref.kind == "personal" else repo.food(ref.id)
    if food is None:
        raise service.NotFound("食品不存在或不属于当前用户")
    snapshot = data.snapshot(unit)
    row = FoodPrice(user_id=user_id, food_id=ref.id if ref.kind == "public" else None,
        user_food_id=ref.id if ref.kind == "personal" else None, price_cny=data.price_cny,
        package_weight=Decimal(snapshot["amount"]), unit=unit, is_free=data.is_free,
        purchase_date=datetime.now(service.CHINA).date(), price_kind=data.kind)
    session.add(row)
    session.flush()
    return snapshot


def cost(snapshot, amount):
    if not snapshot or snapshot.get("price_cny") is None:
        return None
    return service._money(Decimal(snapshot["price_cny"]) * amount / Decimal(snapshot["amount"]))
