import fs from 'node:fs';import assert from 'node:assert/strict';import {createRequire} from 'node:module';
const require=createRequire(new URL('../package.json',import.meta.url)),ts=require('typescript'),pinia=require('pinia');
const read=p=>fs.readFileSync(new URL('../src/'+p,import.meta.url),'utf8');
function module(source,imports={}){const exports={};const js=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText;new Function('exports','require',js)(exports,name=>{assert.ok(name in imports,name);return imports[name]});return exports}
const storage=new Map();let model='sdk_gphone_x86';
globalThis.uni={getSystemInfoSync:()=>({model}),getStorageSync:k=>storage.get(k),setStorageSync:(k,v)=>storage.set(k,v),removeStorageSync:k=>storage.delete(k),getStorageInfoSync:()=>({keys:[...storage.keys()]})};
const runtime=(env={DEV:false})=>module(read('api/runtime.ts').replaceAll('import.meta.env','('+JSON.stringify(env)+')'));
let config=runtime();assert.equal(config.defaultApiBaseUrl(),'http://10.0.2.2:8000');
const browserURL=globalThis.URL;globalThis.URL=undefined;assert.equal(config.normalizeApiUrl('http://10.0.2.2:8000/'),'http://10.0.2.2:8000');globalThis.URL=browserURL;
for(const invalid of ['http://user:secret@host','https://host?token=x','ftp://host','http://host:99999'])assert.throws(()=>config.normalizeApiUrl(invalid));
storage.set('nutrition-api-url','http://127.0.0.1:8000');assert.equal(config.apiBaseUrl(),'http://10.0.2.2:8000');
storage.set('nutrition-api-url','http://127.0.0.1:8000');storage.set('nutrition-api-url-manual',true);assert.equal(config.apiBaseUrl(),'http://127.0.0.1:8000');
storage.clear();model='V2352A';assert.equal(config.defaultApiBaseUrl(),'http://127.0.0.1:8000');
assert.throws(()=>runtime({VITE_APP_ENV:'production'}).defaultApiBaseUrl(),/HTTPS/);
config=runtime({VITE_APP_ENV:'production',VITE_API_BASE_URL:'https://api.example.com'});assert.equal(config.defaultApiBaseUrl(),'https://api.example.com');assert.throws(()=>config.normalizeApiUrl('http://local.test'),/HTTPS/);
model='sdk_gphone_x86';config=runtime();
const client=module(read('api/client.ts'),{'./runtime':config}),errors=module(read('utils/errors.ts'),{'../api/client':client});
let failure=null,getCalls=0,release;
const profile={id:42,sex:'male',age:30,height_cm:175,current_weight_kg:70,body_fat_percentage:18,goal:'fat_loss',activity_level:'moderate'};
const api={getUser:async()=>{getCalls++;if(failure)throw failure;return profile},health:async()=>{if(failure)throw failure;return {service:'ok',database:'ok'}}};
const prefs={user_id:42,revision:1,preferences:{sodium_tracking_enabled:true,sodium_target_mg:1500}};
function store(){pinia.setActivePinia(pinia.createPinia());return module(read('stores/session.ts'),{'pinia':pinia,'../api/runtime':config,'../api/nutrition':{api},'../api/planning':{planningApi:{preferences:async()=>prefs}},'../api/client':client,'../utils/errors':errors}).useSessionStore()}
storage.clear();let session=store();assert.equal(await session.recover(),false);assert.equal(session.bootState,'new');assert.equal(getCalls,0);
for(const emptyIdentity of [0,'0','{"data":0}']){storage.set('nutrition-user-id',emptyIdentity);assert.equal(await session.recover(),false);assert.equal(session.bootState,'new');assert.equal(session.hasLocalIdentity,false)}
session.configureConnection(config.defaultApiBaseUrl(),'synthetic-token');session.useProfile(profile,4);
storage.set('nutrition-day-type-42-2026-10-13','rest');storage.set('unrelated-app-key','keep');
session=store();assert.equal(await session.recover(),true);assert.equal(session.profile.id,42);assert.equal(session.nTrain,4);assert.equal(session.preferences.preferences.sodium_target_mg,1500);assert.equal(storage.get('nutrition-day-type-42-2026-10-13'),'rest');
for(const [error,status] of [[new client.ApiError(401,'unauthorized'),'token_error'],[new client.ApiError(0,'ERR_CONNECTION_REFUSED'),'service_unavailable'],[new client.ApiError(0,'request timeout'),'network_unreachable']]){
 failure=error;assert.equal(await session.recover(true),false);assert.equal(session.connectionStatus,status);assert.equal(storage.get('nutrition-user-id'),42);assert.equal(session.profile.id,42);
}
failure=new client.ApiError(404,'missing');await session.recover(true);assert.equal(session.bootState,'missing');assert.equal(storage.get('nutrition-user-id'),42);
failure=null;assert.equal(await session.checkConnection(),true);assert.equal(await session.recover(true),true);
api.getUser=()=>new Promise(resolve=>{release=resolve});const pending=session.recover(true);session.resetDevice();release(profile);assert.equal(await pending,false);assert.equal(session.userId,0);assert.equal(session.profile,null);assert.equal(session.bootState,'new');assert.equal(storage.get('unrelated-app-key'),'keep');assert.ok([...storage.keys()].every(k=>!k.startsWith('nutrition-')));
api.getUser=async()=>profile;storage.set('nutrition-user-id','{"data":42}');storage.set('nutrition-api-token','synthetic-token');assert.equal(await session.recover(),true);assert.equal(session.userId,42);
storage.set('nutrition-user-id','corrupt');assert.equal(await session.recover(true),false);assert.equal(session.bootState,'missing');assert.equal(storage.get('nutrition-user-id'),'corrupt');
console.log('Session lifecycle passed: emulator resource-build default, USB default, legacy migration, explicit override, HTTPS guard, cache/identity recovery, scoped days, sodium prefs, 401/network/404 preservation, reset and stale-response rejection. No user-create/delete operation exists in the recovery path.');
