import type { OCRDraft, ExternalProductDraft } from '../../types/api'

export function externalProductToCapture(product:ExternalProductDraft):OCRDraft {
  return {provider:'openfoodfacts',kind:'nutrition',quality:'partial',name:product.name,brand:product.brand,
    barcode:product.barcode,net_content:product.net_content,net_content_unit:product.net_content_unit,
    specification:product.specification,source_label:product.source,source_license:product.source_license,
    source_reference:product.source_reference,
    text:`商品资料来源：${product.source}\n许可：${product.source_license}\n${product.source_reference}\n查询时间：${product.retrieved_at||'未知'}\n规格原文：${product.specification||'未知'}`,
    nutrients:{energy_kcal:null,protein_g:null,carbohydrate_g:null,fat_g:null,fiber_g:null,sodium_mg:null},
    label_basis:null,ingredients:null,confirmation_required:true,
    warnings:['外部社区商品资料仅为草稿，请核对名称、品牌与包装规格。','营养和配料请拍标签补充；未知字段不会按0处理。']}
}

// Separate package photos add evidence; an ingredients photo cannot erase nutrition.
export function mergeCapture(previous: OCRDraft | null, next: OCRDraft): OCRDraft {
  if (!previous) return next
  if (next.provider==='openfoodfacts') return next // An explicit new product import never reuses another food's nutrition.
  if (next.kind === 'nutrition' && next.label_basis) return { ...next, name:next.name||previous.name,brand:next.brand||previous.brand,net_content:next.net_content??previous.net_content,net_content_unit:next.net_content_unit??previous.net_content_unit,source_label:previous.source_label||next.source_label,source_license:previous.source_license||next.source_license,source_reference:previous.source_reference||next.source_reference,specification:previous.specification||next.specification, ingredients: next.ingredients || previous.ingredients, barcode: next.barcode || previous.barcode, barcode_format: next.barcode_format || previous.barcode_format, text: [previous.text, next.text].filter(Boolean).join('\n').slice(0,12000), warnings: [...new Set([...(previous.warnings || []), ...(next.warnings || [])])] }
  if (next.kind === 'nutrition') return { ...previous, warnings: [...new Set([...(previous.warnings || []), ...(next.warnings || [])])] }
  return {
    ...previous,
    ...(next.kind === 'ingredients' ? (next.ingredients?{ ingredients: next.ingredients }:{}) : (next.barcode?{ barcode: next.barcode,barcode_format:next.barcode_format }:{})),
    text: [previous.text, next.text].filter(Boolean).join('\n').slice(0,12000),
    warnings: [...new Set([...(previous.warnings || []), ...(next.warnings || [])])],
  }
}
