import assert from 'node:assert/strict'
import fs from 'node:fs'
import ts from 'typescript'
const compiled=ts.transpileModule(fs.readFileSync(new URL('../src/utils/sodium.ts',import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS}}).outputText
const exports={};new Function('exports',compiled)(exports)
assert.equal(exports.sodiumProgress(null,2000),null)
assert.equal(exports.sodiumProgress(undefined,2000),null)
assert.equal(exports.sodiumProgress(60,null),null)
assert.equal(exports.sodiumProgress(60,0),null)
assert.deepEqual(exports.sodiumProgress(0,2000),{percent:0,width:0})
assert.deepEqual(exports.sodiumProgress(850,2000),{percent:42.5,width:42.5})
assert.deepEqual(exports.sodiumProgress(3000,2000),{percent:150,width:100})
console.log('Sodium display checks passed: null, zero, real ratios, missing target, excess width.')
