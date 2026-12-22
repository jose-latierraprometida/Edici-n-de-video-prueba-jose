// aisla ENTRADA.wav SALIDA.wav MEZCLA(0-100) [calidad 0|1]: aislador de voz de macOS (AUSoundIsolation), sin conexión
import AVFoundation
let a = CommandLine.arguments
let ent = try! AVAudioFile(forReading: URL(fileURLWithPath: a[1])), f = ent.processingFormat
let d = AudioComponentDescription(componentType: kAudioUnitType_Effect, componentSubType: 0x766f6973, componentManufacturer: kAudioUnitManufacturer_Apple, componentFlags: 0, componentFlagsMask: 0)
let m = AVAudioEngine(), p = AVAudioPlayerNode(), e = AVAudioUnitEffect(audioComponentDescription: d)
m.attach(p); m.attach(e); m.connect(p, to: e, format: f); m.connect(e, to: m.mainMixerNode, format: f)
let r1 = AudioUnitSetParameter(e.audioUnit, 0, kAudioUnitScope_Global, 0, Float(a[3])!, 0)
let r2 = AudioUnitSetParameter(e.audioUnit, 1, kAudioUnitScope_Global, 0, a.count > 4 ? Float(a[4])! : 1, 0)
try! m.enableManualRenderingMode(.offline, format: f, maximumFrameCount: 4096)
try! m.start(); p.scheduleFile(ent, at: nil); p.play()
let atraso = Int(e.auAudioUnit.latency * f.sampleRate)
print("parametros", r1, r2, "atraso", atraso)
let sal = try! AVAudioFile(forWriting: URL(fileURLWithPath: a[2]), settings: [AVFormatIDKey: kAudioFormatLinearPCM, AVSampleRateKey: f.sampleRate, AVNumberOfChannelsKey: f.channelCount, AVLinearPCMBitDepthKey: 24, AVLinearPCMIsFloatKey: false])
let b = AVAudioPCMBuffer(pcmFormat: m.manualRenderingFormat, frameCapacity: 4096)!
let total = ent.length + AVAudioFramePosition(atraso)
while m.manualRenderingSampleTime < total {
  if try! m.renderOffline(AVAudioFrameCount(min(4096, total - m.manualRenderingSampleTime)), to: b) == .success { try! sal.write(from: b) }
}
