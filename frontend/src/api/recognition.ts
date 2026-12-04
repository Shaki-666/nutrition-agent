import type { OCRDraft, BarcodeLookupRead } from '../../types/api'
import { ApiError, apiRequest, query } from './client'
import { apiBaseUrl } from './runtime'
export type CaptureKind='nutrition'|'ingredients'|'barcode'

export const lookupBarcode=(userId:number,barcode:string,decodedFormat?:string|null,allowExternal=false)=>apiRequest<BarcodeLookupRead>(`/api/v1/recognition/barcodes/${encodeURIComponent(barcode)}${query({user_id:userId,decoded_format:decodedFormat||undefined,allow_external:allowExternal?'true':'false'})}`)

export function uploadLabel(filePath:string,kind:CaptureKind):Promise<OCRDraft>{
  const base=apiBaseUrl()
  const token=String(uni.getStorageSync('nutrition-api-token')||'')
  return new Promise((resolve,reject)=>uni.uploadFile({url:base+'/api/v1/recognition/images',filePath,name:'file',formData:{kind},header:{Authorization:'Bearer '+token},timeout:60000,
    success:r=>{try{const body=JSON.parse(r.data);if(r.statusCode>=200&&r.statusCode<300)resolve(body);else reject(new ApiError(r.statusCode,body.detail||'识别失败'))}catch{reject(new Error('识别返回格式异常，请重试'))}},fail:()=>reject(new Error('图片上传失败，请检查本地后端连接'))}))
}

export function selectLabel(source:'camera'|'album'):Promise<string>{return new Promise((resolve,reject)=>uni.chooseImage({count:1,sizeType:['compressed'],sourceType:[source],success:r=>resolve(r.tempFilePaths[0]),fail:()=>reject(new Error('未取得图片：拍摄/选择已取消或权限被拒绝，可使用相册或手动填写'))}))}
