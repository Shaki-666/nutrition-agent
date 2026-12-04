import type {AgentRead,PlanningInput,RegenerateInput,PreferencesRead,PreferencePreview,CombinationRead,CombinationPreview,RemainingRead} from '../../types/api'
import {apiRequest,query} from './client'
export const planningApi={
  remaining:(userId:number,nTrain:number,dayType?:string,date?:string)=>apiRequest<RemainingRead>(`/api/v1/planning/remaining${query({user_id:userId,n_train:nTrain,day_type:dayType,day_date:date})}`),
  preferences:(userId:number)=>apiRequest<PreferencesRead>(`/api/v1/planning/preferences${query({user_id:userId})}`),
  preferencePreview:(data:PreferencePreview)=>apiRequest<AgentRead>('/api/v1/planning/preferences/preview','POST',data),
  combinations:(userId:number)=>apiRequest<CombinationRead[]>(`/api/v1/planning/combinations${query({user_id:userId})}`),
  combinationPreview:(data:CombinationPreview)=>apiRequest<AgentRead>('/api/v1/planning/combinations/preview','POST',data),
  suggest:(data:PlanningInput)=>apiRequest<AgentRead>('/api/v1/planning/suggestions','POST',data),
  regenerate:(id:string,data:RegenerateInput)=>apiRequest<AgentRead>(`/api/v1/planning/suggestions/${id}/regenerate`,'POST',data),
}
