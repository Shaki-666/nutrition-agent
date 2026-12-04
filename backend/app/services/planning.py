"""Bounded, deterministic estimates over the user's verified foods. No LLM facts."""
from datetime import datetime, timedelta, time
from bisect import insort
from decimal import Decimal, ROUND_CEILING
from itertools import combinations, product
import re

from app.models import UserDietPreference, MealCombination
from app.repositories.store import Repository
from app.nutrition.engine import NutritionEngine
from app.schemas.api import TargetInput, TargetRead, SummaryRead
from app.schemas.planning import (DietPreferences, PreferencesRead, CombinationRead, CombinationItem,
    PlanningInput, NutritionTotal, GoalProgress, RemainingRead, PlanningRead, PlanMeal, SodiumAlternative, AlternativeFood)
from app.schemas.agent import AgentItem, FoodRef, MealFacts
from app.services import nutrition as service

FIELDS=('energy_kcal','protein_g','carbohydrate_g','fat_g','cost_cny')
MEALS=('breakfast','lunch','dinner','snack')
LABELS=dict(breakfast='早餐',lunch='午餐',dinner='晚餐',snack='加餐')


def total(items,sodium_enabled=False):
    values={}
    for field in FIELDS:
        numbers=[getattr(i.facts,field) if i.facts else None for i in items]
        values[field]=None if any(v is None for v in numbers) else round(sum(numbers),2)
    if sodium_enabled:
        numbers=[i.facts.sodium_mg if i.facts else None for i in items]
        values['sodium_mg']=None if any(v is None for v in numbers) else round(sum(numbers),2)
    return NutritionTotal(**values)


class PlanningService:
    def __init__(self,session,user_id):
        self.session,self.user_id=session,user_id
        self.repo=Repository(session)
        service.get_user(session,user_id)

    def preferences(self):
        row=self.repo.diet_preferences(self.user_id)
        return PreferencesRead(user_id=self.user_id,revision=row.revision if row else 0,
            preferences=DietPreferences.model_validate(row.data) if row else DietPreferences())

    def combinations(self):
        return [CombinationRead.model_validate(row,from_attributes=True) for row in self.repo.combinations(self.user_id)]

    def remaining(self,n_train,day_type=None,day_date=None):
        today=datetime.now(service.CHINA).date()
        targets=service.user_targets(self.session,self.user_id,n_train)
        actual=SummaryRead.model_validate(service.daily_summary(self.session,self.user_id,today))
        selected=day_type if day_date==today else None
        choices=[]
        for kind in ([selected] if selected else ['training','rest']):
            target=NutritionTotal(energy_kcal=getattr(targets,f'{kind}_day_target'),protein_g=targets.protein_g,
                carbohydrate_g=targets.carbs_g[f'{kind}_day'],fat_g=targets.fat_g)
            remaining=NutritionTotal(**{field:None if getattr(actual,field) is None else round(getattr(target,field)-getattr(actual,field),2) for field in FIELDS[:-1]})
            status='unknown'
            if actual.energy_kcal is not None and actual.protein_g is not None:
                status=NutritionEngine.evaluate_checkin(actual.energy_kcal,target.energy_kcal,actual.protein_g,target.protein_g)
            choices.append(GoalProgress(day_type=kind,target=target,remaining=remaining,daily_status=status))
        return RemainingRead(date=today,day_type=selected,targets=targets,actual=actual,choices=choices)

    def baseline(self,options):
        template=self.repo.combination(options.combination_id,self.user_id) if options.combination_id else None
        return {'preferences_revision':self.preferences().revision,
            'template_revision':template.revision if template else None,
            'remaining':self.remaining(options.n_train,options.day_type,options.day_date).model_dump(mode='json')}

    def eligibility(self,food,prefs,kind='personal'):
        name=food.name.casefold();ingredients=(getattr(food,'ingredients',None) or '').strip().casefold()
        if (kind=='personal' and food.id in prefs.excluded_food_ids) or any(word.casefold() in name for word in prefs.disliked_names):return '个人不喜欢或禁忌'
        restrictions=prefs.allergy_terms+prefs.intolerance_terms
        if restrictions and not ingredients:return '配料不完整，无法核对过敏/不耐受'
        if any(word.casefold() in name+' '+ingredients for word in restrictions):return '包含已设置的过敏/不耐受关键词'
        if food.data_confidence!='verified':return '营养未经核验'
        nutrition=food if kind=='personal' else food.nutrient
        if not nutrition or any(getattr(nutrition,field) is None for field in FIELDS[:-1]):return '缺少热量或三大营养素'
        return None

    def validate_items(self,items,options):
        prefs=self.preferences().preferences
        seen=set()
        for item in items:
            if not item.selected:raise ValueError('请先选择食品')
            kind=item.selected.kind
            if kind=='public' and options.strategy!='allow_new':raise ValueError('请先明确允许推荐新食品')
            food=self.repo.user_food(item.selected.id,self.user_id) if kind=='personal' else self.repo.food(item.selected.id)
            if not food:raise service.NotFound('食品已删除或不属于当前用户')
            reason=self.eligibility(food,prefs,kind)
            if reason:raise ValueError(f'{food.name}：{reason}')
            if item.unit!=(food.normalized_unit if kind=='personal' else 'g'):raise ValueError('不能直接换算 g 与 ml')
            if not prefs.accept_repeated and (kind,food.id) in seen:raise ValueError('你已设置不接受重复菜单，请更换食材')
            seen.add((kind,food.id))

    def habits(self,day,prefs,meal_type):
        start=datetime.combine(day-timedelta(days=6),time.min,tzinfo=service.CHINA)
        end=datetime.combine(day+timedelta(days=1),time.min,tzinfo=service.CHINA)
        weights={('personal',fid):100 for fid in prefs.frequent_food_ids}
        for personal_id,public_id,count,last in self.repo.recent_food_usage(self.user_id,start,end):
            key=('personal',personal_id) if personal_id else ('public',public_id)
            weights[key]=weights.get(key,0)+count*10+(last.astimezone(service.CHINA).date()-start.date()).days
        saved={}
        for row in self.repo.combinations(self.user_id):
            if row.meal_type!=meal_type:continue
            for entry in row.items:
                key=('personal',entry['food_id'])
                weights[key]=weights.get(key,0)+30
                saved.setdefault(key,[]).append((Decimal(str(entry['amount'])),entry['unit']))
        return weights,saved

    def assemble(self,options,items,groups,excluded=None,notices=None,template_id=None):
        remaining=self.remaining(options.n_train,options.day_type,options.day_date)
        pref=self.preferences(); notices=list(notices or [])
        plan=PlanningRead(status='ready',options=options,remaining=remaining,totals=total(items,pref.preferences.sodium_tracking_enabled),
            excluded=excluded or [],notices=notices,preferences_revision=pref.revision,template_id=template_id)
        if not remaining.day_type:
            plan.status='needs_day';plan.notices.append('先明确今天是训练日还是休息日，才能生成配餐。');return plan
        choice=remaining.choices[0];target=choice.target
        budget=options.budget_cny if options.budget_cny is not None else pref.preferences.budget_cny
        for meal_type,indices in groups.items():
            share=pref.preferences.allocation[meal_type]/100
            reference=NutritionTotal(**{field:round(getattr(target,field)*share,2) for field in FIELDS[:-1]})
            kcal_limit=float(options.calorie_cap) if options.scope=='meal' and options.calorie_cap is not None else None
            amounts=total([items[i] for i in indices],pref.preferences.sodium_tracking_enabled)
            meal_budget=float(budget)*(share if options.scope=='day' else 1) if budget is not None else None
            within=amounts.energy_kcal is not None and (kcal_limit is None or amounts.energy_kcal<=kcal_limit+0.001)
            if meal_budget is not None and options.scope=='meal':within=within and amounts.cost_cny is not None and amounts.cost_cny<=meal_budget+0.001
            if options.protein_min_g is not None:within=within and amounts.protein_g is not None and amounts.protein_g>=float(options.protein_min_g)-0.001
            if options.protein_max_g is not None:within=within and amounts.protein_g is not None and amounts.protein_g<=float(options.protein_max_g)+0.001
            if options.carbohydrate_min_g is not None:within=within and amounts.carbohydrate_g is not None and amounts.carbohydrate_g>=float(options.carbohydrate_min_g)-0.001
            if options.calorie_min is not None:within=within and amounts.energy_kcal is not None and amounts.energy_kcal>=float(options.calorie_min)-0.001
            plan.meals.append(PlanMeal(meal_type=meal_type,item_indices=indices,reference=reference,totals=amounts,
                calorie_limit=round(kcal_limit,2) if kcal_limit is not None else None,budget_limit=meal_budget,within_limits=within))
        if not items:
            plan.status='needs_data'
            plan.notices.append('可用食材不足，请补充个人食品、营养或价格；也可明确选择允许推荐新食品。')
        elif any(not meal.within_limits for meal in plan.meals):plan.status='limits_exceeded'
        elif options.scope=='day' and len([m for m in plan.meals if m.item_indices])<len(pref.preferences.meal_types):plan.status='partial'
        if items and options.scope=='day' and budget is not None and (plan.totals.cost_cny is None or plan.totals.cost_cny>float(budget)+0.001):plan.status='limits_exceeded'
        plan.notices.extend(['份量是可编辑建议，最终确认才记录；未产生购买支出。',
            '各餐比例仅为参考；全天是否达标使用现有 v1 热量±10%、蛋白质≥90%规则。',
            '只有明确购买才增加购买支出；食用分摊成本与购买支出独立。',
            '过敏核对仅按食品名称和配料关键词，不能保证医学意义上的安全。'])
        if any(field!='sodium_mg' for field in remaining.actual.incomplete_fields):plan.notices.append('今日摄入含未知字段，不能可靠判断全天剩余额度和达标情况。')
        if plan.totals.cost_cny is None:plan.notices.append('部分价格未知，食用分摊成本未知；可以在食品卡片补价格。')
        if options.protein_min_g is not None:plan.notices.append(f'用户明确蛋白质约束：至少 {options.protein_min_g}g'+(f'、最多 {options.protein_max_g}g。' if options.protein_max_g is not None else '。'))
        if options.carbohydrate_min_g is not None:plan.notices.append(f'用户明确单餐碳水下限：至少 {options.carbohydrate_min_g}g；每日目标未修改。')
        if items:
            actual=remaining.actual
            if actual.energy_kcal is not None and actual.protein_g is not None and plan.totals.energy_kcal is not None and plan.totals.protein_g is not None:
                plan.projected_daily_status=NutritionEngine.evaluate_checkin(actual.energy_kcal+plan.totals.energy_kcal,target.energy_kcal,actual.protein_g+plan.totals.protein_g,target.protein_g)
            gaps={field:None if getattr(choice.remaining,field) is None else round(getattr(choice.remaining,field)-getattr(plan.totals,field),2) for field in FIELDS[:-1]}
            labels=dict(energy_kcal=('热量','kcal'),protein_g=('蛋白质','g'),carbohydrate_g=('碳水','g'),fat_g=('脂肪','g'))
            plan.notices.append('若按建议实际吃完，全天预计剩余：'+ '；'.join(f'{labels[k][0]} '+('未知' if v is None else f'{v:g}{labels[k][1]}') for k,v in gaps.items())+'。尚未计入实际摄入；负数表示预计超出。')
            if options.scope=='day' and plan.status=='ready':
                actual=remaining.actual
                reliable=actual.energy_kcal is not None and actual.protein_g is not None
                would_complete=reliable and NutritionEngine.evaluate_checkin(actual.energy_kcal+plan.totals.energy_kcal,target.energy_kcal,actual.protein_g+plan.totals.protein_g,target.protein_g)=='compliant'
                if not would_complete:
                    plan.status='partial';plan.notices.append('现有食材与份量参考不能形成可靠达标的一日计划，请补充或调整；没有修改你的目标。')
        return plan

    def generate(self,options,tools):
        if options.user_id!=self.user_id:raise ValueError('资料作用域不匹配')
        prefs=self.preferences().preferences
        remaining=self.remaining(options.n_train,options.day_type,options.day_date)
        if not remaining.day_type:return [],self.assemble(options,[],{})
        if options.combination_id:
            row=self.repo.combination(options.combination_id,self.user_id)
            if not row:raise service.NotFound('常用搭配不存在')
            items=[]
            for entry in row.items:
                choice=CombinationItem.model_validate(entry)
                items.append(self.item(choice.food_id,choice.amount,choice.unit,tools,len(items),estimated=False))
            self.validate_items(items,options)
            plan=self.assemble(options,items,{options.meal_type:list(range(len(items)))},template_id=row.id)
            return items,plan
        budget=options.budget_cny if options.budget_cny is not None else prefs.budget_cny
        available=[];excluded=[]
        weights,saved=self.habits(remaining.date,prefs,options.meal_type)
        foods=[('personal',food) for food in self.repo.user_foods(self.user_id)]
        # Public search is opt-in; the budget strategy never implies permission to buy.
        if options.strategy=='allow_new':foods += [('public',food) for food in self.repo.search_foods()]
        for kind,food in foods:
            reason=self.eligibility(food,prefs,kind)
            if reason:excluded.append(f'{food.name}：{reason}');continue
            detail=tools.get_food_detail(FoodRef(kind=kind,id=food.id))
            if (budget is not None or options.cheap or options.strategy=='budget') and detail.price_cny is None:
                excluded.append(f'{food.name}：价格未知，请补充价格');continue
            base=(detail.quick_portions.preferred or detail.quick_portions.last_used or detail.quick_portions.package) if detail.quick_portions else None
            amount=Decimal(str(base.amount if base else 100))
            candidates=[]
            portions={(amount*scale).quantize(Decimal('0.01')) for scale in (Decimal('0.5'),Decimal(1),Decimal('1.5'))}
            portions.update(amount for amount,unit in saved.get((kind,food.id),[]) if unit==detail.unit)
            if options.carbohydrate_min_g is not None and detail.nutrients_per_100.carbohydrate_g:
                needed=(options.carbohydrate_min_g*100/Decimal(str(detail.nutrients_per_100.carbohydrate_g))).quantize(Decimal('0.01'),rounding=ROUND_CEILING)
                portions.add(needed)
            for portion in sorted(portions)[:6]:
                if Decimal('0.01')<=portion<=10000:candidates.append(self.item(food.id,portion,detail.unit,tools,0,kind=kind))
            if candidates:available.append(((kind,food.id),candidates))
        # ponytail: bounded search, up to 12 foods/6 portions; no solver dependency.
        available.sort(key=lambda pair:(pair[0][0]!='personal',-weights.get(pair[0],0),pair[0][1]))
        available=available[:12]
        if not prefs.accept_repeated:
            used={('personal',m['user_food_id']) if m['user_food_id'] else ('public',m['food_id']) for m in service.list_meals(self.session,self.user_id,remaining.date)}
            available=[pair for pair in available if pair[0] not in used]
        groups={};items=[];alternatives=[];choice=remaining.choices[0];target=choice.target
        requested=prefs.meal_types if options.scope=='day' else [options.meal_type]
        for meal_type in requested:
            share=prefs.allocation[meal_type]/100
            cap=float(options.calorie_cap) if options.scope=='meal' and options.calorie_cap is not None else target.energy_kcal*share
            if options.scope=='day':cap=max(0,choice.remaining.energy_kcal if choice.remaining.energy_kcal is not None else target.energy_kcal)*share
            meal_budget=float(budget)*(share if options.scope=='day' else 1) if budget is not None else None
            protein=target.protein_g*share
            if options.high_protein and options.scope=='meal' and choice.remaining.protein_g is not None:protein=max(0,choice.remaining.protein_g)
            if choice.remaining.protein_g is not None:protein=min(protein,max(0,choice.remaining.protein_g))
            carbs=target.carbohydrate_g*share;fat=target.fat_g*share
            if choice.remaining.carbohydrate_g is not None:carbs=min(carbs,max(0,choice.remaining.carbohydrate_g))
            if choice.remaining.fat_g is not None:fat=min(fat,max(0,choice.remaining.fat_g))
            if options.scope=='day':
                protein=max(0,choice.remaining.protein_g)*share if choice.remaining.protein_g is not None else protein
                carbs=max(0,choice.remaining.carbohydrate_g)*share if choice.remaining.carbohydrate_g is not None else carbs
                fat=max(0,choice.remaining.fat_g)*share if choice.remaining.fat_g is not None else fat
            result,alternative=self.solve(available,cap,protein,meal_budget,options,max_items=2 if options.scope=='day' else 3,
                carbs=carbs,fat=fat,weights=weights,sodium_enabled=prefs.sodium_tracking_enabled,
                sodium_choice=options.sodium_choices.get(meal_type,'standard'))
            if alternative:
                alternatives.append(SodiumAlternative(meal_type=meal_type,
                    choice='standard' if options.sodium_choices.get(meal_type)=='lower_sodium' else 'lower_sodium',
                    foods=[AlternativeFood(kind=i.selected.kind,food_id=i.selected.id,name=i.food_name,amount=i.amount,unit=i.unit) for i in alternative],
                    totals=total(alternative,True)))
            groups[meal_type]=[]
            for item in result:
                item.index=len(items);groups[meal_type].append(item.index);items.append(item)
            if not prefs.accept_repeated:
                chosen={(i.selected.kind,i.selected.id) for i in result};available=[pair for pair in available if pair[0] not in chosen]
        notices=['优先个人食品；参考最近7天实际记录、常用搭配和常用食材。食品库不代表剩余库存，请核对手边余量。',
            '公共食品需自行备齐，不会自动购买或增加购买支出。' if options.strategy=='allow_new' else '未调用公共食品库；食材不足时请补充，或选择允许推荐新食品。',
            '缺少个人份量或包装时，以100g/100ml作为可编辑参考，绝不自动记录。']
        plan=self.assemble(options,items,groups,excluded,notices)
        plan.sodium_alternatives=alternatives
        if prefs.sodium_tracking_enabled and not alternatives:plan.notices.append('没有不同的可用低钠备选；缺少钠或价格的方案不会标为低钠。')
        return items,plan

    def item(self,food_id,amount,unit,tools,index,estimated=True,kind='personal'):
        detail=tools.get_food_detail(FoodRef(kind=kind,id=food_id))
        return AgentItem(index=index,query=detail.name,original_text=detail.name,candidates=[detail],selected=FoodRef(kind=kind,id=food_id),
            food_name=detail.name,quantity=None,portion_unit=None,amount=float(amount),unit=unit,estimated=estimated,
            confirmation_required=estimated,message='配餐建议份量，请核对实际食用量' if estimated else '常用搭配中的已确认份量，本次仍需确认记录',
            facts=MealFacts.model_validate(service.preview_meal(self.session,self.user_id,food_id,kind=='personal',Decimal(str(float(amount))),unit)))

    @staticmethod
    def solve(available,cap,protein,budget,options,max_items,carbs,fat,weights=None,sodium_enabled=False,sodium_choice='standard'):
        ranked=[];sequence=0;weights=weights or {};lowest=None
        for count in range(1,max_items+1):
            for selected in combinations(available,count):
                for trial in product(*(pair[1] for pair in selected)):
                    totals=total(trial,sodium_enabled)
                    if totals.energy_kcal is None or totals.energy_kcal>cap+0.001:continue
                    if budget is not None and (totals.cost_cny is None or totals.cost_cny>budget+0.001):continue
                    if options.protein_min_g is not None and totals.protein_g<float(options.protein_min_g)-0.001:continue
                    if options.protein_max_g is not None and totals.protein_g>float(options.protein_max_g)+0.001:continue
                    if options.carbohydrate_min_g is not None and (totals.carbohydrate_g is None or totals.carbohydrate_g<float(options.carbohydrate_min_g)-0.001):continue
                    if options.calorie_min is not None and totals.energy_kcal<float(options.calorie_min)-0.001:continue
                    # Hard caps first; protein comes before a closer calorie/macro distribution.
                    protein_gap=abs(protein-totals.protein_g)/max(1,protein)
                    energy_gap=max(0,cap-totals.energy_kcal)/max(1,cap)
                    macro_gap=abs(carbs-totals.carbohydrate_g)/max(1,carbs)+abs(fat-totals.fat_g)/max(1,fat)
                    price=totals.cost_cny or 0
                    public=sum(i.selected.kind=='public' for i in trial)
                    habit=sum(weights.get((i.selected.kind,i.selected.id),0) for i in trial)/count
                    score=(public,round(protein_gap,4),price if options.cheap or options.strategy=='budget' else -habit,
                        -habit,round(macro_gap,4),round(energy_gap,4),count)
                    # Keep a small ranked set; 'another' changes the result without dropping pantry priority.
                    sequence+=1;insort(ranked,(score,sequence,trial))
                    if len(ranked)>101:ranked.pop()
                    if sodium_enabled and totals.sodium_mg is not None and totals.cost_cny is not None:
                        key=(public,totals.sodium_mg,score,sequence)
                        if lowest is None or key<lowest[0]:lowest=(key,trial)
        best=ranked[options.variant%len(ranked)][2] if ranked else []
        lower=lowest[1] if lowest and best and lowest[0][0]==ranked[0][0][0] and total(best,True).sodium_mg is not None and lowest[0][1]<total(best,True).sodium_mg else []
        chosen,other=(lower,best) if lower and sodium_choice=='lower_sodium' else (best,lower)
        return ([item.model_copy(deep=True) for item in chosen],[item.model_copy(deep=True) for item in other])

    def save_preferences(self,data):
        row=self.repo.diet_preferences(self.user_id)
        actual=row.revision if row else 0
        if actual!=data['revision']:raise service.Conflict('饮食偏好已变化，请重新核对')
        prefs=DietPreferences.model_validate(data['preferences'])
        for food_id in prefs.frequent_food_ids+prefs.excluded_food_ids:
            if not self.repo.user_food(food_id,self.user_id):raise ValueError('偏好中的食品必须属于当前用户')
        if not row:row=UserDietPreference(user_id=self.user_id,revision=1,data=prefs.model_dump(mode='json'));self.session.add(row)
        else:row.revision+=1;row.data=prefs.model_dump(mode='json')

    def save_combination(self,data,action_id):
        mode=data['mode'];row=None
        if mode!='create':
            row=self.repo.combination(data['combination_id'],self.user_id,lock=True)
            if not row:raise service.NotFound('常用搭配不存在')
            if row.revision!=data['revision']:raise service.Conflict('搭配已变化，请重新核对')
        if mode=='delete':row.is_deleted=True;row.revision+=1;return
        entries=[CombinationItem.model_validate(i) for i in data['items']]
        if not entries:raise ValueError('搭配至少需要一个食品')
        for entry in entries:
            food=self.repo.user_food(entry.food_id,self.user_id)
            if not food:raise service.NotFound('搭配食品不存在')
            if entry.unit!=food.normalized_unit:raise ValueError('搭配单位与标签不兼容')
        items=[i.model_dump(mode='json') for i in entries]
        if not row:self.session.add(MealCombination(id=str(action_id),user_id=self.user_id,name=data['name'].strip(),meal_type=data['meal_type'],revision=1,items=items))
        else:row.name=data['name'].strip();row.meal_type=data['meal_type'];row.items=items;row.revision+=1

    @staticmethod
    def parse_options(data,plan):
        # Constraints must appear in the original user message, never in model-generated facts.
        energy=re.search(r'(\d+(?:\.\d+)?)\s*(?:kcal|千卡|大卡)',data.text,re.I)
        energy_range=re.search(r'(\d+(?:\.\d+)?)\s*[-~～至到]\s*(\d+(?:\.\d+)?)\s*(?:kcal|千卡|大卡)',data.text,re.I)
        protein=re.search(r'(?:蛋白质?\s*(\d+(?:\.\d+)?)\s*(?:g|克)|(\d+(?:\.\d+)?)\s*(?:g|克)\s*(?:的)?蛋白质?)',data.text,re.I)
        protein_range=re.search(r'(?:蛋白质?\s*)?(\d+(?:\.\d+)?)\s*[-~～至到]\s*(\d+(?:\.\d+)?)\s*(?:g|克)\s*(?:的)?蛋白质?|蛋白质?\s*(\d+(?:\.\d+)?)\s*[-~～至到]\s*(\d+(?:\.\d+)?)\s*(?:g|克)',data.text,re.I)
        price=re.search(r'(\d+(?:\.\d+)?)\s*元',data.text)
        deny_new=bool(re.search('(?:不允许|不要|不想|不接受|不愿|不买|不推荐|不考虑|不需要|别|只用).*(?:新食品|新食材|购买|已有食材)',data.text))
        return PlanningInput(user_id=data.user_id,message_id=data.message_id,n_train=data.n_train,day_type=data.day_type,day_date=data.day_date,
            scope='day' if re.search('一日|一天|全天|每天.*计划',data.text) else 'meal',meal_type=plan.meal_type if plan.meal_type!='snack' else 'dinner',
            calorie_cap=Decimal(energy_range[2]) if energy_range else Decimal(energy[1]) if energy else None,
            calorie_min=Decimal(energy_range[1]) if energy_range else None,
            protein_min_g=Decimal(protein_range[1] or protein_range[3]) if protein_range else Decimal(protein[1] or protein[2]) if protein else None,
            protein_max_g=Decimal(protein_range[2] or protein_range[4]) if protein_range else None,
            budget_cny=Decimal(price[1]) if price else None,
            high_protein='高蛋白' in data.text,cheap=bool(re.search('便宜|省钱|低价',data.text)),
            strategy='allow_new' if not deny_new and re.search('允许.*(?:新食品|新食材|购买)|推荐新(?:食品|食材)|可以买|愿意买',data.text) else 'budget' if re.search('根据预算|预算.*重新|便宜|省钱',data.text) else 'owned')
