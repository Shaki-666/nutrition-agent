// Execute the actual Pinia store, with deterministic transport and device storage substitutes.
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
const require=createRequire(new URL('../package.json',import.meta.url));
const ts=require('typescript'),pinia=require('pinia');
const source=fs.readFileSync(new URL('../src/stores/agent.ts',import.meta.url),'utf8');
const compiled=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText;
const storage=new Map();globalThis.uni={getStorageSync:k=>storage.get(k),setStorageSync:(k,v)=>storage.set(k,v),removeStorageSync:k=>storage.delete(k)};
const session={userId:1,nTrain:4,baseUrl:'http://local.test',token:'synthetic-marker',restore(){}};
const today=new Date(Date.now()+8*3600000).toISOString().slice(0,10);
const response=(extra={})=>({request_id:'00000000-0000-4000-8000-000000000001',state:'COMPLETED',states:['COMPLETED'],provider:'fake',reply:'数据库结果',date:today,items:[],...extra});
let calls=[],nextResponse=response(),restored=response(),counter=0,fail=false;
const api={get:async()=>restored,message:async payload=>{calls.push(payload);await Promise.resolve();if(fail)throw Error('network');return nextResponse},confirm:async()=>{throw Error('unexpected confirm')}};
const imports={
 'vue':require('vue'),'pinia':pinia,'../api/nutrition':{localDate:()=>today},
 '../api/agent':{agentApi:api,messageId:()=>`00000000-0000-4000-8000-${String(++counter).padStart(12,'0')}`},
 '../api/planning':{planningApi:{}},'../api/navigation':{navigationDestination:()=>{}},
 '../utils/capture':{mergeCapture:()=>{}},'../utils/errors':{friendlyError:()=> '连接失败，可重试'},
 './session':{useSessionStore:()=>session},
};
function store(){pinia.setActivePinia(pinia.createPinia());const module={exports:{}};new Function('require','module','exports',compiled)(name=>{assert.ok(name in imports,name);return imports[name]},module,module.exports);return module.exports.useAgentStore()}
function reset(){storage.clear();calls=[];nextResponse=response();fail=false}
for(const staleDate of [false,true]){
 reset();restored=response({action_id:'00000000-0000-4000-8000-000000000099',revision:1,state:'READY_TO_COMMIT',date:staleDate?'2000-01-01':today,expires_at:staleDate?'2099-01-01T00:00:00Z':'2000-01-01T00:00:00Z'});
 storage.set('nutrition-agent-action-1',restored.action_id);const agent=store();await agent.restore();assert.equal(agent.pending,false);assert.match(agent.error,/已过期/);assert.equal(storage.has('nutrition-agent-action-1'),false);await agent.send('今天吃了多少蛋白质？');assert.equal(calls.length,1);
}
reset();restored=response({action_id:'00000000-0000-4000-8000-000000000099',revision:1,state:'READY_TO_COMMIT',expires_at:'2099-01-01T00:00:00Z'});storage.set('nutrition-agent-action-1',restored.action_id);
let agent=store();await agent.send('新的记录');assert.equal(calls.length,0);assert.match(agent.error,/确认或取消/);
reset();agent=store();await agent.restore();await Promise.all([agent.send('同一条消息'),agent.send('同一条消息')]);assert.equal(calls.length,1);assert.equal(agent.messages.filter(m=>m.role==='user').length,1);
reset();agent=store();await agent.restore();fail=true;await agent.send('网络失败后重试');assert.equal(agent.text,'网络失败后重试');assert.ok(agent.retryDraft);const id=calls[0].message_id;fail=false;await agent.send();assert.equal(calls[1].message_id,id);assert.equal(agent.retryDraft,null);assert.equal(agent.messages.filter(m=>m.role==='user').length,1);
reset();agent=store();await agent.restore();nextResponse=response({state:'FAILED',error_code:'provider_schema',reply:'格式失败，输入已保留'});await agent.send('模型格式失败');assert.ok(agent.retryDraft);assert.equal(agent.text,'模型格式失败');assert.match(agent.error,/格式失败/);
reset();restored=response({action_id:'00000000-0000-4000-8000-000000000099',revision:1,state:'NEEDS_PORTION_CONFIRMATION',operation:'create',expires_at:'2099-01-01T00:00:00Z',items:[{index:0,selected:{kind:'personal',id:10},amount:null,unit:'g',confirmation_required:true}]});storage.set('nutrition-agent-action-1',restored.action_id);
const edits=[];api.edit=async(id,payload)=>{edits.push(payload);return {...restored,revision:2,state:'READY_TO_COMMIT',items:[{...restored.items[0],amount:200,confirmation_required:false}]}};
agent=store();await agent.send('200毫升');assert.equal(edits.length,0);assert.match(agent.error,/不能直接换算/);
await agent.send('200克');assert.equal(calls.length,0);assert.equal(edits.length,1);assert.deepEqual(edits[0].items,[{index:0,amount:200,unit:'g'}]);assert.equal(agent.result.revision,2);assert.equal(agent.pending,true);
restored={...restored,state:'NEEDS_FOOD_CONFIRMATION',items:[...restored.items,{index:1,selected:null,amount:null}]};edits.length=0;agent=store();await agent.send('200g');assert.equal(edits.length,0);assert.match(agent.error,/确认或取消/);
console.log('Agent store: regression cases passed, including natural portion follow-up via existing revision/edit API; no message/create/confirm call and no g/ml guess.');
