// Generated from frontend/openapi.json. Run: python scripts/generate_openapi_types.py
// Do not edit by hand.

export interface ActionCancel {
  "user_id": number;
}

export interface ActionConfirm {
  "user_id": number;
  "revision": number;
  "accept_estimated"?: boolean;
}

export interface ActionEdit {
  "user_id": number;
  "revision": number;
  "items": Array<ItemEdit>;
}

export interface AgentItem {
  "quantity_source"?: "explicit" | "preferred" | "last";
  "portion_basis"?: "explicit" | "preferred" | "last_used" | "package" | "serving";
  "portion_snapshot"?: Record<string, unknown> | null;
  "preferred_before"?: FoodQuantity | null;
  "price_draft"?: Record<string, unknown> | null;
  "price"?: PriceInput | null;
  "price_baseline"?: Record<string, unknown> | null;
  "index": number;
  "query": string;
  "original_text": string;
  "candidates": Array<FoodOption>;
  "selected": FoodRef | null;
  "food_name": string | null;
  "quantity": number | null;
  "portion_unit": string | null;
  "amount": number | null;
  "unit": "g" | "ml" | null;
  "estimated": boolean;
  "confirmation_required": boolean;
  "message": string;
  "facts": MealFacts | null;
  "meal_id"?: number | null;
  "recorded_at"?: string | null;
  "before"?: MealRead | null;
  "recent_candidates"?: Array<MealRead>;
}

export interface AgentMessage {
  "day_type"?: "training" | "rest" | null;
  "day_date"?: string | null;
  "context_action_id"?: string | null;
  "user_id": number;
  "text": string;
  "n_train": number;
  "message_id": string;
}

export interface AgentRead {
  "carbohydrate"?: CarbohydrateCard | null;
  "knowledge"?: KnowledgeAnswer | null;
  "request_id": string;
  "provider": string;
  "state": AgentState;
  "states": Array<AgentState>;
  "reply": string;
  "action_id"?: string | null;
  "revision"?: number | null;
  "operation"?: "create" | "update" | "delete" | "navigate" | "price" | "preference" | "diet_preferences" | "combination_mutation" | null;
  "expires_at"?: string | null;
  "items"?: Array<AgentItem>;
  "tools"?: Array<ToolEvent>;
  "summary"?: SummaryRead | null;
  "targets"?: PersonalTargetRead | null;
  "meals"?: Array<MealRead>;
  "navigation"?: Array<NavigationCard>;
  "trend"?: Array<SummaryRead>;
  "error_code"?: string | null;
  "date": string;
  "remaining"?: RemainingRead | null;
  "planning"?: PlanningRead | null;
  "planning_mutation"?: PlanningMutation | null;
  "combinations"?: Array<CombinationRead>;
}

export type AgentState = "NEEDS_CARBOHYDRATE_DETAILS" | "IDLE" | "PARSING" | "SEARCHING_FOOD" | "RETRIEVING_KNOWLEDGE" | "NEEDS_FOOD_CONFIRMATION" | "NEEDS_PORTION_CONFIRMATION" | "READY_TO_COMMIT" | "READY_TO_NAVIGATE" | "COMMITTING" | "COMPLETED" | "FAILED" | "CANCELLED";

export interface AlternativeFood {
  "kind": "personal" | "public";
  "food_id": number;
  "name": string;
  "amount": number;
  "unit": "g" | "ml";
}

export interface BarcodeLookupRead {
  "barcode": string;
  "decoded_format"?: string | null;
  "status": "matched_personal" | "matched_public" | "matched_external" | "not_found";
  "candidates"?: Array<FoodOption>;
  "external_products"?: Array<ExternalProductDraft>;
  "checks"?: Array<BarcodeSourceCheck>;
  "message": string;
  "confirmation_required"?: boolean;
}

export interface BarcodeSourceCheck {
  "source": "personal" | "local_public" | "external";
  "status": "hit" | "miss" | "not_queried" | "not_configured" | "unavailable";
}

export interface BodyRecordInput {
  "record_date": string;
  "weight_kg": number | string;
  "body_fat_percentage"?: number | string | null;
  "update_profile"?: boolean;
}

export interface BodyRecordRead {
  "id": number;
  "user_id": number;
  "record_date": string;
  "weight_kg": number;
  "body_fat_percentage": number | null;
  "version": string;
}

export interface BodyRecordReceipt {
  "record": BodyRecordRead;
  "profile_updated": boolean;
}

export interface BodyRecordUpdate {
  "record_date": string;
  "weight_kg": number | string;
  "body_fat_percentage"?: number | string | null;
  "update_profile"?: boolean;
  "version": string;
}

export interface Body_image_api_v1_recognition_images_post {
  "kind": "nutrition" | "ingredients" | "barcode";
  "file": string;
}

export interface CarbohydrateCard {
  "scope"?: "choose" | "daily" | "meal";
  "quantity_g"?: number | null;
  "accept_extra_calories"?: boolean;
  "current_extra_g"?: number;
  "n_train": number;
  "day_type"?: "training" | "rest" | null;
  "day_date"?: string | null;
  "meal_type"?: "breakfast" | "lunch" | "dinner" | "snack";
  "before"?: PersonalTargetRead | null;
  "after"?: PersonalTargetRead | null;
}

export interface CarbohydrateConfigure {
  "user_id": number;
  "message_id": string;
  "revision": number;
  "scope": "daily" | "meal";
  "quantity_g"?: number | string | null;
  "accept_extra_calories"?: boolean;
  "meal_type"?: "breakfast" | "lunch" | "dinner" | "snack";
}

export interface CombinationItem {
  "food_id": number;
  "amount": number | string;
  "unit": "g" | "ml";
}

export interface CombinationPreview {
  "user_id": number;
  "message_id": string;
  "mode"?: "create" | "update" | "delete";
  "combination_id"?: string | null;
  "revision"?: number | null;
  "name"?: string | null;
  "meal_type"?: "breakfast" | "lunch" | "dinner" | "snack" | null;
  "items"?: Array<CombinationItem>;
  "source_action_id"?: string | null;
  "source_revision"?: number | null;
}

export interface CombinationRead {
  "id": string;
  "name": string;
  "meal_type": "breakfast" | "lunch" | "dinner" | "snack";
  "revision": number;
  "items": Array<CombinationItem>;
  "last_used_at": string | null;
}

export interface DecodedBarcode {
  "value": string;
  "format": string;
}

export interface DietPreferences {
  "extra_carbohydrate_g"?: number | string;
  "sodium_tracking_enabled"?: boolean;
  "sodium_target_mg"?: number;
  "disliked_names"?: Array<string>;
  "excluded_food_ids"?: Array<number>;
  "allergy_terms"?: Array<string>;
  "intolerance_terms"?: Array<string>;
  "frequent_food_ids"?: Array<number>;
  "budget_cny"?: number | string | null;
  "meal_types"?: Array<"breakfast" | "lunch" | "dinner" | "snack">;
  "accept_repeated"?: boolean;
  "allocation"?: Record<string, number>;
}

export interface ExternalProductDraft {
  "barcode": string;
  "name"?: string | null;
  "brand"?: string | null;
  "specification"?: string | null;
  "net_content"?: number | null;
  "net_content_unit"?: "g" | "ml" | null;
  "retrieved_at"?: string | null;
  "source_modified_at"?: string | null;
  "source": string;
  "source_license": string;
  "source_reference": string;
  "unit"?: "g" | "ml" | null;
  "nutrients_per_100"?: NutrientRead;
  "confirmation_required"?: boolean;
}

export interface FoodCreate {
  "name": string;
  "canonical_name": string;
  "barcode"?: string | null;
  "source": string;
  "source_license"?: string | null;
  "source_reference"?: string | null;
  "data_confidence": "verified" | "estimated";
  "nutrients_per_100g": NutrientInput;
  "nutrient_provenance"?: Record<string, NutrientProvenance>;
  "aliases"?: Array<string>;
  "portions"?: Array<PortionInput>;
}

export interface FoodOption {
  "kind": "public" | "personal";
  "id": number;
  "brand"?: string | null;
  "quick_portions"?: FoodQuickPortions | null;
  "barcode"?: string | null;
  "price_kind"?: "reference" | "purchase" | null;
  "name": string;
  "unit": "g" | "ml";
  "source": string;
  "confidence": "verified" | "estimated";
  "nutrients_per_100": NutrientRead;
  "price_cny": number | null;
  "package_amount": number | null;
  "portions": Array<string>;
  "nutrient_provenance": Record<string, unknown>;
  "source_license"?: string | null;
  "source_reference"?: string | null;
}

export interface FoodQuantity {
  "amount": number;
  "unit": "g" | "ml";
}

export interface FoodQuickPortions {
  "preferred"?: FoodQuantity | null;
  "last_used"?: FoodQuantity | null;
  "last_meal_id"?: number | null;
  "package"?: FoodQuantity | null;
  "primary"?: FoodQuantity | null;
  "source": "preferred" | "last_used" | "package" | "default" | "manual";
}

export interface FoodRead {
  "id": number;
  "name": string;
  "canonical_name": string;
  "barcode": string | null;
  "source": string;
  "source_license": string | null;
  "source_reference": string | null;
  "data_confidence": "verified" | "estimated";
  "nutrients_per_100g": NutrientRead;
  "nutrient_provenance": Record<string, NutrientProvenance>;
  "aliases": Array<string>;
  "portions": Array<PortionRead>;
}

export interface FoodRef {
  "kind": "public" | "personal";
  "id": number;
}

export interface GoalProgress {
  "day_type": "training" | "rest";
  "target": NutritionTotal;
  "remaining": NutritionTotal;
  "daily_status": "compliant" | "failed" | "normal" | "unknown";
}

export interface HTTPValidationError {
  "detail"?: Array<ValidationError>;
}

export interface HealthRead {
  "service": string;
  "database": string;
}

export interface ItemEdit {
  "price"?: PriceInput | null;
  "index": number;
  "food"?: FoodRef | null;
  "meal_id"?: number | null;
  "amount"?: number | string | null;
  "unit"?: "g" | "ml" | null;
}

export interface KnowledgeAnswer {
  "method"?: string;
  "status": "found" | "no_results" | "conflict" | "out_of_scope";
  "evidence"?: Array<KnowledgeEvidence>;
  "notice": string;
  "conclusion": string;
  "explanation"?: Array<string>;
  "facts"?: Array<KnowledgeFact>;
  "goal"?: string | null;
  "day_type"?: "training" | "rest" | null;
  "calculation_version"?: string | null;
  "synthesis"?: "provider" | "deterministic_fallback" | "not_requested";
}

export interface KnowledgeEvidence {
  "evidence_id": string;
  "topic": "protein" | "carbs" | "fat" | "energy" | "cycle" | "label" | "units" | "sodium" | "sugar" | "fiber" | "progress";
  "kind": "science" | "product_rule";
  "text": string;
  "title": string;
  "institution": string;
  "published": string | null;
  "version": string;
  "location": string;
  "source_url": string | null;
  "license": string;
  "license_url": string | null;
  "attribution": string;
  "scope": string;
  "reviewed_on": string;
}

export interface KnowledgeFact {
  "label": string;
  "value": number | null;
  "unit": string;
  "basis": string;
}

export interface MealCreate {
  "user_id": number;
  "food_id": number;
  "grams": number | string;
  "meal_type"?: "breakfast" | "lunch" | "dinner" | "snack";
}

export interface MealFacts {
  "fiber_g"?: number | null;
  "sodium_mg"?: number | null;
  "energy_kcal": number | null;
  "protein_g": number | null;
  "carbohydrate_g": number | null;
  "fat_g": number | null;
  "cost_cny": number | null;
  "cost_basis"?: Record<string, unknown> | null;
  "data_source": string;
  "confidence": "verified" | "estimated";
  "nutrient_provenance": Record<string, unknown>;
}

export interface MealRead {
  "fiber_g"?: number | null;
  "sodium_mg"?: number | null;
  "id": number;
  "user_id": number;
  "food_id": number | null;
  "user_food_id": number | null;
  "food_name"?: string | null;
  "amount": number;
  "unit": "g" | "ml";
  "consumed_weight_g": number | null;
  "energy_kcal": number | null;
  "protein_g": number | null;
  "carbohydrate_g": number | null;
  "fat_g": number | null;
  "cost_cny": number | null;
  "cost_basis"?: Record<string, unknown> | null;
  "data_source": string;
  "confidence": "verified" | "estimated";
  "nutrient_provenance": Record<string, NutrientProvenance>;
  "consumed_at": string;
}

export interface MealUpdate {
  "user_id": number;
  "grams"?: number | string | null;
  "amount"?: number | string | null;
  "unit"?: "g" | "ml" | null;
  "meal_type"?: "breakfast" | "lunch" | "dinner" | "snack" | null;
}

export interface MonthlySummaryRead {
  "sodium_tracking_enabled"?: boolean;
  "sodium_mg"?: number | null;
  "user_id": number;
  "month": string;
  "days": Array<SummaryRead>;
  "energy_kcal": number | null;
  "protein_g": number | null;
  "carbohydrate_g": number | null;
  "fat_g": number | null;
  "cost_cny": number | null;
  "purchase_spend_cny": number;
  "incomplete_fields": Array<string>;
}

export interface NavigationCard {
  "capture"?: "all" | "barcode" | "nutrition" | "ingredients" | null;
  "target": "pantry_new" | "pantry_edit" | "pantry" | "profile" | "settings" | "stats" | "food_search" | "meals" | "planning_settings";
  "title": string;
  "description": string;
  "button": string;
  "food_id"?: number | null;
  "food_name"?: string | null;
  "price_cny"?: number | null;
  "height_cm"?: number | null;
  "weight_kg"?: number | null;
  "n_train"?: number | null;
}

export interface NutrientInput {
  "energy_kcal"?: number | string | null;
  "protein_g"?: number | string | null;
  "carbohydrate_g"?: number | string | null;
  "fat_g"?: number | string | null;
  "fiber_g"?: number | string | null;
  "sodium_mg"?: number | string | null;
}

export interface NutrientProvenance {
  "source": string;
  "confidence": "verified" | "estimated";
  "is_estimated"?: boolean;
}

export interface NutrientRead {
  "energy_kcal"?: number | null;
  "protein_g"?: number | null;
  "carbohydrate_g"?: number | null;
  "fat_g"?: number | null;
  "fiber_g"?: number | null;
  "sodium_mg"?: number | null;
}

export interface NutritionTotal {
  "sodium_mg"?: number | null;
  "energy_kcal": number | null;
  "protein_g": number | null;
  "carbohydrate_g": number | null;
  "fat_g": number | null;
  "cost_cny"?: number | null;
}

export interface OCRDraft {
  "provider"?: string;
  "kind": "nutrition" | "ingredients" | "barcode";
  "text": string;
  "name"?: string | null;
  "brand"?: string | null;
  "source_label"?: string | null;
  "source_license"?: string | null;
  "source_reference"?: string | null;
  "specification"?: string | null;
  "barcode"?: string | null;
  "barcode_format"?: string | null;
  "decoded_barcodes"?: Array<DecodedBarcode>;
  "quality"?: "complete" | "partial" | "not_found";
  "regions"?: Array<OCRRegion>;
  "preprocessing"?: Array<string>;
  "image_width"?: number | null;
  "image_height"?: number | null;
  "ingredients"?: string | null;
  "net_content"?: number | null;
  "net_content_unit"?: "g" | "ml" | null;
  "label_basis"?: "per_100g" | "per_100ml" | "per_serving" | null;
  "serving_size"?: number | null;
  "serving_unit"?: "g" | "ml" | null;
  "nutrients"?: NutrientRead;
  "other_nutrients"?: Record<string, OtherNutrient>;
  "confidence"?: Record<string, number>;
  "warnings"?: Array<string>;
  "confirmation_required"?: boolean;
}

export interface OCRRegion {
  "kind": "nutrition" | "ingredients" | "other";
  "text": string;
  "bounds"?: Array<number> | null;
  "confidence": number;
}

export interface OtherNutrient {
  "value": number | string;
  "unit": "g" | "mg" | "μg";
}

export interface PackagePurchase {
  "price_cny": number | string;
  "purchase_date": string;
  "is_free": boolean;
}

export interface PackagePurchaseRead {
  "price_cny": number;
  "purchase_date": string;
  "is_free": boolean;
}

export interface PersonalTargetRead {
  "base_target": number;
  "training_day_target": number;
  "rest_day_target": number;
  "protein_g": number;
  "fat_g": number;
  "carbs_g": Record<string, number>;
  "n_train": number;
  "calculation_version": string;
  "base_targets"?: TargetRead | null;
  "extra_carbohydrate_g"?: number;
  "extra_energy_kcal"?: number;
  "target_source"?: "nutrition_engine_v1" | "v1_with_confirmed_adjustment";
}

export interface PlanMeal {
  "meal_type": "breakfast" | "lunch" | "dinner" | "snack";
  "item_indices": Array<number>;
  "reference": NutritionTotal;
  "totals": NutritionTotal;
  "calorie_limit"?: number | null;
  "budget_limit"?: number | null;
  "within_limits": boolean | null;
}

export interface PlanningInput {
  "carbohydrate_min_g"?: number | string | null;
  "sodium_choices"?: Record<string, "standard" | "lower_sodium">;
  "protein_min_g"?: number | string | null;
  "protein_max_g"?: number | string | null;
  "calorie_min"?: number | string | null;
  "user_id": number;
  "message_id": string;
  "n_train": number;
  "day_type"?: "training" | "rest" | null;
  "day_date"?: string | null;
  "scope"?: "meal" | "day";
  "meal_type"?: "breakfast" | "lunch" | "dinner" | "snack";
  "calorie_cap"?: number | string | null;
  "budget_cny"?: number | string | null;
  "high_protein"?: boolean;
  "cheap"?: boolean;
  "strategy"?: "owned" | "allow_new" | "budget";
  "combination_id"?: string | null;
  "variant"?: number;
}

export interface PlanningMutation {
  "title": string;
  "description": string;
  "previous_sodium_target_mg"?: number | null;
  "foods"?: Array<string>;
  "preferences"?: DietPreferences | null;
  "combination"?: CombinationPreview | null;
}

export interface PlanningRead {
  "sodium_alternatives"?: Array<SodiumAlternative>;
  "status": "ready" | "partial" | "needs_day" | "needs_data" | "limits_exceeded";
  "options": PlanningInput;
  "remaining": RemainingRead;
  "meals"?: Array<PlanMeal>;
  "totals": NutritionTotal;
  "excluded"?: Array<string>;
  "notices"?: Array<string>;
  "preferences_revision": number;
  "template_id"?: string | null;
  "projected_daily_status"?: "compliant" | "failed" | "normal" | "unknown";
}

export interface PortionInput {
  "name": string;
  "gram_weight": number | string;
  "is_estimated": boolean;
  "source": string;
}

export interface PortionPreferenceInput {
  "amount": number | string;
  "unit": "g" | "ml";
}

export interface PortionRead {
  "name": string;
  "gram_weight": number | string;
  "is_estimated": boolean;
  "source": string;
  "id": number;
}

export interface PreferencePreview {
  "user_id": number;
  "message_id": string;
  "revision": number;
  "preferences": DietPreferences;
}

export interface PreferencesRead {
  "user_id": number;
  "revision": number;
  "preferences": DietPreferences;
}

export interface PriceCreate {
  "user_id": number;
  "price_cny": number | string;
  "package_weight": number | string;
  "unit": "g" | "kg";
  "purchase_date": string;
  "is_free": boolean;
}

export interface PriceInput {
  "price_cny": number | string;
  "basis_amount": number | string;
  "basis_unit": string;
  "unit_content"?: number | string | null;
  "content_unit"?: string | null;
  "is_free"?: boolean;
  "kind"?: string;
}

export interface PriceRead {
  "user_id": number;
  "price_cny": number | string;
  "package_weight": number | string;
  "unit": "g" | "kg";
  "purchase_date": string;
  "is_free": boolean;
  "id": number;
  "food_id": number;
  "price_per_100g": number;
}

export interface QuickRecordInput {
  "user_id": number;
  "user_food_id": number;
  "amount": number | string;
  "unit": "g" | "ml";
  "meal_type"?: "breakfast" | "lunch" | "dinner" | "snack";
  "message_id": string;
}

export interface RegenerateInput {
  "user_id": number;
  "revision": number;
  "options": PlanningInput;
}

export interface RemainingRead {
  "date": string;
  "day_type": "training" | "rest" | null;
  "targets": TargetRead;
  "actual": SummaryRead;
  "choices": Array<GoalProgress>;
  "estimated"?: boolean;
  "notice"?: string;
}

export interface ResolveInput {
  "text": string;
}

export interface ResolveRead {
  "original_text": string;
  "food_id": number | null;
  "food_name": string | null;
  "quantity": number | null;
  "unit": string | null;
  "grams": number | null;
  "is_estimated": boolean;
  "confirmation_required": boolean;
  "message": string;
}

export interface RetrievalRead {
  "method"?: string;
  "status": "found" | "no_results" | "conflict" | "out_of_scope";
  "evidence"?: Array<KnowledgeEvidence>;
  "notice": string;
}

export interface SodiumAlternative {
  "meal_type": "breakfast" | "lunch" | "dinner" | "snack";
  "choice": "standard" | "lower_sodium";
  "foods": Array<AlternativeFood>;
  "totals": NutritionTotal;
  "notice"?: string;
}

export interface SummaryRead {
  "sodium_tracking_enabled"?: boolean;
  "sodium_mg"?: number | null;
  "sodium_target_mg"?: number | null;
  "user_id": number;
  "date": string;
  "energy_kcal": number | null;
  "protein_g": number | null;
  "carbohydrate_g": number | null;
  "fat_g": number | null;
  "cost_cny": number | null;
  "purchase_spend_cny": number;
  "incomplete_fields": Array<string>;
}

export interface TargetInput {
  "sex": "male" | "female";
  "age": number;
  "height_cm": number | string;
  "current_weight_kg": number | string;
  "body_fat_percentage"?: number | string | null;
  "goal": "fat_loss" | "muscle_gain" | "maintain";
  "activity_level": "sedentary" | "light" | "moderate" | "active" | "very_active";
  "n_train": number;
}

export interface TargetRead {
  "base_target": number;
  "training_day_target": number;
  "rest_day_target": number;
  "protein_g": number;
  "fat_g": number;
  "carbs_g": Record<string, number>;
  "n_train": number;
  "calculation_version": string;
}

export interface ToolEvent {
  "name": string;
  "success": boolean;
  "latency_ms": number;
}

export interface UserCreate {
  "sex": "male" | "female";
  "age": number;
  "height_cm": number | string;
  "current_weight_kg": number | string;
  "body_fat_percentage"?: number | string | null;
  "goal": "fat_loss" | "muscle_gain" | "maintain";
  "activity_level": "sedentary" | "light" | "moderate" | "active" | "very_active";
}

export interface UserFoodInput {
  "ingredients"?: string | null;
  "label_text"?: string | null;
  "other_nutrients"?: Record<string, OtherNutrient>;
  "name": string;
  "brand"?: string | null;
  "barcode"?: string | null;
  "net_content": number | string;
  "net_content_unit": "g" | "kg" | "ml" | "l";
  "label_basis": "per_100g" | "per_100ml" | "per_serving";
  "serving_size"?: number | string | null;
  "serving_unit"?: "g" | "ml" | null;
  "label_source": string;
  "data_confidence": "verified" | "estimated";
  "nutrients": NutrientInput;
  "nutrient_provenance"?: Record<string, NutrientProvenance>;
  "purchase"?: PackagePurchase | null;
}

export interface UserFoodMealCreate {
  "user_id": number;
  "user_food_id": number;
  "amount": number | string;
  "unit": "g" | "ml";
  "meal_type"?: "breakfast" | "lunch" | "dinner" | "snack";
}

export interface UserFoodRead {
  "quick_portions"?: FoodQuickPortions | null;
  "ingredients"?: string | null;
  "label_text"?: string | null;
  "other_nutrients"?: Record<string, OtherNutrient>;
  "id": number;
  "user_id": number;
  "name": string;
  "brand": string | null;
  "barcode": string | null;
  "net_content": number;
  "net_content_unit": "g" | "ml";
  "normalized_unit": "g" | "ml";
  "label_basis": "per_100g" | "per_100ml" | "per_serving";
  "serving_size": number | null;
  "label_source": string;
  "data_confidence": "verified" | "estimated";
  "nutrients_per_100": NutrientRead;
  "nutrient_provenance": Record<string, NutrientProvenance>;
  "latest_purchase": PackagePurchaseRead | null;
}

export interface UserRead {
  "sex": "male" | "female";
  "age": number;
  "height_cm": number | string;
  "current_weight_kg": number | string;
  "body_fat_percentage"?: number | string | null;
  "goal": "fat_loss" | "muscle_gain" | "maintain";
  "activity_level": "sedentary" | "light" | "moderate" | "active" | "very_active";
  "id": number;
}

export interface ValidationError {
  "loc": Array<string | number>;
  "msg": string;
  "type": string;
  "input"?: unknown;
  "ctx"?: {  };
}

export interface ApiOperationMap {
  "GET /api/v1/agent/actions/{action_id}": { params: { "action_id": string; "user_id": number }; body: never; response: AgentRead };
  "PATCH /api/v1/agent/actions/{action_id}": { params: { "action_id": string }; body: ActionEdit; response: AgentRead };
  "POST /api/v1/agent/actions/{action_id}/cancel": { params: { "action_id": string }; body: ActionCancel; response: AgentRead };
  "POST /api/v1/agent/actions/{action_id}/carbohydrate": { params: { "action_id": string }; body: CarbohydrateConfigure; response: AgentRead };
  "POST /api/v1/agent/actions/{action_id}/confirm": { params: { "action_id": string }; body: ActionConfirm; response: AgentRead };
  "GET /api/v1/agent/foods": { params: { "user_id": number; "q": string }; body: never; response: Array<FoodOption> };
  "POST /api/v1/agent/messages": { params: {  }; body: AgentMessage; response: AgentRead };
  "POST /api/v1/agent/quick-record": { params: {  }; body: QuickRecordInput; response: AgentRead };
  "GET /api/v1/daily-summary/{user_id}": { params: { "user_id": number; "date"?: string | null }; body: never; response: SummaryRead };
  "POST /api/v1/foods": { params: {  }; body: FoodCreate; response: FoodRead };
  "POST /api/v1/foods/resolve": { params: {  }; body: ResolveInput; response: ResolveRead };
  "GET /api/v1/foods/search": { params: { "q"?: string | null; "barcode"?: string | null }; body: never; response: Array<FoodRead> };
  "GET /api/v1/foods/{food_id}": { params: { "food_id": number }; body: never; response: FoodRead };
  "POST /api/v1/foods/{food_id}/prices": { params: { "food_id": number }; body: PriceCreate; response: PriceRead };
  "GET /api/v1/knowledge/search": { params: { "q": string }; body: never; response: RetrievalRead };
  "GET /api/v1/meals": { params: { "user_id": number; "date": string }; body: never; response: Array<MealRead> };
  "POST /api/v1/meals": { params: {  }; body: MealCreate; response: MealRead };
  "POST /api/v1/meals/user-foods": { params: {  }; body: UserFoodMealCreate; response: MealRead };
  "PATCH /api/v1/meals/{meal_id}": { params: { "meal_id": number }; body: MealUpdate; response: MealRead };
  "DELETE /api/v1/meals/{meal_id}": { params: { "meal_id": number; "user_id": number }; body: never; response: void };
  "GET /api/v1/monthly-summary/{user_id}": { params: { "user_id": number; "month": string }; body: never; response: MonthlySummaryRead };
  "POST /api/v1/nutrition/targets": { params: {  }; body: TargetInput; response: TargetRead };
  "GET /api/v1/planning/combinations": { params: { "user_id": number }; body: never; response: Array<CombinationRead> };
  "POST /api/v1/planning/combinations/preview": { params: {  }; body: CombinationPreview; response: AgentRead };
  "GET /api/v1/planning/preferences": { params: { "user_id": number }; body: never; response: PreferencesRead };
  "POST /api/v1/planning/preferences/preview": { params: {  }; body: PreferencePreview; response: AgentRead };
  "GET /api/v1/planning/remaining": { params: { "user_id": number; "n_train": number; "day_type"?: string | null; "day_date"?: string | null }; body: never; response: RemainingRead };
  "POST /api/v1/planning/suggestions": { params: {  }; body: PlanningInput; response: AgentRead };
  "POST /api/v1/planning/suggestions/{action_id}/regenerate": { params: { "action_id": string }; body: RegenerateInput; response: AgentRead };
  "GET /api/v1/recognition/barcodes/{barcode}": { params: { "barcode": string; "user_id": number; "decoded_format"?: string | null; "allow_external"?: boolean }; body: never; response: BarcodeLookupRead };
  "POST /api/v1/recognition/images": { params: {  }; body: never; response: OCRDraft };
  "POST /api/v1/users": { params: {  }; body: UserCreate; response: UserRead };
  "GET /api/v1/users/{user_id}": { params: { "user_id": number }; body: never; response: UserRead };
  "PUT /api/v1/users/{user_id}": { params: { "user_id": number }; body: UserCreate; response: UserRead };
  "GET /api/v1/users/{user_id}/body-records": { params: { "user_id": number; "limit"?: number }; body: never; response: Array<BodyRecordRead> };
  "POST /api/v1/users/{user_id}/body-records": { params: { "user_id": number }; body: BodyRecordInput; response: BodyRecordReceipt };
  "PUT /api/v1/users/{user_id}/body-records/{record_id}": { params: { "user_id": number; "record_id": number }; body: BodyRecordUpdate; response: BodyRecordReceipt };
  "DELETE /api/v1/users/{user_id}/body-records/{record_id}": { params: { "user_id": number; "record_id": number; "version": string }; body: never; response: void };
  "GET /api/v1/users/{user_id}/foods": { params: { "user_id": number; "q"?: string | null }; body: never; response: Array<UserFoodRead> };
  "POST /api/v1/users/{user_id}/foods": { params: { "user_id": number }; body: UserFoodInput; response: UserFoodRead };
  "GET /api/v1/users/{user_id}/foods/{food_id}": { params: { "user_id": number; "food_id": number }; body: never; response: UserFoodRead };
  "PUT /api/v1/users/{user_id}/foods/{food_id}": { params: { "user_id": number; "food_id": number }; body: UserFoodInput; response: UserFoodRead };
  "DELETE /api/v1/users/{user_id}/foods/{food_id}": { params: { "user_id": number; "food_id": number }; body: never; response: void };
  "PUT /api/v1/users/{user_id}/foods/{food_id}/preferred-portion": { params: { "user_id": number; "food_id": number }; body: PortionPreferenceInput; response: UserFoodRead };
  "DELETE /api/v1/users/{user_id}/foods/{food_id}/preferred-portion": { params: { "user_id": number; "food_id": number }; body: never; response: UserFoodRead };
  "POST /api/v1/users/{user_id}/foods/{food_id}/purchases": { params: { "user_id": number; "food_id": number }; body: PackagePurchase; response: UserFoodRead };
  "GET /api/v1/users/{user_id}/nutrition-targets": { params: { "user_id": number; "n_train": number }; body: never; response: PersonalTargetRead };
  "GET /health": { params: {  }; body: never; response: HealthRead };
}
