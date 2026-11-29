export const markets = [
  { symbol: 'BTC-USDT', name: 'Bitcoin', code: 'BTC' },
  { symbol: 'ETH-USDT', name: 'Ethereum', code: 'ETH' },
]

const decimal = new Intl.NumberFormat('en-US', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

export function price(value) {
  if (value == null || value === '' || !Number.isFinite(Number(value)))
    return '—'
  return decimal.format(Number(value))
}

export function delta(value, baseline) {
  if (value == null || baseline == null) return '—'
  const change = Number(value) - Number(baseline)
  if (!Number.isFinite(change)) return '—'
  return (change > 0 ? '+' : change < 0 ? '−' : '') + price(Math.abs(change))
}

export function timeLabel(ts) {
  const when = Number(ts)
  return Number.isFinite(when) && when > 0
    ? new Date(when).toISOString().slice(11, 19) + ' UTC'
    : 'Awaiting timestamp'
}

export function view(model) {
  const { page, marketIndex, data, waiting, fault } = model
  const selected = markets[marketIndex]
  const market =
    waiting === 'start'
      ? selected
      : (markets.find((x) => x.symbol === data?.symbol) ?? selected)
  if (fault || !data)
    return {
      kind: 'notice',
      label: 'CONNECTION',
      title: fault ? 'Service unavailable' : 'Connecting…',
      lines: [
        fault
          ? 'Watch status cannot be confirmed.'
          : 'Checking the market service.',
      ],
      action: fault ? 'Tap to retry' : '',
    }
  if (waiting)
    return {
      kind: 'notice',
      label: market.symbol,
      title: waiting === 'start' ? 'Starting watch…' : 'Stopping watch…',
      lines: ['Waiting for OKX to confirm.'],
      action: '',
    }
  if (page === 'stop')
    return {
      kind: 'notice',
      label: market.symbol,
      title: 'Stop this watch?',
      lines: ['Close the public ticker subscription.'],
      action: 'Tap to stop',
      hint: 'Swipe to keep',
    }
  if (page === 'review')
    return {
      kind: 'notice',
      label: 'OKX SPOT MARKET',
      title: markets[marketIndex].name,
      lines: [
        markets[marketIndex].symbol + '  /  Public ticker',
        'Compare each update with the first price.',
      ],
      action: 'Tap to start',
      hint: 'Swipe to go back',
    }
  if (page === 'choose')
    return {
      kind: 'choose',
      label: 'CHOOSE A MARKET',
      marketIndex,
      action: 'Tap to review',
      hint: 'Swipe to switch',
    }
  if (data.state === 'stopped' && data.ack === 'unsubscribe')
    return {
      kind: 'notice',
      label: market.symbol,
      title: 'Watch stopped',
      lines: ['OKX confirmed the unsubscribe.'],
      action: 'Choose market',
    }
  if (data.state === 'stopped')
    return {
      kind: 'notice',
      label: market.symbol,
      title: 'Stopped locally',
      lines: ['OKX did not confirm the unsubscribe.'],
      action: 'Choose market',
    }
  if (data.state === 'live' || data.state === 'stale')
    return {
      kind: 'quote',
      label: market.symbol,
      stale: data.state === 'stale',
      data,
      action: 'Tap to stop',
      hint: '',
    }
  if (data.state === 'subscribed')
    return {
      kind: 'notice',
      label: market.symbol,
      title: 'Subscribed',
      lines: [
        'OKX confirmed the subscription.',
        'Waiting for the first price.',
      ],
      action: 'Tap to stop',
    }
  if (data.state === 'offline' || data.state === 'connecting')
    return {
      kind: 'notice',
      label: market.symbol,
      title: data.state === 'offline' ? 'Feed offline' : 'Connecting…',
      lines: ['Waiting for a confirmed feed.'],
      action: 'Tap to stop',
    }
  return {
    kind: 'choose',
    label: 'CHOOSE A MARKET',
    marketIndex,
    action: 'Tap to review',
    hint: 'Swipe to switch',
  }
}
