import type { Preferences } from './api'

let context: AudioContext | undefined

// A short, damped burst of noise gives controls a paper-tap sound.
export function tap({ sound, volume = 0.5 }: Preferences) {
  if (!sound || !volume || !window.AudioContext) return
  try {
    context ??= new AudioContext()
    if (context.state === 'suspended') void context.resume().catch(() => undefined)
    const source = context.createBufferSource()
    const samples = context.createBuffer(1, Math.floor(context.sampleRate * 0.045), context.sampleRate)
    const data = samples.getChannelData(0)
    for (let i = 0; i < data.length; i++) {
      data[i] = (2 * Math.random() - 1) * Math.exp(-7 * i / data.length) * volume * 0.22
    }
    source.buffer = samples
    source.connect(context.destination)
    source.start()
  } catch {
    // Sound is optional on devices with autoplay or hardware restrictions.
  }
}
