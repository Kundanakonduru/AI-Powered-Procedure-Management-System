const BASE = '/api'
let token = null
export const setToken = value => { token = value }
export const api = async (path, options={}) => {
  const response = await fetch(`${BASE}${path}`, {
    ...options,
    headers: {'Content-Type':'application/json', ...(token ? {Authorization:`Bearer ${token}`} : {}), ...(options.headers||{})}
  })
  const data = await response.json().catch(()=>({error:'Unexpected server response'}))
  if (!response.ok) throw new Error(data.error || 'Request failed')
  return data
}
