import { delta, markets, price, timeLabel } from './view.js'

export function paint(canvas, screen) {
  const g = canvas.getContext('2d', { alpha: false })
  const white = '#ffffff',
    muted = '#bebebe'
  g.fillStyle = '#000'
  g.fillRect(0, 0, 576, 288)
  function line(x, y, x2, y2, shade = '#888') {
    g.strokeStyle = shade
    g.lineWidth = 1
    g.beginPath()
    g.moveTo(x, y)
    g.lineTo(x2, y2)
    g.stroke()
  }
  function text(
    value,
    x,
    y,
    size,
    weight = 500,
    shade = white,
    align = 'left',
    max = 530,
  ) {
    g.fillStyle = shade
    g.textBaseline = 'alphabetic'
    g.textAlign = align
    g.font = weight + ' ' + size + 'px Arial, sans-serif'
    g.fillText(String(value), x, y, max)
  }
  // A four-tick market mark and a compact masthead leave room for the actual quote.
  g.fillStyle = white
  for (const [i, h] of [10, 19, 13, 17].entries())
    g.fillRect(19 + i * 5, 28 - h, 3, h)
  text('BellLedger', 49, 29, 22, 700)
  text(screen.label, 556, 28, 18, 600, muted, 'right')
  line(18, 42, 558, 42)
  if (screen.kind === 'choose') {
    text('Market watch', 18, 83, 34, 700)
    markets.forEach((m, i) => {
      const y = 96 + i * 55
      const selected = screen.marketIndex === i
      if (selected) {
        g.fillStyle = white
        g.fillRect(18, y, 540, 49)
      }
      const shade = selected ? '#000' : white
      text(m.name, 35, y + 33, 26, 650, shade)
      text(m.symbol, 538, y + 31, 20, 600, shade, 'right')
    })
  } else if (screen.kind === 'quote') {
    const { quote, baseline } = screen.data
    text(
      screen.stale ? 'LAST SEEN  /  STALE' : 'LIVE  /  LAST PRICE',
      18,
      70,
      19,
      700,
    )
    text(price(quote?.last), 18, 126, 53, 700, white, 'left', 415)
    text('USDT', 555, 123, 23, 600, muted, 'right')
    text('Since start', 20, 161, 21, 500, muted)
    text(
      delta(quote?.last, baseline) + ' USDT',
      555,
      161,
      24,
      700,
      white,
      'right',
    )
    line(20, 176, 556, 176)
    text('Bid ' + price(quote?.bid), 20, 207, 21, 500)
    text('Ask ' + price(quote?.ask), 555, 207, 21, 500, white, 'right')
  } else {
    text(screen.title, 18, 108, 42, 700)
    screen.lines.forEach((v, i) => text(v, 20, 153 + i * 32, 23, 500, muted))
  }
  line(18, 231, 558, 231)
  text(screen.action, 20, 269, 23, 650)
  const hint =
    screen.kind === 'quote' ? timeLabel(screen.data.quote?.ts) : screen.hint
  if (hint) text(hint, 556, 268, 19, 500, muted, 'right')
}

export function inputAction(e) {
  const event = e.textEvent ?? e.sysEvent
  if (!event) return
  // Protobuf omits zero-valued CLICK_EVENT on touch-sourced system events.
  const sourceIsTouch = [1, 2, 3].includes(e.sysEvent?.eventSource)
  const type = event.eventType ?? (e.textEvent || sourceIsTouch ? 0 : undefined)
  return ['choose', 'previous', 'next', 'back'][type]
}

export async function linkDisplay(onInput) {
  const {
    waitForEvenAppBridge,
    StartUpPageCreateResult,
    ImageRawDataUpdateResult,
  } = await import('@evenrealities/even_hub_sdk')
  const hub = await waitForEvenAppBridge()
  const tiles = [
    [0, 0],
    [288, 0],
    [0, 144],
    [288, 144],
  ].map(([x, y], i) => ({
    containerID: i + 2,
    containerName: 'pane' + i,
    xPosition: x,
    yPosition: y,
    width: 288,
    height: 144,
  }))
  const input = {
    containerID: 1,
    containerName: 'keys',
    xPosition: 0,
    yPosition: 0,
    width: 576,
    height: 288,
    content: '',
    isEventCapture: 1,
  }
  const result = await hub.createStartUpPageContainer({
    containerTotalNum: 5,
    textObject: [input],
    imageObject: tiles,
  })
  if (result !== StartUpPageCreateResult.success)
    throw Error('Glasses rejected the display layout')
  hub.onEvenHubEvent((e) => {
    const action = inputAction(e)
    if (action) onInput(action)
  })
  const buffer = document.createElement('canvas')
  buffer.width = 288
  buffer.height = 144
  const g = buffer.getContext('2d')
  const previous = []
  return async (canvas) => {
    for (const tile of tiles) {
      g.drawImage(
        canvas,
        tile.xPosition,
        tile.yPosition,
        288,
        144,
        0,
        0,
        288,
        144,
      )
      const data = buffer.toDataURL('image/png').split(',')[1]
      if (previous[tile.containerID] === data) continue
      const status = await hub.updateImageRawData({
        containerID: tile.containerID,
        containerName: tile.containerName,
        imageData: data,
      })
      if (!ImageRawDataUpdateResult.isSuccess(status))
        throw Error('Display update was not accepted')
      previous[tile.containerID] = data
    }
  }
}
