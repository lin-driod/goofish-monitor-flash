import { http } from '@/lib/http'

export interface AccountAutoRenewState {
  enabled: boolean
  last_run_at?: string | null
  last_ok?: boolean | null
  last_error?: string | null
  last_changed?: number | null
}

export interface AccountItem {
  name: string
  path: string
  auto_renew?: AccountAutoRenewState
}

export interface AccountDetail extends AccountItem {
  content: string
}

export async function listAccounts(): Promise<AccountItem[]> {
  return await http('/api/accounts')
}

export async function getAccount(name: string): Promise<AccountDetail> {
  return await http(`/api/accounts/${encodeURIComponent(name)}`)
}

export async function createAccount(payload: { name: string; content: string }): Promise<AccountDetail> {
  return await http('/api/accounts', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export async function updateAccount(name: string, content: string): Promise<AccountDetail> {
  return await http(`/api/accounts/${encodeURIComponent(name)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ content }),
  })
}

export async function deleteAccount(name: string): Promise<{ message: string }> {
  return await http(`/api/accounts/${encodeURIComponent(name)}`, { method: 'DELETE' })
}


export interface AccountLoginCheckResult {
  status: 'valid' | 'expired' | 'unknown'
  message: string
  checked_at: string
  user_id?: string
}

export async function checkAccountLogin(name: string): Promise<AccountLoginCheckResult> {
  return await http(`/api/accounts/${encodeURIComponent(name)}/check-login`, { method: 'POST' })
}

export interface AccountAutoRenewResponse {
  auto_renew: AccountAutoRenewState
  run: {
    ok: boolean
    status?: string
    changed?: number
    message?: string
    error?: string
  } | null
}

export async function setAccountAutoRenew(
  name: string,
  enabled: boolean,
): Promise<AccountAutoRenewResponse> {
  return await http(`/api/accounts/${encodeURIComponent(name)}/auto-renew`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ enabled }),
  })
}
