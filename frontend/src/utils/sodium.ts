export function sodiumProgress(intake: number | null | undefined, target: number | null | undefined) {
  if (intake == null || target == null || target <= 0) return null
  const percent = Math.round(intake / target * 1000) / 10
  return { percent, width: Math.min(100, Math.max(0, percent)) }
}
