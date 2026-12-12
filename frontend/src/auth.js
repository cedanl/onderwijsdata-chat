import { STORAGE_TOKEN, STORAGE_USERINFO } from './constants'

export const getToken = () => localStorage.getItem(STORAGE_TOKEN)
const setToken = (t) => localStorage.setItem(STORAGE_TOKEN, t)
export const clearToken = () => {
  localStorage.removeItem(STORAGE_TOKEN)
  localStorage.removeItem(STORAGE_USERINFO)
}

const sessionEndedListeners = new Set()

// The server no longer accepts the token (expired or tampered): drop it and let the app
// show the login screen (#480). Logout clears the token itself; it needs no notice.
export function endSession() {
  stopTokenRefresh()
  clearToken()
  sessionEndedListeners.forEach(cb => cb())
}

export function onSessionEnded(cb) {
  sessionEndedListeners.add(cb)
  return () => { sessionEndedListeners.delete(cb) }
}

const tokenRefreshedListeners = new Set()

// Een geslaagde verversing (#1667): wie een verbinding op het oude token heeft (de chatsocket), zet die over op het
// nieuwe. De socket draagt het token van de handshake, en de server weigert dat 5 minuten later (4001).
export function onTokenRefreshed(cb) {
  tokenRefreshedListeners.add(cb)
  return () => { tokenRefreshedListeners.delete(cb) }
}

// A 401 for an older token (a parallel request, or one from before a new login) has no
// session left to end.
export function endSessionIfCurrent(token) {
  if (token && token === getToken()) endSession()
}

// True when there was a session at some earlier point and it has since been
// cleared (logout or expiry). With auth off there is never a token: false.
export const sessionEndedSince = (tokenThen) => tokenThen !== null && getToken() === null

export const getUserInfo = () => {
  const item = localStorage.getItem(STORAGE_USERINFO)
  if (!item) return null
  try {
    return JSON.parse(item)
  } catch {
    return null
  }
}

const setUserInfo = (info) => localStorage.setItem(STORAGE_USERINFO, JSON.stringify(info))

export async function fetchAuthStatus() {
  const res = await fetch("/api/auth/status")
  if (!res.ok) throw new Error(`Auth status check failed: ${res.status}`)
  return res.json()
}

// Alleen het verzoek, nog zonder uitleg van het antwoord: bij het laden gaat het meteen weg, naast /api/auth/status
// (#1662); fetchUserInfo leest het pas na de statuscheck, zodat een 401 alleen telt als de app een login vraagt.
export const vraagUserInfo = (token) => fetch('/api/auth/user', { headers: { Authorization: `Bearer ${token}` } })

// Fetch user info from server (OIDC only, server is source of truth)
// Zonder OIDC (wachtwoordlogin of geen login) bestaat het endpoint niet: 404, geen fout.
// `verzoek`: een verzoek van vraagUserInfo(token) dat al loopt; zonder gaat er nu een weg.
export async function fetchUserInfo(token, verzoek) {
  try {
    const res = await (verzoek ?? vraagUserInfo(token))
    if (res.status === 401) {
      endSessionIfCurrent(token)
      return null
    }
    if (res.status === 404) return null  // Geen OIDC: het endpoint bestaat niet
    if (!res.ok) throw new Error(`User info fetch failed: ${res.status}`)
    return res.json()
  } catch (err) {
    console.warn('fetchUserInfo failed:', err)
    return null
  }
}

// Refresh auth token before expiration (alleen met OIDC ingesteld)
// Zonder OIDC bestaat het endpoint niet. Met OIDC aan bestaat het wel en vernieuwt het ook een token uit de
// wachtwoordlogin. Uitkomsten: `{ newToken, user }` bij succes; `{ retry: true }` bij een tijdelijke fout (netwerk,
// 5xx, 429), waarna startTokenRefresh het later opnieuw probeert (#1666); `null` bij 401, 404 of een sessie die
// intussen voorbij is: dan valt er niets meer te verversen.
export async function refreshAuthToken(token) {
  let res
  try {
    res = await fetch("/api/auth/refresh", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token }),
    })
  } catch (err) {
    console.warn('refreshAuthToken failed:', err)
    return { retry: true }
  }
  if (res.status === 401) {
    endSessionIfCurrent(token)
    return null
  }
  if (res.status === 404) return null  // Geen OIDC: het endpoint bestaat niet
  if (res.status >= 500 || res.status === 429) {
    console.warn(`refreshAuthToken failed: ${res.status}`)
    return { retry: true }
  }
  if (!res.ok) {
    console.warn(`refreshAuthToken failed: ${res.status}`)
    return null
  }
  let body
  try {
    body = await res.json()
  } catch (err) {
    console.warn('refreshAuthToken failed:', err)
    return { retry: true }
  }
  const { token: newToken, user } = body
  // The session ended (logout, a 401 elsewhere) while this refresh was under way: storing the
  // new token would log the user back in, and returning it would arm the next refresh (#499).
  if (token !== getToken()) return null
  setToken(newToken)
  if (user) setUserInfo(user)
  tokenRefreshedListeners.forEach(cb => cb(newToken))
  return { newToken, user }
}

// Eén verversingstimer voor de hele app, voor elke manier van inloggen (bij het laden en na het wachtwoordformulier,
// #1666): een nieuwe start ruimt de vorige op, en het einde van de sessie stopt hem (endSession, uitloggen).
export const REFRESH_RETRY_MS = 60 * 1000
const REFRESH_MARGIN_MS = 5 * 60 * 1000
let refreshTimer = null
let refreshGeneration = 0  // telt elke start en stop: een poging die nog liep, ziet zo dat ze achterhaald is

export function stopTokenRefresh() {
  refreshGeneration++
  if (refreshTimer) clearTimeout(refreshTimer)
  refreshTimer = null
}

const isValid = (token) => {
  const expiresAt = tokenExpiresAt(token)
  return !!expiresAt && expiresAt > Date.now()
}

// Ververst ca. 5 minuten voor het verlopen; na een tijdelijke fout elke minuut opnieuw met hetzelfde token, zolang
// dat geldt en nog het token van deze sessie is. Een oude timer ververst nooit het token van een voorbije sessie.
export function startTokenRefresh(token, delay) {
  stopTokenRefresh()
  if (!token || !isValid(token)) return
  const generation = refreshGeneration
  const refreshIn = delay ?? Math.max(REFRESH_RETRY_MS, tokenExpiresAt(token) - Date.now() - REFRESH_MARGIN_MS)
  refreshTimer = setTimeout(async () => {
    refreshTimer = null
    if (token !== getToken() || !isValid(token)) return
    const result = await refreshAuthToken(token)
    // Intussen uitgelogd, de sessie geëindigd (401) of opnieuw ingelogd: die stop of nieuwe start gaat voor.
    if (generation !== refreshGeneration) return
    if (result?.retry) startTokenRefresh(token, REFRESH_RETRY_MS)
    else if (result?.newToken) startTokenRefresh(result.newToken)
  }, refreshIn)
}

// A refused WebSocket handshake reaches the browser as a bare close 1006, the same as a
// network outage. Ask the server: only an explicit 401 ends the session (#480). The session
// endpoint exists with and without OIDC and returns no user data (#499).
export async function checkSession() {
  const token = getToken()
  if (!token) return
  try {
    const res = await fetch('/api/auth/session', { headers: { Authorization: `Bearer ${token}` } })
    if (res.status === 401) endSessionIfCurrent(token)
  } catch {
    // Offline: the socket keeps retrying, the token stays.
  }
}

// Retrieve stored SRAM user info (fallback, prefer fetchUserInfo for fresh data)
export function getStoredUserInfo() {
  return getUserInfo()
}

// De naam van de bewaarde sessie, voor als /api/auth/status niet antwoordt (offline, server weg; #670): de app
// toont zich dan met die sessie en de offline-melding. Zonder token is er niets te tonen en volgt het loginscherm.
export function bewaardeSessieNaam() {
  if (!getToken()) return null
  const info = getStoredUserInfo()
  return info ? info.name || info.username : 'user'
}

export async function login(username, password) {
  const res = await fetch("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || "Inloggen mislukt")
  }
  const data = await res.json()
  setToken(data.token)
  return data
}

// Revoke the token server-side (#479). Fire-and-forget: logging out locally never waits for it or fails on it.
export function logout(token) {
  if (!token) return
  fetch('/api/auth/logout', { method: 'POST', headers: { Authorization: `Bearer ${token}` } }).catch(() => {})
}

// Tokens are `base64url("<username>|<session start>|<expiry seconds>").<signature>` (older: no start); returns the expiry in ms.
export function tokenExpiresAt(token) {
  try {
    const decoded = atob(token.split('.')[0].replace(/-/g, '+').replace(/_/g, '/'))
    const seconds = Number(decoded.slice(decoded.lastIndexOf('|') + 1))
    return seconds > 0 ? seconds * 1000 : null
  } catch {
    return null
  }
}

// The chat socket carries the token as subprotocol ["bearer", token]: a browser
// cannot set headers on a WebSocket, and a query string ends up in logs (#103).
export function chatSocket() {
  const proto = location.protocol === 'https:' ? 'wss' : 'ws'
  const token = getToken()
  return new WebSocket(`${proto}://${location.host}/api/chat`, token ? ['bearer', token] : undefined)
}

// After a redirect back from /api/auth/oidc/callback, the token arrives in the
// fragment (#token=...), which a browser never sends to a server or proxy (#103).
// Pick it up, persist it, and strip it from the URL (it shouldn't linger in history).
export function consumeTokenFromUrl() {
  const params = new URLSearchParams(window.location.hash.slice(1))
  const token = params.get('token')
  if (!token) return null
  setToken(token)

  // Extract user_data if present (from SRAM OIDC callback) and persist it
  const userDataParam = params.get('user_data')
  let userData = null
  if (userDataParam) {
    try {
      userData = JSON.parse(decodeURIComponent(userDataParam))
      setUserInfo(userData)
    } catch {
      // Ignore parse errors
    }
  }

  params.delete('token')
  params.delete('user_data')
  const rest = params.toString()
  window.history.replaceState({}, '', window.location.pathname + window.location.search + (rest ? `#${rest}` : ''))

  return { token, userData }
}
