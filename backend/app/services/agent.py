"""Confirmed, durable orchestration over the existing deterministic services."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import logging
import re
from time import perf_counter
from uuid import UUID
from collections import Counter

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AgentAction
from app.repositories.store import Repository
from app.schemas.agent import (ActionConfirm, ActionEdit, AgentItem, AgentMessage,
    AgentRead, AgentState, FoodOption, FoodRef, IntentPlan, MealFacts, ReplyPlan, ToolEvent)
from app.schemas.api import (MealCreate, MealRead, MealUpdate, ResolveInput,
    SummaryRead, TargetInput, TargetRead, UserFoodMealCreate)
from app.services import nutrition as service
from app.services.llm import LLMProvider, ProviderError, provider_request_id
from app.services.food_language import NUMBER_UNIT, ANY_NUMBER_UNIT, explicit_foods, persona_reply
from app.services.intent_router import IntentRouter
from app.services.pricing import PriceInput, parse_price, save_price, cost
from app.services import portions
from app.schemas.api import PortionPreferenceInput
from app.schemas.knowledge import KnowledgePlan
from app.services.knowledge import KnowledgeRetrievalService, build_answer, compose_answer
from app.services.planning import PlanningService
from app.schemas.planning import PlanningInput, PlanningMutation, CombinationPreview, CombinationItem, PreferencePreview


logger = logging.getLogger("nutrition.agent")
logger.setLevel(logging.INFO)
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())
UNITS = {"克": "g", "千克": "kg", "毫升": "ml", "升": "l"}
FIELDS = (("energy_kcal", "热量", "kcal"), ("protein_g", "蛋白质", "g"),
          ("carbohydrate_g", "碳水", "g"), ("fat_g", "脂肪", "g"), ("cost_cny", "饮食成本", "元"))


def value_text(value, unit):
    return "未知" if value is None else f"{float(value):g}{unit}"


def meal_fingerprint(meal):
    return {k: str(getattr(meal, k)) for k in ("id", "food_id", "user_food_id", "amount",
        "unit", "cost_basis", "energy_kcal", "protein_g", "carbohydrate_g", "fat_g", "fiber_g", "sodium_mg", "cost_cny", "consumed_at")}


class AgentTools:
    def __init__(self, session: Session, user_id: int, request_id: UUID, provider: str):
        self.session, self.user_id = session, user_id
        self.request_id, self.provider = request_id, provider
        self.events: list[ToolEvent] = []

    def call(self, name, function, *args, **kwargs):
        started = perf_counter()
        success = False
        request_context=provider_request_id.set(str(self.request_id))
        try:
            result = function(*args, **kwargs)
            success = True
            return result
        finally:
            provider_request_id.reset(request_context)
            latency = round((perf_counter() - started) * 1000)
            self.events.append(ToolEvent(name=name, success=success, latency_ms=latency))
            logger.info("request_id=%s tool=%s success=%s latency_ms=%d provider=%s",
                        self.request_id, name, success, latency, self.provider)

    def search_food(self, query: str, barcode: str | None = None):
        # Context is trusted by the server. LLM cannot set user_id or inject a DB query.
        if barcode is None and re.fullmatch(r"\d{8,14}", query):
            barcode = query
        public = service.search_foods(self.session, query, barcode)
        personal = service.list_user_foods(self.session, self.user_id, barcode or query)
        return [self.get_food_detail(FoodRef(kind="personal", id=f["id"])) for f in personal[:50]] + [
            self.get_food_detail(FoodRef(kind="public", id=f["id"])) for f in public]

    def get_food_detail(self, ref: FoodRef):
        repo = Repository(self.session)
        today = datetime.now(service.CHINA).date()
        if ref.kind == "personal":
            food = service.get_user_food(self.session, self.user_id, ref.id)
            price = repo.latest_user_food_price(ref.id, self.user_id, today)
            return FoodOption(**ref.model_dump(), brand=food['brand'], quick_portions=food['quick_portions'], name=food["name"], barcode=food.get("barcode"), price_kind=price.price_kind if price else None, unit=food["normalized_unit"],
                source=food["label_source"], confidence=food["data_confidence"],
                nutrients_per_100=food["nutrients_per_100"],
                price_cny=price.price_cny if price else None,
                package_amount=price.package_weight if price else None, portions=["包装净含量（需确认）"],
                nutrient_provenance=food["nutrient_provenance"])
        food = service.get_food(self.session, ref.id)
        price = repo.latest_price(ref.id, self.user_id, today)
        package = price.package_weight * (1000 if price.unit == "kg" else 1) if price else None
        return FoodOption(**ref.model_dump(), name=food["name"], barcode=food.get("barcode"), price_kind=price.price_kind if price else None, unit="g", source=food["source"],
            confidence=food["data_confidence"], nutrients_per_100=food["nutrients_per_100g"],
            price_cny=price.price_cny if price else None, package_amount=package,
            portions=[f'{p["name"]}：{p["gram_weight"]}g' for p in food["portions"]],
            nutrient_provenance=food["nutrient_provenance"], source_license=food["source_license"],
            source_reference=food["source_reference"])

    def match_food(self, query, candidates):
        # Prefer this user's foods, while retaining brand/recipe ambiguity.
        preferred = [food for food in candidates if food.kind == 'personal'] or candidates
        exact = [food for food in preferred if food.name.strip().casefold() == query.strip().casefold()]
        if len(exact) == 1:
            return exact[0]
        if exact or any(food.kind == 'personal' for food in preferred):
            return None
        # A substring (e.g. beef -> beef sauce) is not an equivalent food.
        # ponytail: public alias checks are capped at 50 search results; batch only if measured slow.
        key = query.strip().casefold()
        aliases = [food for food in preferred if key in {name.casefold() for name in
            service.get_food(self.session, food.id)['aliases']}]
        return aliases[0] if len(preferred) == 1 and len(aliases) == 1 else None

    def list_recent_personal_foods(self):
        foods = service.list_user_foods(self.session, self.user_id, None)
        used = [food for food in foods if food['quick_portions']['last_meal_id'] is not None]
        used.sort(key=lambda food: food['quick_portions']['last_meal_id'], reverse=True)
        return [self.get_food_detail(FoodRef(kind='personal', id=food['id'])) for food in used[:50]]

    def resolve_food_quantity(self, text: str, ref: FoodRef, quantity_source='explicit'):
        detail = self.get_food_detail(ref)
        match = NUMBER_UNIT.match(re.sub(r"\s+", "", text))
        quantity = float(service._quantity(match[1])) if match else None
        unit = match[2].lower() if match else None
        normalized = UNITS.get(unit, unit)
        result = {"quantity": quantity, "portion_unit": unit, "amount": None, "unit": detail.unit,
                  "estimated": True, "confirmation_required": True,
                  "message": "大概是多少克或毫升？请填写实际食用量，不会替你猜份量。"}
        if quantity_source != 'explicit':
            if ref.kind != 'personal':
                result['message'] = '请选择这款个人食品，才能读取其常用量或上次记录'
                return result
            basis = 'last_used' if quantity_source == 'last' else 'preferred'
            options = detail.quick_portions
            selected = getattr(options, basis)
            if selected is None:
                result['message'] = '没有已保存的上次食用量，请填写实际份量' if basis == 'last_used' else '尚未设置常用量，请填写实际份量'
                return result
            snapshot = selected.model_dump()
            if basis == 'last_used':
                snapshot['meal_id'] = options.last_meal_id
            result.update(amount=selected.amount, unit=selected.unit, estimated=False, confirmation_required=False,
                portion_basis=basis, portion_snapshot=snapshot, message='使用上次已保存的实际食用量' if basis=='last_used' else '使用你已确认的常用份量')
            return result
        if not match:
            return result
        if ref.kind == "public":
            # Existing Resolver remains the authority for public portion weights.
            resolved = service.resolve_food(self.session, ResolveInput(text=match[0] + service.get_food(self.session, ref.id)["canonical_name"]))
            if normalized in ("ml", "l"):
                result["message"] = "此食品按克标注，密度未知，不能把 ml 当成 g；请填写克重或选择按 ml 标注的个人食品"
                return result
            result.update(amount=float(resolved["grams"]) if resolved["grams"] is not None else None,
                          estimated=resolved["is_estimated"], confirmation_required=resolved["confirmation_required"], message=resolved["message"])
            return result
        food = service.get_user_food(self.session, self.user_id, ref.id)
        if normalized in ("g", "kg", "ml", "l"):
            basis = "g" if normalized in ("g", "kg") else "ml"
            if basis != detail.unit:
                result["message"] = "重量与容量不能直接换算，请使用食品标签的单位"
                return result
            result.update(amount=quantity * (1000 if normalized in ("kg", "l") else 1),
                          estimated=False, confirmation_required=False, message="已按明确数量解析")
        elif unit in ("盒", "袋", "瓶") and food["net_content"] is not None and food['net_content_unit'] == detail.unit:
            result.update(amount=quantity * float(food["net_content"]), estimated=True,
                          portion_basis='package', portion_snapshot=detail.quick_portions.package.model_dump(),
                          message="按一份包装净含量换算，请确认吃的是这个包装")
        elif unit == '份' and food['label_basis'] == 'per_serving' and food['serving_size'] is not None:
            result.update(amount=quantity * float(food['serving_size']), estimated=True,
                portion_basis='serving', portion_snapshot={'amount':float(food['serving_size']),'unit':detail.unit},
                message='按你已保存标签的每份规格换算，请确认实际吃的是这一份量')
        return result

    def preview(self, item: AgentItem, consumed_at=None):
        if item.selected is None or item.amount is None:
            return None
        amount = Decimal(str(item.amount))
        if not Decimal("0.01") <= amount <= 10000 or amount.as_tuple().exponent < -2:
            raise ValueError("食用量应在 0.01 到 10000 之间，最多两位小数")
        return MealFacts.model_validate(service.preview_meal(self.session, self.user_id,
            item.selected.id, item.selected.kind == "personal", amount, item.unit, consumed_at,
            cost_basis=(item.before.cost_basis if item.before else None)))

    def list_recent_meals(self, limit=50):
        # Phase 3.0 supports today's records only; no hidden date or meal-type inference.
        meals = service.list_meals(self.session, self.user_id, datetime.now(service.CHINA).date())
        return [MealRead.model_validate(m) for m in (meals[:limit] if limit else meals)]

    def get_daily_summary(self):
        return SummaryRead.model_validate(service.daily_summary(self.session, self.user_id))

    def get_targets(self, n_train):
        return service.user_targets(self.session, self.user_id, n_train)

    def get_nutrition_trend(self):
        today = datetime.now(service.CHINA).date()
        return [SummaryRead.model_validate(service.daily_summary(self.session, self.user_id, today - timedelta(days=i)))
                for i in range(6, -1, -1)]

    def create_meal(self, item, meal_type):
        if item.selected.kind == "public":
            return service.create_meal(self.session, MealCreate(user_id=self.user_id,
                food_id=item.selected.id, grams=Decimal(str(item.amount)), meal_type=meal_type), commit=False)
        return service.create_user_food_meal(self.session, UserFoodMealCreate(user_id=self.user_id,
            user_food_id=item.selected.id, amount=Decimal(str(item.amount)), unit=item.unit, meal_type=meal_type), commit=False)

    def update_meal(self, item):
        return service.update_meal(self.session, item.meal_id, MealUpdate(user_id=self.user_id,
            amount=Decimal(str(item.amount)), unit=item.unit), commit=False)

    def delete_meal(self, item):
        service.delete_meal(self.session, item.meal_id, self.user_id, commit=False)


def state_for(items):
    if any(i.selected is None or (i.recent_candidates and i.meal_id is None) for i in items):
        return AgentState.NEEDS_FOOD_CONFIRMATION
    if any(i.amount is None or i.confirmation_required for i in items):
        return AgentState.NEEDS_PORTION_CONFIRMATION
    return AgentState.READY_TO_COMMIT


def pending_reply(operation, items):
    missing = [item.query for item in items if item.selected is None and not item.candidates]
    if operation == 'create' and missing:
        return '没找到' + '、'.join(missing) + '的食品数据。能补充完整名称或营养标签吗？我不会猜它的营养值。'
    if any(i.selected is None for i in items):
        if operation == 'create' and any(i.candidates and i.selected is None and not NUMBER_UNIT.match(i.original_text) for i in items):
            return "先选择对应的生熟或品种参考；大概吃了多少克？食品和份量都确认后才会记录。"
        return "请先选择对应食品或记录；没找到时可以搜索其他名称，或手动添加个人食品。"
    if any(i.amount is None for i in items):
        unresolved = [i for i in items if i.amount is None]
        if len(unresolved) == 1 and operation == 'create':
            item = unresolved[0]
            return f'{item.food_name}大概是多少{"毫升" if item.unit=="ml" else "克"}？可以直接回复数量和单位，也可以在卡片里修改。'
        return "这些份量还不确定，请分别在卡片里填写实际克重或毫升数。"
    if operation == "price":
        return "请核对参考价格与单位。参考价不会增加购买支出；修改已记录成本须在卡片确认。"
    if operation == 'preference':
        return '请核对这款个人食品的常用份量。确认只保存偏好，不记录饮食或购买。'
    return "请核对下面的" + {"create": "饮食", "update": "修改", "delete": "删除"}[operation] + "预览，确认后才会保存。"


class DietAgent:
    def __init__(self, session: Session, owner_hash: str, provider: LLMProvider | None = None):
        self.session, self.owner_hash, self.provider = session, owner_hash, provider

    def _action(self, action_id, user_id, *, lock=False):
        action = Repository(self.session).agent_action(str(action_id), user_id, self.owner_hash, lock=lock)
        if action is None:
            raise service.NotFound("action not found for this user and token")
        return action

    def _active(self, action, revision):
        if action.state in (AgentState.COMPLETED.value, AgentState.CANCELLED.value):
            raise service.Conflict("操作已完成或取消")
        expiry = action.expires_at.replace(tzinfo=timezone.utc) if action.expires_at.tzinfo is None else action.expires_at
        if expiry <= datetime.now(timezone.utc):
            raise service.Conflict("确认已过期，请重新发送消息")
        if action.revision != revision:
            raise service.Conflict("预览已更新，请刷新后重新确认")

    def get(self, action_id, user_id):
        return AgentRead.model_validate(self._action(action_id, user_id).payload["response"])

    def quick_record(self, data):
        service.get_user(self.session, data.user_id)
        previous = Repository(self.session).agent_action(str(data.message_id), data.user_id, self.owner_hash)
        if previous:
            if previous.payload.get('quick_input') != data.model_dump(mode='json'):
                raise service.Conflict('同一快捷记录请求不能改变食品、份量或餐次')
            return AgentRead.model_validate(previous.payload['response'])
        tools = AgentTools(self.session, data.user_id, data.message_id, 'deterministic')
        ref = FoodRef(kind='personal', id=data.user_food_id)
        detail = tools.call('get_food_detail', tools.get_food_detail, ref)
        if data.unit != detail.unit:
            raise ValueError('记录单位必须与食品标签一致，不能直接转换 ml 与 g')
        item = AgentItem(index=0, query=detail.name, original_text=f'{data.amount}{data.unit}{detail.name}',
            candidates=[detail], selected=ref, food_name=detail.name, quantity=None, portion_unit=None,
            amount=float(data.amount), unit=data.unit, estimated=False, confirmation_required=False,
            message='用户已选择的实际食用量，确认后才记录', facts=None)
        self._fill_item(item, tools, 'create')
        response = AgentRead(request_id=data.message_id, provider='deterministic', state=AgentState.READY_TO_COMMIT,
            states=[AgentState.IDLE, AgentState.READY_TO_COMMIT], reply=pending_reply('create',[item]),
            action_id=data.message_id, revision=1, operation='create', items=[item], tools=tools.events,
            expires_at=datetime.now(timezone.utc)+timedelta(minutes=30), date=datetime.now(service.CHINA).date())
        self.session.add(AgentAction(id=str(data.message_id), user_id=data.user_id, owner_hash=self.owner_hash,
            state=response.state.value, revision=1, expires_at=response.expires_at,
            payload={'response':response.model_dump(mode='json'),'meal_type':data.meal_type,'fingerprints':{},'tone':'plain','quick_input':data.model_dump(mode='json')}))
        self.session.commit()
        return response

    def _previous_preview(self,data,input_key):
        previous=Repository(self.session).agent_action(str(data.message_id),data.user_id,self.owner_hash)
        if previous:
            if previous.payload.get(input_key)!=data.model_dump(mode='json'):raise service.Conflict('同一请求不能改变操作内容')
            return AgentRead.model_validate(previous.payload['response'])

    def _save_preview(self,response,payload,input_key,data):
        previous=self._previous_preview(data,input_key)
        if previous:return previous
        self.session.add(AgentAction(id=str(response.action_id),user_id=data.user_id,owner_hash=self.owner_hash,state=response.state.value,
            revision=1,expires_at=response.expires_at,payload={**payload,'response':response.model_dump(mode='json'),input_key:data.model_dump(mode='json')}))
        self.session.commit();return response

    def _preview_response(self,data,operation,reply):
        return AgentRead(request_id=data.message_id,provider='deterministic',state=AgentState.READY_TO_COMMIT,
            states=[AgentState.IDLE,AgentState.READY_TO_COMMIT],reply=reply,action_id=data.message_id,revision=1,operation=operation,
            expires_at=datetime.now(timezone.utc)+timedelta(minutes=30),date=datetime.now(service.CHINA).date())

    def plan(self,data:PlanningInput,provider='deterministic',initial_events=None):
        planner=PlanningService(self.session,data.user_id)
        previous=self._previous_preview(data,'planning_input')
        if previous:return previous
        tools=AgentTools(self.session,data.user_id,data.message_id,provider)
        items,plan=tools.call('generate_personal_meal',planner.generate,data,tools)
        response=self._preview_response(data,'create','这是可编辑的配餐建议，确认后才记录。')
        response.provider=provider;response.items=items;response.planning=plan;response.remaining=plan.remaining;response.tools=list(initial_events or [])+tools.events
        response.states=[AgentState.IDLE,AgentState.SEARCHING_FOOD,AgentState.READY_TO_COMMIT]
        if not items:response.reply='暂时无法生成完整配餐，请核对当天类型、食品营养、配料与价格。'
        return self._save_preview(response,{'meal_type':data.meal_type,'fingerprints':{},'tone':'warm','planning_baseline':planner.baseline(data)},'planning_input',data)

    def regenerate(self,action_id,data,*,commit=True):
        action=self._action(action_id,data.user_id,lock=True);self._active(action,data.revision)
        response=AgentRead.model_validate(action.payload['response'])
        if not response.planning:raise ValueError('当前操作不是配餐预览')
        if data.options.user_id!=data.user_id or str(data.options.message_id)!=str(action_id):raise ValueError('配餐参数作用域不匹配')
        if data.options.combination_id!=response.planning.options.combination_id:raise ValueError('不能替换模板ID，请重新选择搭配')
        planner=PlanningService(self.session,data.user_id);tools=AgentTools(self.session,data.user_id,response.request_id,'deterministic')
        response.items,response.planning=tools.call('regenerate_personal_meal',planner.generate,data.options,tools)
        response.remaining=response.planning.remaining;response.revision=action.revision=action.revision+1
        response.reply='已重新生成预览，尚未记录。';response.tools.extend(tools.events)
        action.payload={**action.payload,'planning_baseline':planner.baseline(data.options),'planning_input':data.options.model_dump(mode='json'),'response':response.model_dump(mode='json')}
        if commit:self.session.commit()
        return response

    def adjust_plan(self,data):
        from hashlib import sha256
        from app.schemas.planning import RegenerateInput
        action=self._action(data.context_action_id,data.user_id,lock=True)
        response=AgentRead.model_validate(action.payload['response'])
        signature=sha256(data.text.encode('utf-8')).hexdigest()
        previous=action.payload.get('adjustments',{}).get(str(data.message_id))
        if previous:
            if previous!=signature:raise service.Conflict('同一调整请求不能改变内容')
            return response
        self._active(action,response.revision)
        parsed=PlanningService.parse_options(data,IntentPlan(intent='planning'))
        options=response.planning.options.model_copy(update={'variant':response.planning.options.variant+1})
        if parsed.budget_cny is not None:options.budget_cny=parsed.budget_cny
        if parsed.calorie_cap is not None:options.calorie_cap=parsed.calorie_cap
        if parsed.calorie_min is not None:options.calorie_min=parsed.calorie_min
        if parsed.protein_min_g is not None:options.protein_min_g=parsed.protein_min_g;options.protein_max_g=parsed.protein_max_g
        if parsed.cheap:options.cheap=True
        updated=self.regenerate(action.id,RegenerateInput(user_id=data.user_id,revision=response.revision,options=options),commit=False)
        adjustments={**action.payload.get('adjustments',{}),str(data.message_id):signature}
        action.payload={**action.payload,'adjustments':dict(list(adjustments.items())[-20:])}
        self.session.commit();return updated

    def preview_preferences(self,data,*,sodium_target_only=False):
        previous=self._previous_preview(data,'preference_input')
        if previous:return previous
        planner=PlanningService(self.session,data.user_id)
        current=planner.preferences()
        if current.revision!=data.revision:raise service.Conflict('饮食偏好已变化，请重新加载')
        response=self._preview_response(data,'diet_preferences','请确认饮食偏好，仅保存设置，不产生饮食记录。')
        response.planning_mutation=PlanningMutation(title='确认饮食偏好',description='过敏/不耐受使用严格模式：配料未知的食品也不主动推荐。',preferences=data.preferences,previous_sodium_target_mg=current.preferences.sodium_target_mg)
        if sodium_target_only:
            current=current.preferences
            response.reply='请确认每日钠目标；不会自动开启钠追踪，也不会修改热量或历史饮食。'
            response.planning_mutation.title='调整每日钠目标'
            response.planning_mutation.description='钠指标仅作饮食参考，不作为医疗判断。'+('当前追踪关闭，保存目标不会自动开启。' if not current.sodium_tracking_enabled else '')
            response.planning_mutation.previous_sodium_target_mg=current.sodium_target_mg
        return self._save_preview(response,{'mutation':data.model_dump(mode='json'),'fingerprints':{}},'preference_input',data)

    def preview_combination(self,data:CombinationPreview):
        previous=self._previous_preview(data,'combination_input')
        if previous:return previous
        planner=PlanningService(self.session,data.user_id);mutation=data.model_dump(mode='json')
        if data.source_action_id:
            source=self.get(data.source_action_id,data.user_id)
            if source.revision!=data.source_revision or source.state in (AgentState.FAILED,AgentState.CANCELLED):raise service.Conflict('来源预览已变化或取消')
            if not source.planning:raise ValueError('请选择配餐卡片中的一餐保存')
            meal=next((m for m in source.planning.meals if m.meal_type==data.meal_type),None)
            if not meal or not meal.item_indices:raise ValueError('这餐没有可保存食品')
            if any(source.items[i].selected.kind!='personal' for i in meal.item_indices):
                raise ValueError('请先将公共食品导入个人食材库，再保存为常用搭配')
            mutation['items']=[CombinationItem(food_id=source.items[i].selected.id,amount=source.items[i].amount,unit=source.items[i].unit).model_dump(mode='json') for i in meal.item_indices]
        if data.mode!='delete':
            if not mutation['items'] or not data.name.strip():raise ValueError('请填写搭配名称并添加食品')
            for entry in mutation['items']:
                food=planner.repo.user_food(entry['food_id'],data.user_id)
                if not food:raise service.NotFound('搭配食品不属于当前用户')
                if entry['unit']!=food.normalized_unit:raise ValueError('搭配单位与食品标签不兼容')
        if data.mode!='create':
            current=planner.repo.combination(data.combination_id,data.user_id)
            if not current:raise service.NotFound('搭配不存在')
            if current.revision!=data.revision:raise service.Conflict('搭配已变化，请重新加载')
        response=self._preview_response(data,'combination_mutation','请确认搭配操作；模板与实际饮食记录相互独立。')
        response.planning_mutation=PlanningMutation(title={'create':'保存常用搭配','update':'修改常用搭配','delete':'删除常用搭配'}[data.mode],description=data.name or '将删除选择的搭配模板，已有饮食不变。',combination=data.model_copy(update={'items':[CombinationItem.model_validate(i) for i in mutation['items']],'source_action_id':None,'source_revision':None}))
        response.planning_mutation.foods=[(planner.repo.user_food(i['food_id'],data.user_id).name if planner.repo.user_food(i['food_id'],data.user_id) else '已不可用食品') for i in mutation['items']]
        return self._save_preview(response,{'mutation':mutation,'fingerprints':{}},'combination_input',data)

    def message(self, data: AgentMessage):
        service.get_user(self.session, data.user_id)
        previous = Repository(self.session).agent_action(str(data.message_id), data.user_id, self.owner_hash)
        if previous:
            return AgentRead.model_validate(previous.payload["response"])
        personality = persona_reply(data.text)
        if personality:
            tools = AgentTools(self.session, data.user_id, data.message_id, 'deterministic')
            reply = tools.call('shaki_persona', lambda: personality)
            return AgentRead(request_id=data.message_id, provider='deterministic', state=AgentState.COMPLETED,
                states=[AgentState.IDLE, AgentState.COMPLETED], reply=reply, tools=tools.events,
                date=datetime.now(service.CHINA).date())
        sodium_target=IntentRouter.sodium_target(data.text)
        if sodium_target is not None:
            current=PlanningService(self.session,data.user_id).preferences()
            preferences=current.preferences.model_copy(update={'sodium_target_mg':sodium_target})
            return self.preview_preferences(PreferencePreview(user_id=data.user_id,message_id=data.message_id,
                revision=current.revision,preferences=preferences),sodium_target_only=True)
        from app.services import carbohydrate
        if data.context_action_id:
            contextual = self.get(data.context_action_id, data.user_id)
            if contextual.carbohydrate:
                return carbohydrate.configure(self, data.context_action_id, data, text=data.text)
        if carbohydrate.matches(data.text):
            return carbohydrate.start(self, data)
        if data.context_action_id and not IntentRouter.sodium_query(data.text):
            contextual=self.get(data.context_action_id,data.user_id)
            if contextual.planning and re.search('预算|便宜|控制.*元|重新.*搭配',data.text):
                return self.adjust_plan(data)
            if re.search('保存.*(?:搭配|早餐|午餐|晚餐|加餐)',data.text):
                meal_type=next((key for key,label in (('breakfast','早餐'),('lunch','午餐'),('dinner','晚餐'),('snack','加餐')) if label in data.text),'dinner')
                name=re.sub(r'^.*(?:保存|存).*?(?:为|成)','',data.text).strip(' 。！')[:80] or '常用'+meal_type
                return self.preview_combination(CombinationPreview(user_id=data.user_id,message_id=data.message_id,name=name,meal_type=meal_type,
                    source_action_id=data.context_action_id,source_revision=self.get(data.context_action_id,data.user_id).revision))
            return self.price_message(data)
        response = AgentRead(request_id=data.message_id, provider=self.provider.name,
            state=AgentState.PARSING, states=[AgentState.IDLE, AgentState.PARSING], reply="",
            date=datetime.now(service.CHINA).date())
        tools = AgentTools(self.session, data.user_id, data.message_id, self.provider.name)
        try:
            plan = tools.call("interpret", lambda: IntentRouter.sodium_query(data.text) or IntentPlan.model_validate(self.provider.interpret(data.text)))
            if plan.intent == 'create':
                mentions = explicit_foods(data.text)
                if mentions and all(NUMBER_UNIT.match(m.text)[2].lower() in ('g', 'kg', 'ml', 'l', '克', '千克', '毫升', '升') for m in mentions):
                    plan.foods = mentions
            route_kind = tools.call("route_intent", IntentRouter.classify, plan)
            if plan.intent=='planning':
                return self.plan(PlanningService.parse_options(data,plan),provider=self.provider.name,initial_events=tools.events)
            elif plan.intent=='remaining' or (plan.intent=='summary' and plan.focus in ('remaining','remaining_protein','remaining_energy')):
                response.remaining=tools.call('get_remaining_targets',PlanningService(self.session,data.user_id).remaining,data.n_train,data.day_type,data.day_date)
                response.summary=response.remaining.actual;response.targets=response.remaining.targets
                response.state=AgentState.COMPLETED
                response.reply='已读取今天的真实记录和目标。剩余额度是估算值；单餐只作参考，全天才评估达标。' if response.remaining.day_type else '目标按训练日和按休息日分别展示；请先选择今天的类型。'
                response.reply='今日热量 '+value_text(response.summary.energy_kcal,'kcal')+'，蛋白质 '+value_text(response.summary.protein_g,'g')+'。'+response.reply
            elif plan.intent in ('combination_save','combination_use'):
                response.combinations=PlanningService(self.session,data.user_id).combinations()
                response.state=AgentState.COMPLETED
                response.reply='请在配餐卡片点击「保存常用搭配」。' if plan.intent=='combination_save' else '选择已保存搭配，系统会重新读取食品和价格，确认后才记录。'
                if plan.intent=='combination_use' and plan.meal_type!='snack':response.combinations=[c for c in response.combinations if c.meal_type==plan.meal_type]
                if not response.combinations:response.reply+=' 当前没有匹配的常用搭配。'
            elif plan.intent == "unsupported":
                response.state = AgentState.COMPLETED
                response.reply = "我可以帮你记录、修改或查询饮食，也可以打开食品、身体资料和设置卡片。复杂建议暂不支持。"
            elif route_kind == "navigation":
                response.operation = "navigate"
                response.navigation = tools.call("prepare_navigation", IntentRouter.navigation,
                    self.session, data.user_id, plan, data.text)
                response.state = AgentState.READY_TO_NAVIGATE
                response.reply = "选择下面的入口继续，尚未保存任何食品或资料。"
                response.action_id = data.message_id
                response.revision = 1
                response.expires_at = datetime.now(timezone.utc) + timedelta(minutes=30)
                response.states.append(response.state)
                response.tools = tools.events
                self.session.add(AgentAction(id=str(data.message_id), user_id=data.user_id, owner_hash=self.owner_hash,
                    state=response.state.value, revision=1, expires_at=response.expires_at,
                    payload={"response": response.model_dump(mode="json"), "fingerprints": {}, "tone": "plain"}))
                self.session.commit()
                return response
            elif plan.intent == 'knowledge':
                response.states.append(AgentState.RETRIEVING_KNOWLEDGE)
                retrieval=tools.call('retrieve_knowledge',KnowledgeRetrievalService(self.session).retrieve,data.text)
                response.targets=tools.call('get_targets',tools.get_targets,data.n_train)
                response.summary=tools.call('get_daily_summary',tools.get_daily_summary)
                profile=service.get_user(self.session,data.user_id)
                day_type=data.day_type if data.day_date==response.date else None
                answer=build_answer(retrieval,data.text,profile,response.targets,response.summary,day_type)
                if answer.status=='found':
                    try:
                        knowledge_plan=tools.call('compose_knowledge',lambda:KnowledgePlan.model_validate(self.provider.compose_knowledge({
                            'question':data.text,'evidence':[e.model_dump(mode='json') for e in answer.evidence],
                            'facts':[f.model_dump() for f in answer.facts],'goal':answer.goal})))
                        answer=tools.call('validate_knowledge_references',compose_answer,answer,knowledge_plan)
                    except (ProviderError,ValidationError,ValueError):
                        answer.explanation=[e.text for e in answer.evidence]
                        answer.synthesis='deterministic_fallback'
                        answer.notice+=' 回答组织服务暂不可用，以下为直接核验的资料摘要与真实数据。'
                response.knowledge=answer
                response.reply=answer.conclusion
                response.state=AgentState.COMPLETED
            elif plan.intent in ("targets", "trend"):
                response.targets = tools.call("get_targets", tools.get_targets, data.n_train)
                if plan.intent == "trend":
                    response.trend = tools.call("get_nutrition_trend", tools.get_nutrition_trend)
                response.state = AgentState.COMPLETED
                response.reply = "这里是最近七天的真实记录。" if plan.intent == "trend" else "训练日和休息日目标在下面；今天的类型仍由你决定。"
            elif plan.intent in ("summary", "list"):
                response.summary = tools.call("get_daily_summary", tools.get_daily_summary)
                if plan.focus != 'sodium':
                    response.meals = tools.call("list_recent_meals", tools.list_recent_meals, limit=None)
                    response.targets = tools.call("get_targets", tools.get_targets, data.n_train)
                response.state = AgentState.COMPLETED
                response.reply = self._summary_reply(plan, response)
                try:
                    style = ReplyPlan(tone='plain') if plan.focus == 'sodium' else ReplyPlan.model_validate(tools.call("explain", self.provider.explain, {"operation": plan.intent,
                        "summary": response.summary.model_dump(mode="json"), "focus": plan.focus}))
                    if style.tone == "warm":
                        response.reply = "我帮你查好了。 " + response.reply
                except ProviderError:
                    response.reply += " 表达服务暂不可用，以上为数据库结果。"
            else:
                response.operation = plan.intent
                response.states.append(AgentState.SEARCHING_FOOD)
                fingerprints = {}
                explicit_quantities = Counter((service._quantity(m[1]), UNITS.get(m[2].lower(), m[2].lower()))
                    for m in ANY_NUMBER_UNIT.finditer(re.sub(r"\s+", "", data.text)))
                planned_quantities = Counter((service._quantity(m[1]), UNITS.get(m[2].lower(), m[2].lower()))
                    for mention in plan.foods if (m := NUMBER_UNIT.match(re.sub(r"\s+", "", mention.text))))
                if plan.intent == "price" and not plan.foods:
                    recent = tools.call("list_recent_meals", tools.list_recent_meals)
                    if not recent:
                        raise ValueError("今天没有可补价格的记录，请先记录饮食")
                    from app.schemas.agent import FoodMention
                    group = [recent[0]]
                    for saved in self.session.scalars(select(AgentAction).where(
                            AgentAction.user_id == data.user_id, AgentAction.owner_hash == self.owner_hash,
                            AgentAction.state == "COMPLETED").order_by(AgentAction.created_at.desc()).limit(30)):
                        receipt = saved.payload.get("response", {})
                        ids = {i.get("meal_id") for i in receipt.get("items", [])}
                        if receipt.get("operation") == "create" and recent[0].id in ids:
                            group = [m for m in recent if m.id in ids]
                            break
                    plan.foods = [FoodMention(query=m.food_name, text=m.food_name) for m in group]
                for index, mention in enumerate(plan.foods):
                    if mention.quantity_source != 'explicit' and not re.search('上次' if mention.quantity_source=='last' else '常用|默认', data.text):
                        raise ValueError('份量来源必须来自用户明确表达')
                    parsed_quantity = NUMBER_UNIT.match(re.sub(r"\s+", "", mention.text))
                    grounded_text = mention.text
                    pair = (service._quantity(parsed_quantity[1]), UNITS.get(parsed_quantity[2].lower(), parsed_quantity[2].lower())) if parsed_quantity else None
                    if parsed_quantity and planned_quantities[pair] > explicit_quantities[pair]:
                        # Even a schema-valid LLM quantity must have been present in the user's message.
                        grounded_text = mention.query
                    item = AgentItem(index=index, query=mention.query, original_text=mention.text,
                        candidates=[], selected=None, food_name=None, quantity=None, portion_unit=None,
                        amount=None, unit=None, estimated=True, confirmation_required=True, message="请选择食品", facts=None)
                    item.original_text = grounded_text
                    item.quantity_source = mention.quantity_source
                    if plan.intent in ("create", "price", 'preference'):
                        if mention.quantity_source == 'last' and mention.query == '最近个人食品':
                            item.candidates = tools.call('list_recent_personal_foods', tools.list_recent_personal_foods)
                        else:
                            item.candidates = tools.call("search_food", tools.search_food, mention.query)
                        if plan.intent == 'preference' or mention.quantity_source != 'explicit':
                            item.candidates = [f for f in item.candidates if f.kind == 'personal']
                        option = tools.call('match_food_candidate', tools.match_food, mention.query, item.candidates) if plan.intent == 'create' and mention.quantity_source == 'explicit' else (item.candidates[0] if len(item.candidates) == 1 else None)
                        if option is not None:
                            item.selected = FoodRef(kind=option.kind, id=option.id)
                    else:
                        recent = tools.call("list_recent_meals", tools.list_recent_meals)
                        item.recent_candidates = [m for m in recent if mention.query in (m.food_name or "")]
                        # Exact same food: '刚才' means most recent. Different matching foods require selection.
                        refs = {(m.food_id, m.user_food_id) for m in item.recent_candidates}
                        if len(refs) == 1:
                            self._select_meal(item, item.recent_candidates[0], tools, plan.intent)
                    if plan.intent == "price" and item.selected:
                        matches = [m for m in tools.list_recent_meals() if (m.user_food_id if item.selected.kind == "personal" else m.food_id) == item.selected.id]
                        if matches:
                            self._select_meal(item, matches[0], tools, "price")
                            item.amount, item.unit = matches[0].amount, matches[0].unit
                            item.estimated = item.confirmation_required = False
                    self._fill_item(item, tools, plan.intent)
                    if plan.intent == "price":
                        item.price_draft = parse_price(data.text)
                        self._apply_price(item, tools)
                    if item.meal_id:
                        fingerprints[str(item.meal_id)] = meal_fingerprint(Repository(self.session).meal(item.meal_id, data.user_id))
                    response.items.append(item)
                response.state = self._state(response)
                if plan.intent == "create":
                    response.navigation = [IntentRouter.card("pantry_new", food_name=item.query, capture="all")
                        for item in response.items if item.selected is None and not item.candidates]
                response.reply = pending_reply(plan.intent, response.items)
                response.action_id = data.message_id
                response.revision = 1
                response.expires_at = datetime.now(timezone.utc) + timedelta(minutes=30)
                response.states.append(response.state)
                response.tools = tools.events
                tone = "warm"
                try:
                    tone = ReplyPlan.model_validate(tools.call("explain", self.provider.explain, {
                        "operation": plan.intent, "foods": [{"name": i.food_name,
                        "facts": i.facts.model_dump(mode="json") if i.facts else None} for i in response.items]})).tone
                except (ProviderError, ValidationError):
                    response.reply += " 表达服务暂不可用，预览来自数据库。"
                action = AgentAction(id=str(data.message_id), user_id=data.user_id, owner_hash=self.owner_hash,
                    state=response.state.value, revision=1, expires_at=response.expires_at,
                    payload={"response": response.model_dump(mode="json"), "meal_type": plan.meal_type,
                             "fingerprints": fingerprints, "tone": tone})
                self.session.add(action)
                self.session.commit()
                return response
        except (ProviderError, ValidationError, ValueError) as exc:
            response.state = AgentState.FAILED
            response.error_code = exc.code if isinstance(exc, ProviderError) else "plan_invalid"
            response.reply = str(exc) if isinstance(exc, ProviderError) else "无法可靠解析这条消息，请换一种表达或手动记录。"
        response.states.append(response.state)
        response.tools = tools.events
        return response

    def _select_meal(self, item, meal, tools, operation):
        item.meal_id = meal.id
        item.before = meal
        item.selected = FoodRef(kind="public" if meal.food_id else "personal", id=meal.food_id or meal.user_food_id)
        stamp = meal.consumed_at
        item.recorded_at = (stamp.replace(tzinfo=service.CHINA) if stamp.tzinfo is None else stamp).astimezone(service.CHINA)
        if operation == "delete":
            item.amount, item.unit = meal.amount, meal.unit
            item.estimated = item.confirmation_required = False
            item.food_name = meal.food_name
            item.message = "将删除下面这条历史记录，确认后才会执行"
        else:
            item.candidates = [tools.call("get_food_detail", tools.get_food_detail, item.selected)]

    def _fill_item(self, item, tools, operation, *, reference_label='默认参考'):
        if item.selected is None:
            return
        if operation == "delete":
            meal = Repository(self.session).meal(item.meal_id, tools.user_id)
            if meal is None:
                raise service.NotFound("meal no longer exists")
            # A deletion preview shows the stored snapshot, even if its food was archived.
            item.facts = MealFacts.model_validate(meal, from_attributes=True)
            return
        detail = tools.call("get_food_detail", tools.get_food_detail, item.selected)
        item.food_name = detail.name
        if operation == 'preference':
            if item.selected.kind != 'personal':
                raise ValueError('常用份量只能针对本人个人食品设置')
            item.preferred_before = detail.quick_portions.preferred
            if item.amount is None:
                resolved = tools.call('resolve_food_quantity', tools.resolve_food_quantity, item.original_text, item.selected)
                if resolved.get('portion_basis') == 'package':
                    resolved['amount'] = None
                for field, value in resolved.items():
                    setattr(item, field, value)
            item.message = '只设置常用份量，不新增饮食或购买；单位来自这款食品标签'
            item.facts = None
            return
        if operation == "price":
            item.unit = detail.unit
            item.estimated = item.confirmation_required = False
        if operation not in ("delete", "price") and item.amount is None:
            resolved = tools.call("resolve_food_quantity", tools.resolve_food_quantity, item.original_text, item.selected, item.quantity_source)
            for field, value in resolved.items():
                setattr(item, field, value)
        if item.amount is not None:
            consumed = Repository(self.session).meal(item.meal_id, tools.user_id).consumed_at if item.meal_id else None
            item.facts = tools.call("preview_meal", tools.preview, item, consumed)
        if item.selected.kind == 'public' and operation == 'create' and item.query != detail.name:
            if not (item.message or '').startswith(('默认参考：', '已选择参考：', '参考食品：')):
                item.message = f'{reference_label}：{detail.name}（公共食品数据）。' + (item.message or '')

    def edit(self, action_id, data: ActionEdit):
        action = self._action(action_id, data.user_id, lock=True)
        self._active(action, data.revision)
        response = AgentRead.model_validate(action.payload["response"])
        if response.operation == "navigate":
            raise ValueError("页面入口不能修改饮食项；请进入白名单表单核对")
        tools = AgentTools(self.session, data.user_id, response.request_id, response.provider)
        fingerprints = dict(action.payload["fingerprints"])
        if len({i.index for i in data.items}) != len(data.items):
            raise ValueError("不能重复修改同一项")
        for edit in data.items:
            if edit.index >= len(response.items):
                raise ValueError("食品项不存在")
            item = response.items[edit.index]
            if response.operation == "delete" and (edit.amount is not None or edit.food):
                raise ValueError("删除只能选择待删除记录")
            if edit.meal_id is not None:
                if response.operation == "create":
                    raise ValueError("新增动作不能选择已有记录")
                meal = next((m for m in item.recent_candidates if m.id == edit.meal_id), None)
                if meal is None:
                    raise service.NotFound("meal not in scoped recent candidates")
                current = Repository(self.session).meal(meal.id, data.user_id)
                if current is None:
                    raise service.NotFound("meal no longer exists")
                if MealRead.model_validate(current, from_attributes=True).model_dump(exclude={"food_name"}) != meal.model_dump(exclude={"food_name"}):
                    raise service.Conflict("候选饮食记录已发生变化，请重新生成预览")
                self._select_meal(item, meal, tools, response.operation)
                fingerprints[str(meal.id)] = meal_fingerprint(current)
            if edit.food is not None:
                if response.operation not in ("create", "price", 'preference'):
                    raise ValueError("修改食用量不能替换食品；请删除后重新记录")
                detail = tools.call("get_food_detail", tools.get_food_detail, edit.food)
                item.selected = edit.food
                item.candidates = [detail]
                draft = item.price_draft if response.operation == "price" else None
                item.amount = item.facts = item.price = item.price_baseline = None
                item.portion_snapshot = None
                item.portion_basis = 'explicit'
                item.price_draft = draft
                item.unit = detail.unit
                if response.operation == "price":
                    matches = [m for m in tools.list_recent_meals() if (m.user_food_id if edit.food.kind == "personal" else m.food_id) == edit.food.id]
                    if matches:
                        self._select_meal(item, matches[0], tools, "price")
                        item.amount, item.unit = matches[0].amount, matches[0].unit
                        item.estimated = item.confirmation_required = False
                        fingerprints[str(item.meal_id)] = meal_fingerprint(Repository(self.session).meal(item.meal_id, data.user_id))
            if edit.amount is not None:
                if item.selected is None:
                    raise ValueError("请先选择食品")
                detail = tools.get_food_detail(item.selected)
                if edit.unit != detail.unit:
                    raise ValueError("单位必须与数据库营养标签一致")
                item.amount, item.unit = float(edit.amount), edit.unit
                item.quantity = item.portion_unit = None
                item.quantity_source = item.portion_basis = 'explicit'
                item.portion_snapshot = None
                item.estimated = item.confirmation_required = False
                item.message = "用户填写的实际食用量"
            self._fill_item(item, tools, response.operation, reference_label='已选择参考' if edit.food else '参考食品')
            if edit.price is not None:
                if response.operation in ('delete','preference') or not item.selected:
                    raise ValueError("请先选择食品，删除预览不可补价格")
                item.price = edit.price
                item.price_draft = edit.price.model_dump(mode="json")
                item.price_baseline = item.facts.cost_basis if item.facts else None
            self._apply_price(item, tools)
        response.state = self._state(response)
        response.states.append(response.state)
        response.reply = pending_reply(response.operation, response.items)
        if response.planning:
            planner=PlanningService(self.session,data.user_id)
            planner.validate_items(response.items,response.planning.options)
            response.planning=planner.assemble(response.planning.options,response.items,{m.meal_type:m.item_indices for m in response.planning.meals},response.planning.excluded,template_id=response.planning.template_id)
            response.reply='配餐预览已重新计算，请核对份量和上限。'
        response.tools.extend(tools.events)
        action.revision += 1
        response.revision = action.revision
        action.state = response.state.value
        action.payload = {**action.payload, "response": response.model_dump(mode="json"), "fingerprints": fingerprints}
        self.session.commit()
        return response

    def confirm(self, action_id, data: ActionConfirm):
        action = self._action(action_id, data.user_id, lock=True)
        if action.state == AgentState.COMPLETED.value:
            return AgentRead.model_validate(action.payload["response"])
        self._active(action, data.revision)
        response = AgentRead.model_validate(action.payload["response"])
        if response.date != datetime.now(service.CHINA).date():
            raise service.Conflict("日期已变化，请重新生成预览")
        if response.operation in ('diet_preferences','combination_mutation'):
            Repository(self.session).lock_user(data.user_id)
            if response.carbohydrate:
                if response.state != AgentState.READY_TO_COMMIT or not response.carbohydrate.accept_extra_calories:
                    raise ValueError('请明确碳水数量并接受热量变化，先生成完整预览')
                current_targets = service.user_targets(self.session, data.user_id, response.carbohydrate.n_train)
                if current_targets.model_dump(mode='json') != action.payload.get('target_baseline'):
                    raise service.Conflict('身体档案或个人目标已变化，请重新生成碳水预览')
            planner=PlanningService(self.session,data.user_id)
            tools=AgentTools(self.session,data.user_id,response.request_id,'deterministic')
            if response.operation=='diet_preferences':tools.call('save_diet_preferences',planner.save_preferences,action.payload['mutation'])
            else:tools.call('save_meal_combination',planner.save_combination,action.payload['mutation'],action.id)
            response.state=AgentState.COMPLETED;response.states.extend([AgentState.COMMITTING,AgentState.COMPLETED])
            response.reply='已保存饮食偏好。没有新增饮食或购买。' if response.operation=='diet_preferences' else '搭配操作已完成。没有新增饮食或购买。'
            if response.carbohydrate:
                response.targets = service.user_targets(self.session, data.user_id, response.carbohydrate.n_train)
                response.reply = f'个人碳水目标已保存：每天在v1基础上额外{response.targets.extra_carbohydrate_g:g}g，对应额外{response.targets.extra_energy_kcal:g}kcal。蛋白质与脂肪目标保持不变；历史饮食未修改。'
            response.tools.extend(tools.events);action.state=response.state.value
            action.payload={**action.payload,'response':response.model_dump(mode='json')};self.session.commit();return response
        if response.planning:
            Repository(self.session).lock_user(data.user_id)
            planner=PlanningService(self.session,data.user_id)
            if planner.baseline(response.planning.options)!=action.payload['planning_baseline']:
                raise service.Conflict('目标、今日摄入或饮食偏好已变化，请重新生成配餐预览')
            planner.validate_items(response.items,response.planning.options)
            verified=planner.assemble(response.planning.options,response.items,{m.meal_type:m.item_indices for m in response.planning.meals})
            if verified.status not in ('ready','partial') or not response.items:raise ValueError('请补齐配餐数据或调整超出上限的份量，暂不能记录')
        if response.operation == "navigate":
            # Confirming a route records a receipt only; no food/profile/purchase Service is called.
            response.state = AgentState.COMPLETED
            response.states.append(response.state)
            response.reply = "编辑入口已准备好。进入页面后核对并保存，才会修改数据。"
            action.state = response.state.value
            action.payload = {**action.payload, "response": response.model_dump(mode="json")}
            self.session.commit()
            return response
        if response.operation == 'preference':
            if len(response.items)!=1 or not response.items[0].selected or response.items[0].amount is None:
                raise ValueError('请先选择个人食品并填写常用份量')
            item = response.items[0]
            if item.selected.kind != 'personal':
                raise ValueError('请选择本人个人食品')
            food = Repository(self.session).lock_user_food(item.selected.id, data.user_id)
            if food is None:
                raise service.NotFound('user food no longer exists')
            actual = portions.options(self.session, food).preferred
            if actual != item.preferred_before:
                raise service.Conflict('常用份量已变化，请重新生成确认卡片')
            tools = AgentTools(self.session, data.user_id, response.request_id, response.provider)
            tools.call('set_preferred_portion', portions.save, self.session, data.user_id, item.selected.id,
                PortionPreferenceInput(amount=item.amount,unit=item.unit), commit=False)
            response.state = AgentState.COMPLETED
            response.states.extend([AgentState.COMMITTING, AgentState.COMPLETED])
            response.reply = f'已保存{item.food_name}常用份量 {item.amount:g}{item.unit}；未新增饮食或购买。'
            response.tools.extend(tools.events)
            action.state = response.state.value
            action.payload = {**action.payload, 'response':response.model_dump(mode='json')}
            self.session.commit()
            return response
        if response.operation == "price" and any(i.price is None for i in response.items):
            raise ValueError("请填写并核对价格、基准量和明确的单位换算")
        if any(i.selected is None or (response.operation != "price" and i.amount is None) or (i.recent_candidates and i.meal_id is None) for i in response.items):
            raise ValueError("请先选择食品并填写份量")
        if any(i.confirmation_required or i.estimated for i in response.items) and not data.accept_estimated:
            raise ValueError("估算份量需要明确确认")
        tools = AgentTools(self.session, data.user_id, response.request_id, response.provider)
        try:
            for item in response.items:
                if item.portion_snapshot and item.selected.kind == 'personal':
                    detail = tools.get_food_detail(item.selected)
                    if item.portion_basis == 'serving':
                        food = service.get_user_food(self.session, data.user_id, item.selected.id)
                        actual = {'amount':float(food['serving_size']),'unit':detail.unit} if food['label_basis']=='per_serving' and food['serving_size'] is not None else None
                    else:
                        source = getattr(detail.quick_portions, item.portion_basis)
                        actual = source.model_dump() if source else None
                    if actual is not None and item.portion_basis == 'last_used':
                        actual['meal_id'] = detail.quick_portions.last_meal_id
                    if actual != item.portion_snapshot:
                        raise service.Conflict('包装规格、常用量或上次记录已变化，请重新核对份量')
                consumed = None
                if item.meal_id:
                    current = Repository(self.session).lock_meal(item.meal_id, data.user_id)
                    if current is None or meal_fingerprint(current) != action.payload["fingerprints"].get(str(item.meal_id)):
                        raise service.Conflict("饮食记录已发生变化，请重新生成预览")
                    consumed = current.consumed_at
                if response.operation != "delete" and item.amount is not None:
                    now_facts = tools.call("preview_meal", tools.preview, item, consumed)
                    if item.price:
                        if now_facts.cost_basis != item.price_baseline:
                            raise service.Conflict("价格基准已变化，请更新并重新确认预览")
                        now_facts.cost_basis = item.price.snapshot(item.unit)
                        now_facts.cost_cny = float(cost(now_facts.cost_basis, Decimal(str(item.amount))))
                    if now_facts.model_dump(mode="json") != item.facts.model_dump(mode="json"):
                        raise service.Conflict("营养或价格已变化，请重新生成预览")
            response.states.append(AgentState.COMMITTING)
            for item in response.items:
                if item.price:
                    basis = tools.call("save_confirmed_price", save_price, self.session, data.user_id, item.selected, item.price, item.unit)
                    if item.meal_id:
                        service.apply_meal_cost(self.session, item.meal_id, data.user_id, basis)
                if response.operation == "price":
                    continue
                if response.operation == "create":
                    meal_type=action.payload["meal_type"]
                    if response.planning:meal_type=next(m.meal_type for m in response.planning.meals if item.index in m.item_indices)
                    meal = tools.call("create_meal", tools.create_meal, item, meal_type)
                    item.meal_id = meal.id
                elif response.operation == "update":
                    meal = tools.call("update_meal", tools.update_meal, item)
                else:
                    tools.call("delete_meal", tools.delete_meal, item)
                if response.operation != "delete":
                    saved_facts = MealFacts.model_validate(meal, from_attributes=True)
                    if saved_facts.model_dump(mode="json") != item.facts.model_dump(mode="json"):
                        raise service.Conflict("保存时营养或价格发生变化，请重新确认预览")
            response.summary = tools.call("get_daily_summary", tools.get_daily_summary)
            if response.planning:
                response.remaining=PlanningService(self.session,data.user_id).remaining(response.planning.options.n_train,response.planning.options.day_type,response.planning.options.day_date)
                response.planning.remaining=response.remaining
            if response.planning and response.planning.template_id:
                template=Repository(self.session).combination(response.planning.template_id,data.user_id,lock=True)
                if not template:raise service.Conflict('常用搭配已删除，请重新生成预览')
                template.last_used_at=datetime.now(timezone.utc)
            response.meals = tools.call("list_recent_meals", tools.list_recent_meals)
            response.state = AgentState.COMPLETED
            response.states.append(response.state)
            response.reply = {"create": "已记录啦。", "update": "已修改啦。", "delete": "已删除这条记录。", "price": "已保存你确认的价格。"}[response.operation] if action.payload["tone"] == "warm" else "操作已完成。"
            response.reply += " 今日热量 " + value_text(response.summary.energy_kcal, "kcal") + "，蛋白质 " + value_text(response.summary.protein_g, "g") + "，饮食成本 " + value_text(response.summary.cost_cny, "元") + "。"
            response.tools.extend(tools.events)
            action.state = response.state.value
            action.payload = {**action.payload, "response": response.model_dump(mode="json")}
            # One transaction covers every existing Service write AND the idempotency receipt.
            self.session.commit()
            return response
        except Exception:
            self.session.rollback()
            raise

    def _state(self, response):
        if response.operation == "price":
            if any(i.selected is None for i in response.items):
                return AgentState.NEEDS_FOOD_CONFIRMATION
            return AgentState.READY_TO_COMMIT if all(i.price for i in response.items) else AgentState.NEEDS_PORTION_CONFIRMATION
        return state_for(response.items)

    def _apply_price(self, item, tools):
        if item.selected is None or (item.price is None and item.price_draft is None):
            return
        detail = tools.get_food_detail(item.selected)
        item.unit = detail.unit
        if item.price_draft and not item.price:
            try:
                item.price = PriceInput.model_validate(item.price_draft)
                item.price.snapshot(item.unit)
            except ValueError:
                item.price = None
        item.message = "参考价格请核对金额、数量与单位；个/盒需填写真实净含量"
        if item.price:
            item.message = "参考价只用于食用成本，最终确认才保存" if item.price.kind == "reference" else "已标记今天确实购买，最终确认才计入购买支出"
            item.price.snapshot(item.unit)
            if item.facts:
                item.price_baseline = item.facts.cost_basis
                item.facts.cost_basis = item.price.snapshot(item.unit)
                item.facts.cost_cny = float(cost(item.facts.cost_basis, Decimal(str(item.amount))))

    def price_message(self, data):
        action = self._action(data.context_action_id, data.user_id, lock=True)
        self._active(action, action.revision)
        response = AgentRead.model_validate(action.payload["response"])
        if response.operation not in ("create", "update", "price"):
            raise ValueError("当前卡片不可补价格")
        draft = parse_price(data.text)
        matches = [i for i in response.items if i.food_name and (i.food_name in data.text or i.query in data.text)]
        if not matches and len(response.items) == 1:
            matches = response.items
        if draft and len(matches) != 1:
            raise ValueError("请说明是哪项食品的价格，或在对应卡片内填写")
        tools = AgentTools(self.session, data.user_id, response.request_id, response.provider)
        for item in matches:
            if draft:
                item.price = None
                item.price_draft = draft
                self._fill_item(item, tools, response.operation)
                self._apply_price(item, tools)
        response.revision = action.revision = action.revision + 1
        response.state = self._state(response)
        if response.planning:
            response.planning=PlanningService(self.session,data.user_id).assemble(response.planning.options,response.items,{m.meal_type:m.item_indices for m in response.planning.meals},response.planning.excluded,template_id=response.planning.template_id)
        response.reply = "已提取你输入的参考价格，请核对单位；最终确认才会保存。" if draft else "请展开对应食品的补充价格，填写金额与真实基准量。"
        action.payload = {**action.payload, "response": response.model_dump(mode="json")}
        action.state = response.state.value
        self.session.commit()
        return response

    def cancel(self, action_id, user_id):
        action = self._action(action_id, user_id, lock=True)
        if action.state == AgentState.COMPLETED.value:
            raise service.Conflict("已保存的操作不能取消，请新建修改或删除预览")
        response = AgentRead.model_validate(action.payload["response"])
        response.state = AgentState.CANCELLED
        response.states.append(response.state)
        response.reply = "已取消，没有修改数据。"
        action.state = response.state.value
        action.payload = {**action.payload, "response": response.model_dump(mode="json")}
        self.session.commit()
        return response

    def _summary_reply(self, plan, response):
        if plan.focus == "sodium":
            summary = response.summary
            if not summary.sodium_tracking_enabled:
                return "你还没有开启钠摄入追踪，可以在我的 → 健康设置中开启。"
            if summary.sodium_mg is None:
                return "今天有饮食记录缺少钠数据，钠摄入总量未知；请核对食品标签，未知没有按零计算。"
            percent = round(summary.sodium_mg / summary.sodium_target_mg * 100, 1)
            return f"今天钠摄入 {summary.sodium_mg:g}mg，约占每日参考目标 {summary.sodium_target_mg}mg 的 {percent:g}%。钠指标仅作为饮食参考，不作为医疗判断。"
        if plan.intent == "list":
            return "今天还没有记录饮食。" if not response.meals else "今天记录了：" + "、".join(f"{m.food_name} {m.amount:g}{m.unit}" for m in response.meals) + "。"
        if plan.focus == "remaining_protein":
            actual = response.summary.protein_g
            if actual is None:
                return "今日蛋白质包含未知数据，暂时无法计算还差多少。"
            difference = response.targets.protein_g - actual
            return f"今日蛋白质 {actual:g}g，目标 {response.targets.protein_g:g}g，" + (f"还差 {difference:g}g。" if difference >= 0 else f"已超出 {-difference:g}g。")
        if plan.focus in ("remaining", "remaining_energy"):
            actual = response.summary.energy_kcal
            if actual is None:
                return "今日热量包含未知数据，暂时无法计算剩余热量。"
            target = response.targets
            return f"今日已摄入 {actual:g}kcal。按训练日还差 {target.training_day_target - actual:g}kcal，按休息日还差 {target.rest_day_target - actual:g}kcal（负数表示超出）；你尚未指定今天的类型。"
        selected = FIELDS if plan.focus == "all" else [f for f in FIELDS if f[0] == {"protein": "protein_g", "energy": "energy_kcal", "cost": "cost_cny"}[plan.focus]]
        reply = "今日" + "，".join(label + " " + value_text(getattr(response.summary, field), unit) for field, label, unit in selected) + "。"
        if plan.focus == "cost":
            reply += " 实际购买支出 " + value_text(response.summary.purchase_spend_cny, "元") + "。"
        if response.summary.incomplete_fields:
            reply += " 有记录缺少数据，未知部分没有按零计算。"
        return reply
