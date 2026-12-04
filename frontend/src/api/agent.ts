import type { ActionConfirm, ActionEdit, AgentMessage, AgentRead, FoodOption, QuickRecordInput, CarbohydrateConfigure } from '../../types/api'
import { apiRequest, query } from './client'

export const agentApi = {
  quickRecord:(data:QuickRecordInput)=>apiRequest<AgentRead>('/api/v1/agent/quick-record','POST',data),
  message: (data: AgentMessage) => apiRequest<AgentRead>('/api/v1/agent/messages', 'POST', data),
  search: (userId: number, q: string) => apiRequest<FoodOption[]>(`/api/v1/agent/foods${query({ user_id: userId, q })}`),
  get: (id: string, userId: number) => apiRequest<AgentRead>(`/api/v1/agent/actions/${id}${query({ user_id: userId })}`),
  edit: (id: string, data: ActionEdit) => apiRequest<AgentRead>(`/api/v1/agent/actions/${id}`, 'PATCH', data),
  carbohydrate: (id: string, data: CarbohydrateConfigure) => apiRequest<AgentRead>(`/api/v1/agent/actions/${id}/carbohydrate`, 'POST', data),
  confirm: (id: string, data: ActionConfirm) => apiRequest<AgentRead>(`/api/v1/agent/actions/${id}/confirm`, 'POST', data),
  cancel: (id: string, userId: number) => apiRequest<AgentRead>(`/api/v1/agent/actions/${id}/cancel`, 'POST', { user_id: userId }),
}

export function messageId() {
  // Request identity, not a credential; supported by the Android WebView.
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = Math.floor(Math.random() * 16)
    return (c === 'x' ? r : (r & 3) | 8).toString(16)
  })
}
