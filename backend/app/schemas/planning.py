from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.schemas.api import TargetRead, SummaryRead

MealType=Literal['breakfast','lunch','dinner','snack']


class Strict(BaseModel):
    model_config=ConfigDict(extra='forbid')


class DietPreferences(Strict):
    extra_carbohydrate_g:Decimal=Field(default=Decimal('0'),ge=0,le=500,decimal_places=2)
    sodium_tracking_enabled:bool=Field(default=False,strict=True)
    sodium_target_mg:int=Field(default=2000,ge=300,le=5000,strict=True)
    disliked_names:list[str]=Field(default_factory=list,max_length=30)
    excluded_food_ids:list[int]=Field(default_factory=list,max_length=50)
    allergy_terms:list[str]=Field(default_factory=list,max_length=30)
    intolerance_terms:list[str]=Field(default_factory=list,max_length=30)
    frequent_food_ids:list[int]=Field(default_factory=list,max_length=50)
    budget_cny:Decimal|None=Field(default=None,ge=0,le=100000,decimal_places=2)
    meal_types:list[MealType]=Field(default_factory=lambda:['breakfast','lunch','dinner','snack'],min_length=1,max_length=4)
    accept_repeated:bool=True
    allocation:dict[MealType,int]=Field(default_factory=lambda:dict(breakfast=25,lunch=35,dinner=30,snack=10))

    @model_validator(mode='after')
    def valid(self):
        for field in ('disliked_names','allergy_terms','intolerance_terms'):
            words=[v.strip() for v in getattr(self,field)]
            if any(not v or len(v)>60 for v in words):raise ValueError('偏好词应为1到60个字符')
            setattr(self,field,list(dict.fromkeys(words)))
        for field in ('excluded_food_ids','frequent_food_ids'):
            values=getattr(self,field)
            if any(type(v) is not int or v<=0 for v in values):raise ValueError('食品ID必须为正整数')
            setattr(self,field,list(dict.fromkeys(values)))
        if len(set(self.meal_types))!=len(self.meal_types):raise ValueError('餐次不能重复')
        if set(self.allocation)!=set(('breakfast','lunch','dinner','snack')) or sum(self.allocation.values())!=100 or any(type(v) is not int or v<0 or v>100 for v in self.allocation.values()):raise ValueError('四餐参考比例应合计100%')
        return self


class PreferencesRead(BaseModel):
    user_id:int
    revision:int
    preferences:DietPreferences


class PreferencePreview(Strict):
    user_id:int=Field(gt=0)
    message_id:UUID
    revision:int=Field(ge=0)
    preferences:DietPreferences


class CombinationItem(Strict):
    food_id:int=Field(gt=0)
    amount:Decimal=Field(ge=Decimal('0.01'),le=10000,decimal_places=2)
    unit:Literal['g','ml']


class CombinationRead(BaseModel):
    id:UUID
    name:str
    meal_type:MealType
    revision:int
    items:list[CombinationItem]
    last_used_at:datetime|None


class CombinationPreview(Strict):
    user_id:int=Field(gt=0)
    message_id:UUID
    mode:Literal['create','update','delete']='create'
    combination_id:UUID|None=None
    revision:int|None=Field(default=None,ge=1)
    name:str|None=Field(default=None,min_length=1,max_length=80)
    meal_type:MealType|None=None
    items:list[CombinationItem]=Field(default_factory=list,max_length=10)
    source_action_id:UUID|None=None
    source_revision:int|None=Field(default=None,ge=1)

    @model_validator(mode='after')
    def valid(self):
        if self.mode!='create' and (not self.combination_id or not self.revision):raise ValueError('编辑或删除需要模板ID和版本')
        if self.mode=='create' and (self.combination_id or self.revision):raise ValueError('新模板不能指定旧版本')
        if self.mode!='delete' and (not self.name or not self.meal_type):raise ValueError('请填写搭配名称和餐次')
        if (self.source_action_id is None)!=(self.source_revision is None):raise ValueError('来源Action与版本必须成对提供')
        if self.source_action_id and self.items:raise ValueError('来源预览与手工食品不能混用')
        return self


class PlanningInput(Strict):
    carbohydrate_min_g:Decimal|None=Field(default=None,gt=0,le=500,decimal_places=2)
    sodium_choices:dict[MealType,Literal['standard','lower_sodium']]=Field(default_factory=dict)
    protein_min_g:Decimal|None=Field(default=None,ge=0,le=1000,decimal_places=2)
    protein_max_g:Decimal|None=Field(default=None,ge=0,le=1000,decimal_places=2)
    calorie_min:Decimal|None=Field(default=None,ge=0,le=20000,decimal_places=2)
    user_id:int=Field(gt=0)
    message_id:UUID
    n_train:int=Field(ge=0,le=7,strict=True)
    day_type:Literal['training','rest']|None=None
    day_date:date|None=None
    scope:Literal['meal','day']='meal'
    meal_type:MealType='dinner'
    calorie_cap:Decimal|None=Field(default=None,gt=0,le=20000,decimal_places=2)
    budget_cny:Decimal|None=Field(default=None,ge=0,le=100000,decimal_places=2)
    high_protein:bool=False
    cheap:bool=False
    strategy:Literal['owned','allow_new','budget']='owned'
    combination_id:UUID|None=None
    variant:int=Field(default=0,ge=0,le=100)

    @model_validator(mode='after')
    def paired(self):
        if self.protein_max_g is not None and (self.protein_min_g is None or self.protein_max_g<self.protein_min_g):raise ValueError('蛋白质范围无效')
        if self.calorie_min is not None and (self.calorie_cap is None or self.calorie_min>self.calorie_cap):raise ValueError('热量范围无效')
        if self.scope=='day' and (self.protein_min_g is not None or self.calorie_min is not None):raise ValueError('明确单餐约束请使用单餐配餐')
        if self.scope=='day' and self.carbohydrate_min_g is not None:raise ValueError('明确碳水下限请使用单餐配餐')
        if (self.day_type is None)!=(self.day_date is None):raise ValueError('当天类型和日期应成对提供')
        if self.scope=='day' and (self.calorie_cap is not None or self.combination_id):raise ValueError('一日计划使用已有全天目标，不支持单餐热量上限或单餐模板')
        return self


class RegenerateInput(Strict):
    user_id:int=Field(gt=0)
    revision:int=Field(ge=1)
    options:PlanningInput


class NutritionTotal(BaseModel):
    sodium_mg:float|None=None
    energy_kcal:float|None
    protein_g:float|None
    carbohydrate_g:float|None
    fat_g:float|None
    cost_cny:float|None=None


class GoalProgress(BaseModel):
    day_type:Literal['training','rest']
    target:NutritionTotal
    remaining:NutritionTotal
    daily_status:Literal['compliant','failed','normal','unknown']


class RemainingRead(BaseModel):
    date:date
    day_type:Literal['training','rest']|None
    targets:TargetRead
    actual:SummaryRead
    choices:list[GoalProgress]
    estimated:bool=True
    notice:str='目标与剩余额度为估算值，仅根据已保存饮食；负数表示超出。单餐分配不是达标标准，全天按已有v1规则评估。'


class PlanMeal(BaseModel):
    meal_type:MealType
    item_indices:list[int]
    reference:NutritionTotal
    totals:NutritionTotal
    calorie_limit:float|None=None
    budget_limit:float|None=None
    within_limits:bool|None


class AlternativeFood(BaseModel):
    kind:Literal['personal','public']
    food_id:int
    name:str
    amount:float
    unit:Literal['g','ml']


class SodiumAlternative(BaseModel):
    meal_type:MealType
    choice:Literal['standard','lower_sodium']
    foods:list[AlternativeFood]
    totals:NutritionTotal
    notice:str='两份方案的营养与成本可能不同，请核对后选择；钠少不代表更符合蛋白质或全天目标。'


class PlanningRead(BaseModel):
    sodium_alternatives:list[SodiumAlternative]=Field(default_factory=list)
    status:Literal['ready','partial','needs_day','needs_data','limits_exceeded']
    options:PlanningInput
    remaining:RemainingRead
    meals:list[PlanMeal]=Field(default_factory=list)
    totals:NutritionTotal
    excluded:list[str]=Field(default_factory=list)
    notices:list[str]=Field(default_factory=list)
    preferences_revision:int
    template_id:UUID|None=None
    projected_daily_status:Literal['compliant','failed','normal','unknown']='unknown'


class PlanningMutation(BaseModel):
    title:str
    description:str
    previous_sodium_target_mg:int|None=None
    foods:list[str]=Field(default_factory=list)
    preferences:DietPreferences|None=None
    combination:CombinationPreview|None=None
