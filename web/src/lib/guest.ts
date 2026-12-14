/** 网页游客身份：本地生成一次随机 id 并存起来，服务端当「坐这排的人是谁」。 */

const ID_KEY = 'arena.guest.id'
const NAME_KEY = 'arena.guest.name'
const ID_RE = /^[A-Za-z0-9_-]{6,64}$/

function randomId(): string {
  try {
    if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
      return crypto.randomUUID().replace(/-/g, '')
    }
  } catch {
    /* ignore */
  }
  let out = ''
  for (let i = 0; i < 24; i += 1) out += Math.floor(Math.random() * 36).toString(36)
  return out
}

export function getGuestId(): string {
  if (typeof localStorage === 'undefined') return 'guestfallback0001'
  let id = localStorage.getItem(ID_KEY)
  if (!id || !ID_RE.test(id)) {
    id = randomId()
    localStorage.setItem(ID_KEY, id)
  }
  return id
}

export function getGuestName(): string {
  if (typeof localStorage === 'undefined') return '观众'
  return localStorage.getItem(NAME_KEY) || '观众'
}

export function setGuestName(name: string): void {
  if (typeof localStorage !== 'undefined') {
    localStorage.setItem(NAME_KEY, (name || '观众').trim().slice(0, 32) || '观众')
  }
}
