<script setup lang="ts">
import { ref, watch } from 'vue'
import type { OCRDraft, FoodOption, BarcodeLookupRead, ExternalProductDraft } from '../../types/api'
import { selectLabel, uploadLabel, lookupBarcode, type CaptureKind } from '../api/recognition'
import { useSessionStore } from '../stores/session'
import { friendlyError } from '../utils/errors'
import { externalProductToCapture } from '../utils/capture'
const emit=defineEmits<{review:[draft:OCRDraft];select:[food:FoodOption];manual:[]}>()
const session=useSessionStore(),busy=ref(false),error=ref(''),stage=ref(''),barcode=ref('')
const decodedFormat=ref<string|null>(null),lookup=ref<BarcodeLookupRead|null>(null),options=ref<FoodOption[]>([])
const allowExternal=ref(false)
const consentKey=()=>`nutrition-off-consent-${session.baseUrl}-${session.userId}`
watch([()=>session.userId,()=>session.baseUrl],()=>{allowExternal.value=Boolean(uni.getStorageSync(consentKey()))},{immediate:true})
function consent(event:Event){session.restore();const enabled=Boolean((event as CustomEvent<{value:boolean}>).detail.value);allowExternal.value=enabled;if(!enabled){uni.setStorageSync(consentKey(),false);return}uni.showModal({title:'查询 Open Food Facts',content:'未命中本地食品时，仅把条码数字发给 Open Food Facts。照片、身体资料和饮食记录保留在本地。返回社区资料须人工核对。',success:r=>{allowExternal.value=r.confirm;uni.setStorageSync(consentKey(),r.confirm)},fail:()=>{allowExternal.value=false;uni.setStorageSync(consentKey(),false)}})}
function importExternal(product:ExternalProductDraft){uni.showModal({title:'导入待核对商品资料',content:'将开始新的食品草稿，填入平台实际返回的名称及包装规格。营养和配料请继续拍标签，核对后再保存。',success:r=>{if(r.confirm)emit('review',externalProductToCapture(product))}})}
async function search(){
  session.restore();if(busy.value)return
  if(!/^\d{8,14}$/.test(barcode.value)){error.value='请输入完整商品条码数字';return}
  busy.value=true;error.value='';stage.value='正在按条码查询商品资料…';lookup.value=null;options.value=[]
  const uid=session.userId,code=barcode.value,origin=session.baseUrl
  try{
    allowExternal.value=Boolean(uni.getStorageSync(consentKey()))
    const result=await lookupBarcode(uid,code,decodedFormat.value,allowExternal.value)
    if(uid!==session.userId||code!==barcode.value||origin!==session.baseUrl)return
    lookup.value=result;options.value=result.candidates||[]
    if(result.status==='not_found')emit('review',{kind:'barcode',provider:'barcode-lookup',text:code,barcode:code,barcode_format:decodedFormat.value,nutrients:{},warnings:[result.message],confirmation_required:true})
  }catch(e){error.value=friendlyError(e,'条码查询失败；没有生成商品资料')}
  finally{busy.value=false}
}
async function picture(kind:CaptureKind,source:'camera'|'album'){
  if(busy.value)return
  busy.value=true;error.value='';stage.value=kind==='barcode'?'正在解码条形码数字…':'正在校正方向、区分区域并识别草稿…'
  try{
    const path=await selectLabel(source),draft=await uploadLabel(path,kind)
    if(kind==='barcode'){
      if(draft.barcode){barcode.value=draft.barcode;decodedFormat.value=draft.barcode_format||null;busy.value=false;await search()}
      else error.value=draft.warnings?.join('；')||'未识别到唯一商品条码'
    }else emit('review',draft)
  }catch(e){error.value=friendlyError(e,'识别失败，可重拍或手动填写')}
  finally{busy.value=false}
}
function pick(kind:CaptureKind){
  error.value=''
  uni.showActionSheet({itemList:['拍照（本机OCR）','选择相册图片'],success:r=>picture(kind,r.tapIndex===0?'camera':'album'),fail:()=>{error.value='已取消选择，可继续手动录入。'}})
}
function scan(){
  // #ifdef APP-PLUS
  if(busy.value)return
  busy.value=true;error.value='';stage.value='正在识别条码数字…'
  uni.scanCode({scanType:['barCode'],onlyFromCamera:false,success:r=>{busy.value=false;barcode.value=r.result;decodedFormat.value=r.scanType||null;search()},fail:()=>{busy.value=false;error.value='扫码未完成或相机权限被拒绝，可输入条码或选择条码图片。'}})
  return
  // #endif
  // #ifndef APP-PLUS
  error.value='浏览器请手动输入条码或上传条码图片。'
  // #endif
}
const statuses={hit:'命中',miss:'未命中',not_queried:'未查询',not_configured:'未开启',unavailable:'不可用'}
</script>
<template><view class="capture-tools">
  <view class="capture-grid"><button :disabled="busy" @click="scan">扫一扫条形码</button><button :disabled="busy" @click="pick('nutrition')">拍营养成分表</button><button :disabled="busy" @click="pick('ingredients')">拍配料表</button><button :disabled="busy" @click="emit('manual')">手动添加</button></view>
  <view class="capture-guide">分别拍全标签标题与正文，避免反光和边缘截断。</view>
  <label class="external-setting"><switch :checked="allowExternal" color="#8FA08C" @change="consent"/><text>本地未命中时查询 Open Food Facts</text></label>
  <view class="barcode-input"><input v-model="barcode" type="number" maxlength="14" placeholder="手动输入商品条码" @input="decodedFormat=null;lookup=null;options=[]"/><button :disabled="busy" @click="search">查询</button><button :disabled="busy" @click="picture('barcode','album')">图片</button></view>
  <view class="privacy">图片仅发送至配置的本机 FastAPI，不上传第三方，不自动保存食品。JPEG/PNG/WebP ≤5MB。</view>
  <view v-if="busy" class="loading">{{stage}}</view><view v-if="error" class="error">{{error}}</view>
  <view v-if="lookup" class="barcode-result"><view>条码 {{lookup.barcode}}<text v-if="lookup.decoded_format"> · 解码器报告 {{lookup.decoded_format}}</text></view><view>{{lookup.message}}</view><view v-if="lookup.status==='not_found'" class="muted">条码数字已取得，商品资料尚未补齐。请继续拍标签或手动填写。</view><view class="muted">{{(lookup.checks||[]).map(c=>(c.source==='personal'?'个人库':c.source==='local_public'?'本地公共库':'外部库')+'：'+statuses[c.status]).join(' · ')}}</view></view>
  <view v-for="f in options" :key="`${f.kind}-${f.id}`" class="scan-candidate"><view>{{f.name}} · {{f.kind==='personal'?'个人食材':'公共食品'}}<view class="muted">{{f.source}} · {{f.confidence==='verified'?'已核验':'估算'}}<view v-if="f.source_license">许可：{{f.source_license}}</view></view></view><button @click="emit('select',f)">{{f.kind==='personal'?'使用 / 核对':'导入核对表单'}}</button></view>
  <view v-for="(product,index) in lookup?.external_products||[]" :key="index" class="external-candidate"><view>{{product.name||'名称未知，待填写'}}</view><view class="muted">品牌 {{product.brand||'未知'}} · 规格 {{product.specification||'未知'}}</view><view class="muted">{{product.source}} · {{product.source_license}}</view><view class="muted">营养、配料和价格仍待补充</view><button @click="importExternal(product)">填入核对表单</button></view>
</view></template>
<style scoped>
.capture-tools{font-size:13px;line-height:1.6}
.capture-grid{display:grid;grid-template-columns:1fr 1fr;grid-gap:8px}
.capture-grid button{width:100%;background:var(--blush-soft);font-size:13px;margin:0;border-radius:var(--radius-sm);padding:12px 4px;line-height:1.6}
.capture-guide{margin-top:10px;color:var(--ink-soft);font-size:13px}
.barcode-input{display:flex;align-items:center;margin:12px 0}
.barcode-input input{flex:1;min-width:0;height:44px;box-sizing:border-box;line-height:24px;background:var(--canvas);padding:8px;border-radius:8px}
.barcode-input button,.scan-candidate button{font-size:13px;line-height:1.6;padding:8px;margin:0 0 0 5px;background:var(--sage-soft);flex-shrink:0}
.barcode-result{padding:12px;background:var(--coffee-soft);border-radius:12px;line-height:1.7;margin:12px 0;font-size:13px}
.barcode-result .muted{margin-top:6px}
.privacy{font-size:13px;line-height:1.6;color:var(--ink-soft)}
.error,.loading{padding:12px 0}
.scan-candidate{display:flex;align-items:center;justify-content:space-between;padding:12px 0;border-top:1px solid var(--line)}
.scan-candidate>view{min-width:0;overflow-wrap:break-word}
.external-setting{display:flex;align-items:center;margin-top:12px;font-size:13px;color:var(--ink-soft)}
.external-setting text{margin-left:8px;flex:1;min-width:0}
.external-candidate{margin-top:12px;padding:12px;border:1px solid var(--line);border-radius:12px;overflow-wrap:break-word}
.external-candidate button{margin-top:10px;background:var(--sage-soft);font-size:13px;line-height:1.6;padding:8px}
</style>
