import assert from 'node:assert/strict'
import fs from 'node:fs'
import ts from 'typescript'
const source=fs.readFileSync(new URL('../src/utils/targetProgress.ts',import.meta.url),'utf8')
const compiled=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText
const exports={};new Function('exports',compiled)(exports)
const {targetProgress,goalDifference,displayAmount}=exports
assert.equal(displayAmount(null),'未知')
assert.equal(displayAmount(0),'0')
assert.equal(displayAmount(0.01),'0.01')
assert.equal(displayAmount(1168.34),'1168.3')
assert.deepEqual(targetProgress(735,2370),{difference:1635,percent:31,width:31,exceeded:false})
assert.deepEqual(targetProgress(null,2170),{difference:null,percent:null,width:null,exceeded:false})
assert.equal(targetProgress(undefined,2170).width,null)
assert.equal(targetProgress(0,2170).percent,0)
assert.equal(targetProgress(0,0).percent,null)
assert.equal(targetProgress(100,0).exceeded,true)
assert.deepEqual(targetProgress(3000,2170),{difference:-830,percent:138.2,width:100,exceeded:true})
assert.equal(targetProgress(1200,2170).difference,970)
assert.deepEqual(goalDifference('fat_loss',970),{label:'目标热量缺口',value:970})
assert.deepEqual(goalDifference('muscle_gain',300),{label:'距增肌目标',value:300})
assert.deepEqual(goalDifference('maintain',500),{label:'距离目标',value:500})
assert.deepEqual(goalDifference('muscle_gain',-300),{label:'超过目标',value:300})
assert.equal(goalDifference('fat_loss',null).value,null)
assert.equal(goalDifference('maintain',0).label,'热量已达目标')
for(const invalid of [NaN,Infinity,-1])assert.equal(targetProgress(invalid,2170).difference,null)
console.log('Target progress checks passed: real ratios, unknown vs zero, overflow, all goals, zero denominator')
