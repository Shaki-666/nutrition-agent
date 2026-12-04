import type {
  FoodRead, MealCreate, MealRead, MealUpdate, MonthlySummaryRead, PackagePurchase,
  PriceCreate, ResolveRead, SummaryRead, TargetInput, TargetRead, UserCreate,
  PersonalTargetRead, BodyRecordInput, BodyRecordUpdate, BodyRecordRead, BodyRecordReceipt,
  UserFoodInput, UserFoodMealCreate, UserFoodRead, UserRead, PortionPreferenceInput,
} from '../../types/api'
import { apiRequest, query } from './client'

export const api = {
  health: () => apiRequest<{ service: string; database: string }>('/health', 'GET', undefined, 5000),
  createUser: (body: UserCreate) => apiRequest<UserRead>('/api/v1/users', 'POST', body),
  getUser: (id: number) => apiRequest<UserRead>(`/api/v1/users/${id}`, 'GET', undefined, 15000),
  updateUser: (id: number, body: UserCreate) => apiRequest<UserRead>(`/api/v1/users/${id}`, 'PUT', body),
  targets: (body: TargetInput) => apiRequest<TargetRead>('/api/v1/nutrition/targets', 'POST', body),
  userTargets: (userId: number, nTrain: number) => apiRequest<PersonalTargetRead>(`/api/v1/users/${userId}/nutrition-targets${query({n_train:nTrain})}`),
  bodyRecords: (userId: number) => apiRequest<BodyRecordRead[]>(`/api/v1/users/${userId}/body-records`),
  createBodyRecord: (userId: number, body: BodyRecordInput) => apiRequest<BodyRecordReceipt>(`/api/v1/users/${userId}/body-records`, 'POST', body),
  updateBodyRecord: (userId: number, id: number, body: BodyRecordUpdate) => apiRequest<BodyRecordReceipt>(`/api/v1/users/${userId}/body-records/${id}`, 'PUT', body),
  deleteBodyRecord: (userId: number, id: number, version: string) => apiRequest<void>(`/api/v1/users/${userId}/body-records/${id}${query({version})}`, 'DELETE'),
  daily: (userId: number, date?: string) => apiRequest<SummaryRead>(`/api/v1/daily-summary/${userId}${query({ date })}`),
  monthly: (userId: number, month: string) => apiRequest<MonthlySummaryRead>(`/api/v1/monthly-summary/${userId}${query({ month })}`),
  searchFoods: (term: string) => {
    const value = term.trim()
    return apiRequest<FoodRead[]>(`/api/v1/foods/search${query(/^\d{8,14}$/.test(value) ? { barcode: value } : { q: value })}`)
  },
  resolveFood: (text: string) => apiRequest<ResolveRead>('/api/v1/foods/resolve', 'POST', { text }),
  addPrice: (foodId: number, body: PriceCreate) => apiRequest(`/api/v1/foods/${foodId}/prices`, 'POST', body),
  addMeal: (body: MealCreate) => apiRequest<MealRead>('/api/v1/meals', 'POST', body),
  addUserFoodMeal: (body: UserFoodMealCreate) => apiRequest<MealRead>('/api/v1/meals/user-foods', 'POST', body),
  meals: (userId: number, date: string) => apiRequest<MealRead[]>(`/api/v1/meals${query({ user_id: userId, date })}`),
  updateMeal: (id: number, body: MealUpdate) => apiRequest<MealRead>(`/api/v1/meals/${id}`, 'PATCH' as never, body),
  deleteMeal: (id: number, userId: number) => apiRequest<void>(`/api/v1/meals/${id}${query({ user_id: userId })}`, 'DELETE'),
  userFoods: (userId: number, q?: string) => apiRequest<UserFoodRead[]>(`/api/v1/users/${userId}/foods${query({ q })}`),
  setPreferredPortion:(userId:number,id:number,body:PortionPreferenceInput)=>apiRequest<UserFoodRead>(`/api/v1/users/${userId}/foods/${id}/preferred-portion`,'PUT',body),
  resetPreferredPortion:(userId:number,id:number)=>apiRequest<UserFoodRead>(`/api/v1/users/${userId}/foods/${id}/preferred-portion`,'DELETE'),
  createUserFood: (userId: number, body: UserFoodInput) => apiRequest<UserFoodRead>(`/api/v1/users/${userId}/foods`, 'POST', body),
  updateUserFood: (userId: number, id: number, body: UserFoodInput) => apiRequest<UserFoodRead>(`/api/v1/users/${userId}/foods/${id}`, 'PUT', body),
  deleteUserFood: (userId: number, id: number) => apiRequest<void>(`/api/v1/users/${userId}/foods/${id}`, 'DELETE'),
  addUserFoodPurchase: (userId: number, id: number, body: PackagePurchase) => apiRequest<UserFoodRead>(`/api/v1/users/${userId}/foods/${id}/purchases`, 'POST', body),
}

// Match the backend's Beijing reporting day even when the emulator uses UTC.
const beijingIso = (date: Date) => new Date(date.getTime() + 8 * 60 * 60 * 1000).toISOString()
export const localDate = (date = new Date()) => beijingIso(date).slice(0, 10)
export const localTime = (value: string) => beijingIso(new Date(value)).slice(11, 16)
export const localMonth = (date = new Date()) => localDate(date).slice(0, 7)
