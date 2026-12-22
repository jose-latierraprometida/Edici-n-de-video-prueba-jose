// toca SUB MANU salida.wav segundos  < eventos "t estado nota vel"
import AVFoundation
func cc(_ s: String) -> UInt32 { var x: UInt32 = 0; for b in s.padding(toLength:4,withPad:" ",startingAt:0).utf8 { x = x<<8 | UInt32(b) }; return x }
let A = CommandLine.arguments
let desc = AudioComponentDescription(componentType: kAudioUnitType_MusicDevice, componentSubType: cc(A[1]), componentManufacturer: cc(A[2]), componentFlags: 0, componentFlagsMask: 0)
var ev: [(Double, UInt8, UInt8, UInt8)] = []
while let l = readLine() { let p = l.split(separator: " "); if p.count >= 3 { ev.append((Double(p[0])!, UInt8(p[1])!, UInt8(p[2])!, p.count > 3 ? UInt8(p[3])! : 0)) } }
let sr = 48000.0, dur = Double(A[4])!
let eng = AVAudioEngine(); let fmt = AVAudioFormat(standardFormatWithSampleRate: sr, channels: 2)!
var unidad: AVAudioUnit? = nil; var fin = false
AVAudioUnit.instantiate(with: desc, options: []) { u, e in unidad = u; fin = true; if let e = e { print("error", e) } }
while !fin { RunLoop.main.run(until: Date().addingTimeInterval(0.1)) }
guard let u = unidad as? AVAudioUnitMIDIInstrument ?? unidad else { print("no cargó"); exit(1) }
let pre = u.auAudioUnit.factoryPresets ?? []
print("presets", pre.count, pre.prefix(12).map { "\($0.number):\($0.name)" }, "actual", u.auAudioUnit.currentPreset?.name ?? "-")
if A.count > 5, let n = Int(A[5]), let q = pre.first(where: { $0.number == n }) { u.auAudioUnit.currentPreset = q; print("uso", q.name) }
try eng.enableManualRenderingMode(.offline, format: fmt, maximumFrameCount: 512)
eng.attach(u); eng.connect(u, to: eng.mainMixerNode, format: fmt)
try eng.start()
RunLoop.main.run(until: Date().addingTimeInterval(8))   // deja cargar las muestras
let midi = u.auAudioUnit.scheduleMIDIEventBlock
let buf = AVAudioPCMBuffer(pcmFormat: fmt, frameCapacity: 512)!
let out = try AVAudioFile(forWriting: URL(fileURLWithPath: A[3]), settings: [AVFormatIDKey: kAudioFormatLinearPCM, AVSampleRateKey: sr, AVNumberOfChannelsKey: 2, AVLinearPCMBitDepthKey: 32, AVLinearPCMIsFloatKey: true])
var i = 0, n = 0.0; ev.sort { $0.0 < $1.0 }
while n < dur * sr {
  while i < ev.count, ev[i].0 * sr < n + 512 { let b: [UInt8] = [ev[i].1, ev[i].2, ev[i].3]; midi?(AUEventSampleTimeImmediate + Int64(max(ev[i].0 * sr - n, 0)), 0, (b[0] & 0xF0) == 0xC0 ? 2 : 3, b); i += 1 }
  if try eng.renderOffline(512, to: buf) == .success { try out.write(from: buf) }
  n += 512
  if Int(n / 512) % 40 == 0 { RunLoop.main.run(until: Date().addingTimeInterval(0.002)) }
}
print("listo")
