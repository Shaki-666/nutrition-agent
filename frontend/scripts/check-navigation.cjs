const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const ts=require('typescript');
const source=fs.readFileSync(path.join(__dirname,'../src/api/navigation.ts'),'utf8');
const compiled=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS}}).outputText;
const exportsObject={};vm.runInNewContext(compiled,{exports:exportsObject});
const route=exportsObject.navigationDestination;
assert.equal(route({target:'pantry_new',food_name:'蛋白粉'}).url,'/pages/pantry/index');
assert.equal(route({target:'profile',height_cm:175}).tab,true);
assert.equal(route({target:'settings',n_train:0}).tab,true);
assert.equal(route({target:'pantry_edit',food_id:44,price_cny:0}).url,'/pages/pantry/index');
assert.equal(route({target:'stats',url:'https://example.com'}).url,'/pages/stats/index');
for(const card of [{target:'https://example.com'},{target:'../database'},
    {target:'pantry_edit',food_id:-1},{target:'pantry_edit',price_cny:NaN},
    {target:'profile',height_cm:Infinity},{target:'profile',weight_kg:-1},
    {target:'settings',n_train:8},{target:'settings',n_train:2.5},
    {target:'pantry_new',food_name:' '.repeat(2)}])assert.throws(()=>route(card));
console.log('Navigation whitelist: 5 valid routes/prefills and 9 invalid parameter cases passed.');
