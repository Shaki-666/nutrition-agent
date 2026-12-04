import type { NavigationCard } from '../../types/api'

const routes = {
  planning_settings: { url:'/pages/planning/index',tab:false },
  pantry_new: { url: '/pages/pantry/index', tab: false },
  pantry_edit: { url: '/pages/pantry/index', tab: false },
  pantry: { url: '/pages/pantry/index', tab: false },
  profile: { url: '/pages/profile/index', tab: true },
  settings: { url: '/pages/profile/index', tab: true },
  stats: { url: '/pages/stats/index', tab: true },
  food_search: { url: '/pages/foods/search', tab: true },
  meals: { url: '/pages/meals/index', tab: true },
} as const

export function navigationDestination(card: NavigationCard) {
  if (!Object.prototype.hasOwnProperty.call(routes, card.target)) throw new Error('导航目标不在白名单内')
  if (card.food_id != null && (!Number.isInteger(card.food_id) || card.food_id <= 0)) throw new Error('食品参数无效')
  if (card.food_name != null && (!card.food_name.trim() || card.food_name.length > 120)) throw new Error('食品名称参数无效')
  for (const [value, min, max] of [[card.price_cny, 0, 1000000], [card.height_cm, 100, 250], [card.weight_kg, 30, 300]] as const) {
    if (value != null && (!Number.isFinite(value) || value < min || value > max)) throw new Error('预填数字参数无效')
  }
  if (card.n_train != null && (!Number.isInteger(card.n_train) || card.n_train < 0 || card.n_train > 7)) throw new Error('训练天数参数无效')
  return routes[card.target]
}
