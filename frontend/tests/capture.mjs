import assert from 'node:assert/strict'
import fs from 'node:fs'
import ts from 'typescript'

const source=fs.readFileSync(new URL('../src/utils/capture.ts',import.meta.url),'utf8')
const compiled=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText
const exports={};new Function('exports',compiled)(exports)
const {mergeCapture}=exports
const nutrition={kind:'nutrition',label_basis:'per_100ml',text:'每100ml 能量250kJ',nutrients:{energy_kcal:59.75,protein_g:null},warnings:['核对标签']}
const ingredients={kind:'ingredients',text:'配料：水、牛奶、白砂糖',ingredients:'水、牛奶、白砂糖',warnings:['核对配料']}
const barcode={kind:'barcode',text:'5901234123457',barcode:'5901234123457',barcode_format:'EAN13',warnings:[]}
for(const images of [[nutrition,ingredients,barcode],[ingredients,barcode,nutrition]]){
  const draft=images.reduce(mergeCapture,null)
  assert.equal(draft.nutrients.energy_kcal,59.75)
  assert.equal(draft.nutrients.protein_g,null)
  assert.equal(draft.ingredients,'水、牛奶、白砂糖')
  assert.equal(draft.barcode,'5901234123457')
  assert.equal(draft.barcode_format,'EAN13')
}
const failed=mergeCapture(nutrition,{kind:'nutrition',label_basis:null,text:'',warnings:['重拍']})
assert.equal(failed.nutrients.energy_kcal,59.75)
assert.ok(failed.warnings.includes('重拍'))
const valid=mergeCapture(nutrition,ingredients)
const incomplete=mergeCapture(valid,{kind:'ingredients',ingredients:null,text:'生产地址 NRV%',warnings:['识别不完整']})
assert.equal(incomplete.ingredients,ingredients.ingredients)
assert.equal(incomplete.nutrients.energy_kcal,59.75)
const missingBarcode=mergeCapture(mergeCapture(valid,barcode),{kind:'barcode',barcode:null,text:'',warnings:['重拍']})
assert.equal(missingBarcode.barcode,barcode.barcode)
console.log('5 capture draft scenarios passed: both photo orders, failed nutrition, failed ingredients, failed barcode; null and evidence preserved')
const external=exports.externalProductToCapture({barcode:'5901234123457',name:'合成外部牛奶',brand:'合成品牌',net_content:250,net_content_unit:'ml',source:'Open Food Facts',source_license:'ODbL 1.0',source_reference:'https://world.openfoodfacts.org/product/5901234123457'})
assert.equal(mergeCapture(valid,external).nutrients.energy_kcal,null)
const withLabel=mergeCapture(external,nutrition)
assert.equal(withLabel.name,'合成外部牛奶')
assert.equal(withLabel.net_content,250)
assert.equal(withLabel.source_license,'ODbL 1.0')
assert.equal(withLabel.nutrients.energy_kcal,59.75)
assert.equal(withLabel.nutrients.protein_g,null)
console.log('External import: name/package provenance retained; different product nutrition cleared; OCR fills actual values')
