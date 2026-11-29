import { test } from 'node:test'
import assert from 'node:assert/strict'
import { view, price, delta, timeLabel } from '../src/view.js'
import { inputAction } from '../src/display.js'

const base = {
  page: 'status',
  marketIndex: 0,
  data: { provider: 'OKX', state: 'idle' },
}
test('native simulator taps omit the zero enum, and lifecycle events never select a market', () => {
  assert.equal(inputAction({ sysEvent: { eventSource: 1 } }), 'choose')
  assert.equal(
    inputAction({ sysEvent: { eventType: 4, eventSource: 1 } }),
    undefined,
  )
  assert.equal(inputAction({ sysEvent: {} }), undefined)
  assert.equal(inputAction({ textEvent: { eventType: 2 } }), 'next')
  assert.equal(inputAction({ textEvent: { eventType: 3 } }), 'back')
})
test('empty, connecting and unavailable quotes remain explicit', () => {
  assert.equal(price(null), '—')
  assert.equal(timeLabel(undefined), 'Awaiting timestamp')
  assert.equal(view({ ...base, data: null }).title, 'Connecting…')
  assert.equal(view({ ...base, fault: 'timeout' }).title, 'Service unavailable')
})
test('both supported markets lead to a review before subscription', () => {
  for (const [marketIndex, name] of ['Bitcoin', 'Ethereum'].entries()) {
    assert.equal(view({ ...base, marketIndex }).kind, 'choose')
    assert.equal(view({ ...base, page: 'review', marketIndex }).title, name)
  }
})
test('provider acknowledgement, a quote and freshness are separate display states', () => {
  assert.equal(
    view({ ...base, data: { state: 'subscribed' } }).title,
    'Subscribed',
  )
  assert.equal(view({ ...base, data: { state: 'stale' } }).stale, true)
  assert.equal(view({ ...base, data: { state: 'live' } }).stale, false)
  assert.equal(
    view({ ...base, data: { state: 'offline' } }).title,
    'Feed offline',
  )
})
test('starting a different market labels the new subscription while awaiting its receipt', () => {
  const screen = view({
    ...base,
    marketIndex: 1,
    data: { state: 'stopped', symbol: 'BTC-USDT' },
    waiting: 'start',
  })
  assert.equal(screen.label, 'ETH-USDT')
  assert.equal(screen.title, 'Starting watch…')
})
test('only an explicit unsubscribe receipt claims a confirmed stop', () => {
  const localStop = view({ ...base, data: { state: 'stopped', ack: null } })
  assert.equal(localStop.title, 'Stopped locally')
  assert.equal(localStop.action, 'Choose market')
  assert.equal(
    view({ ...base, data: { state: 'stopped', ack: 'unsubscribe' } }).title,
    'Watch stopped',
  )
  assert.equal(view({ ...base, waiting: 'stop' }).title, 'Stopping watch…')
})
test('movement is change in quote currency since the first observation', () => {
  assert.equal(delta('3002.1', '3000'), '+2.10')
  assert.equal(delta('6.00', '7.23'), '−1.23')
  assert.equal(delta('0.00', null), '—')
  assert.equal(price('123456.789'), '123,456.79')
  assert.equal(timeLabel(Date.UTC(2026, 10, 29, 19, 0, 7)), '19:00:07 UTC')
})
