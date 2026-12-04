import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import type { AgentItem, AgentMessage, AgentRead, FoodOption, ItemEdit, NavigationCard, OCRDraft, UserFoodRead, CarbohydrateConfigure } from '../../types/api'
import { localDate } from '../api/nutrition'
import { agentApi, messageId } from '../api/agent'
import { planningApi } from '../api/planning'
import type {PlanningInput,PreferencePreview,CombinationPreview,CombinationRead} from '../../types/api'
import { navigationDestination } from '../api/navigation'
import { mergeCapture } from '../utils/capture'
import { friendlyError } from '../utils/errors'
import { useSessionStore } from './session'

export const useAgentStore = defineStore('agent', () => {
  const session = useSessionStore()
  const text = ref(''), busy = ref(false), error = ref(''), loadingText = ref(''), sheetOpen = ref(false)
  const messages = ref<Array<{role:'user'|'shaki';text:string;action?:string}>>([])
  const result = ref<AgentRead|null>(null), amounts = ref<Record<number,string>>({}), queries = ref<Record<number,string>>({})
  const captureDraft=ref<OCRDraft|null>(null),captureFood=ref<FoodOption|null>(null)
  const captureKey=()=>`nutrition-food-capture-${session.userId}`
  const priceOpen=ref<Record<number,boolean>>({})
  const alternatives = ref<Record<number,FoodOption[]>>({}), expanded = ref<Record<number,boolean>>({})
  const acceptEstimated = ref(false), changes = ref(0), scrollVersion = ref(0)
  const retryDraft=ref<AgentMessage|null>(null)
  const planningSource=ref('')
  const planningEditOpen=ref(false)
  const carbQuantity=ref(''),carbAccept=ref(false),carbMeal=ref<CarbohydrateConfigure['meal_type']>('dinner')
  let carbRetry:{signature:string;data:CarbohydrateConfigure}|null=null
  const sourceKey=()=>`nutrition-agent-planning-source-${session.userId}`
  const draftKey=()=>`nutrition-agent-message-${session.userId}-${encodeURIComponent(session.baseUrl)}`
  let identity = '', navigating = false
  const pending = computed(() => !!result.value?.action_id && !['COMPLETED','CANCELLED','FAILED'].includes(result.value.state))
  const mealPending = computed(() => pending.value && result.value?.operation !== 'navigate')
  const carbConfirmed=computed(()=>!result.value?.carbohydrate||(result.value.state==='READY_TO_COMMIT'&&result.value.carbohydrate.scope==='daily'&&result.value.carbohydrate.n_train===session.nTrain&&carbQuantity.value.trim()!==''&&Number(carbQuantity.value)===result.value.carbohydrate.quantity_g&&carbAccept.value&&result.value.carbohydrate.accept_extra_calories))
  const canConfirm = computed(() => mealPending.value && carbConfirmed.value && (!result.value?.planning||(['ready','partial'].includes(result.value.planning.status)&&!!result.value.items?.length)) && (result.value?.items || []).every(i => i.selected && (result.value?.operation==='price'?!!i.price:i.amount!=null) && (!(i.recent_candidates || []).length || i.meal_id)))
  const hasEstimate = computed(() => !!result.value?.items?.some(i => i.estimated || i.confirmation_required))
  const key = () => `nutrition-agent-action-${session.userId}`
  const contextKey = () => `nutrition-agent-navigation-${session.userId}`
  const currentIdentity = () => { session.restore(); return `${session.userId}|${session.baseUrl}|${session.token}` }
  const stateLabels: Record<string,string> = { NEEDS_CARBOHYDRATE_DETAILS:'选择碳水调整方式',NEEDS_FOOD_CONFIRMATION:'选择真实食品',NEEDS_PORTION_CONFIRMATION:'核对份量',READY_TO_COMMIT:'待你确认',READY_TO_NAVIGATE:'选择操作入口',COMPLETED:'真实结果',CANCELLED:'已取消',FAILED:'请求失败' }
  const stateLabel = computed(() => stateLabels[result.value?.state || ''] || '')

  function expirePending() {
    const action=result.value
    if(!pending.value||!action)return false
    if(action.date===localDate()&&(!action.expires_at||Date.parse(action.expires_at)>Date.now()))return false
    result.value=null;uni.removeStorageSync(key())
    if(retryDraft.value?.message_id===action.action_id||retryDraft.value?.context_action_id===action.action_id){retryDraft.value=null;uni.removeStorageSync(draftKey())}
    error.value='上次确认卡片已过期，未保存。可以直接发送新消息，重新生成预览。'
    scrollVersion.value++
    return true
  }

  function apply(response: AgentRead) {
    const keepPending=response.state==='FAILED'&&pending.value
    if(!keepPending)result.value = response
    error.value = response.state === 'FAILED' ? response.reply : ''
    if(!keepPending){
      planningEditOpen.value=false
      carbQuantity.value=response.carbohydrate?.quantity_g==null?'':String(response.carbohydrate.quantity_g)
      carbAccept.value=!!response.carbohydrate?.accept_extra_calories;carbMeal.value=response.carbohydrate?.meal_type||'dinner'
      acceptEstimated.value = false; alternatives.value = {}; expanded.value = {}
      amounts.value = Object.fromEntries((response.items||[]).map(i => [i.index,i.amount == null ? '' : String(i.amount)]))
      if (response.action_id) uni.setStorageSync(key(),response.action_id)
      else uni.removeStorageSync(key())
    }
    // Revisions are updates to the same Action message, not new chat turns.
    const action=String(response.action_id||response.request_id)
    const existing=messages.value.find(m=>m.role==='shaki'&&m.action===action)
    if(existing){existing.text=response.reply;messages.value.splice(messages.value.indexOf(existing),1);messages.value.push(existing)}
    else messages.value.push({role:'shaki',text:response.reply,action})
    for(const item of response.items||[])if(item.price_draft)priceOpen.value[item.index]=true
    messages.value = messages.value.slice(-30); scrollVersion.value++
    expirePending()
  }
  async function request(label:string, operation:()=>Promise<AgentRead>) {
    if (busy.value) return false
    const owner = identity
    busy.value=true; error.value=''; loadingText.value=label
    try {
      const response=await operation()
      if (owner !== currentIdentity()) { error.value='当前资料或连接已变化，请重新打开助手。'; return false }
      apply(response); return response.state !== 'FAILED'
    } catch(cause) { error.value=friendlyError(cause,'Shaki 请求失败，请重试'); return false }
    finally { busy.value=false }
  }
  async function restore(force=false) {
    const next=currentIdentity()
    if (identity !== next) { identity=next; result.value=null;messages.value=[];text.value='';error.value='';alternatives.value={};acceptEstimated.value=false;retryDraft.value=null }
    else if (!force) return
    const draft=uni.getStorageSync(captureKey());captureDraft.value=draft?.draft||null;captureFood.value=draft?.food||null
    planningSource.value=String(uni.getStorageSync(sourceKey())||'')
    const saved=uni.getStorageSync(key())
    if(saved && session.userId) await request('正在恢复上次的操作卡片…',()=>agentApi.get(String(saved),session.userId))
    const failed=uni.getStorageSync(draftKey()) as AgentMessage|undefined
    if(failed?.user_id===session.userId&&typeof failed.text==='string'&&failed.text.length<=500&&typeof failed.message_id==='string'&&/^[0-9a-f-]{36}$/.test(failed.message_id)){
      retryDraft.value=failed;text.value=failed.text
      error.value='上次未完成的消息已恢复，点击发送重试；不会自动执行。'
    }
  }
  async function send(content=text.value) {
    await restore()
    content=content.trim()
    if(!content || busy.value) return
    expirePending()
    if(!session.userId){error.value='请先在「我的」建立身体资料。';return}
    const saveCombination=!!result.value?.planning&&/保存.*(?:搭配|早餐|午餐|晚餐|加餐)/.test(content)
    const planAdjustment=!!result.value?.planning&&pending.value&&/预算|便宜|控制.*元|重新.*搭配/.test(content)
    const priceMessage=pending.value&&(/元|补.*(?:价格|钱)/.test(content))&&!/安排|搭配|配餐|计划|预算/.test(content)
    const carbMessage=pending.value&&!!result.value?.carbohydrate
    const portionReply=/^(\d+(?:\.\d{1,2})?)\s*(g|克|ml|毫升)$/i.exec(content)
    const unresolved=(result.value?.items||[]).filter(item=>item.selected&&(item.amount==null||item.confirmation_required))
    if(pending.value&&result.value?.operation==='create'&&result.value.state==='NEEDS_PORTION_CONFIRMATION'&&portionReply&&unresolved.length===1){
      const item=unresolved[0],unit=/^(ml|毫升)$/i.test(portionReply[2])?'ml':'g'
      if(unit!==item.unit){error.value=`这款食品按${item.unit}标注，重量与容量不能直接换算。`;return}
      if(await edit([{index:item.index,amount:Number(portionReply[1]),unit}]))text.value=''
      return
    }
    if(pending.value&&!priceMessage&&!saveCombination&&!planAdjustment&&!carbMessage){error.value='请先确认或取消当前卡片，再发送新操作。';scrollVersion.value++;return}
    if(saveCombination&&result.value?.action_id){planningSource.value=result.value.action_id;uni.setStorageSync(sourceKey(),planningSource.value)}
    const date=localDate(),selected=uni.getStorageSync(`nutrition-day-type-${session.userId}-${date}`)
    const currentDay=selected==='training'||selected==='rest'?selected:null
    const contextId=priceMessage||saveCombination||planAdjustment||carbMessage?result.value?.action_id:null
    const same=retryDraft.value?.text===content&&retryDraft.value.n_train===session.nTrain&&retryDraft.value.context_action_id===contextId&&retryDraft.value.day_type===currentDay&&retryDraft.value.day_date===(currentDay?date:null)
    const payload:AgentMessage=same?retryDraft.value!:{user_id:session.userId,text:content,n_train:session.nTrain,message_id:messageId(),context_action_id:contextId,day_type:selected==='training'||selected==='rest'?selected:null,day_date:selected==='training'||selected==='rest'?date:null}
    if(!messages.value.some(m=>m.role==='user'&&m.action===payload.message_id))messages.value.push({role:'user',text:content,action:payload.message_id})
    text.value='';scrollVersion.value++
    retryDraft.value=payload;uni.setStorageSync(draftKey(),payload)
    const owner=identity,key=draftKey()
    const succeeded=await request('正在理解、检索并核对真实数据…',()=>agentApi.message(payload))
    if(owner!==identity)return
    if(succeeded){retryDraft.value=null;uni.removeStorageSync(key)}else text.value=content
  }
  function edit(items:ItemEdit[]) {
    if(expirePending())return
    const action=result.value
    if(!action?.action_id || !action.revision)return
    return request('正在重新计算真实预览…',()=>agentApi.edit(action.action_id!,{user_id:session.userId,revision:action.revision!,items}))
  }
  async function configureCarbohydrate(scope:'daily'|'meal',chooseOnly=false){
    if(busy.value||expirePending())return
    const action=result.value;if(!action?.action_id||!action.revision||!action.carbohydrate)return
    const raw=chooseOnly?'':carbQuantity.value.trim(),quantity=raw===''?null:Number(raw)
    if(quantity!=null&&(!Number.isFinite(quantity)||quantity<0||quantity>500||!/^\d+(\.\d{1,2})?$/.test(raw)||(scope==='meal'&&quantity===0))){error.value='请输入有效碳水克数，最多500g、最多两位小数；单餐需大于0g。';return}
    const values={user_id:session.userId,revision:action.revision,scope,quantity_g:quantity,accept_extra_calories:chooseOnly?false:carbAccept.value,meal_type:carbMeal.value}
    const signature=action.action_id+'|'+JSON.stringify(values)
    const data=carbRetry?.signature===signature?carbRetry.data:{...values,message_id:messageId()}
    carbRetry={signature,data}
    if(await request('正在核对真实目标和食材，尚未保存…',()=>agentApi.carbohydrate(action.action_id!,data)))carbRetry=null
  }
  const selectFood=(item:AgentItem,food:FoodOption)=>edit([{index:item.index,food:{kind:food.kind,id:food.id}}])
  function changeAmount(item:AgentItem) {
    const amount=Number(amounts.value[item.index])
    if(!Number.isFinite(amount)||amount<0.01||amount>10000||!item.unit){error.value='请输入 0.01 到 10000 之间的实际食用量。';return}
    return edit([{index:item.index,amount,unit:item.unit}])
  }
  async function searchOther(item:AgentItem) {
    const q=(queries.value[item.index]||'').trim();if(!q||busy.value)return
    const owner=identity;busy.value=true;loadingText.value='正在搜索公共与个人食品…';error.value=''
    try { let foods=await agentApi.search(session.userId,q);if(owner!==currentIdentity())return;if(result.value?.operation==='preference'||result.value?.planning)foods=foods.filter(food=>food.kind==='personal');alternatives.value[item.index]=foods;if(!foods.length)error.value='没找到食品，请换名称或手动新增。' }
    catch(cause){error.value=friendlyError(cause,'食品搜索失败')}finally{busy.value=false}
  }
  async function confirm() {
    if(expirePending())return
    const action=result.value;if(!action?.action_id||!action.revision||!canConfirm.value)return
    if(hasEstimate.value&&!acceptEstimated.value){error.value='请明确接受估算份量，或填写实际食用量。';return}
    if(await request('正在保存并刷新今日数据…',()=>agentApi.confirm(action.action_id!,{user_id:session.userId,revision:action.revision!,accept_estimated:acceptEstimated.value})))changes.value++
  }
  async function cancel() {
    if(result.value?.action_id) await request('正在取消卡片…',()=>agentApi.cancel(result.value!.action_id!,session.userId))
  }
  async function navigate(index:number) {
    if(busy.value||navigating)return
    const action=result.value, card=action?.navigation?.[index]
    if(!action?.action_id||!action.revision||!card)return
    navigating=true
    try {
      const destination=navigationDestination(card)
      if(action.state==='CANCELLED'){error.value='此入口已取消，请重新发送。';return}
      if(action.operation==='navigate'&&action.state!=='COMPLETED'&&!await request('正在准备编辑入口，尚未保存业务数据…',()=>agentApi.confirm(action.action_id!,{user_id:session.userId,revision:action.revision!,accept_estimated:false})))return
      uni.setStorageSync(contextKey(),{userId:session.userId,actionId:action.action_id,index})
      sheetOpen.value=false
      await new Promise<void>((resolve,reject)=>{
        const options={url:destination.url,success:()=>resolve(),fail:()=>reject(new Error('页面打开失败，请重试入口卡片'))}
        destination.tab?uni.switchTab(options):uni.navigateTo(options)
      })
    }catch(cause){error.value=friendlyError(cause,'无法打开操作页面')}
    finally{navigating=false}
  }
  async function navigationContext():Promise<{id:string;card:NavigationCard}|null> {
    await restore()
    const saved=uni.getStorageSync(contextKey()) as {userId?:number;actionId?:string;index?:number}|undefined
    if(!saved||saved.userId!==session.userId||!saved.actionId||!Number.isInteger(saved.index)||saved.index! < 0)return null
    // Reload authoritative server data, rather than trusting prefill fields in device storage.
    const response=await agentApi.get(saved.actionId,session.userId)
    const card=response.navigation?.[saved.index!];if(!card)return null
    if(!((response.operation==='navigate'&&response.state==='COMPLETED')||(response.operation==='create'&&card.target==='pantry_new'&&!['COMPLETED','CANCELLED','FAILED'].includes(response.state))))return null
    navigationDestination(card)
    return {id:`${saved.actionId}:${saved.index}`,card}
  }
  function clearNavigation(){uni.removeStorageSync(contextKey())}
  async function foodSaved(food:UserFoodRead){
    try{const context=await navigationContext()
      if(result.value?.operation==='create'&&mealPending.value&&context?.card.target==='pantry_new'){
        const item=result.value.items?.find(item=>item.query===context.card.food_name&&!item.selected)
        if(item)await edit([{index:item.index,food:{kind:'personal',id:food.id}}])
      }
    }catch(cause){error.value=friendlyError(cause,'食品已经保存，但饮食预览恢复失败，请返回助手重新选择。')}
  }
  function reviewCapture(draft:OCRDraft){captureDraft.value=mergeCapture(captureDraft.value,draft);captureFood.value=null;uni.setStorageSync(captureKey(),{draft:captureDraft.value,food:null});scrollVersion.value++}
  function selectCapture(food:FoodOption){captureFood.value=food;captureDraft.value=null;uni.setStorageSync(captureKey(),{draft:null,food});openCaptureForm()}
  function clearCapture(){captureDraft.value=null;captureFood.value=null;uni.removeStorageSync(captureKey())}
  function openCaptureForm(){const index=result.value?.navigation?.findIndex(c=>c.target==='pantry_new')??-1;if(index>=0){void navigate(index);return}sheetOpen.value=false;uni.navigateTo({url:'/pages/pantry/index',fail:()=>{error.value='核对表单打开失败，请重试。'}})}
  async function open(content=''){sheetOpen.value=true;await restore();if(content)text.value=content}
  async function regenerate(options:PlanningInput){if(expirePending())return;const action=result.value;if(!action?.action_id||!action.revision)return;return request('正在根据真实食材重新搭配…',()=>planningApi.regenerate(action.action_id!,{user_id:session.userId,revision:action.revision!,options}))}
  async function previewPreferences(data:PreferencePreview){await restore();if(pending.value){error.value='请先确认或取消当前操作。';return false}return request('正在准备饮食偏好确认…',()=>planningApi.preferencePreview(data))}
  async function previewCombination(data:CombinationPreview){await restore();if(data.source_action_id){planningSource.value=data.source_action_id;uni.setStorageSync(sourceKey(),data.source_action_id)}else if(pending.value){error.value='请先确认或取消当前操作。';return false}return request('正在准备常用搭配确认…',()=>planningApi.combinationPreview(data))}
  async function returnToPlan(){if(pending.value){error.value='请先确认或取消模板操作。';return}if(planningSource.value){await request('正在恢复原配餐预览…',()=>agentApi.get(planningSource.value,session.userId));uni.removeStorageSync(sourceKey());planningSource.value=''}}
  async function useCombination(combo:CombinationRead){await restore();if(pending.value){error.value='请先确认或取消当前操作。';return}const date=localDate(),day=uni.getStorageSync(`nutrition-day-type-${session.userId}-${date}`);return request('正在重新读取搭配食品与当前价格…',()=>planningApi.suggest({user_id:session.userId,message_id:messageId(),n_train:session.nTrain,day_type:day==='training'||day==='rest'?day:null,day_date:day==='training'||day==='rest'?date:null,scope:'meal',meal_type:combo.meal_type,combination_id:combo.id}))}
  function openPlanning(){sheetOpen.value=false;uni.navigateTo({url:'/pages/planning/index',fail:()=>{error.value='偏好页面打开失败，请重试。'}})}
  return {text,busy,error,loadingText,sheetOpen,messages,result,amounts,queries,alternatives,expanded,priceOpen,captureDraft,captureFood,reviewCapture,selectCapture,clearCapture,openCaptureForm,
    acceptEstimated,changes,scrollVersion,pending,mealPending,canConfirm,hasEstimate,stateLabel,
    planningSource,planningEditOpen,regenerate,previewPreferences,previewCombination,returnToPlan,useCombination,openPlanning,
    carbQuantity,carbAccept,carbMeal,configureCarbohydrate,
    retryDraft,restore,send,edit,selectFood,changeAmount,searchOther,confirm,cancel,navigate,navigationContext,clearNavigation,foodSaved,open}
})
