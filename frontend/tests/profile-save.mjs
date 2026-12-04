import assert from 'node:assert/strict'
import fs from 'node:fs'
import ts from 'typescript'

const read=relative=>fs.readFileSync(new URL(relative,import.meta.url),'utf8')
const compile=source=>ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText
const client={};new Function('exports','require',compile(read('../src/api/client.ts')))(client,()=>({apiBaseUrl:()=>''}))
const errors={};new Function('exports','require',compile(read('../src/utils/errors.ts')))(errors,()=>client)
const source=read('../src/pages/profile/index.vue').match(/<script setup lang="ts">([\s\S]*?)<\/script>/)[1]
const stored=new Map(),toasts=[],calls=[],session={userId:0,nTrain:3,token:'',save(){stored.set('nutrition-api-token',this.token)},useProfile(p,n){this.userId=p.id;this.profile=p;this.nTrain=n}}
globalThis.uni={getStorageSync:key=>stored.get(key),showToast:options=>toasts.push(options),switchTab:()=>{},showTabBar:()=>{},pageScrollTo:()=>{}}
const api={targets:async body=>{calls.push('targets');return {calculation_version:'v1'}},createUser:async body=>{calls.push('create');return {...body,id:987}},updateUser:async()=>{calls.push('update');throw new Error('Unexpected update')}}
const modules={vue:{ref:value=>({value}),computed:fn=>({get value(){return fn()}}),reactive:value=>value},'@dcloudio/uni-app':{onShow:()=>{}},'../../api/nutrition':{api},'../../stores/session':{useSessionStore:()=>session},'../../stores/agent':{useAgentStore:()=>({clearNavigation(){}})},'../../utils/errors':errors,'../../api/client':client}
const page=new Function('exports','require',compile(source)+';return {form,trainingDays,save,saveError,saving,showAdvanced,nextStep,previousStep,step};')({},name=>modules[name]||{})
await page.save()
assert.match(page.saveError.value,/健身目标|减脂/)
assert.equal(toasts.at(-1).title,page.saveError.value)
assert.equal(calls.length,0)
Object.assign(page.form,{sex:'male',goal:'maintain',activity:'moderate',age:'17',height:'175',weight:'70',bodyFat:''})
await page.save();assert.match(page.saveError.value,/18–100/)
page.form.age='28'
page.nextStep();assert.equal(page.step.value,2)
page.nextStep();assert.equal(page.step.value,3)
page.nextStep();assert.equal(page.step.value,4)
page.previousStep();assert.equal(page.step.value,3)
page.nextStep();assert.equal(page.step.value,4)
stored.delete('nutrition-api-token');await page.save();assert.match(page.saveError.value,/Token/);assert.equal(page.showAdvanced.value,true);assert.equal(calls.length,0)
stored.set('nutrition-api-token','synthetic-test-token')
for(const [status,expected] of [[401,/Token/],[0,/服务不可用/]]){
  api.targets=async()=>{throw new client.ApiError(status,'Synthetic failure')}
  await page.save();assert.match(page.saveError.value,expected);assert.equal(page.saving.value,false);assert.equal(page.form.weight,'70')
}
let release
api.targets=body=>{calls.push('targets');return new Promise(resolve=>{release=resolve})}
const saving=page.save()
await page.save()
assert.deepEqual(calls,['targets'])
assert.equal(page.saving.value,true)
release({calculation_version:'v1'})
await saving
assert.deepEqual(calls,['targets','create'])
assert.equal(session.userId,987)
assert.equal(page.saveError.value,'')
assert.equal(page.saving.value,false)
assert.equal(toasts.at(-1).icon,'success')
console.log('Profile save checks passed: visible validation, missing token, auth/network errors, preserved inputs, successful create and duplicate-click guard.')
