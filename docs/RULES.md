# Nutrition rules v1

Audience: healthy adults aged 18–100. Inputs are validated; this version does not provide medical advice.

- BMR estimate: simplified Mifflin–St Jeor resting energy equation, `10 × weight_kg + 6.25 × height_cm − 5 × age + sex_offset`; offset is +5 for male, −161 for female.
- TDEE: `BMR × activity_factor`: sedentary 1.2, light 1.375, moderate 1.55, active 1.725, very active 1.9. This is the daily average over a week; individual workout calories are not added again.
- Target calories: TDEE − 300 for fat loss, + 300 for muscle gain, unchanged for maintenance. The 300 kcal adjustment is a v1 product heuristic, not an individualized clinical prescription. `calorie_deficit = TDEE − target` (negative for a surplus).
- Protein: 1.8 g/kg for fat loss or muscle gain, 1.6 g/kg for maintenance; both sit within the 1.4–2.0 g/kg range described for most exercising adults by the ISSN.
- Fat: 0.8 g/kg. Carbohydrate: remaining calories divided by 4 after protein at 4 kcal/g and fat at 9 kcal/g. A negative carbohydrate target is rejected.
- Nutrient gap: actual minus target; a negative value indicates remaining intake.
- Allocated meal cost: package purchase price × consumed grams / package grams, using that user's latest purchase on or before the meal date. Without an eligible price, cost is `NULL`, and today's allocated total is `NULL` and marked incomplete. A recorded zero price counts as free only when explicitly flagged `is_free=true`.
- Purchase spending: sum of a user's package purchases dated today. This is separate from allocated consumed cost, so buying a package and eating part of it do not count as the same amount.
- Unknown nutrients remain `NULL` through the meal snapshot and today's totals. A total is incomplete if any meal lacks that nutrient; a gap is `NULL` when its actual total is unknown. Values explicitly supplied as zero stay zero. No vitamin or mineral values are inferred.
- Check-in: no calorie intake is `normal`; within ±10% of calorie target and at least 90% of protein target is `compliant`; otherwise `failed`. Explicit cheat or post-cheat flags take precedence. The function exists but no check-in API is exposed yet.

Decimal arithmetic and half-up rounding to 0.01 are used. Target responses include `calculation_version: v1`. Age is an explicit input, so repeating identical inputs produces identical results. The API uses China local date (Asia/Shanghai) for today's summary.

For `n_train` integer training days per week (0–7), set `n_rest = 7 − n_train` and `base_target` to the goal-adjusted daily calorie target above. When `0 < n_train < 7`, `training_bonus = min(base_target × 0.05, 150)`, `training_day_target = base_target + training_bonus`, and `rest_day_target = base_target − training_bonus × n_train / n_rest`. When `n_train` is 0 or 7, both day targets equal `base_target`. The weekly calorie total is `7 × base_target` within cent rounding. Protein and fat targets are the same on both day types; carbohydrates are `(day_target_kcal − protein_g × 4 − fat_g × 9) / 4`. If either day target cannot cover protein plus fat energy, calculation fails with a clear error instead of generating negative carbohydrates. All target calculations retain `calculation_version = "v1"`. The target API returns `carbs_g.training_day` and `carbs_g.rest_day` alongside scalar day calorie targets.

The daily summary has no day type input in this phase. It reports actual intake and cost only, without selecting a training/rest target, calculating target gaps, or judging compliance. `training_plans` remains in the data model for a later phase; no training schedule write API or stored `n_train` is added here.

Sources: [Mifflin et al., 1990](https://pubmed.ncbi.nlm.nih.gov/2305711/); [ISSN position stand on protein and exercise](https://pmc.ncbi.nlm.nih.gov/articles/PMC5477153/). Activity multipliers, the calorie adjustment, fat rule and check-in thresholds are explicit v1 heuristics requiring later product validation.
