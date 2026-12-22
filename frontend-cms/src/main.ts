import App from './App.vue'

import { registerPlugins } from '@/plugins'
import '@/assets/styles/main.scss'

import { useAuthStore } from '@/store/auth'
import { isBackendUrl } from '@/services'
import Keycloak, { type KeycloakConfig, type KeycloakOnLoad } from 'keycloak-js'
import axios, { type InternalAxiosRequestConfig } from 'axios'

// Same runtime-config pattern as frontend-beheer-2024: no build-time env
// vars, no static config.json -- Keycloak config is fetched live from the
// backend at page load (backend/app/routers/public/default.py's
// `GET /api/config`, unchanged, shared by both frontends/one Keycloak
// client). See the internal design notes, D1's auth section.
let APIurl = 'http://localhost:8000/aanleverapi'
if (process.env.NODE_ENV === 'production') {
  APIurl = `${window.location.origin}/aanleverapi`
}

let keycloakConfigUrl = 'http://localhost:8000/api/config'
if (process.env.NODE_ENV === 'production') {
  keycloakConfigUrl = `${window.location.origin}/api/config`
}

/** What `GET /api/config` serves; used to construct the Keycloak client. */
interface BackendKeycloakConfig {
  keycloak_uri: string
  keycloak_realm: string
  keycloak_client: string
}

export function getConfigs(): Promise<BackendKeycloakConfig | null> {
  return new Promise((resolve) => {
    axios
      .get<BackendKeycloakConfig>(keycloakConfigUrl, { timeout: 2000 })
      .then((response) => {
        resolve(response.data)
      })
      .catch(function (err: unknown) {
        console.log('failed to get config ' + err)
        resolve(null)
      })
  })
}

getConfigs().then((response) => {
  if (!response) return
  const initOptions: KeycloakConfig & { onLoad: KeycloakOnLoad } = {
    url: `${response.keycloak_uri}`,
    realm: `${response.keycloak_realm}`,
    clientId: `${response.keycloak_client}`,
    onLoad: 'login-required',
  }
  const keycloak = new Keycloak(initOptions)

  keycloak
    .init({ onLoad: initOptions.onLoad })
    .then(() => {
      // always add the authentication header to axios requests
      axios.interceptors.request.use(function (
        config: InternalAxiosRequestConfig
      ) {
        config.baseURL = APIurl
        if (isBackendUrl(config.url, APIurl)) {
          config.headers.Authorization = `Bearer ${keycloak.idToken}`
        }
        return config
      })

      const app = createApp(App)
      registerPlugins(app)
      // store keycloak object in pinia
      const authStore = useAuthStore()
      authStore.keycloak = keycloak
      authStore.APIurl = APIurl

      app.mount('#app')

      // check token every 6 seconds
      setInterval(() => {
        keycloak.updateToken(70)
      }, 6000)
    })
    .catch((error) => {
      console.log(error)
    })
})
