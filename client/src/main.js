import './style.css'
import { markets, view } from './view.js'
import { linkDisplay, paint } from './display.js'

const canvas = document.querySelector('canvas')
const announcement = document.querySelector('#spoken')
const connection = document.querySelector('#bridge')
const model = {
  page: 'status',
  marketIndex: 0,
  data: null,
  waiting: '',
  fault: '',
}
let sendGlasses,
  drawing = false,
  revision = 0,
  requestEpoch = 0
let currentScreen, lastAnnouncement
let polling = false

async function pushDisplay() {
  if (drawing || !sendGlasses) return
  drawing = true
  try {
    let seen
    do {
      seen = revision
      const frame = document.createElement('canvas')
      frame.width = canvas.width
      frame.height = canvas.height
      frame.getContext('2d').drawImage(canvas, 0, 0)
      await sendGlasses(frame)
    } while (seen !== revision)
  } catch (error) {
    connection.textContent = 'Glasses display interrupted'
    console.error('display:', error.message)
  } finally {
    drawing = false
  }
}

function render() {
  const screen = view(model)
  const key = JSON.stringify(screen)
  if (key === currentScreen) return
  currentScreen = key
  paint(canvas, screen)
  const note =
    screen.title ??
    (screen.kind === 'quote'
      ? screen.label + ' · ' + screen.data.state
      : screen.label)
  if (lastAnnouncement !== note) {
    console.info('BellLedger:', note)
    lastAnnouncement = note
    announcement.textContent = note
  }
  const canNavigate =
    !model.waiting &&
    (screen.kind === 'choose' || ['review', 'stop'].includes(model.page)) &&
    !model.fault
  document.querySelector('#previous').disabled = !canNavigate
  document.querySelector('#next').disabled = !canNavigate
  document.querySelector('#choose').disabled = !screen.action
  revision++
  void pushDisplay()
}

async function api(path, body) {
  const response = await fetch('/api/watch' + path, {
    method: body ? 'POST' : 'GET',
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body: body ? JSON.stringify(body) : undefined,
    cache: 'no-store',
    signal: AbortSignal.timeout(18000),
  })
  if (!response.ok) throw Error('Watch service returned ' + response.status)
  const data = await response.json()
  if (
    data.provider !== 'OKX' ||
    ![
      'idle',
      'connecting',
      'subscribed',
      'live',
      'stale',
      'offline',
      'stopped',
    ].includes(data.state)
  )
    throw Error('Unexpected watch status')
  return data
}

function observe(snapshot) {
  model.data = snapshot
  model.fault = ''
  const active = !['idle', 'stopped'].includes(snapshot.state)
  if (active && ['choose', 'review'].includes(model.page)) model.page = 'status'
  if (!active && model.page === 'stop') model.page = 'status'
  render()
}

async function refresh() {
  if (polling || model.waiting) return
  polling = true
  const epoch = requestEpoch
  try {
    const snapshot = await api('')
    if (epoch === requestEpoch) observe(snapshot)
  } catch (error) {
    if (epoch === requestEpoch) {
      model.fault = error.message
      render()
    }
  } finally {
    polling = false
  }
}

async function request(action) {
  if (model.waiting) return
  ++requestEpoch
  model.waiting = action
  render()
  try {
    const data = await api(
      '/' + action,
      action === 'start' ? { symbol: markets[model.marketIndex].symbol } : {},
    )
    model.page = 'status'
    model.waiting = ''
    observe(data)
  } catch (error) {
    // Recover by reading the authoritative state. Never repeat a possibly accepted write automatically.
    model.page = 'status'
    model.waiting = ''
    model.fault = error.message
    render()
    await refresh()
  }
}

function act(input) {
  if (model.waiting) return
  if (model.fault || !model.data) {
    if (input === 'choose') void refresh()
    return
  }
  const current = view(model)
  if (input !== 'choose') {
    if (model.page === 'review') model.page = 'choose'
    else if (model.page === 'stop') model.page = 'status'
    else if (current.kind === 'choose' && input !== 'back')
      model.marketIndex = 1 - model.marketIndex
  } else if (current.kind === 'choose') model.page = 'review'
  else if (model.page === 'review') {
    void request('start')
    return
  } else if (model.page === 'stop') {
    void request('stop')
    return
  } else if (model.data.state === 'stopped') model.page = 'choose'
  else model.page = 'stop'
  render()
}
for (const id of ['previous', 'next', 'choose'])
  document.querySelector('#' + id).onclick = () => act(id)
const bridgeWait = setTimeout(() => {
  connection.textContent = 'Browser controls available'
}, 2500)
linkDisplay(act)
  .then((send) => {
    clearTimeout(bridgeWait)
    sendGlasses = send
    connection.textContent = 'Even Hub connected'
    void pushDisplay()
  })
  .catch((error) => {
    clearTimeout(bridgeWait)
    connection.textContent = 'Browser controls available'
    console.warn('Glasses connection:', error.message)
  })
render()
void refresh()
setInterval(refresh, 1000)
