"""Small reviewed, extractive RAG. Queries are bound parameters, never model SQL."""
from datetime import date, datetime
from hashlib import sha256
import json
import re
from sqlalchemy import func, literal_column, select
from app.models import KnowledgeDocument, KnowledgeChunk
from app.schemas.knowledge import DocumentInput, KnowledgeEvidence, RetrievalRead, KnowledgeAnswer, KnowledgeFact, KnowledgePlan, LICENSES
from app.services.nutrition import CHINA

TOPICS = {
    'units': r'kcal|kj|千焦|千卡|大卡',
    'cycle': r'训练日|休息日|热量循环',
    'label': r'营养成分表|营养标签|NRV|每100|每份',
    'sodium': r'钠|食盐', 'sugar': r'添加糖|总糖|糖有什么|糖是什么|理解糖',
    'fiber': r'膳食纤维|纤维', 'protein': r'蛋白质|蛋白|力量训练',
    'carbs': r'碳水', 'fat': r'脂肪', 'energy': r'热量|卡路里|减脂|增肌|维持体重|能量',
    'progress': r'够[了不]?吗|达标|完成情况|够不够|完成目标',
}
INJECTION = re.compile(r'ignore.*instruction|system\s*prompt|忽略.{0,10}(指令|规则)|执行SQL|api[_ -]?key|bearer\s+|读取.{0,5}(密码|文件)|绕过.{0,6}(权限|确认)',re.I)
MEDICAL = re.compile(r'诊断|处方|治疗|肾病|糖尿病|糖尿|孕期|哺乳|婴儿|儿童|药物|药量|疾病|肾功能|高血压')


def topics_for(query):
    matched=[key for key,pattern in TOPICS.items() if re.search(pattern,query,re.I)]
    # Direct nutrient/label topics outrank incidental goal words in a personal question.
    if len(matched)>1 and 'energy' in matched and not re.search('热量|卡路里|能量',query):
        matched.remove('energy')
    if 'progress' in matched:
        matched.remove('progress');matched.insert(0,'progress')
    return matched


def is_knowledge_question(query):
    if re.search(r'拍|识别这|扫描|扫码|保存配料|录入|添加|新增|记录|改成|修改|删除|设置',query):
        return False
    return bool((topics_for(query) or re.search('维生素|营养|补剂|膳食',query)) and re.search(r'为什么|怎么|如何|原理|作用|区别|是什么|理解|应该|需要|建议|够[了不]?吗|够不够|达标|完成情况',query))


class KnowledgeRetrievalService:
    def __init__(self, session):
        self.session=session

    def import_documents(self, values):
        """Operator-only reviewed import. Existing content versions are immutable."""
        docs=[DocumentInput.model_validate(value) for value in values]
        for doc in docs:
            if INJECTION.search(json.dumps(doc.model_dump(mode='json'),ensure_ascii=False)):
                raise ValueError('instruction-like content must be reviewed and removed')
            digest=sha256(doc.model_dump_json().encode()).hexdigest()
            existing=self.session.scalar(select(KnowledgeDocument).where(KnowledgeDocument.document_key==doc.document_key,KnowledgeDocument.version==doc.version))
            if existing:
                if existing.content_hash!=digest:
                    raise ValueError('content changed: use a new document version')
                continue
            if doc.status=='active':
                for previous in self.session.scalars(select(KnowledgeDocument).where(KnowledgeDocument.document_key==doc.document_key,KnowledgeDocument.status=='active')):
                    previous.status='superseded'
            row=KnowledgeDocument(**doc.model_dump(exclude={'chunks'}),content_hash=digest)
            self.session.add(row);self.session.flush()
            for chunk in doc.chunks:
                self.session.add(KnowledgeChunk(document_id=row.id,**chunk.model_dump()))
        self.session.flush()
        return len(docs)

    def retrieve(self, query):
        topics=topics_for(query)
        if MEDICAL.search(query) or INJECTION.search(query):
            return RetrievalRead(status='out_of_scope',notice='当前资料仅覆盖健康成年人的基础营养知识，不提供疾病诊断、治疗或药物建议。')
        if not topics:
            return RetrievalRead(status='no_results',notice='知识库暂未覆盖这个问题，无法给出可靠依据。')
        today=datetime.now(CHINA).date()
        statement=select(KnowledgeChunk,KnowledgeDocument).join(KnowledgeDocument).where(
            KnowledgeChunk.topic.in_(topics),KnowledgeDocument.status.in_(['active','conflict']),
            KnowledgeDocument.reviewed_on<=today,KnowledgeDocument.review_due>=today,KnowledgeDocument.license.in_(LICENSES))
        if self.session.get_bind().dialect.name=='postgresql':
            # Reviewed ASCII topic tokens supply Chinese synonym expansion; PostgreSQL GIN indexes them.
            vector=func.to_tsvector(literal_column("'simple'::regconfig"),KnowledgeChunk.search_terms)
            statement=statement.where(vector.op('@@')(func.to_tsquery('simple',' | '.join(topics))))
        rows=[row for row in self.session.execute(statement.order_by(KnowledgeChunk.id)).all()
              if not INJECTION.search(row[0].content+' '+row[1].title+' '+row[1].scope)]
        if not rows:
            return RetrievalRead(status='no_results',notice='没有找到仍在复核期限内、许可明确的相关资料。')
        claims={}
        for chunk,doc in rows:
            if doc.status=='conflict':
                return RetrievalRead(status='conflict',notice='相关资料存在未完成核对的冲突，暂不生成专业结论。')
            if chunk.claim_key in claims and claims[chunk.claim_key]!=chunk.content:
                return RetrievalRead(status='conflict',notice='相关资料的同一主张存在冲突，需要人工核对。')
            claims[chunk.claim_key]=chunk.content
        # Prefer direct topic, then product rule + scientific basis, with a short evidence budget.
        personal=bool(re.search('我|今天|目标|应该|需要|达标|够',query))
        exercise=bool(re.search('力量训练|增肌|健身|运动',query))
        rows.sort(key=lambda row:(topics.index(row[0].topic),
            0 if (row[0].kind=='product_rule')==personal else 1,
            0 if (row[1].license=='CC-BY-4.0')==exercise else 1,row[0].id))
        evidence=[]
        for chunk,doc in rows[:4]:
            evidence.append(KnowledgeEvidence(evidence_id=chunk.evidence_key,topic=chunk.topic,kind=chunk.kind,
                text=chunk.content,location=chunk.location,**{k:getattr(doc,k) for k in (
                    'title','institution','published','version','source_url','license','license_url','attribution','scope','reviewed_on')}))
        return RetrievalRead(status='found',evidence=evidence,notice='仅使用已核验中文摘要；资料的一般建议与 App 默认规则分开显示。')


def build_answer(retrieval, query, profile, targets, summary, day_type):
    answer=KnowledgeAnswer(**retrieval.model_dump(),conclusion=retrieval.notice,goal=profile['goal'],day_type=day_type,calculation_version=targets.calculation_version)
    if getattr(targets,'extra_carbohydrate_g',0):
        answer.notice+=f' 当前目标含你确认的每日额外碳水 {targets.extra_carbohydrate_g:g}g、热量 {targets.extra_energy_kcal:g}kcal；这是个人设置，不是文献建议或v1默认公式。'
    if retrieval.status!='found':
        return answer
    # The visible reply must answer the question; source expansion is supporting detail.
    answer.conclusion='。'.join(re.split(r'[。；]',retrieval.evidence[0].text)[:2]).rstrip('。')+'。'
    goal={'fat_loss':'减脂','muscle_gain':'增肌','maintain':'维持体重'}[profile['goal']]
    personal=bool(re.search('我|今天|目标|应该|需要|达标|够',query))
    if personal and any(e.topic in ('protein','energy','cycle','progress') for e in retrieval.evidence):
        answer.facts=[KnowledgeFact(label='蛋白质目标',value=targets.protein_g,unit='g',basis=f'当前{goal}档案 · App {targets.calculation_version}'),
            KnowledgeFact(label='训练日热量目标',value=targets.training_day_target,unit='kcal',basis='现有目标服务'),
            KnowledgeFact(label='休息日热量目标',value=targets.rest_day_target,unit='kcal',basis='现有目标服务')]
        if 'protein' in topics_for(query):
            answer.conclusion=f'按当前{goal}档案，App 的蛋白质目标为 {targets.protein_g:g}g/天。'
    if 'progress' in topics_for(query) or '今天' in query:
        nutrient='protein_g' if 'protein' in topics_for(query) else 'carbohydrate_g' if 'carbs' in topics_for(query) else 'fat_g' if 'fat' in topics_for(query) else 'energy_kcal'
        label={'protein_g':'蛋白质','carbohydrate_g':'碳水','fat_g':'脂肪','energy_kcal':'热量'}[nutrient]
        unit='kcal' if nutrient=='energy_kcal' else 'g'
        actual=getattr(summary,nutrient)
        answer.facts.insert(0,KnowledgeFact(label='今日'+label,value=actual,unit=unit,basis='已保存饮食的真实汇总'))
        target=targets.protein_g if nutrient=='protein_g' else targets.fat_g if nutrient=='fat_g' else (
            (targets.training_day_target if day_type=='training' else targets.rest_day_target) if nutrient=='energy_kcal' else targets.carbs_g['training_day' if day_type=='training' else 'rest_day']) if day_type else None
        if actual is None:
            answer.conclusion=f'今天的{label}数据不完整，无法可靠判断是否达标；未知不等于零。'
        elif target is None:
            answer.conclusion=f'已记录{label} {actual:g}{unit}。今天尚未选择训练日或休息日，请对照两套目标。'
        else:
            answer.conclusion=f'已记录{label} {actual:g}{unit}，目标 {target:g}{unit}；'+(f'还差 {max(target-actual,0):g}{unit}。' if actual<target else '已达到当前 App 目标。')
        if not day_type:
            answer.notice+=' 今天类型尚未选择；不会推断。蛋白质与脂肪两套目标相同。'
        else:
            answer.notice+=f' 今天按你在本机确认的{"训练日" if day_type=="training" else "休息日"}目标比较。'
        answer.notice+=' 仅反映已记录的饮食。'
    return answer


def compose_answer(answer, plan):
    allowed={e.evidence_id:e for e in answer.evidence}
    if len(set(plan.evidence_ids))!=len(plan.evidence_ids) or any(key not in allowed for key in plan.evidence_ids):
        raise ValueError('provider references must belong to retrieved evidence')
    # Keep all relevant safety/product context; the provider only determines ordering.
    ordered=[allowed[key] for key in plan.evidence_ids]+[e for e in answer.evidence if e.evidence_id not in plan.evidence_ids]
    answer.evidence=ordered
    answer.explanation=[e.text for e in ordered]
    answer.synthesis='provider'
    return answer
