// Display-only comparisons of API values; nutrition targets remain server-owned.
export function displayAmount(value:number|null|undefined) {
  if(value==null)return '未知'
  const rounded=Math.round(value*10)/10
  return String(value!==0&&rounded===0?value:rounded)
}

export function targetProgress(actual:number|null|undefined,target:number) {
  const known=actual!=null&&Number.isFinite(actual)&&actual>=0&&Number.isFinite(target)&&target>=0
  const difference=known?Math.round((target-actual!)*100)/100:null
  const percent=known&&target>0?Math.round(actual!/target*1000)/10:null
  return {difference,percent,width:percent==null?null:Math.max(0,Math.min(100,percent)),exceeded:difference!=null&&difference<0}
}

export function goalDifference(goal:'fat_loss'|'muscle_gain'|'maintain'|null|undefined,difference:number|null) {
  if(difference!=null&&difference<0)return {label:'超过目标',value:Math.abs(difference)}
  const label=goal==='fat_loss'?'目标热量缺口':goal==='muscle_gain'?'距增肌目标':'距离目标'
  return {label:difference===0?'热量已达目标':label,value:difference}
}
