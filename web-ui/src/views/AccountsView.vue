<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { listAccounts, getAccount, createAccount, updateAccount, deleteAccount, checkAccountLogin, setAccountAutoRenew, type AccountItem, type AccountLoginCheckResult } from '@/api/accounts'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { Label } from '@/components/ui/label'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { toast } from '@/components/ui/toast'
const { t } = useI18n()

const accounts = ref<AccountItem[]>([])
const isLoading = ref(false)
const isSaving = ref(false)
const router = useRouter()

const isCreateDialogOpen = ref(false)
const isEditDialogOpen = ref(false)
const isDeleteDialogOpen = ref(false)

const newName = ref('')
const newContent = ref('')
const editName = ref('')
const editContent = ref('')
const deleteName = ref('')
const loginCheckResults = ref<Record<string, AccountLoginCheckResult>>({})
const checkingNames = ref<Record<string, boolean>>({})
function loginDotClass(name: string) {
  const r = loginCheckResults.value[name]
  if (!r) return 'bg-slate-300'
  if (r.status === 'valid') return 'bg-emerald-500'
  if (r.status === 'expired') return 'bg-rose-500'
  return 'bg-amber-400'
}
function loginStatusText(name: string) {
  const r = loginCheckResults.value[name]
  if (!r) return ''
  return r.message || ''
}
async function handleCheckLogin(name: string) {
  if (checkingNames.value[name]) return
  checkingNames.value[name] = true
  try {
    const res = await checkAccountLogin(name)
    loginCheckResults.value = { ...loginCheckResults.value, [name]: res }
    if (res.status === 'valid') {
      toast({ title: t('accounts.loginCheck.valid'), description: res.message })
    } else if (res.status === 'expired') {
      toast({ title: t('accounts.loginCheck.expired'), description: res.message, variant: 'destructive' })
    } else {
      toast({ title: t('accounts.loginCheck.unknown'), description: res.message, variant: 'destructive' })
    }
  } catch (e) {
    toast({ title: t('accounts.loginCheck.failed'), description: (e as Error).message, variant: 'destructive' })
  } finally {
    checkingNames.value[name] = false
  }
}

// ---- 账号自动续期（2026-12-20）----
const autoRenewBusy = ref<Record<string, boolean>>({})
function autoRenewState(name: string) {
  return accounts.value.find(a => a.name === name)?.auto_renew || { enabled: false }
}
function autoRenewDotClass(name: string) {
  const st = autoRenewState(name)
  if (!st.enabled) return 'bg-slate-300'
  if (st.last_ok === true) return 'bg-emerald-500'
  if (st.last_ok === false) return 'bg-rose-500'
  return 'bg-amber-400'
}
function autoRenewTooltip(name: string): string {
  const st = autoRenewState(name)
  if (!st.enabled) return ''
  if (st.last_ok === true) return t('accounts.autoRenew.okHint', { time: st.last_run_at || '' })
  if (st.last_ok === false) return t('accounts.autoRenew.errorHint', { error: st.last_error || '' })
  return t('accounts.autoRenew.waiting')
}
async function handleToggleAutoRenew(name: string) {
  if (autoRenewBusy.value[name]) return
  const st = autoRenewState(name)
  autoRenewBusy.value[name] = true
  try {
    const res = await setAccountAutoRenew(name, !st.enabled)
    // 更新本地列表里的 auto_renew 状态（不整页刷新,灯立即变化）
    accounts.value = accounts.value.map(a =>
      a.name === name ? { ...a, auto_renew: res.auto_renew } : a,
    )
    if (res.auto_renew.enabled) {
      toast({
        title: t('accounts.autoRenew.enable'),
        description: res.auto_renew.last_ok === false
          ? t('accounts.autoRenew.errorHint', { error: res.auto_renew.last_error || '' })
          : t('accounts.autoRenew.enabledOn'),
        variant: res.auto_renew.last_ok === false ? 'destructive' : undefined,
      })
    } else {
      toast({ title: t('accounts.autoRenew.disable'), description: t('accounts.autoRenew.enabledOff') })
    }
  } catch (e) {
    toast({ title: t('accounts.autoRenew.toggleFailed'), description: (e as Error).message, variant: 'destructive' })
  } finally {
    autoRenewBusy.value[name] = false
  }
}

async function fetchAccounts() {
  isLoading.value = true
  try {
    accounts.value = await listAccounts()
  } catch (e) {
    toast({ title: t('accounts.toasts.loadFailed'), description: (e as Error).message, variant: 'destructive' })
  } finally {
    isLoading.value = false
  }
}

function openCreateDialog() {
  newName.value = ''
  newContent.value = ''
  isCreateDialogOpen.value = true
}

async function openEditDialog(name: string) {
  isSaving.value = true
  try {
    const detail = await getAccount(name)
    editName.value = detail.name
    editContent.value = detail.content
    isEditDialogOpen.value = true
  } catch (e) {
    toast({ title: t('accounts.toasts.loadContentFailed'), description: (e as Error).message, variant: 'destructive' })
  } finally {
    isSaving.value = false
  }
}

function openDeleteDialog(name: string) {
  deleteName.value = name
  isDeleteDialogOpen.value = true
}

function goCreateTask(name: string) {
  router.push({ path: '/tasks', query: { account: name, create: '1' } })
}

async function handleCreateAccount() {
  if (!newName.value.trim() || !newContent.value.trim()) {
    toast({ title: t('accounts.toasts.incomplete'), description: t('accounts.toasts.createDescriptionRequired'), variant: 'destructive' })
    return
  }
  isSaving.value = true
  try {
    await createAccount({ name: newName.value.trim(), content: newContent.value.trim() })
    toast({ title: t('accounts.toasts.created') })
    isCreateDialogOpen.value = false
    await fetchAccounts()
  } catch (e) {
    toast({ title: t('accounts.toasts.createFailed'), description: (e as Error).message, variant: 'destructive' })
  } finally {
    isSaving.value = false
  }
}

async function handleUpdateAccount() {
  if (!editContent.value.trim()) {
    toast({ title: t('accounts.toasts.contentRequired'), description: t('accounts.toasts.updateDescriptionRequired'), variant: 'destructive' })
    return
  }
  isSaving.value = true
  try {
    await updateAccount(editName.value, editContent.value.trim())
    toast({ title: t('accounts.toasts.updated') })
    isEditDialogOpen.value = false
    await fetchAccounts()
  } catch (e) {
    toast({ title: t('accounts.toasts.updateFailed'), description: (e as Error).message, variant: 'destructive' })
  } finally {
    isSaving.value = false
  }
}

async function handleDeleteAccount() {
  isSaving.value = true
  try {
    await deleteAccount(deleteName.value)
    toast({ title: t('accounts.toasts.deleted') })
    isDeleteDialogOpen.value = false
    await fetchAccounts()
  } catch (e) {
    toast({ title: t('accounts.toasts.deleteFailed'), description: (e as Error).message, variant: 'destructive' })
  } finally {
    isSaving.value = false
  }
}

onMounted(fetchAccounts)
</script>

<template>
  <div>
    <div class="mb-6 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <h1 class="text-2xl font-bold text-gray-800">{{ t('accounts.title') }}</h1>
        <p class="text-sm text-gray-500 mt-1">{{ t('accounts.description') }}</p>
      </div>
      <Button class="w-full sm:w-auto" @click="openCreateDialog">{{ t('accounts.add') }}</Button>
    </div>

    <Card class="app-surface mb-6 border-none">
      <CardHeader>
        <CardTitle>{{ t('accounts.cookieGuide.title') }}</CardTitle>
      </CardHeader>
      <CardContent class="text-sm text-gray-600">
        <ol class="list-decimal list-inside space-y-1">
          <li>
            {{ t('accounts.cookieGuide.step1Prefix') }}
            <a
              class="text-blue-600 hover:underline"
              href="https://chromewebstore.google.com/detail/xianyu-login-state-extrac/eidlpfjiodpigmfcahkmlenhppfklcoa"
              target="_blank"
              rel="noopener noreferrer"
            >{{ t('accounts.cookieGuide.extension') }}</a>
          </li>
          <li>
            {{ t('accounts.cookieGuide.step2Prefix') }}
            <a
              class="text-blue-600 hover:underline"
              href="https://www.goofish.com"
              target="_blank"
              rel="noopener noreferrer"
            >{{ t('accounts.cookieGuide.website') }}</a>
          </li>
          <li>{{ t('accounts.cookieGuide.step3') }}</li>
          <li>{{ t('accounts.cookieGuide.step4') }}</li>
          <li>{{ t('accounts.cookieGuide.step5') }}</li>
        </ol>
      </CardContent>
    </Card>

    <Card class="app-surface border-none">
      <CardHeader>
        <CardTitle>{{ t('accounts.list.title') }}</CardTitle>
        <CardDescription>{{ t('accounts.list.description') }}</CardDescription>
      </CardHeader>
      <CardContent>
        <div class="space-y-4 md:hidden">
          <div v-if="isLoading" class="py-10 text-center text-sm text-muted-foreground">{{ t('common.loading') }}</div>
          <div v-else-if="accounts.length === 0" class="py-10 text-center text-sm text-muted-foreground">{{ t('accounts.list.empty') }}</div>
          <article
            v-else
            v-for="account in accounts"
            :key="account.name"
            class="app-surface-subtle p-4"
          >
            <div class="space-y-2">
              <div class="flex items-center justify-between gap-3">
                <div class="flex min-w-0 items-center gap-2">
                  <span
                    class="inline-block h-2.5 w-2.5 shrink-0 rounded-full"
                    :class="loginDotClass(account.name)"
                    :title="loginStatusText(account.name)"
                  ></span>
                  <span
                    v-if="autoRenewState(account.name).enabled"
                    class="inline-block h-2.5 w-2.5 shrink-0 rounded-full"
                    :class="autoRenewDotClass(account.name)"
                    :title="autoRenewTooltip(account.name)"
                  ></span>
                  <h3 class="truncate text-base font-semibold text-slate-900">{{ account.name }}</h3>
                </div>
                <Button size="sm" variant="outline" @click="goCreateTask(account.name)">{{ t('accounts.list.createTask') }}</Button>
              </div>
              <p class="break-all text-sm text-slate-500">{{ account.path }}</p>
            </div>
            <div class="mt-4 flex flex-wrap gap-2">
              <Button size="sm" variant="outline" class="flex-1 min-w-[120px]" :disabled="checkingNames[account.name]" @click="handleCheckLogin(account.name)">{{ checkingNames[account.name] ? t('accounts.loginCheck.checking') : t('accounts.loginCheck.check') }}</Button>
              <Button
                size="sm"
                :variant="autoRenewState(account.name).enabled ? 'default' : 'outline'"
                class="flex-1 min-w-[120px]"
                :disabled="autoRenewBusy[account.name]"
                :title="autoRenewTooltip(account.name)"
                @click="handleToggleAutoRenew(account.name)"
              >
                <span
                  v-if="autoRenewState(account.name).enabled"
                  class="inline-block h-2 w-2 shrink-0 rounded-full"
                  :class="autoRenewDotClass(account.name)"
                ></span>
                {{ t('accounts.autoRenew.enable') }}
              </Button>
              <Button size="sm" variant="outline" class="flex-1 min-w-[120px]" @click="openEditDialog(account.name)">{{ t('accounts.list.update') }}</Button>
              <Button size="sm" variant="destructive" class="flex-1 min-w-[120px]" @click="openDeleteDialog(account.name)">{{ t('accounts.list.delete') }}</Button>
            </div>
          </article>
        </div>

        <div class="hidden md:block">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>{{ t('accounts.list.name') }}</TableHead>
                <TableHead>{{ t('accounts.list.file') }}</TableHead>
                <TableHead class="text-right">{{ t('accounts.list.actions') }}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              <TableRow v-if="isLoading">
                <TableCell colspan="3" class="h-20 text-center text-muted-foreground">{{ t('common.loading') }}</TableCell>
              </TableRow>
              <TableRow v-else-if="accounts.length === 0">
                <TableCell colspan="3" class="h-20 text-center text-muted-foreground">{{ t('accounts.list.empty') }}</TableCell>
              </TableRow>
              <TableRow v-else v-for="account in accounts" :key="account.name">
                <TableCell class="font-medium">
                  <div class="flex items-center gap-2">
                    <span
                      class="inline-block h-2.5 w-2.5 shrink-0 rounded-full"
                      :class="loginDotClass(account.name)"
                      :title="loginStatusText(account.name)"
                    ></span>
                    <span
                      v-if="autoRenewState(account.name).enabled"
                      class="inline-block h-2.5 w-2.5 shrink-0 rounded-full"
                      :class="autoRenewDotClass(account.name)"
                      :title="autoRenewTooltip(account.name)"
                    ></span>
                    <span>{{ account.name }}</span>
                  </div>
                </TableCell>
                <TableCell class="text-sm text-gray-500">{{ account.path }}</TableCell>
                <TableCell class="text-right">
                  <div class="flex justify-end gap-2">
                    <Button size="sm" variant="outline" :disabled="checkingNames[account.name]" @click="handleCheckLogin(account.name)">{{ checkingNames[account.name] ? t('accounts.loginCheck.checking') : t('accounts.loginCheck.check') }}</Button>
                    <Button
                      size="sm"
                      :variant="autoRenewState(account.name).enabled ? 'default' : 'outline'"
                      :disabled="autoRenewBusy[account.name]"
                      :title="autoRenewTooltip(account.name)"
                      @click="handleToggleAutoRenew(account.name)"
                    >
                      <span
                        v-if="autoRenewState(account.name).enabled"
                        class="inline-block h-2 w-2 shrink-0 rounded-full"
                        :class="autoRenewDotClass(account.name)"
                      ></span>
                      {{ t('accounts.autoRenew.enable') }}
                    </Button>
                    <Button size="sm" variant="outline" @click="goCreateTask(account.name)">{{ t('accounts.list.createTask') }}</Button>
                    <Button size="sm" variant="outline" @click="openEditDialog(account.name)">{{ t('accounts.list.update') }}</Button>
                    <Button size="sm" variant="destructive" @click="openDeleteDialog(account.name)">{{ t('accounts.list.delete') }}</Button>
                  </div>
                </TableCell>
              </TableRow>
            </TableBody>
          </Table>
        </div>
      </CardContent>
    </Card>

    <Dialog v-model:open="isCreateDialogOpen">
      <DialogContent class="sm:max-w-[700px]">
        <DialogHeader>
          <DialogTitle>{{ t('accounts.createDialog.title') }}</DialogTitle>
          <DialogDescription>{{ t('accounts.createDialog.description') }}</DialogDescription>
        </DialogHeader>
        <div class="space-y-4">
          <div class="grid gap-2">
            <Label>{{ t('accounts.createDialog.name') }}</Label>
            <Input v-model="newName" :placeholder="t('accounts.createDialog.namePlaceholder')" />
          </div>
          <div class="grid gap-2">
            <Label>{{ t('accounts.createDialog.jsonContent') }}</Label>
            <Textarea v-model="newContent" class="min-h-[200px]" :placeholder="t('accounts.createDialog.jsonPlaceholder')" />
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" @click="isCreateDialogOpen = false">{{ t('common.cancel') }}</Button>
          <Button :disabled="isSaving" @click="handleCreateAccount">
            {{ isSaving ? t('common.saving') : t('common.save') }}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>

    <Dialog v-model:open="isEditDialogOpen">
      <DialogContent class="sm:max-w-[700px]">
        <DialogHeader>
          <DialogTitle>{{ t('accounts.editDialog.title', { name: editName }) }}</DialogTitle>
          <DialogDescription>{{ t('accounts.editDialog.description') }}</DialogDescription>
        </DialogHeader>
        <div class="space-y-4">
          <div class="grid gap-2">
            <Label>{{ t('accounts.createDialog.jsonContent') }}</Label>
            <Textarea v-model="editContent" class="min-h-[200px]" />
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" @click="isEditDialogOpen = false">{{ t('common.cancel') }}</Button>
          <Button :disabled="isSaving" @click="handleUpdateAccount">
            {{ isSaving ? t('common.saving') : t('common.save') }}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>

    <Dialog v-model:open="isDeleteDialogOpen">
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{{ t('accounts.deleteDialog.title') }}</DialogTitle>
          <DialogDescription>{{ t('accounts.deleteDialog.description', { name: deleteName }) }}</DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button variant="outline" @click="isDeleteDialogOpen = false">{{ t('common.cancel') }}</Button>
          <Button variant="destructive" :disabled="isSaving" @click="handleDeleteAccount">
            {{ isSaving ? t('accounts.deleteDialog.deleting') : t('accounts.list.delete') }}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  </div>
</template>
