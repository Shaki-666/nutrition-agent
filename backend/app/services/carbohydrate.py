"""Confirmed target additions and meal constraints; no model-derived quantities."""
from hashlib import sha256
from datetime import datetime
import re

from app.schemas.agent import AgentState, IntentPlan
from app.schemas.carbohydrate import CarbohydrateCard, CarbohydrateConfigure
from app.schemas.planning import PreferencePreview
from app.services import nutrition as service
from app.services.planning import PlanningService


def matches(text):
    if '碳水' not in text:
        return False
    if re.search('为什么|为何|什么是|原因', text) and not re.search('帮我|我要|请帮', text):
        return False
    return bool(re.search('调整|拉高|增加|提高|高碳水|恢复.*默认', text))


def parsed(text, current):
    reset = bool(re.search('恢复.*默认|取消.*额外', text))
    scope = 'daily' if reset or re.search('每天|每日|日目标|全天目标|长期', text) else 'meal' if re.search('配餐|这顿|这一餐|这餐|早餐|午餐|晚餐|午饭|晚饭', text) else current.scope
    amounts = list(re.finditer(r'(?<![\d.])(-?\d+(?:\.\d+)?)\s*(?:g(?![a-z])|克)', text, re.I))
    quantity = None
    # No absolute daily target is silently reinterpreted as an addition.
    # Food weight ("50g米饭") is not a carbohydrate quantity.
    suffix = text[amounts[0].end():].lstrip() if len(amounts) == 1 else ''
    macro_quantity = len(amounts) == 1 and (not suffix or bool(re.match(r'碳水|[，,。.!！；;]', suffix)))
    if macro_quantity and not re.search('蛋白|脂肪|最多|不超过', text):
        if scope == 'meal' or re.search('增加|提高|拉高|额外|再加|多加', text):
            quantity = service._quantity(amounts[0].group(1))
            if quantity < 0:
                raise ValueError('碳水数量不能为负数')
            if scope == 'daily' and not re.search('额外.*(?:设为|设置为|改成|调整为)', text):
                quantity += service._quantity(str(current.current_extra_g))
    if reset:
        quantity = service._quantity('0')
    accept = reset or bool(re.search('同意.*热量|允许.*热量|接受.*热量|可以.*热量', text))
    if re.search('不.*(?:增加|提高|改变).*热量|不允许.*热量|不同意', text):
        accept = False
    meal = next((kind for kind, label in [('breakfast', '早餐'), ('lunch', '午餐'), ('dinner', '晚餐'), ('snack', '加餐')] if label in text), current.meal_type)
    return scope, quantity, accept, meal


def start(agent, data):
    before = service.user_targets(agent.session, data.user_id, data.n_train)
    card = CarbohydrateCard(n_train=data.n_train, day_type=data.day_type, day_date=data.day_date,
                           current_extra_g=before.extra_carbohydrate_g, before=before)
    response = agent._preview_response(data, 'diet_preferences', '你想调整每日目标，还是只调整这顿配餐？先选一种，再核对克数。')
    response.carbohydrate = card
    response.state = AgentState.NEEDS_CARBOHYDRATE_DETAILS
    response.states = [AgentState.IDLE, response.state]
    options = PlanningService.parse_options(data, IntentPlan(intent='planning'))
    scope, quantity, accept, meal = parsed(data.text, card)
    payload = {'carbohydrate_context': options.model_dump(mode='json'), 'fingerprints': {}}
    _configure(agent, data.user_id, response, payload, scope, quantity, accept, meal)
    return agent._save_preview(response, payload, 'carbohydrate_request', data)


def _configure(agent, user_id, response, payload, scope, quantity, accept, meal):
    from app.services.agent import AgentTools
    card = response.carbohydrate
    before = service.user_targets(agent.session, user_id, card.n_train)
    card.current_extra_g, card.before = before.extra_carbohydrate_g, before
    card.scope, card.quantity_g, card.accept_extra_calories, card.meal_type = scope, None if quantity is None else float(quantity), accept, meal
    card.after = None
    response.planning_mutation = None
    response.state = AgentState.NEEDS_CARBOHYDRATE_DETAILS
    if scope == 'choose':
        return
    validated = CarbohydrateConfigure(user_id=user_id, message_id=response.request_id,
        revision=response.revision, scope=scope, quantity_g=quantity, accept_extra_calories=accept, meal_type=meal)
    if scope == 'daily':
        response.reply = '每天在v1基础上额外增加多少克碳水？蛋白质和脂肪保持不变，需要你明确接受对应热量变化。'
        if quantity is None:
            return
        card.after = service.user_targets(agent.session, user_id, card.n_train, extra_carbohydrate_g=validated.quantity_g)
        if not accept:
            response.reply = '这会改变热量目标，不会自动降低脂肪。请核对并接受热量变化，或改选单餐配餐。'
            return
        planner = PlanningService(agent.session, user_id)
        current = planner.preferences()
        changed = current.preferences.model_copy(update={'extra_carbohydrate_g': validated.quantity_g})
        payload['mutation'] = PreferencePreview(user_id=user_id, message_id=response.request_id,
            revision=current.revision, preferences=changed).model_dump(mode='json')
        payload['target_baseline'] = before.model_dump(mode='json')
        response.state = AgentState.READY_TO_COMMIT
        response.reply = '请核对两套目标的变化。确认后保存个人设置，不修改历史饮食。'
        return
    response.reply = '这顿配餐的碳水至少需要多少克？每日目标保持不变。'
    if quantity is None:
        return
    from app.schemas.planning import PlanningInput
    options = PlanningInput.model_validate({**payload['carbohydrate_context'], 'scope': 'meal',
        'carbohydrate_min_g': str(validated.quantity_g), 'meal_type': meal})
    planner = PlanningService(agent.session, user_id)
    tools = AgentTools(agent.session, user_id, response.request_id, 'deterministic')
    response.items, response.planning = tools.call('generate_high_carbohydrate_meal', planner.generate, options, tools)
    response.operation = 'create'
    response.carbohydrate = None
    response.remaining = response.planning.remaining
    response.tools.extend(tools.events)
    response.state = AgentState.READY_TO_COMMIT
    response.reply = '这是满足碳水下限的配餐预览；确认后才记录，每日目标未修改。' if response.items else '现有食材或约束无法满足这个碳水下限。请补充食材、选择今天类型或修改要求。'
    payload.update(planning_input=options.model_dump(mode='json'), planning_baseline=planner.baseline(options),
                   meal_type=meal, tone='warm')


def configure(agent, action_id, data, text=None):
    action = agent._action(action_id, data.user_id, lock=True)
    from app.schemas.agent import AgentRead
    response = AgentRead.model_validate(action.payload['response'])
    signature = sha256((text if text is not None else data.model_dump_json()).encode()).hexdigest()
    previous = action.payload.get('carbohydrate_changes', {}).get(str(data.message_id))
    if previous:
        if previous != signature:
            raise service.Conflict('同一碳水配置请求不能改变内容')
        return response
    revision = response.revision if text is not None else data.revision
    agent._active(action, revision)
    if response.date != datetime.now(service.CHINA).date():
        raise service.Conflict('日期已变化，请重新发送碳水调整要求')
    if not response.carbohydrate:
        raise ValueError('当前卡片不是碳水设置，请重新发送要求')
    if text is not None and re.fullmatch(r'\s*(取消|不用了|取消这次调整)[。！!]?\s*', text):
        return agent.cancel(action_id, data.user_id)
    if text is not None:
        scope, quantity, accept, meal = parsed(text, response.carbohydrate)
        if quantity is None and scope == response.carbohydrate.scope:
            quantity = response.carbohydrate.quantity_g
        accept = accept or response.carbohydrate.accept_extra_calories
        if re.search('不.*(?:增加|提高|改变).*热量|不允许.*热量|不同意', text):
            accept = False
    else:
        scope, quantity, accept, meal = data.scope, data.quantity_g, data.accept_extra_calories, data.meal_type
    payload = dict(action.payload)
    _configure(agent, data.user_id, response, payload, scope, quantity, accept, meal)
    response.revision = action.revision = action.revision + 1
    response.states.append(response.state)
    changes = {**payload.get('carbohydrate_changes', {}), str(data.message_id): signature}
    action.state = response.state.value
    action.payload = {**payload, 'carbohydrate_changes': dict(list(changes.items())[-30:]), 'response': response.model_dump(mode='json')}
    agent.session.commit()
    return response
