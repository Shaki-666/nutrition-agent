"""Conservative quantity splitting and fixed Shaki replies; no nutrition facts."""
import re
from app.schemas.agent import FoodMention

NUMBER_UNIT = re.compile(r"^(\d+(?:\.\d+)?|[一二两三四五六七八九十半]{1,2})(kg|ml|g|l|千克|毫升|克|升|个|只|枚|盒|根|份|碗|袋|瓶|杯)", re.I)
ANY_NUMBER_UNIT = re.compile(NUMBER_UNIT.pattern[1:], re.I)


def explicit_foods(text):
    """Return only a complete list of explicit quantity + name clauses."""
    compact = re.sub(r"\s+", "", text).strip("。！! ")
    compact = re.sub(r"^(?:我|今天|今日|刚刚|刚才|早餐|早饭|午餐|午饭|晚餐|晚饭|加餐|吃了|喝了|吃|喝|记录)+", "", compact)
    matches = list(ANY_NUMBER_UNIT.finditer(compact))
    if not matches or matches[0].start() != 0:
        return None
    foods = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(compact)
        name = re.sub(r"(?:[，、,;；]|还有|以及|和)+$", "", compact[match.end():end])
        # Questions, modifiers, unknown numbers and incomplete clauses stay with the LLM.
        if not name or re.search(r"[，、,;；?？\d]|吗|多少|不是|改成|还有|以及|和", name):
            return None
        foods.append(FoodMention(query=name, text=match[0] + name))
    return foods if len(foods) <= 10 else None


def persona_reply(text):
    bare = text.strip(' ?？。!！～')
    self_topic = re.search(r'你|Shaki|小猪', text, re.I) or re.fullmatch(r'(?:为什么|为何|怎么)(?:(?:是|这么|那么)?(?:粉色|粉红|粉粉的)|(?:头|头顶|耳朵)(?:是|这么|那么)?(?:尖|尖尖)(?:的)?)', bare)
    if not self_topic:
        return None
    if ANY_NUMBER_UNIT.search(text) or re.search(r"记录|删除|修改|调整|设置|吃了|喝了|食品|配餐|计划|安排|热量|蛋白|碳水|脂肪|纤维|钠|成本|价格|摄入", text):
        return None
    if re.search(r"(?:头|耳朵).*(?:尖|造型)|(?:为什么|怎么).*(?:头尖|尖尖)", text):
        return "小猪才不是阿诺小猪！🐷\n这是Shaki专属的小造型～"
    if re.search(r"(?:为什么|怎么|为何).*(?:粉色|粉红|这么粉)|(?:粉色|粉红).*(?:为什么|怎么|原因)", text):
        return "奶油粉是我的温柔小底色，想让每次见面都轻松一点～"
    if re.search(r"(?:你|小猪|Shaki).*(?:是不是|是|算).*(?:猪|谁)|你是谁", text, re.I):
        return "我是 Shaki，你的虚拟小猪营养伙伴。记录、核对、好好吃饭，我都陪着你。"
    return None
