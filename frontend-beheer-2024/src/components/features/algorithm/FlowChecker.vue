<template>
  <template v-if="loading > 0">
    <v-progress-circular indeterminate :size="21" :width="3" /> &nbsp; Aan het
    laden...
  </template>
  <p v-else-if="!flowStructure">(Nog) Geen publicatieproces beschikbaar.</p>
  <v-form v-else v-model="valid" @submit.prevent="saveRoles">
    <strong> Stel hier het publicatieproces in </strong> <br />
    Gekozen proces: {{ flowStructure.alias }}
    <div class="flow-warning">
      <span> Let op! </span>
      Een gebruiker kan altijd maar deelnemen aan 1 type publicatieproces. Als
      een gebruiker toegang heeft tot meerdere organisaties, zorg dan eerst dat
      deze gebruiker geen rollen meer heeft voor andere publicatieprocessen. Dit
      kan je doen door zijn/haar rollen te controleren bij het
      gebruikersoverzicht.
    </div>
    <div v-for="(role, n) in flowStructure?.roles" :key="n">
      <p>
        {{ role.alias }}
      </p>
      <v-select
        v-model="role.members"
        :items="itemsFor(role)"
        multiple
        item-title="username"
        return-object
        variant="outlined"
        :rules="[
          (value: unknown[]) => minRequiredRule(value, role.min_required),
        ]"
      >
        <template #item="{ item, index, props: itemProps }">
          <v-list-subheader v-if="startsGroup(itemsFor(role), index)">
            {{ GROUP_TITLES[scopeOf(item.raw)] }}
          </v-list-subheader>
          <v-list-item
            v-bind="itemProps"
            :title="displayName(item.raw)"
            :subtitle="item.raw.username"
          >
            <template #prepend="{ isSelected }">
              <v-checkbox-btn
                :model-value="isSelected"
                :ripple="false"
                tabindex="-1"
              />
            </template>
          </v-list-item>
        </template>
        <template #selection="{ item, index }">
          <template v-if="index < SHOWN_MEMBERS">
            {{ item.raw.first_name }} {{ item.raw.last_name }}:
            {{ item.raw.username }}
          </template>
          <span
            v-else-if="index === SHOWN_MEMBERS"
            class="text-medium-emphasis"
          >
            en nog {{ role.members.length - SHOWN_MEMBERS }} anderen — open de
            lijst om iedereen te zien
          </span>
        </template>
      </v-select>
    </div>
    <div>
      <algreg-button :disabled="!valid" type="submit" width="68%" class="mr-2">
        Opslaan
      </algreg-button>
      <algreg-button
        :disabled="valid"
        theme="delete"
        width="30%"
        :warn-with-dialog="true"
        dialog-text="Je staat op het punt een foutieve of onvolledige instelling op te slaan. Hiermee kan het publicatieproces van deze organisatie breken. Weet je het zeker?"
        dialog-title="Publicatieproces verkeerd ingevuld"
        label="Forceer opslaan"
        @confirm="saveRoles"
      />
    </div>
  </v-form>
</template>

<script setup lang="ts">
import AlgregButton from '@/components/AlgregButton.vue'
import { getFlowInstructions } from '@/services/flow'
import { getAllUsers, updateUser } from '@/services/user'
import { Flow, FlowRole } from '@/types/flow'
import { Role } from '@/types/role'
import { User } from '@/types/user'

import { minRequiredRule } from '@/utils/rules'
import { useSnackbarStore } from '@/store/snackbar'
import { arrayToggleValue } from '@/utils'

const { add: addNotification } = useSnackbarStore()

const props = defineProps<{
  flow?: string
  orgId?: string
}>()

const loading = ref<number>(0)
const valid = ref<boolean>(true)

const SHOWN_MEMBERS = 10

enum UserScope {
  Organisation,
  Admin,
}

const GROUP_TITLES: Record<UserScope, string> = {
  [UserScope.Organisation]: 'Deze organisatie',
  [UserScope.Admin]: 'Beheerders (alle organisaties)',
}

const users = ref<User[]>([])
const scopeByUsername = ref(new Map<string, UserScope>())

const MISSING_NAME = 'Not available'

const displayName = (user: User) =>
  [user.first_name, user.last_name]
    .filter((part) => part && part !== MISSING_NAME)
    .join(' ') || user.username

const scopeOf = (user: User): UserScope =>
  scopeByUsername.value.get(user.username) ?? UserScope.Admin

const ADMIN_ROLES = new Set<string>([Role.ICTU])

const adminsFirst = ref<User[]>([])

const itemsFor = (role: FlowRole) =>
  ADMIN_ROLES.has(role.key) ? adminsFirst.value : users.value

const startsGroup = (items: User[], index: number) =>
  index === 0 || scopeOf(items[index]) !== scopeOf(items[index - 1])

const getUsersInScope = async () => {
  if (!props.orgId) return
  loading.value++
  const adminUsers = await getAllUsers({ role: Role.AllGroups })
  const orgUsers = await getAllUsers({ org: props.orgId })

  const scopes = new Map<string, UserScope>()
  const unique = new Map<string, User>()
  for (const user of orgUsers) {
    scopes.set(user.username, UserScope.Organisation)
    unique.set(user.username, user)
  }
  for (const user of adminUsers) {
    if (!unique.has(user.username)) {
      scopes.set(user.username, UserScope.Admin)
      unique.set(user.username, user)
    }
  }

  const byName = (a: User, b: User) =>
    displayName(a).localeCompare(displayName(b), 'nl')
  const all = [...unique.values()]
  const org = all
    .filter((user) => scopes.get(user.username) === UserScope.Organisation)
    .sort(byName)
  const admin = all
    .filter((user) => scopes.get(user.username) === UserScope.Admin)
    .sort(byName)
  users.value = [...org, ...admin]
  adminsFirst.value = [...admin, ...org]
  scopeByUsername.value = scopes
  loading.value--
}
getUsersInScope()

const flowStructure = ref<Flow>()
const getFlow = async () => {
  loading.value++
  if (!props.orgId) return
  await getFlowInstructions(props.orgId).then((response) => {
    flowStructure.value = response.data
  })
  loading.value--
}
getFlow()

const saveRoles = async () => {
  if (!flowStructure.value) return
  // Determine need for updating per user
  users.value.forEach(async (user) => {
    let updatedRoles = [...user.roles]
    // Assigns or removes roles based on their new membership.
    let needsUpdate = false
    flowStructure.value!.roles.forEach((role) => {
      const userHasRole = role.members
        .map((m) => m.username)
        .includes(user.username)
      const userHadRole = user.roles.includes(role.key)
      updatedRoles = arrayToggleValue(updatedRoles, userHasRole, role.key)
      if (userHadRole !== userHasRole) needsUpdate = true
    })
    if (needsUpdate) {
      await updateUser(user.id, { roles: updatedRoles }).then(() => {
        addNotification({ message: `Gebruiker ${user.username} aangepast` })
      })
    }
  })
  addNotification({
    message: 'De publicatieproces-instellingen zijn opgeslagen.',
  })
  await getUsersInScope()
  await getFlow()
}

watch(
  () => [props.orgId, props.flow],
  async () => {
    getUsersInScope()
    getFlow()
  }
)
</script>

<style scoped lang="scss">
.flow-warning {
  span {
    color: red;
  }
  font-size: 0.7em;
}
</style>
