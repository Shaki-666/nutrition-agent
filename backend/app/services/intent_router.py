"""Only known capabilities/routes; navigation prepares forms and never saves them."""
from decimal import Decimal
import re

from app.schemas.agent import IntentPlan, NavigationCard
from app.services import nutrition as service


class IntentRouter:
    @staticmethod
    def sodium_target(text):
        if not re.search(r'钠|\bsodium\b',text,re.I) or not re.search(r'目标|每日|每天',text) or not re.search(r'改|调|设|控制|不超过|上限',text):return None
        # Only an explicit user amount with an explicit sodium unit can change the target.
        values=re.findall(r'(-?\d+(?:\.\d+)?)\s*(?:mg|毫克)',text,re.I)
        if len(values)!=1:raise ValueError('请明确一个每日钠目标，单位为mg或毫克；范围300–5000mg。')
        value=Decimal(values[0])
        if value!=int(value) or not 300<=value<=5000:raise ValueError('每日钠目标应为300–5000mg的整数，仅作饮食参考。')
        return int(value)

    @staticmethod
    def sodium_query(text):
        # Tracking queries are deterministic. General nutrition knowledge keeps its existing route.
        if re.search(r'钠|\bsodium\b|\bNa\b', text, re.I) and re.search(r'今天|今日|摄入多少|today', text, re.I) and re.search(r'多少|查询|统计|摄入量|how much',text,re.I):
            return IntentPlan(intent='summary', focus='sodium')
        return None

    # No arbitrary URLs, SQL, user IDs or database IDs can come from a provider plan.
    OPERATIONS = {"preference": "write", "price": "write", "create": "write", "update": "write", "delete": "write",
        "summary": "read", "list": "read", "targets": "read", "trend": "read", "knowledge": "read",
        "navigate": "navigation", "unsupported": "unsupported", "planning":"read", "remaining":"read", "combination_save":"write", "combination_use":"read"}
    ROUTES = {
        "planning_settings": ("饮食偏好与常用搭配", "核对过敏、不耐受、食用预算与模板。修改仍需确认，不会自动记录饮食。", "管理我的偏好"),
        "pantry_new": ("添加个人食品", "营养、净含量和价格请按真实标签填写；进入表单后核对保存。", "打开新增表单"),
        "pantry_edit": ("编辑个人食品", "请先选择食品。包装价格表示本次购买，不会回改历史购买或已记录饮食成本。", "打开编辑表单"),
        "pantry": ("个人食材库", "查看包装标签、价格和个人食品。", "打开食材库"),
        "profile": ("更新身体资料", "进入页面核对身高与体重，点击保存后才会修改个人资料。", "打开资料编辑"),
        "settings": ("每周训练设置", "训练天数只保存在本机用于目标计算，不写入服务器训练计划，也不决定今天的类型。", "核对本机设置"),
        "stats": ("营养与消费统计", "每日、月度结果来自真实记录，未知部分保持未知。", "查看统计"),
        "food_search": ("食品搜索", "搜索公共食品，未知食品可到个人库手动添加。", "打开食品搜索"),
        "meals": ("饮食记录", "在记录页选择日期、编辑食用量或确认删除。", "查看记录"),
    }

    @classmethod
    def classify(cls, plan: IntentPlan):
        return cls.OPERATIONS[plan.intent]

    @classmethod
    def card(cls, target, **fields):
        title, description, button = cls.ROUTES[target]
        return NavigationCard(target=target, title=title, description=description, button=button, **fields)

    @classmethod
    def navigation(cls, session, user_id, plan: IntentPlan, text: str):
        draft = plan.navigation
        if draft.target == "choose":
            return [cls.card(target) for target in ("meals", "pantry", "profile")]
        fields = {"food_name": draft.food_name}
        if draft.capture is not None:
            fields["capture"] = draft.capture
        if draft.target == "pantry_new":
            # A fixed entry menu also works if the language provider omits an optional hint.
            fields["capture"] = ("ingredients" if "配料" in text else "nutrition" if "营养" in text
                                 else "barcode" if "条形码" in text or "扫码" in text else "all")
        # A provider's numeric prefill must be present, with the right unit, in the user's text.
        units = {"price_cny": r"元", "height_cm": r"cm|厘米", "weight_kg": r"kg|公斤|千克", "n_train": r"天"}
        for key, unit in units.items():
            value = getattr(draft, key)
            values = [service._quantity(m[1]) for m in re.finditer(
                rf"(\d+(?:\.\d+)?|[一二两三四五六七八九十半]{{1,2}})\s*(?:{unit})", text, re.I)]
            fields[key] = float(value) if key != "n_train" and value is not None and Decimal(str(value)) in values else (
                value if key == "n_train" and value is not None and Decimal(value) in values else None)
        if draft.target == "pantry_edit" and draft.food_name:
            matches = service.list_user_foods(session, user_id, draft.food_name)
            if matches:
                cards = []
                for food in matches[:10]:
                    card = cls.card(draft.target, **{**fields, "food_name": food["name"], "food_id": food["id"]})
                    card.title = "编辑 " + food["name"]
                    card.description = (f'{food["brand"] or "未填写品牌"} · {food["net_content"]}{food["net_content_unit"]}。'
                        + card.description)
                    cards.append(card)
                return cards
        return [cls.card(draft.target, **fields)]
